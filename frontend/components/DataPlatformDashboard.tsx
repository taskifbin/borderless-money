"use client";

import dynamic from "next/dynamic";
import { useEffect, useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

const ForceGraph2D = dynamic(() => import("react-force-graph-2d"), { ssr: false });

const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL ||
  process.env.NEXT_PUBLIC_API_BASE ||
  "http://localhost:8000";

type ConnectorStatus = {
  status: "connected" | "unavailable" | "not_configured";
  error?: string;
  parquet_exists?: boolean;
};

type FxObservation = {
  corridor: string;
  pair: string;
  source: string;
  rate: number;
  fetched_at: string;
};

type GraphNode = { id: string; group: string };
type GraphLink = { source: string; target: string; label: string };

const SOURCE_COLORS: Record<string, string> = {
  open_er_api: "#0070E0",
  exchange_rate_api: "#067647",
  partner_auto_push: "#B45309",
};

export default function DataPlatformDashboard() {
  const [connectors, setConnectors] = useState<Record<string, ConnectorStatus>>({});
  const [history, setHistory] = useState<FxObservation[]>([]);
  const [graph, setGraph] = useState<{ nodes: GraphNode[]; links: GraphLink[] }>({
    nodes: [],
    links: [],
  });
  const [anomaly, setAnomaly] = useState<{ status: string; method: string; robust_z_score?: number } | null>(null);
  const [errors, setErrors] = useState<string[]>([]);

  useEffect(() => {
    const controller = new AbortController();
    const get = async (path: string) => {
      const response = await fetch(`${API_BASE}${path}`, { signal: controller.signal });
      if (!response.ok) throw new Error(`${path}: HTTP ${response.status}`);
      return response.json();
    };

    Promise.allSettled([
      get("/api/analytics/data-platform"),
      get("/api/analytics/fx-history?corridor=uae_bd"),
      get("/api/analytics/graph"),
    ]).then(([platformResult, fxResult, graphResult]) => {
      const failures: string[] = [];
      if (platformResult.status === "fulfilled") {
        setConnectors(platformResult.value.connectors ?? {});
      } else {
        failures.push("Connector status unavailable");
      }
      if (fxResult.status === "fulfilled") {
        setHistory(fxResult.value.observations ?? []);
        setAnomaly(fxResult.value.anomaly ?? null);
      } else {
        failures.push("FX history unavailable");
      }
      if (graphResult.status === "fulfilled") {
        setGraph(graphResult.value);
      } else {
        failures.push("Neo4j graph unavailable");
      }
      setErrors(failures);
    }).catch((error: unknown) => {
      if (error instanceof DOMException && error.name === "AbortError") return;
      if (error instanceof Error) setErrors([error.message]);
    });

    return () => controller.abort();
  }, []);

  const comparison = useMemo(() => {
    const latest = new Map<string, FxObservation>();
    for (const item of history) latest.set(item.source, item);
    return Array.from(latest.values()).map((item) => ({
      source: item.source.replaceAll("_", " "),
      rate: item.rate,
    }));
  }, [history]);

  const chartHistory = useMemo(() => {
    const points = new Map<string, Record<string, string | number>>();
    for (const item of history) {
      const point = points.get(item.fetched_at) ?? { fetched_at: item.fetched_at };
      point[item.source] = item.rate;
      points.set(item.fetched_at, point);
    }
    return Array.from(points.values()).sort((a, b) =>
      String(a.fetched_at).localeCompare(String(b.fetched_at)),
    );
  }, [history]);

  const connectorNames: Record<string, string> = {
    neo4j: "Neo4j graph database",
    qdrant: "Qdrant vector database",
    duckdb_parquet: "DuckDB + Parquet lakehouse",
  };

  return (
    <section className="mt-8 rounded-xl border border-[#DCE3EC] bg-white p-5 sm:p-7">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-[#0C2340]">Data engineering pipeline</h2>
          <p className="mt-1 max-w-3xl text-sm text-[#64748B]">
            Scheduled FX extraction, historical analysis, persistent vector search, and regulatory entity graph.
          </p>
        </div>
        {anomaly && (
          <span className={`rounded-full border px-3 py-1 text-xs font-semibold ${
            anomaly.status === "anomaly"
              ? "border-[#B42318]/20 bg-[#FDECEA] text-[#B42318]"
              : "border-[#DCE3EC] bg-[#F4F7FB] text-[#0C2340]"
          }`}>
            FX check: {anomaly.status.replaceAll("_", " ")}
          </span>
        )}
      </div>

      <div className="mt-5 grid gap-3 sm:grid-cols-3">
        {Object.entries(connectorNames).map(([key, label]) => {
          const item = connectors[key];
          const connected = item?.status === "connected";
          return (
            <div key={key} className="rounded-lg border border-[#DCE3EC] bg-[#F8FAFC] p-3">
              <p className="text-sm font-semibold text-[#0C2340]">{label}</p>
              <p className={`mt-1 text-xs font-medium ${connected ? "text-[#067647]" : "text-[#B45309]"}`}>
                {item?.status ?? "checking"}
                {key === "duckdb_parquet" && item?.parquet_exists ? " · Parquet ready" : ""}
              </p>
            </div>
          );
        })}
      </div>

      {errors.length > 0 && (
        <p role="status" className="mt-3 text-xs text-[#B45309]">
          Some data-platform services are unavailable. Start the Docker services and reload to populate this dashboard.
        </p>
      )}

      <div className="mt-6 grid gap-6 xl:grid-cols-2">
        <div className="rounded-lg border border-[#DCE3EC] p-4">
          <h3 className="text-sm font-semibold text-[#0C2340]">FX history by source</h3>
          <p className="mt-1 text-xs text-[#64748B]">Reference rates are cross-checks, not provider payout quotes.</p>
          <div className="mt-3 h-64">
            {history.length > 0 ? (
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={chartHistory} margin={{ top: 8, right: 12, bottom: 4, left: 0 }}>
                  <CartesianGrid stroke="#E2E8F0" strokeDasharray="3 3" />
                  <XAxis dataKey="fetched_at" tickFormatter={(value: string) => value.slice(5, 10)} tick={{ fontSize: 10 }} />
                  <YAxis domain={["auto", "auto"]} tick={{ fontSize: 10 }} />
                  <Tooltip labelFormatter={(value) => new Date(String(value)).toLocaleString()} />
                  <Legend />
                  {Object.keys(SOURCE_COLORS).map((source) => (
                    <Line
                      key={source}
                      type="monotone"
                      dataKey={source}
                      name={source.replaceAll("_", " ")}
                      stroke={SOURCE_COLORS[source]}
                      dot={false}
                      connectNulls
                    />
                  ))}
                </LineChart>
              </ResponsiveContainer>
            ) : (
              <div className="flex h-full items-center justify-center text-sm text-[#64748B]">
                FX history appears after the first scheduled ingestion.
              </div>
            )}
          </div>
        </div>

        <div className="rounded-lg border border-[#DCE3EC] p-4">
          <h3 className="text-sm font-semibold text-[#0C2340]">Latest source comparison</h3>
          <p className="mt-1 text-xs text-[#64748B]">Different sources are kept separate for transparent comparison.</p>
          <div className="mt-3 h-64">
            {comparison.length > 0 ? (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={comparison} margin={{ top: 8, right: 12, bottom: 4, left: 0 }}>
                  <CartesianGrid stroke="#E2E8F0" strokeDasharray="3 3" />
                  <XAxis dataKey="source" tick={{ fontSize: 10 }} />
                  <YAxis domain={["auto", "auto"]} tick={{ fontSize: 10 }} />
                  <Tooltip />
                  <Bar dataKey="rate" fill="#0070E0" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <div className="flex h-full items-center justify-center text-sm text-[#64748B]">
                Waiting for FX observations.
              </div>
            )}
          </div>
        </div>
      </div>

      <div className="mt-6 rounded-lg border border-[#DCE3EC] p-4">
        <h3 className="text-sm font-semibold text-[#0C2340]">Regulatory knowledge graph</h3>
        <p className="mt-1 text-xs text-[#64748B]">Neo4j entities and relationships extracted from the source corpus.</p>
        <div className="mt-3 h-72 overflow-hidden rounded-md bg-[#F8FAFC]">
          {graph.nodes.length > 0 ? (
            <ForceGraph2D
              graphData={graph}
              nodeLabel={(node) => `${node.group ?? "node"}: ${node.id ?? ""}`}
              nodeColor={(node) => node.group === "RegulatoryEntity" ? "#0070E0" : "#B45309"}
              linkLabel={(link) => String(link.label ?? "")}
              linkDirectionalArrowLength={3}
              linkDirectionalArrowRelPos={1}
              width={900}
              height={288}
            />
          ) : (
            <div className="flex h-full items-center justify-center px-4 text-center text-sm text-[#64748B]">
              Graph appears after Neo4j starts and the regulatory corpus is indexed.
            </div>
          )}
        </div>
      </div>

      {anomaly?.robust_z_score !== undefined && (
        <p className="mt-3 text-xs text-[#64748B]">
          Anomaly method: {anomaly.method}; robust z-score {anomaly.robust_z_score.toFixed(2)} (threshold 3.5).
        </p>
      )}
    </section>
  );
}
