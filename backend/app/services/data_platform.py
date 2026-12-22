"""Local data-platform integrations used by the scheduled demo pipeline."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import math
import os
import threading
import uuid
from pathlib import Path
from typing import Any

import httpx

from app.services import corridor as corridor_cfg
from app.services import fx, regulatory_rag

logger = logging.getLogger(__name__)

_NEO4J_URL = os.environ.get("XPAY_NEO4J_HTTP_URL", "").rstrip("/")
_QDRANT_URL = os.environ.get("XPAY_QDRANT_URL", "").rstrip("/")
_DUCKDB_PATH = Path(
    os.environ.get(
        "XPAY_DUCKDB_PATH",
        str(Path(__file__).resolve().parents[2] / "data" / "warehouse" / "xpay.duckdb"),
    )
)
_PARQUET_PATH = Path(
    os.environ.get(
        "XPAY_PARQUET_PATH",
        str(Path(__file__).resolve().parents[2] / "data" / "lake" / "fx_observations.parquet"),
    )
)
_QDRANT_COLLECTION = "regulatory_chunks"
_CONNECTOR_TIMEOUT = 3.0
_WRITE_LOCK = threading.Lock()


class DataPlatformUnavailable(RuntimeError):
    pass


def _duckdb():
    try:
        import duckdb
    except ImportError as exc:
        raise DataPlatformUnavailable("DuckDB dependency is not installed") from exc
    return duckdb


def _neo4j_post(statements: list[dict[str, Any]]) -> dict:
    if not _NEO4J_URL:
        raise DataPlatformUnavailable("Neo4j URL is not configured")
    auth = None
    user = os.environ.get("XPAY_NEO4J_USER")
    password = os.environ.get("XPAY_NEO4J_PASSWORD")
    if user and password:
        auth = (user, password)
    response = httpx.post(
        _NEO4J_URL,
        json={"statements": statements},
        auth=auth,
        timeout=_CONNECTOR_TIMEOUT,
    )
    response.raise_for_status()
    body = response.json()
    errors = body.get("errors", [])
    if errors:
        raise DataPlatformUnavailable(f"Neo4j query failed: {errors[0].get('message', 'unknown error')}")
    return body


def _qdrant_request(method: str, path: str, payload: dict | None = None) -> dict:
    if not _QDRANT_URL:
        raise DataPlatformUnavailable("Qdrant URL is not configured")
    response = httpx.request(
        method,
        f"{_QDRANT_URL}{path}",
        json=payload,
        timeout=_CONNECTOR_TIMEOUT,
    )
    response.raise_for_status()
    return response.json()


def _ensure_qdrant_collection() -> None:
    response = httpx.get(
        f"{_QDRANT_URL}/collections/{_QDRANT_COLLECTION}",
        timeout=_CONNECTOR_TIMEOUT,
    )
    if response.status_code == 404:
        created = _qdrant_request(
            "PUT",
            f"/collections/{_QDRANT_COLLECTION}",
            {"vectors": {"size": regulatory_rag.DIM, "distance": "Cosine"}},
        )
        if created.get("status") != "ok":
            raise DataPlatformUnavailable("Qdrant collection creation was not confirmed")
        return
    response.raise_for_status()
    collection = response.json().get("result", {})
    size = collection.get("config", {}).get("params", {}).get("vectors", {}).get("size")
    if size != regulatory_rag.DIM:
        raise DataPlatformUnavailable(
            f"Qdrant collection dimension {size} does not match {regulatory_rag.DIM}"
        )


def _observation_id(record: dict) -> str:
    stable = "|".join(
        str(record.get(key, ""))
        for key in ("corridor", "pair", "source", "fetched_at", "rate_exact")
    )
    return hashlib.sha256(stable.encode("utf-8")).hexdigest()


def _write_fx_records(records: list[dict]) -> int:
    if not records:
        return 0
    duckdb = _duckdb()
    _DUCKDB_PATH.parent.mkdir(parents=True, exist_ok=True)
    _PARQUET_PATH.parent.mkdir(parents=True, exist_ok=True)
    try:
        with _WRITE_LOCK, duckdb.connect(str(_DUCKDB_PATH)) as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS fx_observations (
                    id VARCHAR PRIMARY KEY,
                    corridor VARCHAR NOT NULL,
                    pair VARCHAR NOT NULL,
                    source VARCHAR NOT NULL,
                    rate DECIMAL(20, 8) NOT NULL,
                    fetched_at TIMESTAMPTZ NOT NULL,
                    source_url VARCHAR
                )
                """
            )
            for record in records:
                connection.execute(
                    """
                    INSERT INTO fx_observations
                        (id, corridor, pair, source, rate, fetched_at, source_url)
                    VALUES (?, ?, ?, ?, ?, CAST(? AS TIMESTAMPTZ), ?)
                    ON CONFLICT (id) DO NOTHING
                    """,
                    [
                        record["id"],
                        record["corridor"],
                        record["pair"],
                        record["source"],
                        record["rate_exact"],
                        record["fetched_at"],
                        record.get("source_url"),
                    ],
                )
            temp_path = _PARQUET_PATH.with_name(f"{_PARQUET_PATH.stem}.tmp.parquet")
            temp_path.unlink(missing_ok=True)
            escaped = str(temp_path).replace("'", "''")
            connection.execute(
                f"COPY (SELECT * FROM fx_observations ORDER BY fetched_at, source) "
                f"TO '{escaped}' (FORMAT PARQUET)"
            )
            os.replace(temp_path, _PARQUET_PATH)
    except duckdb.Error as exc:
        raise DataPlatformUnavailable(f"DuckDB write failed: {exc}") from exc
    return len(records)


def _record_from_payload(
    payload: dict,
    *,
    corridor: str,
    source: str | None = None,
) -> dict | None:
    if payload.get("ok") is not True:
        return None
    try:
        rate = float(payload["rate_exact"])
        if not math.isfinite(rate) or rate <= 0:
            return None
        fetched_at = str(payload["fetched_at"])
        pair = str(payload["pair"])
    except (KeyError, TypeError, ValueError):
        return None
    record = {
        "corridor": corridor,
        "pair": pair,
        "source": source or str(payload.get("source") or payload.get("source_url") or "unknown"),
        "rate_exact": str(payload["rate_exact"]),
        "fetched_at": fetched_at,
        "source_url": payload.get("source_url"),
    }
    record["id"] = _observation_id(record)
    return record


def _persist_neo4j_observations(records: list[dict]) -> int:
    if not records:
        return 0
    _neo4j_post(
        [
            {
                "statement": (
                    "UNWIND $rows AS row "
                    "MERGE (c:FxCorridor {code: row.corridor}) "
                    "MERGE (o:FxObservation {id: row.id}) "
                    "SET o.pair = row.pair, o.source = row.source, "
                    "o.rate = row.rate, o.fetched_at = row.fetched_at, "
                    "o.source_url = row.source_url "
                    "MERGE (c)-[:HAS_OBSERVATION]->(o)"
                ),
                "parameters": {
                    "rows": [
                        {
                            **record,
                            "rate": float(record["rate_exact"]),
                        }
                        for record in records
                    ]
                },
            }
        ]
    )
    return len(records)


def ingest_fx_cycle(primary_results: dict[str, dict]) -> dict:
    """Fetch cross-check sources and persist all successful FX observations."""
    records: list[dict] = []
    fetch_errors: list[dict] = []
    for corridor, primary in primary_results.items():
        cfg = corridor_cfg.load_corridor(corridor)
        for payload, source in (
            (primary, "open_er_api"),
            (
                fx.fetch_secondary_public_fx(cfg["source_currency"], cfg["dest_currency"]),
                "exchange_rate_api",
            ),
        ):
            item = _record_from_payload(payload, corridor=corridor, source=source)
            if item:
                records.append(item)
            elif payload.get("ok") is not True:
                fetch_errors.append(
                    {"source": source, "corridor": corridor, "error": payload.get("error")}
                )

    bank_reference = fx.fetch_bangladesh_bank_reference()
    bank_record = _record_from_payload(
        bank_reference,
        corridor="official_reference",
        source="bangladesh_bank_html",
    )
    if bank_record:
        records.append(bank_record)
    elif bank_reference.get("ok") is not True:
        fetch_errors.append(
            {"source": "bangladesh_bank_html", "error": bank_reference.get("error")}
        )

    outcomes: dict[str, Any] = {
        "observations": len(records),
        "source_errors": fetch_errors,
        "stores": {},
    }
    outcomes["stores"].update(persist_observations(records))
    return outcomes


def persist_observations(records: list[dict]) -> dict:
    outcomes: dict[str, dict] = {}
    for name, writer in (
        ("duckdb_parquet", _write_fx_records),
        ("neo4j", _persist_neo4j_observations),
    ):
        try:
            outcomes[name] = {
                "status": "ok",
                "records": writer(records),
            }
        except (DataPlatformUnavailable, OSError, httpx.HTTPError) as exc:
            logger.warning("FX data pipeline store %s unavailable: %s", name, exc)
            outcomes[name] = {"status": "error", "error": str(exc)}
    return outcomes


def ingest_partner_observation(corridor: str, payload: dict) -> dict:
    cfg = corridor_cfg.load_corridor(corridor)
    record = _record_from_payload(
        {
            "ok": True,
            "pair": f"{cfg['source_currency']}/{cfg['dest_currency']}",
            "rate_exact": payload["mid_market_exact"],
            "fetched_at": payload["pushed_at"],
            "source_url": "partner-auto-push",
        },
        corridor=corridor,
        source="partner_auto_push",
    )
    return persist_observations([record] if record else [])


def ingest_regulatory_corpus() -> dict:
    """Index regulatory chunks in Qdrant and persist their entity graph in Neo4j."""
    docs = regulatory_rag._corpus()
    qdrant_count = 0
    neo4j_count = 0
    errors: dict[str, str] = {}

    if docs and _QDRANT_URL:
        try:
            _ensure_qdrant_collection()
            points = []
            for doc in docs:
                vector = regulatory_rag._lexical_embed(doc["contextual_text"])
                point_id = str(uuid.uuid5(uuid.NAMESPACE_URL, doc["id"]))
                points.append(
                    {
                        "id": point_id,
                        "vector": vector,
                        "payload": {
                            "id": doc["id"],
                            "title": doc["title"],
                            "section": doc["section"],
                            "source": doc["source"],
                            "domain": doc["domain"],
                            "text": doc["text"],
                            "contextual_text": doc["contextual_text"],
                        },
                    }
                )
            for offset in range(0, len(points), 64):
                result = _qdrant_request(
                    "PUT",
                    f"/collections/{_QDRANT_COLLECTION}/points?wait=true",
                    {"points": points[offset : offset + 64]},
                )
                if result.get("status") != "ok":
                    raise DataPlatformUnavailable("Qdrant upsert was not confirmed")
            qdrant_count = len(points)
        except (DataPlatformUnavailable, OSError, httpx.HTTPError) as exc:
            logger.warning("Regulatory vector indexing failed: %s", exc)
            errors["qdrant"] = str(exc)

    if docs and _NEO4J_URL:
        try:
            rows = []
            pairs: set[tuple[str, str]] = set()
            for doc in docs:
                entities = [
                    {
                        "key": f"{kind}:{name.lower()}",
                        "name": name,
                        "kind": kind,
                    }
                    for name, kind in regulatory_rag._extract_entities(doc["text"])
                ]
                keys = sorted({entity["key"] for entity in entities})
                for index, left in enumerate(keys):
                    for right in keys[index + 1 :]:
                        pairs.add((left, right))
                rows.append(
                    {
                        "id": doc["id"],
                        "title": doc["title"],
                        "source": doc["source"],
                        "text": doc["text"],
                        "entities": entities,
                    }
                )
            _neo4j_post(
                [
                    {
                        "statement": (
                            "UNWIND $rows AS row "
                            "MERGE (c:CorpusChunk {id: row.id}) "
                            "SET c.title = row.title, c.source = row.source, c.text = row.text "
                            "WITH c, row UNWIND row.entities AS entity "
                            "MERGE (e:RegulatoryEntity {key: entity.key}) "
                            "SET e.name = entity.name, e.kind = entity.kind "
                            "MERGE (c)-[:MENTIONS]->(e)"
                        ),
                        "parameters": {"rows": rows},
                    },
                    {
                        "statement": (
                            "UNWIND $pairs AS pair "
                            "MATCH (a:RegulatoryEntity {key: pair[0]}) "
                            "MATCH (b:RegulatoryEntity {key: pair[1]}) "
                            "MERGE (a)-[:CO_OCCURS_WITH]-(b)"
                        ),
                        "parameters": {"pairs": [list(pair) for pair in sorted(pairs)]},
                    },
                ]
            )
            neo4j_count = len(rows)
        except (DataPlatformUnavailable, OSError, httpx.HTTPError) as exc:
            logger.warning("Regulatory graph indexing failed: %s", exc)
            errors["neo4j"] = str(exc)

    return {
        "documents": len(docs),
        "qdrant_points": qdrant_count,
        "neo4j_chunks": neo4j_count,
        "errors": errors,
    }


def search_vector_chunks(vector: list[float], limit: int = 3) -> list[dict]:
    if not _QDRANT_URL:
        return []
    try:
        result = _qdrant_request(
            "POST",
            f"/collections/{_QDRANT_COLLECTION}/points/search",
            {"vector": vector, "limit": limit, "with_payload": True},
        )
    except (DataPlatformUnavailable, OSError, httpx.HTTPError) as exc:
        logger.warning("Qdrant search unavailable; using local RAG fallback: %s", exc)
        return []
    return result.get("result", [])


def search_graph_chunks(entity_keys: list[str], limit: int = 3) -> list[dict]:
    if not _NEO4J_URL or not entity_keys:
        return []
    try:
        body = _neo4j_post(
            [
                {
                    "statement": (
                        "UNWIND $keys AS key "
                        "MATCH (c:CorpusChunk)-[:MENTIONS]->(e:RegulatoryEntity {key: key}) "
                        "RETURN c.id AS id, count(DISTINCT e) AS score "
                        "ORDER BY score DESC LIMIT $limit"
                    ),
                    "parameters": {"keys": entity_keys, "limit": limit},
                    "resultDataContents": ["row"],
                }
            ]
        )
    except (DataPlatformUnavailable, OSError, httpx.HTTPError) as exc:
        logger.warning("Neo4j retrieval unavailable; using local graph fallback: %s", exc)
        return []
    results = body.get("results", [])
    if not results:
        return []
    columns = results[0].get("columns", [])
    return [dict(zip(columns, row)) for item in results[0].get("data", []) for row in [item["row"]]]


def fx_history(
    corridor: str,
    limit: int = 100,
    source: str | None = None,
) -> list[dict]:
    if not _DUCKDB_PATH.exists():
        return []
    duckdb = _duckdb()
    with _WRITE_LOCK, duckdb.connect(str(_DUCKDB_PATH), read_only=True) as connection:
        table_exists = connection.execute(
            "SELECT count(*) FROM information_schema.tables WHERE table_name = 'fx_observations'"
        ).fetchone()[0]
        if not table_exists:
            return []
        query = """
            SELECT corridor, pair, source, CAST(rate AS DOUBLE) AS rate,
                   CAST(fetched_at AS VARCHAR) AS fetched_at, source_url
            FROM fx_observations WHERE corridor = ?
        """
        params: list[Any] = [corridor]
        if source is not None:
            query += " AND source = ?"
            params.append(source)
        query += """
            ORDER BY fetched_at DESC
            LIMIT ?
        """
        params.append(max(1, min(limit, 1000)))
        rows = connection.execute(query, params).fetchall()
    return [
        {
            "corridor": row[0],
            "pair": row[1],
            "source": row[2],
            "rate": row[3],
            "fetched_at": row[4],
            "source_url": row[5],
        }
        for row in reversed(rows)
    ]


def fx_anomaly_summary(corridor: str, source: str = "open_er_api") -> dict:
    """Flag the latest FX observation using a robust median/MAD score."""
    history = fx_history(corridor, limit=1000, source=source)
    if len(history) < 5:
        return {
            "corridor": corridor,
            "method": "median absolute deviation (MAD)",
            "status": "insufficient_history",
            "observations": len(history),
            "threshold": 3.5,
        }
    rates = [float(item["rate"]) for item in history]

    def median(values: list[float]) -> float:
        mid = len(values) // 2
        return values[mid] if len(values) % 2 else (values[mid - 1] + values[mid]) / 2

    center = median(sorted(rates[:-1]))
    mad = median(sorted(abs(value - center) for value in rates[:-1]))
    latest = rates[-1]
    score = 0.0 if mad == 0 and latest == center else (
        1000.0 if mad == 0 else 0.6745 * abs(latest - center) / mad
    )
    return {
        "corridor": corridor,
        "source": source,
        "method": "median absolute deviation (MAD)",
        "status": "anomaly" if score > 3.5 else "normal",
        "observations": len(rates),
        "baseline_median": round(center, 8),
        "latest_rate": round(latest, 8),
        "robust_z_score": score,
        "threshold": 3.5,
    }


def graph_snapshot(limit: int = 100) -> dict:
    if not _NEO4J_URL:
        raise DataPlatformUnavailable("Neo4j URL is not configured")
    body = _neo4j_post(
        [
            {
                "statement": (
                    "MATCH (a)-[r]->(b) "
                    "RETURN labels(a)[0] AS source_type, "
                    "coalesce(a.code, a.key, a.id) AS source_id, "
                    "type(r) AS relation, labels(b)[0] AS target_type, "
                    "coalesce(b.code, b.key, b.id) AS target_id "
                    "LIMIT $limit"
                ),
                "parameters": {"limit": max(1, min(limit, 500))},
                "resultDataContents": ["row"],
            }
        ]
    )
    results = body.get("results", [])
    if not results:
        return {"nodes": [], "links": []}
    columns = results[0].get("columns", [])
    rows = [dict(zip(columns, item["row"])) for item in results[0].get("data", [])]
    nodes: dict[str, dict] = {}
    links = []
    for row in rows:
        source_id = f"{row['source_type']}:{row['source_id']}"
        target_id = f"{row['target_type']}:{row['target_id']}"
        nodes[source_id] = {"id": source_id, "group": row["source_type"]}
        nodes[target_id] = {"id": target_id, "group": row["target_type"]}
        links.append(
            {"source": source_id, "target": target_id, "label": row["relation"]}
        )
    return {"nodes": list(nodes.values()), "links": links}


def status() -> dict:
    connectors: dict[str, dict] = {}
    if _NEO4J_URL:
        try:
            _neo4j_post([{"statement": "RETURN 1 AS ok"}])
            connectors["neo4j"] = {"status": "connected"}
        except (DataPlatformUnavailable, OSError, httpx.HTTPError) as exc:
            connectors["neo4j"] = {"status": "unavailable", "error": str(exc)}
    else:
        connectors["neo4j"] = {"status": "not_configured"}

    if _QDRANT_URL:
        try:
            response = httpx.get(f"{_QDRANT_URL}/", timeout=_CONNECTOR_TIMEOUT)
            response.raise_for_status()
            connectors["qdrant"] = {"status": "connected"}
        except httpx.HTTPError as exc:
            connectors["qdrant"] = {"status": "unavailable", "error": str(exc)}
    else:
        connectors["qdrant"] = {"status": "not_configured"}

    try:
        duckdb = _duckdb()
    except DataPlatformUnavailable as exc:
        connectors["duckdb_parquet"] = {"status": "unavailable", "error": str(exc)}
    else:
        if not _DUCKDB_PATH.exists():
            connectors["duckdb_parquet"] = {
                "status": "ready",
                "parquet_exists": _PARQUET_PATH.exists(),
            }
        else:
            try:
                with duckdb.connect(str(_DUCKDB_PATH), read_only=True) as connection:
                    connection.execute("SELECT 1")
            except (duckdb.Error, OSError) as exc:
                logger.warning("DuckDB health check failed: %s", exc)
                connectors["duckdb_parquet"] = {"status": "unavailable", "error": str(exc)}
            else:
                connectors["duckdb_parquet"] = {
                    "status": "connected",
                    "parquet_exists": _PARQUET_PATH.exists(),
                }
    return connectors


async def ingest_fx_once() -> dict:
    """Run one multi-source FX ingestion cycle and persist its observations.

    This is shared by the built-in scheduler and the authenticated n8n
    automation endpoint so both paths execute exactly the same pipeline.
    """
    primary_results = await fx.refresh_public_fx_once()
    cycle = await asyncio.to_thread(ingest_fx_cycle, primary_results)
    return {
        "corridors_attempted": len(primary_results),
        "primary_rates_succeeded": sum(
            1 for result in primary_results.values() if result.get("ok") is True
        ),
        **cycle,
    }


async def run_scheduled_ingestion(interval_seconds: int = fx.CACHE_TTL_SECONDS) -> None:
    if interval_seconds <= 0:
        raise ValueError("Ingestion interval must be positive")
    corpus_ready = False
    while True:
        if not corpus_ready:
            corpus = await asyncio.to_thread(ingest_regulatory_corpus)
            logger.info("Regulatory data indexing complete: %s", corpus)
            corpus_ready = not bool(corpus.get("errors"))
        cycle = await ingest_fx_once()
        logger.info("FX data pipeline cycle complete: %s", cycle)
        await asyncio.sleep(interval_seconds)
