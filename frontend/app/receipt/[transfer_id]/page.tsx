"use client";
import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import TopNav from "@/components/TopNav";
import { Card } from "@/components/ui/Card";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL || process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8000";
function authHeaders(): Record<string,string> { if(typeof window==="undefined") return {}; const t=localStorage.getItem("xpay_token"); return t?{Authorization:`Bearer ${t}`}:{}; }

export default function ReceiptPage(){
  const params = useParams() as any;
  const id = params.transfer_id as string;
  const [receipt, setReceipt] = useState<any>(null);
  const [error, setError] = useState<string|null>(null);
  useEffect(()=>{
    fetch(`${API_BASE}/api/transfers/${id}`, { headers:{...authHeaders()}}).then(r=> r.ok? r.json(): r.json().then(j=>{throw new Error(j.detail || "not found")})).then(setReceipt).catch(e=> setError(e.message));
  },[id]);
  if(error) return <div className="min-h-screen bg-[var(--xpay-bg-subtle)]"><TopNav/><main className="mx-auto max-w-[600px] px-6 py-8"><p className="text-sm text-red-600">{error}</p></main></div>;
  if(!receipt) return <div className="min-h-screen bg-[var(--xpay-bg-subtle)]"><TopNav/><main className="mx-auto max-w-[600px] px-6 py-8"><p className="text-sm text-slate-500">Loading...</p></main></div>;
  return (
    <div className="min-h-screen bg-[var(--xpay-bg-subtle)]">
      <TopNav/>
      <main className="mx-auto max-w-[600px] px-6 py-8">
        <Card className="p-6">
          <h1 className="text-xl font-bold text-[var(--xpay-ink)]">Receipt {receipt.reference_number}</h1>
          <dl className="mt-4 space-y-2 text-sm">
            <div className="flex justify-between"><dt className="text-[var(--xpay-text-muted)]">You sent</dt><dd className="font-medium">{receipt.amount_sent} {receipt.currency_sent}</dd></div>
            <div className="flex justify-between"><dt className="text-[var(--xpay-text-muted)]">Recipient gets</dt><dd className="font-semibold text-[var(--xpay-accent)]">{receipt.amount_received} {receipt.currency_received}</dd></div>
            <div className="flex justify-between"><dt className="text-[var(--xpay-text-muted)]">Rate</dt><dd>{receipt.fx_rate}</dd></div>
            <div className="flex justify-between"><dt className="text-[var(--xpay-text-muted)]">Fee</dt><dd>{receipt.fee} {receipt.fee_currency}</dd></div>
            <div className="flex justify-between"><dt className="text-[var(--xpay-text-muted)]">Route</dt><dd>{receipt.route_label}</dd></div>
            <div className="flex justify-between"><dt className="text-[var(--xpay-text-muted)]">Status</dt><dd><span className="rounded-full bg-[var(--xpay-accent)]/10 px-2 py-0.5 text-xs font-medium text-[var(--xpay-accent)]">{receipt.status}</span></dd></div>
            <div className="flex justify-between"><dt className="text-[var(--xpay-text-muted)]">When</dt><dd>{new Date(receipt.created_at).toLocaleString()}</dd></div>
          </dl>
          <button onClick={()=> window.print()} className="mt-6 w-full rounded-lg border border-[var(--xpay-border)] py-2 text-sm font-medium">Print</button>
        </Card>
      </main>
    </div>
  );
}
