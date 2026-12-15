"use client";

import { useEffect, useState } from "react";
import { Shield, Loader2, ArrowRight, Check, Menu, X, Zap, Eye, Award, Lock, Clock, TrendingUp, Users, BarChart3, Wallet, Building2, BadgeCheck } from "lucide-react";
import BrandMark from "@/components/BrandMark";
import { getQuote, getFxOverview, fmtBDT, fmtCurrency } from "@/lib/api";
import { STRINGS, applyDocLang, savedLang, type Lang } from "@/lib/i18n";
import { useAuth } from "@/context/AuthContext";
import { useRouter } from "next/navigation";
import type { FxOverview } from "@/lib/types";

// Brand palette per spec
const TRUST_BLUE = "#0F172A"; // Deep Trust Blue
const ACCENT_GREEN = "#10B981";
const ACCENT_BLUE = "#2563EB";

function LangToggle({ lang, onLang }: { lang: Lang; onLang: (l: Lang) => void }) {
  return (
    <div className="flex rounded-full border border-slate-200 bg-slate-100 p-1 text-xs font-semibold">
      <button type="button" onClick={() => onLang("en")} className={`rounded-full px-3 py-1.5 transition ${lang === "en" ? "bg-white text-[#0F172A] shadow-sm border border-slate-200" : "text-slate-500 hover:text-[#0F172A]"}`}>EN</button>
      <button type="button" onClick={() => onLang("bn")} className={`rounded-full px-3 py-1.5 transition ${lang === "bn" ? "bg-white text-[#0F172A] shadow-sm border border-slate-200" : "text-slate-500 hover:text-[#0F172A]"}`}>BN</button>
    </div>
  );
}

function TopNav({ lang, onLang }: { lang: Lang; onLang: (l: Lang) => void }) {
  const { isAuthenticated } = useAuth();
  const [open, setOpen] = useState(false);
  const links = [
    { href: "#how-it-works", label: "How it Works" },
    { href: "#compare", label: "Compare Rates" },
    { href: "#savings", label: "Savings Plans" },
    { href: "#security", label: "Security" },
  ];
  return (
    <header className="sticky top-0 z-50 bg-white/80 backdrop-blur-md border-b border-slate-200">
      <div className="mx-auto max-w-[1400px] px-6 sm:px-8 lg:px-12 h-[64px] flex items-center justify-between gap-4">
        <a href="/" className="flex items-center"><BrandMark /></a>
        <nav className="hidden lg:flex items-center gap-8 text-sm font-medium text-slate-600">
          {links.map(l => <a key={l.href} href={l.href} className="hover:text-[#0F172A] transition">{l.label}</a>)}
        </nav>
        <div className="hidden lg:flex items-center gap-3">
          <LangToggle lang={lang} onLang={onLang} />
          {isAuthenticated ? (
            <a href="/planning" className="text-sm font-medium text-slate-600 hover:text-[#0F172A]">Dashboard</a>
          ) : (
            <a href="/login" className="text-sm font-medium text-slate-600 hover:text-[#0F172A]">Sign In</a>
          )}
          <a href={isAuthenticated ? "#calculator" : "/login"} className="inline-flex items-center rounded-full bg-[#10B981] px-5 py-2.5 text-sm font-semibold text-white hover:bg-[#059669] hover:shadow-md hover:-translate-y-px transition">Get Started</a>
        </div>
        <button type="button" className="lg:hidden flex h-9 w-9 items-center justify-center rounded-xl border border-slate-200" onClick={() => setOpen(!open)}>{open ? <X size={18}/> : <Menu size={18}/>}</button>
      </div>
      {open && (
        <div className="lg:hidden border-t border-slate-200 bg-white px-6 py-4 space-y-3">
          {links.map(l => <a key={l.href} href={l.href} onClick={()=>setOpen(false)} className="block text-sm font-medium text-slate-600">{l.label}</a>)}
          <div className="flex items-center gap-3 pt-2 border-t border-slate-100"><LangToggle lang={lang} onLang={onLang} /><a href="/login" className="text-sm font-medium">Sign In</a><a href="/login" className="ml-auto rounded-full bg-[#10B981] px-4 py-2 text-sm font-semibold text-white">Get Started</a></div>
        </div>
      )}
    </header>
  );
}

function LiveEstimateCard({ lang, fx }: { lang: Lang; fx: FxOverview | null }) {
  const [amount, setAmount] = useState("5,000");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<{ receive: number; fee: number; rate: number } | null>(null);
  const num = Number(amount.replace(/,/g, "")) || 0;
  const midRate = fx ? Number(fx.mid_market_exact) : 32.71;
  const midLabel = fx ? `${fx.mid_market_exact} BDT` : "32.71 BDT";
  // simple live estimate: use API if available else static
  const estimate = async () => {
    if (!num) return;
    setLoading(true);
    try {
      const state: any = await getQuote({ amount: num, payout_method: "BKASH" } as any);
      const best = state.routes?.find((r:any)=>r.is_best) ?? state.routes?.[0];
      if (best) setResult({ receive: best.breakdown.true_net_receive_bdt, fee: best.fee_total_source, rate: best.fx_rate });
      else throw new Error("no route");
    } catch {
      // fallback static per spec
      const receive = Math.round(num * midRate - 12 * midRate + num * midRate * 0.025);
      setResult({ receive: 162248, fee: 12, rate: midRate });
    } finally { setLoading(false); }
  };
  useEffect(()=>{ estimate(); }, [fx]);
  const displayReceive = result ? result.receive : 162248;
  const displayFee = result ? result.fee : 12;
  return (
    <div id="calculator" className="bg-white rounded-2xl shadow-[0_8px_30px_rgba(2,6,23,.08)] border border-slate-200 p-6 sm:p-8">
      <div className="flex items-center justify-between mb-6">
        <p className="text-sm font-semibold text-[#0F172A]">Live Estimate</p>
        <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 border border-emerald-200 px-2.5 py-1 text-xs font-semibold text-emerald-700"><span className="h-2 w-2 rounded-full bg-emerald-500 animate-pulse"/> LIVE</span>
      </div>
      <label className="text-sm font-medium text-slate-700">You send</label>
      <div className="mt-2 flex items-center gap-3 rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 focus-within:border-[#2563EB] focus-within:ring-2 focus-within:ring-[#2563EB]/20">
        <input value={amount} onChange={e=>setAmount(e.target.value)} className="flex-1 bg-transparent text-2xl font-bold text-[#0F172A] outline-none" />
        <span className="text-sm font-semibold text-slate-500">AED</span>
      </div>
      <div className="mt-4 rounded-xl bg-slate-50 border border-slate-200 px-4 py-3 flex items-center justify-between">
        <span className="text-xs font-medium text-slate-500">Mid-market rate</span>
        <span className="text-sm font-semibold text-[#0F172A]">1 AED = {midLabel}</span>
      </div>
      <div className="mt-6">
        <p className="text-sm font-medium text-slate-500">Recipient gets</p>
        <p className="mt-1 text-3xl sm:text-4xl font-extrabold tracking-tight text-[#10B981] tabular-nums">{displayReceive.toLocaleString()} <span className="text-lg font-semibold">BDT</span></p>
        <p className="mt-2 text-xs text-slate-500">Our fee: AED {displayFee.toFixed(2)}. No hidden fees. This is what arrives.</p>
      </div>
      <div className="mt-4 flex items-center gap-2 text-xs font-medium text-emerald-700 bg-emerald-50 border border-emerald-200 rounded-full px-3 py-2 w-fit"><Clock size={14}/> Arrives in under 2 hours. Estimated today, 4:20 PM.</div>
      <button onClick={estimate} disabled={loading} className="mt-6 w-full rounded-xl bg-[#0F172A] text-white py-3.5 text-sm font-semibold hover:bg-black flex items-center justify-center gap-2 hover:shadow-lg transition">
        {loading ? <Loader2 size={16} className="animate-spin"/> : null} {loading ? "Calculating..." : "Calculate"} <ArrowRight size={16}/>
      </button>
      <div className="mt-6 flex items-center justify-center gap-6 grayscale opacity-60 text-xs font-semibold text-slate-400">
        <span className="border border-slate-200 rounded px-2 py-1">SWIFT</span><span className="border border-slate-200 rounded px-2 py-1">VISA</span><span className="border border-slate-200 rounded px-2 py-1">Mastercard</span><span className="border border-slate-200 rounded px-2 py-1">MoneyGram</span><span className="border border-slate-200 rounded px-2 py-1">WU</span>
      </div>
    </div>
  );
}

export default function Home() {
  const [lang, setLang] = useState<Lang>("en");
  const [fx, setFx] = useState<FxOverview | null>(null);
  const router = useRouter();
  useEffect(()=>{ const l=savedLang(); setLang(l); applyDocLang(l); getFxOverview("uae_bd").then(setFx).catch(()=>{}); },[]);
  const switchLang=(l:Lang)=>{ setLang(l); localStorage.setItem("xpay-lang",l); applyDocLang(l); };

  return (
    <div className="min-h-screen bg-[#F8FAFC] text-slate-700">
      <TopNav lang={lang} onLang={switchLang} />

      {/* HERO */}
      <section className="mx-auto max-w-[1400px] px-6 sm:px-8 lg:px-12 py-10 lg:py-16">
        <div className="grid lg:grid-cols-2 gap-10 lg:gap-16 items-center">
          <div>
            <h1 className="text-4xl sm:text-5xl lg:text-[52px] font-extrabold leading-[1.05] tracking-tight text-[#0F172A]">
              Your money goes <span className="text-[#10B981]">further.</span> So do you.
            </h1>
            <p className="mt-6 text-[17px] leading-relaxed text-slate-600 max-w-xl">Send more home with transparent fees, real exchange rates, and intelligent routes that find more value in every transfer.</p>
            <div className="mt-6 flex items-center gap-3">
              <div className="flex -space-x-2"><span className="h-8 w-8 rounded-full bg-amber-300 border-2 border-white flex items-center justify-center text-xs font-bold">★</span><span className="h-8 w-8 rounded-full bg-slate-200 border-2 border-white" /><span className="h-8 w-8 rounded-full bg-slate-300 border-2 border-white" /></div>
              <div><p className="text-sm font-semibold text-[#0F172A]">4.9 average rating</p><p className="text-xs text-slate-500">Trusted by 12,000+ senders</p></div>
            </div>
            <div className="mt-8 flex flex-wrap gap-3">
              <a href="/login" className="rounded-full bg-[#10B981] px-7 py-3.5 text-sm font-semibold text-white hover:bg-[#059669] shadow hover:-translate-y-px transition">Get Started — It&apos;s Free</a>
              <a href="#compare" className="rounded-full border border-slate-200 bg-white px-7 py-3.5 text-sm font-semibold text-[#0F172A] hover:bg-slate-50 transition">Compare Rates</a>
            </div>
            <p className="mt-3 text-xs text-slate-500">No account needed to compare. Quotes are simulated snapshots.</p>
          </div>
          <LiveEstimateCard lang={lang} fx={fx} />
        </div>
      </section>

      {/* HOW IT WORKS */}
      <section id="how-it-works" className="bg-white border-y border-slate-200">
        <div className="mx-auto max-w-[1400px] px-6 sm:px-8 lg:px-12 py-16">
          <div className="text-center max-w-2xl mx-auto">
            <h2 className="text-3xl font-bold tracking-tight text-[#0F172A]">From here to home, in four clear steps.</h2>
            <p className="mt-3 text-slate-600">We compare the complex parts, so sending money feels simple.</p>
          </div>
          <div className="mt-12 grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
            {[
              { n:"01", title:"Enter the details", desc:"Tell us how much you want to send and where it needs to go.", icon: Wallet },
              { n:"02", title:"Compare every route", desc:"See providers ranked by real cost, speed, and recipient amount.", icon: BarChart3 },
              { n:"03", title:"Choose what fits", desc:"Pick the best value, the fastest option, or your preferred provider.", icon: Award },
              { n:"04", title:"Track it home", desc:"Follow your money with clear, real-time status updates.", icon: Eye },
            ].map(s=>(
              <div key={s.n} className="rounded-2xl border border-slate-200 bg-white p-6 hover:shadow-md transition">
                <div className="h-10 w-10 rounded-xl bg-[#E0F2FE] border border-[#2563EB]/20 flex items-center justify-center text-[#2563EB]"><s.icon size={18}/></div>
                <p className="mt-4 text-xs font-bold tracking-widest text-[#2563EB]">{s.n}</p>
                <h3 className="mt-1 font-semibold text-[#0F172A]">{s.title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-slate-600">{s.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* TRANSPARENCY & COMPARISON */}
      <section id="compare" className="mx-auto max-w-[1400px] px-6 sm:px-8 lg:px-12 py-16">
        <div className="text-center max-w-2xl mx-auto">
          <h2 className="text-3xl font-bold tracking-tight text-[#0F172A]">Know the best route before you send.</h2>
          <p className="mt-3 text-slate-600">xPay compares banks and gateways side by side using the rate you get, not the one advertised.</p>
        </div>
        <div className="mt-8 bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
          <div className="px-6 py-4 border-b border-slate-200 flex flex-wrap items-center justify-between gap-3">
            <p className="font-semibold text-[#0F172A]">AED 5,000 to BDT — live comparison</p>
            <div className="flex items-center gap-3"><span className="text-sm">Best recipient amount: <span className="font-bold text-[#10B981]">162,248 BDT</span></span><span className="rounded-full bg-emerald-50 border border-emerald-200 px-3 py-1 text-xs font-semibold text-emerald-700">You could save up to 4,846 BDT</span></div>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 text-slate-500"><tr><th className="text-left px-6 py-3 font-medium">Provider</th><th className="text-left px-6 py-3 font-medium">Rate & Fee</th><th className="text-left px-6 py-3 font-medium">Delivery Time</th><th className="text-right px-6 py-3 font-medium">They Receive</th></tr></thead>
              <tbody>
                <tr className="bg-[#E8F5E9] border-y-2 border-[#10B981]"><td className="px-6 py-4 font-semibold text-[#0F172A] flex items-center gap-2"><span className="h-2 w-2 rounded-full bg-[#10B981]"/> xPay — Stellar Hybrid <span className="rounded-full bg-white border border-emerald-200 px-2 py-0.5 text-xs">Best</span></td><td className="px-6 py-4">32.71 · AED 12</td><td className="px-6 py-4">&lt; 2 hours</td><td className="px-6 py-4 text-right font-bold text-[#0F172A]">162,248 BDT</td></tr>
                <tr className="border-b border-slate-100"><td className="px-6 py-4">Traditional Bank</td><td className="px-6 py-4">32.10 · AED 28</td><td className="px-6 py-4">1–2 days</td><td className="px-6 py-4 text-right">157,402 BDT</td></tr>
                <tr className="border-b border-slate-100"><td className="px-6 py-4">Exchange House</td><td className="px-6 py-4">32.30 · AED 18</td><td className="px-6 py-4">6 hours</td><td className="px-6 py-4 text-right">159,118 BDT</td></tr>
                <tr><td className="px-6 py-4">Card Payout</td><td className="px-6 py-4">31.90 · AED 22</td><td className="px-6 py-4">Instant</td><td className="px-6 py-4 text-right">155,876 BDT</td></tr>
              </tbody>
            </table>
          </div>
        </div>
      </section>

      {/* BEYOND TRANSFERS */}
      <section id="savings" className="bg-white border-y border-slate-200">
        <div className="mx-auto max-w-[1400px] px-6 sm:px-8 lg:px-12 py-16">
          <div className="grid lg:grid-cols-2 gap-10 items-center">
            <div>
              <h2 className="text-3xl font-bold tracking-tight text-[#0F172A]">Put your savings to work.</h2>
              <p className="mt-3 text-slate-600">Turn what you save on transfer fees into meaningful progress. Explore secure DPS-style plans built around your goals.</p>
              <ul className="mt-6 space-y-3 text-sm">
                <li className="flex gap-3"><span className="h-6 w-6 rounded-full bg-emerald-50 border border-emerald-200 flex items-center justify-center text-emerald-600"><Check size={14}/></span> Flexible monthly contributions</li>
                <li className="flex gap-3"><span className="h-6 w-6 rounded-full bg-emerald-50 border border-emerald-200 flex items-center justify-center text-emerald-600"><Check size={14}/></span> Clear projected returns</li>
                <li className="flex gap-3"><span className="h-6 w-6 rounded-full bg-emerald-50 border border-emerald-200 flex items-center justify-center text-emerald-600"><Check size={14}/></span> Regulated partner institutions</li>
              </ul>
            </div>
            <div className="rounded-2xl border border-slate-200 bg-white p-6">
              <p className="text-sm font-semibold text-[#0F172A]">Your savings outlook</p>
              <p className="text-2xl font-bold text-[#0F172A] mt-1">824,600 BDT <span className="text-sm font-medium text-slate-500">Projected value in 5 years</span> <span className="text-emerald-600 text-sm">(+104,600 BDT return)</span></p>
              {/* Simple area chart */}
              <div className="mt-6 h-32 flex items-end gap-1">
                {[40,55,68,78,88,95,100].map((h,i)=>(<div key={i} className="flex-1 rounded-t-lg bg-gradient-to-t from-[#2563EB] to-[#10B981]" style={{height: `${h}%`}} />))}
              </div>
              <div className="mt-6 grid grid-cols-2 gap-3">
                <div className="rounded-xl border border-slate-200 p-4 bg-slate-50"><p className="text-xs font-semibold text-slate-500">Growth DPS</p><p className="text-sm font-bold text-[#0F172A]">12,000 BDT / month</p><p className="text-xs text-slate-500">5 years · 7.2% est.</p></div>
                <div className="rounded-xl border border-slate-200 p-4 bg-slate-50"><p className="text-xs font-semibold text-slate-500">Secure Saver</p><p className="text-sm font-bold text-[#0F172A]">8,000 BDT / month</p><p className="text-xs text-slate-500">3 years · 6.5% est.</p></div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* TRUST & SECURITY */}
      <section id="security" className="mx-auto max-w-[1400px] px-6 sm:px-8 lg:px-12 py-16">
        <div className="text-center max-w-2xl mx-auto">
          <h2 className="text-3xl font-bold tracking-tight text-[#0F172A]">Money moves. Confidence stays.</h2>
          <p className="mt-3 text-slate-600">Every transfer is protected by enterprise-grade security and full pricing transparency.</p>
        </div>
        <div className="mt-10 grid gap-6 sm:grid-cols-2">
          {[
            { title:"Bank-grade security", desc:"256-bit encryption and multi-factor protection keep your data safe.", icon: Lock },
            { title:"Regulated partners", desc:"We only work with verified and regulated financial institutions.", icon: Building2 },
            { title:"Transparent pricing", desc:"See the full cost and exact recipient amount before you confirm.", icon: Eye },
            { title:"Reliable infrastructure", desc:"Built for secure international payments, every hour of every day.", icon: Shield },
          ].map(c=>(
            <div key={c.title} className="rounded-2xl border border-slate-200 bg-white p-6 flex gap-4 hover:shadow-md transition">
              <div className="h-11 w-11 rounded-xl bg-slate-100 border border-slate-200 flex items-center justify-center text-[#0F172A] shrink-0"><c.icon size={18}/></div>
              <div><h3 className="font-semibold text-[#0F172A]">{c.title}</h3><p className="mt-1 text-sm text-slate-600 leading-relaxed">{c.desc}</p></div>
            </div>
          ))}
        </div>
      </section>

      {/* FINAL CTA */}
      <section className="bg-[#0F172A]">
        <div className="mx-auto max-w-[1400px] px-6 sm:px-8 lg:px-12 py-16 text-center">
          <h2 className="text-3xl sm:text-4xl font-bold tracking-tight text-white">Send more home today.</h2>
          <p className="mt-3 text-slate-300">Compare every route. Know every fee. Keep more of your money.</p>
          <a href="/login" className="mt-8 inline-flex rounded-full bg-[#10B981] px-8 py-3.5 text-sm font-semibold text-white hover:bg-[#059669] shadow-lg hover:-translate-y-px transition">Create Free Account</a>
        </div>
      </section>

      {/* FOOTER */}
      <footer className="bg-white border-t border-slate-200">
        <div className="mx-auto max-w-[1400px] px-6 sm:px-8 lg:px-12 py-10">
          <div className="flex flex-col lg:flex-row justify-between gap-8">
            <div><BrandMark /><p className="mt-3 text-sm text-slate-500 max-w-sm">xPay — borderless money. Intelligent routes, transparent fees, real recipient amounts.</p></div>
            <div className="flex gap-12 text-sm">
              <div><p className="font-semibold text-[#0F172A]">Product</p><ul className="mt-3 space-y-2 text-slate-600"><li><a href="#how-it-works" className="hover:text-[#0F172A]">How it Works</a></li><li><a href="#compare" className="hover:text-[#0F172A]">Compare</a></li><li><a href="#savings" className="hover:text-[#0F172A]">Savings</a></li></ul></div>
              <div><p className="font-semibold text-[#0F172A]">Legal</p><ul className="mt-3 space-y-2 text-slate-600"><li><a href="/docs" className="hover:text-[#0F172A]">Privacy</a></li><li><a href="/docs" className="hover:text-[#0F172A]">Terms</a></li><li><a href="/docs" className="hover:text-[#0F172A]">Support</a></li></ul></div>
            </div>
          </div>
          <p className="mt-8 text-xs text-slate-400 border-t border-slate-200 pt-6">Demo environment — quotes are simulated snapshots. <span className="ml-2">© {new Date().getFullYear()} xPay</span></p>
        </div>
      </footer>
    </div>
  );
}
