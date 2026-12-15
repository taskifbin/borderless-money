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
  const [error, setError] = useState<string|null>(null);
  const [isLive, setIsLive] = useState(false);
  const num = Number(amount.replace(/,/g, "")) || 0;
  const midRate = fx ? Number(fx.mid_market_exact) : 32.71;
  const midLabel = fx ? `${fx.mid_market_exact} BDT` : "32.71 BDT";
  const parseAmount = (t:string)=>{
    // minimal parser: digits + Bangla numerals
    const bnMap:Record<string,string>={"০":"0","১":"1","২":"2","৩":"3","৪":"4","৫":"5","৬":"6","৭":"7","৮":"8","৯":"9"};
    let s=t; Object.entries(bnMap).forEach(([k,v])=> s=s.replaceAll(k,v));
    const m=s.replace(/,/g,"").match(/(\d+(?:\.\d+)?)/);
    if(m) setAmount(Number(m[1]).toLocaleString());
  };
  const estimate = async () => {
    if (!num) return;
    setLoading(true); setError(null); setQuotes(null);
    try {
      const state: any = await getQuote({ amount: num, payout_method: "BKASH" } as any);
      const routes = state.routes ?? state;
      if (Array.isArray(routes) && routes.length>0){
        setQuotes(routes);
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
  useEffect(()=>{ estimate(); }, [fx]);
  const displayReceive = result ? result.receive : 162248;
  const displayFee = result ? result.fee : 12;
  const handleSend = async (route:any)=>{
    if(!isAuthenticated){
      window.location.href = `/auth/signin?next=${encodeURIComponent(`/#calculator`)}`;
      return;
    }
    try{
      const state:any = await (await import("@/lib/api")).executeTransfer({ amount: num, payout_method: "BKASH", selected_route_name: route.name, confirmed: true } as any);
      alert(`Sent via ${route.name}: ${state.transaction?.payment_ref || state.transaction?.transaction_id || "simulated"}`);
    }catch(e:any){ setError(e.message); }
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
      <button onClick={estimate} disabled={loading} className="mt-6 w-full rounded-xl bg-[var(--xpay-primary)] text-white py-3.5 text-sm font-semibold hover:bg-[var(--xpay-primary-hover)] flex items-center justify-center gap-2 hover:shadow-lg transition">
        {loading ? <Loader2 size={16} className="animate-spin"/> : null} {loading ? "Calculating..." : "Calculate"} <ArrowRight size={16}/>
      </button>
      {error && <div role="alert" className="mt-3 rounded-lg bg-amber-50 border border-amber-200 px-3 py-2 text-sm text-amber-800">{error}</div>}
      {quotes && quotes.length>0 && (
        <div className="mt-6 border-t border-[var(--xpay-border)] pt-6">
          <p className="text-sm font-semibold text-[var(--xpay-ink)] mb-3">Ranked routes</p>
          <div className="space-y-2">
            {quotes.slice(0,4).map((route:any)=>(
              <div key={route.name} data-testid="route-row" className={`flex items-center justify-between rounded-xl border p-3 ${route.is_best ? "border-[var(--xpay-accent)] bg-emerald-50" : "border-[var(--xpay-border)] bg-white"}`}>
                <div>
                  <p className="text-sm font-semibold text-[var(--xpay-ink)] flex items-center gap-2">{route.name} {route.is_best && <span className="rounded-full bg-emerald-100 border border-emerald-200 px-2 py-0.5 text-xs text-emerald-700">Best</span>}</p>
                  <p className="text-xs text-[var(--xpay-text-muted)]">{route.fx_rate} BDT/AED · AED {route.fee_total_source} · {route.settlement_time_hrs}h</p>
                  <p className="text-xs text-[var(--xpay-text-muted)]">Recipient receives {route.breakdown?.true_net_receive_bdt?.toLocaleString()} BDT</p>
                </div>
                <button onClick={()=>handleSend(route)} className="rounded-full bg-[var(--xpay-primary)] px-4 py-2 text-xs font-semibold text-white hover:bg-[var(--xpay-primary-hover)]">Send</button>
              </div>
            ))}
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
            <p className="mt-3 text-xs text-slate-500">No account needed to compare. Quotes are simulated snapshots.</p>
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
