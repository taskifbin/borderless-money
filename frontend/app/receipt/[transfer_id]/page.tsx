"use client";
import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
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
  if(error) return <div className="min-h-screen bg-[var(--xpay-bg-subtle)]"><div className="print:hidden"><TopNav/></div><main className="mx-auto max-w-[600px] px-6 py-8"><p className="text-sm text-red-600">{error}</p></main></div>;
  if(!receipt) return <div className="min-h-screen bg-[var(--xpay-bg-subtle)]"><div className="print:hidden"><TopNav/></div><main className="mx-auto max-w-[600px] px-6 py-8"><p className="text-sm text-slate-500">Loading...</p></main></div>;
  return (
    <div className="min-h-screen bg-[var(--xpay-bg-subtle)]">
      <style>{`@media print { .print\\:hidden { display: none !important; } * { print-color-adjust: exact; -webkit-print-color-adjust: exact; } }`}</style>
      <div className="print:hidden"><TopNav/></div>
      <main className="mx-auto max-w-[600px] px-6 py-8">
        <div className="flex items-center gap-2 mb-4 print:hidden">
          <div className="h-8 w-8 rounded-lg bg-[var(--xpay-primary)]" />
          <span className="font-bold text-[var(--xpay-ink)]">xPay</span>
        </div>
        <Card className="p-6 print:shadow-none print:border">
          <h1 className="text-xl font-bold text-[var(--xpay-ink)]">Receipt {receipt.reference_number}</h1>
          <p className="text-xs text-[var(--xpay-text-muted)] mt-1">Demo environment — quotes are simulated snapshots</p>
          <dl className="mt-4 space-y-2 text-sm">
            <div className="flex justify-between"><dt className="text-[var(--xpay-text-muted)]">You sent</dt><dd className="font-medium">{receipt.amount_sent} {receipt.currency_sent}</dd></div>
            <div className="flex justify-between"><dt className="text-[var(--xpay-text-muted)]">Recipient gets</dt><dd className="font-semibold text-[var(--xpay-accent)]">{receipt.amount_received} {receipt.currency_received}</dd></div>
            <div className="flex justify-between"><dt className="text-[var(--xpay-text-muted)]">Rate</dt><dd>{receipt.fx_rate} {receipt.currency_received}/{receipt.currency_sent}</dd></div>
            <div className="flex justify-between"><dt className="text-[var(--xpay-text-muted)]">Fee</dt><dd>{receipt.fee} {receipt.fee_currency}</dd></div>
            <div className="flex justify-between"><dt className="text-[var(--xpay-text-muted)]">Route</dt><dd className="text-right">{receipt.route_label}</dd></div>
            <div className="flex justify-between"><dt className="text-[var(--xpay-text-muted)]">Status</dt><dd><span className="rounded-full bg-[var(--xpay-accent)]/10 px-2 py-0.5 text-xs font-medium text-[var(--xpay-accent)]">{receipt.status}</span></dd></div>
            <div className="flex justify-between"><dt className="text-[var(--xpay-text-muted)]">When</dt><dd>{new Date(receipt.created_at).toLocaleString()}</dd></div>
            <div className="flex justify-between"><dt className="text-[var(--xpay-text-muted)]">Recipient</dt><dd>{receipt.recipient_masked || "***-***-1234"}</dd></div>
            {receipt.protection && (
              <div className="mt-3 rounded-lg bg-[var(--xpay-primary)]/5 border border-[var(--xpay-primary)]/20 p-3">
                <p className="text-xs font-semibold text-[var(--xpay-ink)]">Protection +{receipt.protection.points_earned} points earned</p>
                <p className="text-xs text-[var(--xpay-text-muted)]">Tier: {receipt.protection.current_tier || "none"} {receipt.protection.tier_unlocked_now ? "· Unlocked!" : ""}</p>
                {receipt.protection.benefit_unlocked && (
                  <div className="mt-2 rounded-lg bg-[var(--xpay-accent)]/10 border border-[var(--xpay-accent)]/20 p-2">
                    <p className="text-xs font-semibold text-[var(--xpay-accent)]">Health Voucher {receipt.protection.benefit_unlocked.health_voucher_bdt} BDT · Code {receipt.protection.benefit_unlocked.voucher_code}</p>
                    <p className="text-xs text-[var(--xpay-ink)]">xPay Policy {receipt.protection.benefit_unlocked.xpay_policy_number} Active</p>
                  </div>
                )}
              </div>
            )}
          </dl>
          <div className="mt-6 flex gap-2 print:hidden">
            <button onClick={()=> window.print()} className="flex-1 rounded-lg bg-[var(--xpay-primary)] py-2 text-sm font-medium text-white hover:bg-[var(--xpay-primary-hover)]">Print</button>
            <Link href="/dashboard" className="flex-1 rounded-lg border border-[var(--xpay-border)] py-2 text-center text-sm font-medium text-[var(--xpay-ink)] hover:bg-[var(--xpay-bg-subtle)]">View in dashboard</Link>
          </div>
        </Card>
      </main>
      <footer className="mx-auto max-w-[600px] px-6 py-4 text-center text-xs text-[var(--xpay-text-muted)] print:hidden">Demo environment — quotes are simulated snapshots</footer>
    </div>
  );
}
