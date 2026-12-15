"use client";
import { useEffect, useState } from "react";
const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL || process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8000";
export function BackendStatus() {
  const [status, setStatus] = useState<"checking" | "up" | "down">("checking");
  useEffect(() => {
    const check = () => fetch(`${API_BASE}/api/health`).then(r => setStatus(r.ok ? "up" : "down")).catch(() => setStatus("down"));
    check();
    const t = setInterval(check, 10000);
    return () => clearInterval(t);
  }, []);
  if (status === "up" || status === "checking") return null;
  return (
    <div role="alert" className="fixed top-0 left-0 right-0 bg-red-600 text-white text-sm px-4 py-2 z-50 text-center">
      Backend is unreachable — some actions won&apos;t work. Check <code className="font-mono">docker compose ps</code>.
    </div>
  );
}
