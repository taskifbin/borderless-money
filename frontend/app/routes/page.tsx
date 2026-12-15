"use client";
import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams, useRouter } from "next/navigation";
import { Check } from "lucide-react";
import TopNav from "@/components/TopNav";
import { useLang } from "@/app/providers/LanguageProvider";
import { useAuth } from "@/context/AuthContext";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL || process.env.NEXT_PUBLIC_API_BASE || "";

function authHeaders(): Record<string,string> {
  if(typeof window==="undefined") return {};
  const t=localStorage.getItem("xpay_token");
  return t?{Authorization:`Bearer ${t}`}:{};
}

function RoutesContent(){

  const { lang } = useLang();
  const { isAuthenticated } = useAuth();
  const params = useSearchParams();
  const router = useRouter();
  const quoteIdParam = params.get("quote_id");
  const [quoteId, setQuoteId] = useState<string|null>(quoteIdParam);
  const [quote, setQuote] = useState<any>(null);
  const [error, setError] = useState<string|null>(null);
  const [selectedIndex, setSelectedIndex] = useState(0);
  const [confirming, setConfirming] = useState(false);
  const [receipt, setReceipt] = useState<any>(null);
  const [sending, setSending] = useState(false);

  // fallback from sessionStorage
  useEffect(()=>{
    if(!quoteIdParam){
      try{
        const stored = sessionStorage.getItem("xpay.quote");
        if(stored){
          const j=JSON.parse(stored);
          if(j.quote_id) setQuoteId(j.quote_id);
        }
      }catch{}
    }
  },[quoteIdParam]);

  useEffect(()=>{
    const qid = quoteId || quoteIdParam;
    const amountParam = params.get("amount");
    if(qid){
      (async()=>{
        try{
          const res = await fetch(`${API_BASE}/api/quotes/${encodeURIComponent(qid)}`, { headers: {...authHeaders()}});
          if(!res.ok) throw new Error((await res.json()).detail || `HTTP ${res.status}`);
          const data = await res.json();
          if(data.routes){
            setQuote(data);
          } else if(data.quote){
            setQuote(data.quote);
          } else {
            setQuote(data);
          }
        }catch(e:any){ setError(e.message); }
      })();
    } else if(amountParam){
      // Guest fallback without quote_id — show demo preview that still allows sign-in CTA
      const amt = Number(amountParam);
      setQuote({
        amount: amt,
        corridor: "uae_bd",
        payout_method: "BKASH",
        routes: [
          { name: "Stellar Hybrid Anchor → BKASH", rail: "Stellar Hybrid Anchor", fx_rate: 32.8, fee_total_source: 6, settlement_time_hrs: 2, breakdown: { true_net_receive_bdt: Math.round(amt*32.8 - 6*32.8 + amt*32.8*0.025) }, is_best: true, is_xpay_pathway: true, protection_points_if_sent:  Math.floor(amt/100)*10, pathway_label_en: "xPay Pathway · Earns Health & Insurance Benefit" },
          { name: "Visa Direct → BKASH", rail: "visa_direct", fx_rate: 32.5, fee_total_source: 10, settlement_time_hrs: 1.5, breakdown: { true_net_receive_bdt: Math.round(amt*32.5 - 10*32.5) }, is_best: false, is_xpay_pathway: false },
          { name: "Mastercard Send → BKASH", rail: "mastercard_send", fx_rate: 32.45, fee_total_source: 11, settlement_time_hrs: 2.5, breakdown: { true_net_receive_bdt: Math.round(amt*32.45 - 11*32.45) }, is_best: false, is_xpay_pathway: false },
        ],
        quote_id: null,
      });
    }
  },[quoteId, quoteIdParam, params]);

  const routes = quote?.routes ?? [];
  const amount = quote?.amount;
  const isExpired = quote?.expires_at ? new Date(quote.expires_at) < new Date() : quote?.status === "EXPIRED";

  const confirmSend = async ()=>{
    if(selectedIndex===null || !routes[selectedIndex]) return;
    const qid = quote?.quote_id || quoteId || routes[selectedIndex].quote_id;
    if(!qid){ setError("Missing quote_id"); return; }
    setSending(true);
    try{
      const headers:Record<string,string> = {"Content-Type":"application/json", ...authHeaders()};
      const res = await fetch(`${API_BASE}/api/transfers/execute`, { method:"POST", headers, body: JSON.stringify({ quote_id: qid, idempotency_key: qid })});
      if(!res.ok) throw new Error((await res.json()).detail ?? `HTTP ${res.status}`);
      const receiptData = await res.json();
      setReceipt(receiptData);
      setConfirming(false);
      try{ sessionStorage.removeItem("xpay.quote"); }catch{}
      // Navigate to receipt page after short delay
      setTimeout(()=> router.push(`/receipt/${receiptData.transfer_id}`), 800);
    }catch(e:any){ setError(e.message ?? "Could not send transfer"); }
    finally{ setSending(false); }
  };

  return (
    <div className="min-h-screen bg-[var(--xpay-bg-subtle)]">
      <TopNav />
      <main className="mx-auto max-w-[900px] px-6 sm:px-8 lg:px-12 py-8">
        <h1 className="text-2xl font-bold text-[var(--xpay-ink)]">{lang==="bn" ? "পাঠানোর পদ্ধতি বেছে নিন" : "Choose how to send"}</h1>
        {quote && (
          <p className="mt-2 text-sm text-[var(--xpay-text-muted)]">
            {amount ? `${amount} AED` : ""} {quote.corridor ? `· ${quote.corridor}` : ""} {quote.payout_method ? `· ${quote.payout_method}` : ""} {quote.routes?.[0]?.breakdown?.true_net_receive_bdt ? `· Estimated recipient ${quote.routes[0].breakdown.true_net_receive_bdt} BDT` : ""}
          </p>
        )}
        {error && <div role="alert" className="mt-4 rounded-lg bg-amber-50 border border-amber-200 px-3 py-2 text-sm text-amber-800">{error}</div>}
        {isExpired && (
          <div role="alert" className="mt-4 rounded-lg bg-red-50 border border-red-200 px-4 py-3 text-sm text-red-800">
            Quote expired — please recalculate.
            <Link href="/?resume_calc=1" className="ml-3 inline-flex rounded-lg bg-[var(--xpay-primary)] px-3 py-1 text-xs font-medium text-white">Recalculate</Link>
          </div>
        )}
        {!isExpired && !isAuthenticated && routes.length>0 ? (
          <div className="mt-6 space-y-3">
            <div className="rounded-xl border border-[var(--xpay-border)] bg-white p-4">
              <div className="text-xs font-medium uppercase tracking-wide text-[var(--xpay-text-muted)]">Best route {routes[0].is_xpay_pathway && <span className="ml-2 rounded-full bg-[var(--xpay-primary)]/10 border border-[var(--xpay-primary)]/20 px-2 py-0.5 text-xs font-medium text-[var(--xpay-primary)]">xPay Pathway</span>}</div>
              <div className="mt-1 text-2xl font-bold text-[var(--xpay-accent)]">{routes[0].breakdown?.true_net_receive_bdt?.toLocaleString()} BDT</div>
              <div className="mt-1 text-sm text-[var(--xpay-text-muted)]">{routes[0].name} · {routes[0].settlement_time_hrs}h {routes[0].is_xpay_pathway ? "· xPay Pathway · Sign in to earn protection" : ""}</div>
            </div>
            <div className="rounded-xl border border-dashed border-[var(--xpay-border)] bg-white p-4 text-center">
              <div className="text-sm font-medium text-[var(--xpay-ink)]">{lang==="bn" ? "সব রুট দেখতে ও পাঠাতে সাইন ইন করুন" : "Sign in to see all ranked routes and send"}</div>
              <div className="mt-3 flex justify-center gap-2">
                <Link href={`/auth/signin?next=${encodeURIComponent(`/routes?quote_id=${quoteId || ""}`)}`} className="rounded-lg bg-[var(--xpay-primary)] px-4 py-2 text-sm font-medium text-white hover:bg-[var(--xpay-primary-hover)]">Sign in</Link>
                <Link href={`/auth/signup?next=${encodeURIComponent(`/routes?quote_id=${quoteId || ""}`)}`} className="rounded-lg border border-[var(--xpay-border)] px-4 py-2 text-sm font-medium text-[var(--xpay-ink)] hover:bg-[var(--xpay-bg-subtle)]">Create account</Link>
              </div>
            </div>
          </div>
        ) : !isExpired && routes.length>0 ? (
          <div className="mt-6">
            <div className="space-y-2">
              {routes.map((q:any,i:number)=>(
                <button
                  key={q.quote_id || q.name}
                  type="button"
                  onClick={()=> setSelectedIndex(i)}
                  aria-pressed={selectedIndex===i}
                  data-testid="route-row"
                  data-xpay-pathway={q.is_xpay_pathway ? "true" : "false"}
                  className={`flex w-full items-center justify-between gap-3 rounded-xl border p-3 text-left transition ${selectedIndex===i ? "border-[var(--xpay-primary)] bg-[var(--xpay-primary)]/5 ring-2 ring-[var(--xpay-primary)]/20" : "border-[var(--xpay-border)] bg-white hover:border-[var(--xpay-primary)]/40"}`}
                >
                  <div className="flex items-start gap-3">
                    <div className={`mt-1 grid h-4 w-4 place-items-center rounded-full border-2 ${selectedIndex===i ? "border-[var(--xpay-primary)]" : "border-[var(--xpay-border)]"}`}>
                      {selectedIndex===i && <div className="h-2 w-2 rounded-full bg-[var(--xpay-primary)]" />}
                    </div>
                    <div>
                      <div className="text-sm font-semibold text-[var(--xpay-ink)] flex items-center gap-2">{q.name} {q.is_xpay_pathway && <span className="rounded-full bg-[var(--xpay-primary)]/10 border border-[var(--xpay-primary)]/20 px-2 py-0.5 text-xs font-medium text-[var(--xpay-primary)]">xPay Pathway</span>} {q.is_xpay_pathway && q.protection_points_if_sent ? <span className="text-xs text-[var(--xpay-accent)]">+{q.protection_points_if_sent} pts</span> : null}</div>
                      <div className="mt-0.5 text-xs text-[var(--xpay-text-muted)]">{q.fx_rate} BDT/AED · AED {q.fee_total_source} · {q.settlement_time_hrs}h {q.is_xpay_pathway && q.pathway_label_en ? `· ${q.pathway_label_en}` : ""}</div>
                      <div className="mt-0.5 text-sm font-medium text-[var(--xpay-ink)]">Recipient receives {q.breakdown?.true_net_receive_bdt?.toLocaleString()} BDT</div>
                      {q.is_xpay_pathway && <div className="text-xs text-[var(--xpay-accent)]">Earns Health & Insurance benefit</div>}
                    </div>
                  </div>
                  {i===0 && <span className="rounded-full bg-[var(--xpay-accent)]/10 px-2 py-0.5 text-xs font-medium text-[var(--xpay-accent)]">Best</span>}
                </button>
              ))}
            </div>
            <div className="mt-4 space-y-2">
              <div className="text-xs text-[var(--xpay-text-muted)]">Selected: <span className="font-medium text-[var(--xpay-ink)]">{routes[selectedIndex]?.name}</span></div>
              <button type="button" onClick={()=> setConfirming(true)} className="w-full rounded-lg bg-[var(--xpay-primary)] py-3 text-sm font-semibold text-white hover:bg-[var(--xpay-primary-hover)]">Continue to send</button>
            </div>
          </div>
        ) : !error ? (
          <p className="mt-6 text-sm text-[var(--xpay-text-muted)]">Loading routes...</p>
        ) : null}

        {confirming && routes[selectedIndex] && (
          <div role="dialog" aria-modal="true" className="fixed inset-0 z-50 grid place-items-center bg-[var(--xpay-ink)]/40 p-4">
            <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl">
              <h3 className="text-lg font-semibold text-[var(--xpay-ink)]">Confirm your transfer</h3>
              <dl className="mt-4 space-y-2 text-sm">
                <div className="flex justify-between"><dt className="text-[var(--xpay-text-muted)]">You send</dt><dd className="font-medium">{amount} AED</dd></div>
                <div className="flex justify-between"><dt className="text-[var(--xpay-text-muted)]">Recipient gets</dt><dd className="font-semibold text-[var(--xpay-accent)]">{routes[selectedIndex].breakdown?.true_net_receive_bdt?.toLocaleString()} BDT</dd></div>
                <div className="flex justify-between"><dt className="text-[var(--xpay-text-muted)]">Route</dt><dd className="text-right">{routes[selectedIndex].name}</dd></div>
                <div className="flex justify-between"><dt className="text-[var(--xpay-text-muted)]">Rate</dt><dd>{routes[selectedIndex].fx_rate} BDT/AED</dd></div>
                <div className="flex justify-between"><dt className="text-[var(--xpay-text-muted)]">Fee</dt><dd>AED {routes[selectedIndex].fee_total_source}</dd></div>
                <div className="flex justify-between"><dt className="text-[var(--xpay-text-muted)]">Speed</dt><dd>{routes[selectedIndex].settlement_time_hrs}h</dd></div>
                <div className="flex justify-between"><dt className="text-[var(--xpay-text-muted)]">Recipient</dt><dd>***-***-1234</dd></div>
                {routes[selectedIndex].is_xpay_pathway && (
                  <div className="flex justify-between"><dt className="text-[var(--xpay-text-muted)]">Earns</dt><dd className="font-medium text-[var(--xpay-accent)]">+{routes[selectedIndex].protection_points_if_sent || 0} protection points</dd></div>
                )}
              </dl>
              <div className="mt-6 flex gap-2">
                <button onClick={()=> setConfirming(false)} className="flex-1 rounded-lg border border-[var(--xpay-border)] py-2 text-sm font-medium text-[var(--xpay-ink)] hover:bg-[var(--xpay-bg-subtle)]">Cancel</button>
                <button onClick={async()=>{
                  setSending(true);
                  try{
                    const headers:Record<string,string> = {"Content-Type":"application/json", ...authHeaders()};
                    const qid = quote?.quote_id || quoteId;
                    const res = await fetch(`${API_BASE}/api/transfers/execute`, { method:"POST", headers, body: JSON.stringify({ quote_id: qid, idempotency_key: qid })});
                    if(!res.ok) throw new Error((await res.json()).detail ?? `HTTP ${res.status}`);
                    const receiptData = await res.json();
                    setReceipt(receiptData);
                    setConfirming(false);
                    setTimeout(()=> window.location.href = `/receipt/${receiptData.transfer_id}`, 600);
                  }catch(e:any){ setError(e.message); }
                  finally{ setSending(false); }
                }} disabled={sending} className="flex-1 rounded-lg bg-[var(--xpay-primary)] py-2 text-sm font-medium text-white hover:bg-[var(--xpay-primary-hover)] disabled:opacity-50">{sending ? "Sending..." : "Confirm & Send"}</button>
              </div>
            </div>
          </div>
        )}

        {receipt && (
          <div role="dialog" aria-modal="true" className="fixed inset-0 z-50 grid place-items-center bg-[var(--xpay-ink)]/40 p-4">
            <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl">
              <div className="flex items-center gap-3">
                <div className="grid h-10 w-10 place-items-center rounded-full bg-[var(--xpay-accent)]/10"><Check className="h-6 w-6 text-[var(--xpay-accent)]" /></div>
                <div>
                  <div className="text-lg font-semibold text-[var(--xpay-ink)]">Money sent</div>
                  <div className="text-xs text-[var(--xpay-text-muted)]">Ref: {receipt.reference_number}</div>
                </div>
              </div>
              <dl className="mt-5 space-y-2 text-sm">
                <div className="flex justify-between"><dt className="text-[var(--xpay-text-muted)]">You sent</dt><dd className="font-medium">{receipt.amount_sent} {receipt.currency_sent}</dd></div>
                <div className="flex justify-between"><dt className="text-[var(--xpay-text-muted)]">Recipient gets</dt><dd className="font-semibold text-[var(--xpay-accent)]">{receipt.amount_received} {receipt.currency_received}</dd></div>
                <div className="flex justify-between"><dt className="text-[var(--xpay-text-muted)]">Route</dt><dd className="text-right">{receipt.route_label}</dd></div>
                <div className="flex justify-between"><dt className="text-[var(--xpay-text-muted)]">Status</dt><dd><span className="rounded-full bg-[var(--xpay-accent)]/10 px-2 py-0.5 text-xs font-medium text-[var(--xpay-accent)]">{receipt.status}</span></dd></div>
                <div className="flex justify-between"><dt className="text-[var(--xpay-text-muted)]">When</dt><dd>{new Date(receipt.created_at).toLocaleString()}</dd></div>
              </dl>
              <div className="mt-6 flex gap-2">
                <button onClick={()=> window.print()} className="flex-1 rounded-lg border border-[var(--xpay-border)] py-2 text-sm font-medium">Print</button>
                <Link href={`/receipt/${receipt.transfer_id}`} className="flex-1 rounded-lg bg-[var(--xpay-primary)] py-2 text-center text-sm font-medium text-white">View receipt</Link>
              </div>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}

export default function RoutesPage(){
  return (
    <Suspense fallback={<div className="min-h-screen bg-[var(--xpay-bg-subtle)]"><TopNav/><main className="mx-auto max-w-[900px] px-6 py-8"><p className="text-sm text-slate-500">Loading...</p></main></div>}>
      <RoutesContent />
    </Suspense>
  );
}
