# Local data platform

The local Docker demo runs a scheduled, auditable pipeline over public reference
data. It does not use exchange-house rates as if they were public mid-market
quotes, and it does not initiate real transfers.

## Sources and extraction

- Open ER API JSON is the primary public FX reference source.
- ExchangeRate-API JSON is stored as an independent cross-check; it does not
  override the primary quote reference.
- A table extractor reads the published Bangladesh Bank USD/BDT reference from
  its HTML page. This is a separate official reference pair, not an AED/BDT rate.
- The admin-only partner feed is an ingestion adapter for a future licensed
  partner; no partner is connected by default.
- Regulatory Markdown excerpts are sentence-chunked and entity-extracted for
  retrieval.

The API refreshes FX sources immediately at startup and every 15 minutes. A
failed source is logged and recorded in the cycle result; successful sources
continue through the pipeline independently.

## Storage and analytics

- PostgreSQL remains the application-record store.
- Neo4j persists FX observations and regulatory chunk/entity relationships.
- Qdrant persists lexical 512-dimensional vectors for regulatory chunks and is
  queried by the knowledge-base retrieval path.
- DuckDB stores normalized FX observations and exports an ordered Parquet file
  as the local lakehouse/warehouse output.
- A median-absolute-deviation (MAD) score flags unusual primary-source rates
  once enough observations are available. It is an informational demo signal,
  not a trading or settlement control.

The `neo4j` and `qdrant` services are bound to loopback ports for local
development. DuckDB and Parquet use named Docker volumes. The data dashboard on
`/docs` displays connector state, source history, a source comparison, the MAD
result, and the Neo4j relationship graph.

## API

- `GET /api/analytics/data-platform` — connector and source/orchestration status.
- `GET /api/analytics/fx-history?corridor=uae_bd` — persisted FX history and
  robust anomaly summary.
- `GET /api/analytics/graph` — bounded graph snapshot for visualization.
- `GET /api/knowledge-base/search?q=...` — hybrid regulatory search; uses
  Qdrant/Neo4j when configured and the existing local retrieval fallback when
  either service is unavailable.

## Run locally

Start the full stack with `docker compose up --build`. Neo4j Browser is at
`http://localhost:7474`, Qdrant's local API is at `http://localhost:6333`, and
the app remains at `http://localhost:3000`. To run the API outside Compose,
install `duckdb` from the backend requirements and set:

```text
XPAY_NEO4J_HTTP_URL=http://localhost:7474/db/neo4j/tx/commit
XPAY_QDRANT_URL=http://localhost:6333
XPAY_DUCKDB_PATH=backend/data/warehouse/xpay.duckdb
XPAY_PARQUET_PATH=backend/data/lake/fx_observations.parquet
```

The local graph/vector services have no authentication configured and must not
be exposed to an untrusted network. Public FX rates are reference data only;
provider fees, payout availability, licensing, KYC/AML operations, and actual
settlement still require a real regulated partner.
