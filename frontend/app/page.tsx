"use client";

import { useEffect, useState } from "react";
import { Shield, Loader2, ArrowRight, Check, Eye, Award, Lock, Clock, BarChart3, Wallet, Building2, CalendarRange, Stethoscope, ShieldCheck, ShieldAlert } from "lucide-react";
import Link from "next/link";
import { Card } from "@/components/ui/Card";
import TopNav from "@/components/TopNav";
import { getQuote, getFxOverview } from "@/lib/api";
import { useLang } from "@/app/providers/LanguageProvider";
import { useAuth } from "@/context/AuthContext";
import { VoiceInputButton } from "@/components/VoiceInputButton";
import type { FxOverview } from "@/lib/types";

function LiveEstimateCard({ fx }: { fx: FxOverview | null }) {
  const { lang } = useLang();
  const { isAuthenticated } = useAuth();
  const [amount, setAmount] = useState("5,000");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<{ receive: number; fee: number; rate: number } | null>(null);
  const [quotes, setQuotes] = useState<any[]|null>(null);
  const [quoteId, setQuoteId] = useState<string|null>(null);
  const [selectedIndex, setSelectedIndex] = useState<number>(0);
  const [confirming, setConfirming] = useState(false);
  const [receipt, setReceipt] = useState<any|null>(null);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string|null>(null);
  const [isLive, setIsLive] = useState(false);
  const num = Number(amount.replace(/,/g, "")) || 0;
  const midRate = fx ? Number(fx.mid_market_exact) : 32.71;
  const midLabel = fx ? `${fx.mid_market_exact} BDT` : "32.71 BDT";
  const parseAmount = (t:string)=>{
    const bnMap:Record<string,string>={"০":"0","১":"1","২":"2","৩":"3","৪":"4","৫":"5","৬":"6","৭":"7","৮":"8","৯":"9"};
    let s=t; Object.entries(bnMap).forEach(([k,v])=> s=s.replaceAll(k,v));
    const m=s.replace(/,/g,"").match(/(\d+(?:\.\d+)?)/);
    if(m) setAmount(Number(m[1]).toLocaleString());
  };
  const handleCalculate = async () => {
    if (!num) return;
    setLoading(true); setError(null); setQuotes(null); setReceipt(null);
    // persist for guest resume
    try{ sessionStorage.setItem("xpay.pendingCalc", JSON.stringify({ amount: amount, corridor:"aed-bdt", payout_method:"bkash"})); }catch{}
    try {
      const state: any = await getQuote({ amount: num, payout_method: "BKASH" } as any);
      const routes = state.routes ?? state;
      if (Array.isArray(routes) && routes.length>0){
        setQuotes(routes);
        setQuoteId(state.quote_id || null);
        setSelectedIndex(0);
        const best = routes.find((r:any)=>r.is_best) ?? routes[0];
        if (best) setResult({ receive: best.breakdown.true_net_receive_bdt, fee: best.fee_total_source, rate: best.fx_rate });
        setIsLive(true);
      } else throw new Error("no route");
    } catch (e:any) {
      const msg = e?.message || "Could not calculate";
      if(msg==="API_UNREACHABLE" || msg.includes("401")) setError(msg==="API_UNREACHABLE" ? "Backend unreachable — showing Demo snapshot" : msg);
      else setError(msg);
      setResult({ receive: 162248, fee: 12, rate: midRate });
      setIsLive(false);
    } finally { setLoading(false); }
  };
  // Auto-run on mount via fx, and resume after sign-in
  useEffect(()=>{ handleCalculate(); }, [fx]);
  useEffect(()=>{
    try{
      const pending = sessionStorage.getItem("xpay.pendingCalc");
      const params = new URLSearchParams(window.location.search);
      if(pending && isAuthenticated && params.get("resume_calc")==="1"){
        const p = JSON.parse(pending);
        if(p.amount) setAmount(p.amount);
        // auto-run after state updated
        setTimeout(()=> handleCalculate(), 300);
        sessionStorage.removeItem("xpay.pendingCalc");
        // clean URL
        params.delete("resume_calc");
        const newUrl = window.location.pathname + (params.toString() ? "?" + params.toString() : "");
        window.history.replaceState({}, "", newUrl);
      }
    }catch{}
  }, [isAuthenticated]);

  const displayReceive = result ? result.receive : 162248;
  const displayFee = result ? result.fee : 12;

  const confirmSend = async ()=>{
    if(selectedIndex===null || !quotes) return;
    const route = quotes[selectedIndex];
    const qid = quoteId || (route as any).quote_id || route.name;
    setSending(true);
    try{
      const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL || process.env.NEXT_PUBLIC_API_BASE || "";
      const headers:Record<string,string> = {"Content-Type":"application/json"};
      const t=typeof window!=="undefined" ? localStorage.getItem("xpay_token") : null;
      if(t) headers["Authorization"]=`Bearer ${t}`;
      const res = await fetch(`${API_BASE}/api/transfers/execute`, { method:"POST", headers, body: JSON.stringify({ quote_id: qid, idempotency_key: qid })});
      if(!res.ok) throw new Error((await res.json()).detail ?? `HTTP ${res.status}`);
      const receiptData = await res.json();
      setReceipt(receiptData);
      setConfirming(false);
    }catch(e:any){ setError(e.message ?? "Could not send transfer"); }
    finally{ setSending(false); }
  };
  return (
    <div id="calculator" className="bg-white rounded-2xl shadow-[0_8px_30px_rgba(2,6,23,.08)] border border-[var(--xpay-border)] p-6 sm:p-8">
      <div className="flex items-center justify-between mb-6">
        <p className="text-sm font-semibold text-[var(--xpay-ink)]">Live Estimate</p>
        {isLive ? (
          <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 border border-emerald-200 px-2.5 py-1 text-xs font-semibold text-emerald-700"><span className="h-2 w-2 rounded-full bg-[var(--xpay-accent)] animate-pulse"/> LIVE</span>
        ) : (
          <span className="inline-flex items-center gap-1.5 rounded-full bg-amber-50 border border-amber-200 px-2.5 py-1 text-xs font-semibold text-amber-700">Demo snapshot</span>
        )}
      </div>
      <label className="text-sm font-medium text-slate-700">You send</label>
      <div className="mt-2 flex items-center gap-3 rounded-xl border border-[var(--xpay-border)] bg-slate-50 px-4 py-3 focus-within:border-[var(--xpay-primary)] focus-within:ring-2 focus-within:ring-[var(--xpay-primary)]/20">
        <input value={amount} onChange={e=>setAmount(e.target.value)} className="flex-1 bg-transparent text-2xl font-bold text-[var(--xpay-ink)] outline-none" />
        <span className="text-sm font-semibold text-slate-500">AED</span>
        <VoiceInputButton lang={lang as any} onTranscript={parseAmount} />
      </div>
      <p className="mt-1 text-xs text-[var(--xpay-text-muted)]">Voice-friendly: say amounts in English or বাংলা — tap the mic</p>
      <div className="mt-4 rounded-xl bg-slate-50 border border-[var(--xpay-border)] px-4 py-3 flex items-center justify-between">
        <span className="text-xs font-medium text-slate-500">Mid-market rate</span>
        <span className="text-sm font-semibold text-[var(--xpay-ink)]">1 AED = {midLabel}</span>
      </div>
      <div className="mt-6">
        <p className="text-sm font-medium text-slate-500">Recipient gets</p>
        <p className="mt-1 text-3xl sm:text-4xl font-extrabold tracking-tight text-[var(--xpay-accent)] tabular-nums">{displayReceive.toLocaleString()} <span className="text-lg font-semibold">BDT</span></p>
        <p className="mt-2 text-xs text-slate-500">Our fee: AED {displayFee.toFixed(2)}. No hidden fees. This is what arrives.</p>
      </div>
      <div className="mt-4 flex items-center gap-2 text-xs font-medium text-emerald-700 bg-emerald-50 border border-emerald-200 rounded-full px-3 py-2 w-fit"><Clock size={14}/> Arrives in under 2 hours. Estimated today, 4:20 PM.</div>
      <p className="mt-2 text-xs text-[var(--xpay-text-muted)]">Compare routes free. Sign in to send.</p>
      <button onClick={handleCalculate} disabled={loading} className="mt-6 w-full rounded-xl bg-[var(--xpay-primary)] text-white py-3.5 text-sm font-semibold hover:bg-[var(--xpay-primary-hover)] flex items-center justify-center gap-2 hover:shadow-lg transition">
        {loading ? <Loader2 size={16} className="animate-spin"/> : null} {loading ? "Calculating..." : "Calculate"} <ArrowRight size={16}/>
      </button>
      {error && <div role="alert" className="mt-3 rounded-lg bg-amber-50 border border-amber-200 px-3 py-2 text-sm text-amber-800">{error}</div>}
      {!isAuthenticated && quotes && quotes.length>0 ? (
        <div className="mt-6 space-y-3">
          <div className="rounded-xl border border-[var(--xpay-border)] bg-white p-4">
            <div className="text-xs font-medium uppercase tracking-wide text-[var(--xpay-text-muted)]">Best route {quotes[0].is_xpay_pathway && <span className="ml-2 rounded-full bg-[var(--xpay-primary)]/10 border border-[var(--xpay-primary)]/20 px-2 py-0.5 text-xs font-medium text-[var(--xpay-primary)]">xPay Pathway</span>}</div>
            <div className="mt-1 text-2xl font-bold text-[var(--xpay-accent)]">{quotes[0].breakdown?.true_net_receive_bdt?.toLocaleString() || displayReceive.toLocaleString()} BDT</div>
            <div className="mt-1 text-sm text-[var(--xpay-text-muted)]">{quotes[0].name} · {quotes[0].settlement_time_hrs}h {quotes[0].is_xpay_pathway ? "· Sign in to earn protection" : ""}</div>
            {quotes[0].is_xpay_pathway && <div className="text-xs text-[var(--xpay-accent)] mt-1">xPay Pathway · Sign in to earn protection</div>}
          </div>
          <div className="rounded-xl border border-dashed border-[var(--xpay-border)] bg-[var(--xpay-bg-subtle)] p-4 text-center">
            <div className="text-sm font-medium text-[var(--xpay-ink)]">{lang==="bn" ? "সব রুট দেখতে ও পাঠাতে সাইন ইন করুন" : "Sign in to see all ranked routes and send"}</div>
            <div className="mt-3 flex justify-center gap-2">
              <Link href="/auth/signin?next=/?resume_calc=1" onClick={()=>{ try{sessionStorage.setItem("xpay.pendingCalc", JSON.stringify({amount, corridor:"aed-bdt", payout_method:"bkash"}))}catch{}}} className="rounded-lg bg-[var(--xpay-primary)] px-4 py-2 text-sm font-medium text-white hover:bg-[var(--xpay-primary-hover)]">Sign in</Link>
              <Link href="/auth/signup?next=/?resume_calc=1" onClick={()=>{ try{sessionStorage.setItem("xpay.pendingCalc", JSON.stringify({amount, corridor:"aed-bdt", payout_method:"bkash"}))}catch{}}} className="rounded-lg border border-[var(--xpay-border)] px-4 py-2 text-sm font-medium text-[var(--xpay-ink)] hover:bg-[var(--xpay-bg-subtle)]">Create account</Link>
            </div>
          </div>
        </div>
      ) : isAuthenticated && quotes && quotes.length>0 ? (
        <div className="mt-6 border-t border-[var(--xpay-border)] pt-6">
          <p className="text-sm font-semibold text-[var(--xpay-ink)] mb-3">Ranked routes</p>
          <div className="space-y-2">
            {quotes.slice(0,4).map((q:any,i:number)=>(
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
            {selectedIndex!==null && quotes[selectedIndex] && (
              <div className="text-xs text-[var(--xpay-text-muted)]">Selected: <span className="font-medium text-[var(--xpay-ink)]">{quotes[selectedIndex].name}</span></div>
            )}
            <button type="button" onClick={()=> setConfirming(true)} disabled={selectedIndex===null} className="w-full rounded-lg bg-[var(--xpay-primary)] py-3 text-sm font-semibold text-white hover:bg-[var(--xpay-primary-hover)] disabled:opacity-50">Continue to send</button>
          </div>
        </div>
      ) : null}
      {confirming && quotes && selectedIndex!==null && (
        <div role="dialog" aria-modal="true" className="fixed inset-0 z-50 grid place-items-center bg-[var(--xpay-ink)]/40 p-4">
          <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl">
            <h3 className="text-lg font-semibold text-[var(--xpay-ink)]">Confirm your transfer</h3>
            <dl className="mt-4 space-y-2 text-sm">
              <div className="flex justify-between"><dt className="text-[var(--xpay-text-muted)]">You send</dt><dd className="font-medium">{amount} AED</dd></div>
              <div className="flex justify-between"><dt className="text-[var(--xpay-text-muted)]">Recipient gets</dt><dd className="font-semibold text-[var(--xpay-accent)]">{quotes[selectedIndex].breakdown?.true_net_receive_bdt?.toLocaleString()} BDT</dd></div>
              <div className="flex justify-between"><dt className="text-[var(--xpay-text-muted)]">Route</dt><dd className="text-right">{quotes[selectedIndex].name}</dd></div>
              <div className="flex justify-between"><dt className="text-[var(--xpay-text-muted)]">Rate</dt><dd>{quotes[selectedIndex].fx_rate} BDT/AED</dd></div>
              <div className="flex justify-between"><dt className="text-[var(--xpay-text-muted)]">Fee</dt><dd>AED {quotes[selectedIndex].fee_total_source}</dd></div>
              <div className="flex justify-between"><dt className="text-[var(--xpay-text-muted)]">Speed</dt><dd>{quotes[selectedIndex].settlement_time_hrs}h</dd></div>
              <div className="flex justify-between"><dt className="text-[var(--xpay-text-muted)]">Recipient</dt><dd>***-***-1234</dd></div>
              {quotes[selectedIndex].is_xpay_pathway && (
                <div className="flex justify-between"><dt className="text-[var(--xpay-text-muted)]">Earns</dt><dd className="font-medium text-[var(--xpay-accent)]">+{quotes[selectedIndex].protection_points_if_sent || 0} protection points</dd></div>
              )}
            </dl>
            {quotes[selectedIndex].is_xpay_pathway && (
              <div className="mt-3 rounded-lg bg-[var(--xpay-primary)]/5 border border-[var(--xpay-primary)]/20 p-3 text-xs text-[var(--xpay-ink)]">
                {quotes[selectedIndex].protection_points_if_sent ? `Earns: +${quotes[selectedIndex].protection_points_if_sent} protection points` : "Earns protection points"} {quotes[selectedIndex].is_xpay_pathway ? "· Unlocks Health & Insurance benefit when you reach tier" : ""}
              </div>
            )}
            <div className="mt-6 flex gap-2">
              <button onClick={()=> setConfirming(false)} className="flex-1 rounded-lg border border-[var(--xpay-border)] py-2 text-sm font-medium text-[var(--xpay-ink)] hover:bg-[var(--xpay-bg-subtle)]">Cancel</button>
              <button onClick={confirmSend} disabled={sending} className="flex-1 rounded-lg bg-[var(--xpay-primary)] py-2 text-sm font-medium text-white hover:bg-[var(--xpay-primary-hover)] disabled:opacity-50">{sending ? "Sending..." : "Confirm & Send"}</button>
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
                <div className="text-lg font-semibold text-[var(--xpay-ink)]">{lang==="bn" ? "টাকা পাঠানো হয়েছে" : "Money sent"}</div>
                <div className="text-xs text-[var(--xpay-text-muted)]">Ref: {receipt.reference_number}</div>
              </div>
            </div>
            <dl className="mt-5 space-y-2 text-sm">
              <div className="flex justify-between"><dt className="text-[var(--xpay-text-muted)]">You sent</dt><dd className="font-medium">{receipt.amount_sent} {receipt.currency_sent}</dd></div>
              <div className="flex justify-between"><dt className="text-[var(--xpay-text-muted)]">Recipient gets</dt><dd className="font-semibold text-[var(--xpay-accent)]">{receipt.amount_received} {receipt.currency_received}</dd></div>
              <div className="flex justify-between"><dt className="text-[var(--xpay-text-muted)]">Rate</dt><dd>{receipt.fx_rate} {receipt.currency_received}/{receipt.currency_sent}</dd></div>
              <div className="flex justify-between"><dt className="text-[var(--xpay-text-muted)]">Fee</dt><dd>{receipt.fee} {receipt.fee_currency}</dd></div>
              <div className="flex justify-between"><dt className="text-[var(--xpay-text-muted)]">Route</dt><dd className="text-right">{receipt.route_label}</dd></div>
              <div className="flex justify-between"><dt className="text-[var(--xpay-text-muted)]">Status</dt><dd><span className="rounded-full bg-[var(--xpay-accent)]/10 px-2 py-0.5 text-xs font-medium text-[var(--xpay-accent)]">{receipt.status}</span></dd></div>
              <div className="flex justify-between"><dt className="text-[var(--xpay-text-muted)]">When</dt><dd>{new Date(receipt.created_at).toLocaleString()}</dd></div>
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
            <div className="mt-6 flex gap-2">
              <button onClick={()=> window.print()} className="flex-1 rounded-lg border border-[var(--xpay-border)] py-2 text-sm font-medium text-[var(--xpay-ink)] hover:bg-[var(--xpay-bg-subtle)]">{lang==="bn" ? "প্রিন্ট" : "Print"}</button>
              <Link href="/dashboard" className="flex-1 rounded-lg bg-[var(--xpay-primary)] py-2 text-center text-sm font-medium text-white hover:bg-[var(--xpay-primary-hover)]">{lang==="bn" ? "ড্যাশবোর্ড" : "View in dashboard"}</Link>
            </div>
            <button onClick={()=> setReceipt(null)} className="mt-3 w-full text-xs text-[var(--xpay-text-muted)] hover:text-[var(--xpay-ink)]">Close</button>
          </div>
        </div>
      )}
      <div className="mt-6 flex items-center justify-center gap-6 grayscale opacity-60 text-xs font-semibold text-slate-400">
        <span className="border border-[var(--xpay-border)] rounded px-2 py-1">SWIFT</span><span className="border border-[var(--xpay-border)] rounded px-2 py-1">VISA</span><span className="border border-[var(--xpay-border)] rounded px-2 py-1">Mastercard</span><span className="border border-[var(--xpay-border)] rounded px-2 py-1">MoneyGram</span><span className="border border-[var(--xpay-border)] rounded px-2 py-1">WU</span>
      </div>
    </div>
  );
}

export default function Home() {
  const { lang } = useLang();
  const { isAuthenticated } = useAuth();
  const [fx, setFx] = useState<FxOverview | null>(null);
  useEffect(()=>{ getFxOverview("uae_bd").then(setFx).catch(()=>{}); },[]);

  return (
    <div className="min-h-screen bg-[var(--xpay-bg-subtle)] text-slate-700">
      <TopNav />

      {/* HERO */}
      <section className="mx-auto max-w-[1400px] px-6 sm:px-8 lg:px-12 py-10 lg:py-16">
        <div className="grid lg:grid-cols-2 gap-10 lg:gap-16 items-center">
          <div>
            <h1 className="text-4xl sm:text-5xl lg:text-[52px] font-extrabold leading-[1.05] tracking-tight text-[var(--xpay-ink)]">
              Your money goes <span className="text-[var(--xpay-accent)]">further.</span> So do you.
            </h1>
            <p className="mt-6 text-[17px] leading-relaxed text-slate-600 max-w-xl">Send more home with transparent fees, real exchange rates, and intelligent routes that find more value in every transfer.</p>
            <p className="mt-6 text-xs font-medium text-[var(--xpay-text-muted)]"><span className="font-bold text-[var(--xpay-ink)]">Demo environment</span> · Quotes are simulated snapshots · Compare routes against live corridor config</p>
            <div className="mt-8 flex flex-wrap gap-3">
              {isAuthenticated ? (
                <Link href="/dashboard" className="rounded-full bg-[var(--xpay-primary)] px-7 py-3.5 text-sm font-semibold text-white hover:bg-[var(--xpay-primary-hover)] shadow hover:-translate-y-px transition">Go to Dashboard</Link>
              ) : (
                <Link href="/auth/signup" className="rounded-full bg-[var(--xpay-primary)] px-7 py-3.5 text-sm font-semibold text-white hover:bg-[var(--xpay-primary-hover)] shadow hover:-translate-y-px transition">Get Started — It&apos;s Free</Link>
              )}
              <a href="#compare" className="rounded-full border border-[var(--xpay-border)] bg-white px-7 py-3.5 text-sm font-semibold text-[var(--xpay-ink)] hover:bg-[var(--xpay-bg-subtle)] transition">Compare Rates</a>
            </div>
            <p className="mt-3 text-xs text-slate-500">{lang==="bn" ? "রুট তুলনা বিনামূল্যে। পাঠাতে সাইন ইন করুন।" : "Compare routes free. Sign in to send."}</p>
          </div>
          <LiveEstimateCard fx={fx} />
        </div>
      </section>

      {/* HOW IT WORKS */}
      <section id="how-it-works" className="bg-white border-y border-[var(--xpay-border)]">
        <div className="mx-auto max-w-[1400px] px-6 sm:px-8 lg:px-12 py-16">
          <div className="text-center max-w-2xl mx-auto">
            <h2 className="text-3xl font-bold tracking-tight text-[var(--xpay-ink)]">From here to home, in four clear steps.</h2>
            <p className="mt-3 text-slate-600">We compare the complex parts, so sending money feels simple.</p>
          </div>
          <div className="mt-12 grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
            {[
              { n:"01", title:"Enter the details", desc:"Tell us how much you want to send and where it needs to go.", icon: Wallet },
              { n:"02", title:"Compare every route", desc:"See providers ranked by real cost, speed, and recipient amount.", icon: BarChart3 },
              { n:"03", title:"Beyond the transfer", desc:"Plan with family, pay healthcare, get insurance, all from one dashboard.", icon: Award },
              { n:"04", title:"Track it home", desc:"Follow your money with clear, real-time status updates.", icon: Eye },
            ].map(s=>(
              <div key={s.n} className="rounded-2xl border border-[var(--xpay-border)] bg-white p-6 hover:shadow-md transition">
                <div className="h-10 w-10 rounded-xl bg-blue-50 border border-[var(--xpay-primary)]/20 flex items-center justify-center text-[var(--xpay-primary)]"><s.icon size={18}/></div>
                <p className="mt-4 text-xs font-bold tracking-widest text-[var(--xpay-primary)]">{s.n}</p>
                <h3 className="mt-1 font-semibold text-[var(--xpay-ink)]">{s.title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-slate-600">{s.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* TRANSPARENCY & COMPARISON — trust anchor */}
      <section id="compare" className="mx-auto max-w-[1400px] px-6 sm:px-8 lg:px-12 py-16">
        <div className="text-center max-w-2xl mx-auto">
          <h2 className="text-3xl font-bold tracking-tight text-[var(--xpay-ink)]">See every route, ranked by what lands.</h2>
          <p className="mt-3 text-slate-600">xPay compares banks and gateways side by side using the rate you get, not the one advertised.</p>
        </div>
        <div className="mt-8 bg-white rounded-2xl border border-[var(--xpay-border)] shadow-sm overflow-hidden">
          <div className="px-6 py-4 border-b border-[var(--xpay-border)] flex flex-wrap items-center justify-between gap-3">
            <p className="font-semibold text-[var(--xpay-ink)]">AED 5,000 to BDT — live comparison</p>
            <div className="flex items-center gap-3"><span className="text-sm">Best recipient amount: <span className="font-bold text-[var(--xpay-accent)]">162,248 BDT</span></span><span className="rounded-full bg-emerald-50 border border-emerald-200 px-3 py-1 text-xs font-semibold text-emerald-700">You could save up to 4,846 BDT</span></div>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-[var(--xpay-bg-subtle)] text-slate-500"><tr><th className="text-left px-6 py-3 font-medium">Provider</th><th className="text-left px-6 py-3 font-medium">Rate & Fee</th><th className="text-left px-6 py-3 font-medium">Delivery Time</th><th className="text-right px-6 py-3 font-medium">They Receive</th></tr></thead>
              <tbody>
                <tr className="bg-emerald-50 border-y-2 border-[var(--xpay-accent)]"><td className="px-6 py-4 font-semibold text-[var(--xpay-ink)] flex items-center gap-2"><span className="h-2 w-2 rounded-full bg-[var(--xpay-accent)]"/> xPay — Stellar Hybrid <span className="rounded-full bg-white border border-emerald-200 px-2 py-0.5 text-xs">Best</span></td><td className="px-6 py-4">32.71 · AED 12</td><td className="px-6 py-4">&lt; 2 hours</td><td className="px-6 py-4 text-right font-bold text-[var(--xpay-ink)]">162,248 BDT</td></tr>
                <tr className="border-b border-slate-100"><td className="px-6 py-4">Traditional Bank</td><td className="px-6 py-4">32.10 · AED 28</td><td className="px-6 py-4">1–2 days</td><td className="px-6 py-4 text-right">157,402 BDT</td></tr>
                <tr className="border-b border-slate-100"><td className="px-6 py-4">Exchange House</td><td className="px-6 py-4">32.30 · AED 18</td><td className="px-6 py-4">6 hours</td><td className="px-6 py-4 text-right">159,118 BDT</td></tr>
                <tr><td className="px-6 py-4">Card Payout</td><td className="px-6 py-4">31.90 · AED 22</td><td className="px-6 py-4">Instant</td><td className="px-6 py-4 text-right">155,876 BDT</td></tr>
              </tbody>
            </table>
          </div>
        </div>
      </section>

      {/* EVERYTHING BEYOND THE TRANSFER — 4-card capability grid */}
      <section id="features" className="bg-white border-y border-[var(--xpay-border)]">
        <div className="mx-auto max-w-[1400px] px-6 sm:px-8 lg:px-12 py-16">
          <div className="text-center max-w-2xl mx-auto">
            <h2 className="text-3xl font-bold tracking-tight text-[var(--xpay-ink)]">Everything beyond the transfer.</h2>
            <p className="mt-3 text-slate-600">Transfers are the base. Planning, healthcare, insurance and protection are the suite.</p>
          </div>
          <div className="mt-10 grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
            {[
              { icon: CalendarRange, title: { en:"Family Financial Planning", bn:"পারিবারিক আর্থিক পরিকল্পনা" }, desc:{ en:"Co-create a monthly budget with joint consent. Plan, allocate, track together — never surveillance.", bn:"সম্মতির ভিত্তিতে মাসিক বাজেট তৈরি করুন। একসাথে পরিকল্পনা, বণ্টন ও ট্র্যাকিং।" }, href:"/planning", cta:{ en:"Open planning", bn:"প্ল্যানিং খুলুন" } },
              { icon: Stethoscope, title: { en:"Healthcare Payments", bn:"স্বাস্থ্যসেবা পরিশোধ" }, desc:{ en:"Pay verified clinics, diagnostic centres and pharmacies. Consent-based invoice records.", bn:"যাচাইকৃত ক্লিনিক, ডায়াগনস্টিক সেন্টার ও ফার্মেসিতে পরিশোধ।" }, href:"/healthcare", cta:{ en:"Find a provider", bn:"প্রদানকারী খুঁজুন" } },
              { icon: ShieldCheck, title: { en:"Insurance", bn:"বীমা" }, desc:{ en:"Compare licensed insurance partners. Premium payments through the same rails.", bn:"লাইসেন্সপ্রাপ্ত বীমা অংশীদারদের তুলনা করুন। একই মাধ্যমে প্রিমিয়াম পরিশোধ।" }, href:"/insurance", cta:{ en:"Browse plans", bn:"প্ল্যান দেখুন" } },
              { icon: ShieldAlert, title: { en:"Fraud Protection", bn:"প্রতারণা সুরক্ষা" }, desc:{ en:"Deterministic anomaly detection, sanctions screening, human review, 48h appeal SLA.", bn:"নির্ধারিত অ্যানোমালি সনাক্তকরণ, নিষেধাজ্ঞা স্ক্রিনিং, মানব পর্যালোচনা, ৪৮ ঘণ্টার আপিল।" }, href:"/fraud/review", cta:{ en:"Review queue", bn:"পর্যালোচনা সারি" } },
            ].map((f)=>(
                <Card key={f.href} className="p-6 flex flex-col hover:shadow-lg hover:-translate-y-0.5 transition">
                  <div className="h-10 w-10 rounded-lg bg-[var(--xpay-primary)]/10 text-[var(--xpay-primary)] flex items-center justify-center"><f.icon size={20}/></div>
                  <h3 className="mt-4 text-lg font-semibold text-[var(--xpay-ink)]">{lang==="bn" ? f.title.bn : f.title.en}</h3>
                  <p className="mt-2 text-sm leading-relaxed text-[var(--xpay-text-muted)]">{lang==="bn" ? f.desc.bn : f.desc.en}</p>
                  <Link href={f.href} className="mt-4 inline-flex items-center gap-1 text-sm font-medium text-[var(--xpay-primary)] hover:text-[var(--xpay-primary-hover)]">{lang==="bn" ? f.cta.bn : f.cta.en} <ArrowRight size={14}/></Link>
                </Card>
            ))}
          </div>
          <p className="mt-6 text-center text-xs text-[var(--xpay-text-muted)]">Savings plans (DPS) live in your <Link href="/dashboard" className="text-[var(--xpay-primary)] hover:underline">dashboard quick-links</Link> — not hidden, just deprioritized on the landing.</p>
        </div>
      </section>

      {/* TRUST & SECURITY */}
      <section id="security" className="mx-auto max-w-[1400px] px-6 sm:px-8 lg:px-12 py-16">
        <div className="text-center max-w-2xl mx-auto">
          <h2 className="text-3xl font-bold tracking-tight text-[var(--xpay-ink)]">Money moves. Confidence stays.</h2>
          <p className="mt-3 text-slate-600">Every transfer is protected by enterprise-grade security and full pricing transparency.</p>
        </div>
        <div className="mt-10 grid gap-6 sm:grid-cols-2">
          {[
            { title:"Bank-grade security", desc:"256-bit encryption and multi-factor protection keep your data safe.", icon: Lock },
            { title:"Regulated partners", desc:"We only work with verified and regulated financial institutions.", icon: Building2 },
            { title:"Transparent pricing", desc:"See the full cost and exact recipient amount before you confirm.", icon: Eye },
            { title:"Reliable infrastructure", desc:"Built for secure international payments, every hour of every day.", icon: Shield },
          ].map(c=>(
            <div key={c.title} className="rounded-2xl border border-[var(--xpay-border)] bg-white p-6 flex gap-4 hover:shadow-md transition">
              <div className="h-11 w-11 rounded-xl bg-slate-100 border border-[var(--xpay-border)] flex items-center justify-center text-[var(--xpay-ink)] shrink-0"><c.icon size={18}/></div>
              <div><h3 className="font-semibold text-[var(--xpay-ink)]">{c.title}</h3><p className="mt-1 text-sm text-slate-600 leading-relaxed">{c.desc}</p></div>
            </div>
          ))}
        </div>
      </section>

      {/* FINAL CTA */}
      <section className="bg-[var(--xpay-ink)]">
        <div className="mx-auto max-w-[1400px] px-6 sm:px-8 lg:px-12 py-16 text-center">
          <h2 className="text-3xl sm:text-4xl font-bold tracking-tight text-white">Send more home today.</h2>
          <p className="mt-3 text-slate-300">Compare every route. Know every fee. Keep more of your money.</p>
          <a href="/auth/signup" className="mt-8 inline-flex rounded-full bg-[var(--xpay-primary)] px-8 py-3.5 text-sm font-semibold text-white hover:bg-[var(--xpay-primary-hover)] shadow-lg hover:-translate-y-px transition">Create Free Account</a>
        </div>
      </section>

      {/* FOOTER */}
      <footer className="bg-white border-t border-[var(--xpay-border)]">
        <div className="mx-auto max-w-[1400px] px-6 sm:px-8 lg:px-12 py-10">
          <div className="flex flex-col lg:flex-row justify-between gap-8">
            <div><div className="flex items-center gap-2"><div className="h-8 w-8 rounded-lg bg-[var(--xpay-primary)]" /> <span className="font-bold text-[var(--xpay-ink)]">xPay</span></div><p className="mt-3 text-sm text-slate-500 max-w-sm">xPay — borderless money. Intelligent routes, transparent fees, real recipient amounts.</p></div>
            <div className="flex gap-12 text-sm">
              <div><p className="font-semibold text-[var(--xpay-ink)]">Product</p><ul className="mt-3 space-y-2 text-slate-600"><li><a href="#how-it-works" className="hover:text-[var(--xpay-ink)]">How it Works</a></li><li><a href="#compare" className="hover:text-[var(--xpay-ink)]">Compare</a></li><li><a href="#savings" className="hover:text-[var(--xpay-ink)]">Savings</a></li></ul></div>
              <div><p className="font-semibold text-[var(--xpay-ink)]">Legal</p><ul className="mt-3 space-y-2 text-slate-600"><li><a href="/docs" className="hover:text-[var(--xpay-ink)]">Privacy</a></li><li><a href="/docs" className="hover:text-[var(--xpay-ink)]">Terms</a></li><li><a href="/docs" className="hover:text-[var(--xpay-ink)]">Support</a></li></ul></div>
            </div>
          </div>
          <p className="mt-8 text-xs text-slate-400 border-t border-[var(--xpay-border)] pt-6">Demo environment — quotes are simulated snapshots. <span className="ml-2">© {new Date().getFullYear()} xPay</span></p>
        </div>
      </footer>
    </div>
  );
}
