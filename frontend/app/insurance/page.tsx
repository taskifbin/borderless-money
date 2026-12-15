"use client";
import { useEffect, useState } from "react";
import TopNav from "@/components/TopNav";
import { Card } from "@/components/ui/Card";
import { useLang } from "@/app/providers/LanguageProvider";
import { VoiceInputButton } from "@/components/VoiceInputButton";
import Link from "next/link";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL || process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8000";
function authHeaders(): Record<string,string> { if(typeof window==="undefined") return {}; const t=localStorage.getItem("xpay_token"); return t?{Authorization:`Bearer ${t}`}:{}; }

export default function InsurancePage() {
  const { lang } = useLang();
  const isBn = lang==="bn";
  const [products, setProducts] = useState<any[]>([]);
  const [filter, setFilter] = useState<string>("All");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string|null>(null);
  const [policies, setPolicies] = useState<any[]>([]);
  const [benefits, setBenefits] = useState<any>(null);
  const [status, setStatus] = useState<any>(null);
  const [buyError, setBuyError] = useState<string|null>(null);
  const categories = ["All","TRAVEL","ACCIDENT","EMERGENCY_MEDICAL","REMITTANCE_DELIVERY","TERM_LIFE"];

  const load = async (cat?:string)=>{
    setLoading(true); setError(null);
    try{
      const url = cat && cat!=="All" ? `${API_BASE}/api/insurance/products?category=${cat}` : `${API_BASE}/api/insurance/products`;
      const res = await fetch(url, { headers:{...authHeaders()}});
      if(!res.ok) throw new Error((await res.json()).detail || `HTTP ${res.status}`);
      const data = await res.json();
      setProducts(data.products || []);
    }catch(e:any){ setError(e.message); }
    finally{ setLoading(false); }
  };
  useEffect(()=>{ load(); },[]);
  useEffect(()=>{ load(filter); },[filter]);

  const loadPolicies = async()=>{
    try{
      const res = await fetch(`${API_BASE}/api/insurance/policies`, { headers:{...authHeaders()}});
      if(res.ok){ const d=await res.json(); setPolicies(Array.isArray(d)?d:[]); }
    }catch{}
  };
  const loadBenefits = async()=>{
    try{
      const res = await fetch(`${API_BASE}/api/protection/benefits`, { headers:{...authHeaders()}});
      if(res.ok) setBenefits(await res.json());
      const res2 = await fetch(`${API_BASE}/api/protection/status`, { headers:{...authHeaders()}});
      if(res2.ok) setStatus(await res2.json());
    }catch{}
  };
  useEffect(()=>{ loadPolicies(); loadBenefits(); },[]);

  const buy = async (product:any)=>{
    setBuyError(null);
    try{
      const res = await fetch(`${API_BASE}/api/insurance/policies`, { method:"POST", headers:{"Content-Type":"application/json",...authHeaders()}, body:JSON.stringify({ product_id: product.product_id, payment_method:"BKASH"})});
      if(!res.ok) throw new Error((await res.json()).detail || `HTTP ${res.status}`);
      const data = await res.json();
      alert(`Policy ${data.status} ${data.policy_number || ""}`);
      loadPolicies();
    }catch(e:any){ setBuyError(e.message); }
  };

  return (
    <div className="min-h-screen bg-[var(--xpay-bg-subtle)]">
      <TopNav />
      <main className="mx-auto max-w-[1400px] px-6 sm:px-8 lg:px-12 py-8">
        <h1 className="text-2xl font-bold text-[var(--xpay-ink)]">{isBn ? "বীমা — লাইসেন্সপ্রাপ্ত পার্টনার" : "Insurance — Licensed Partners"}</h1>
        <p className="mt-2 text-sm text-[var(--xpay-text-muted)]">Full terms, conditions, exclusions and claim procedures are governed solely by the insurer. xPay facilitates purchase and premium payment only.</p>

        <div id="my-benefits" className="mt-6">
          <h2 className="text-lg font-semibold text-[var(--xpay-ink)]">{isBn ? "আমার এক্সপে অর্জিত সুবিধা" : "My xPay Earned Benefits"}</h2>
          {status && (
            <div className="mt-2 rounded-xl border border-[var(--xpay-border)] bg-white p-4">
              <p className="text-sm font-medium text-[var(--xpay-ink)]">{status.current_tier ? status.current_tier : "No tier yet"} · {status.lifetime_points} pts {status.next_tier ? `· ${status.points_to_next} pts to ${status.next_tier}` : ""}</p>
              <div className="mt-2 h-2 rounded-full bg-slate-100"><div className="h-2 rounded-full bg-[var(--xpay-primary)]" style={{width: `${Math.min(100, (status.lifetime_points / 300)*100)}%`}} /></div>
            </div>
          )}
          {benefits && (
            <div className="mt-4 grid gap-3 sm:grid-cols-2">
              {(benefits.vouchers || []).map((v:any)=>(
                <Card key={v.voucher_id} className="p-4">
                  <p className="text-sm font-semibold">Health Voucher {v.amount_bdt} BDT · {v.code}</p>
                  <p className="text-xs text-[var(--xpay-text-muted)]">{v.status} · Sponsored by xPay — not a commercial insurer</p>
                </Card>
              ))}
              {(benefits.policies || []).filter((p:any)=> p.source==="EARNED_BY_XPAY").map((p:any)=>(
                <Card key={p.benefit_policy_id} className="p-4">
                  <p className="text-sm font-semibold">xPay Policy {p.policy_number} · {p.status}</p>
                  <p className="text-xs text-[var(--xpay-text-muted)]">{p.coverage_summary_en} · Sponsored by xPay — not a commercial insurer</p>
                </Card>
              ))}
              {(benefits.vouchers||[]).length===0 && (benefits.policies||[]).filter((p:any)=>p.source==="EARNED_BY_XPAY").length===0 && <p className="text-sm text-[var(--xpay-text-muted)]">No earned benefits yet — send via xPay Pathway or save to earn.</p>}
            </div>
          )}
        </div>

        <div className="mt-8">
          <h2 className="text-lg font-semibold text-[var(--xpay-ink)]">Licensed Partner Marketplace</h2>
          <p className="text-sm text-[var(--xpay-text-muted)] mt-1">Want more coverage? Buy from licensed partners below. xPay benefits are additive, not a replacement.</p>
        </div>

        <div className="mt-6 flex flex-wrap gap-2 items-center">
          {categories.map(c=>(
            <button key={c} onClick={()=>setFilter(c)} className={`rounded-full px-3 py-1.5 text-sm font-medium border ${filter===c ? "bg-[var(--xpay-primary)] text-white border-[var(--xpay-primary)]" : "bg-white border-[var(--xpay-border)] text-[var(--xpay-text-muted)]"}`}>{c}</button>
          ))}
          <VoiceInputButton lang={lang} onTranscript={(t)=> setFilter(t.toUpperCase())} />
        </div>

        <div className="mt-4 flex gap-2">
          <input placeholder={isBn ? "অনুসন্ধান" : "Search products"} className="flex-1 rounded-lg border border-[var(--xpay-border)] px-3 py-2 text-sm" onChange={(e)=>{/* filter */}} />
          <VoiceInputButton lang={lang} onTranscript={(t)=> setFilter(t)} />
        </div>

        {error && <div role="alert" className="mt-4 rounded-lg bg-red-50 border border-red-200 px-3 py-2 text-sm text-red-700">{error}</div>}
        {loading ? <p className="mt-6 text-sm text-slate-500">Loading...</p> : products.length===0 ? (
          <Card className="mt-6 p-6 text-center text-sm text-[var(--xpay-text-muted)]">No licensed products yet</Card>
        ) : (
          <div className="mt-6 grid gap-4 md:grid-cols-2">
            {products.map((p:any)=>(
              <Card key={p.product_id} data-testid="product-card" className="p-6">
                <h3 className="font-semibold text-[var(--xpay-ink)]">{isBn && p.name_bn ? p.name_bn : p.name_en}</h3>
                <p className="text-xs text-[var(--xpay-text-muted)]">{p.partner_name_en} · {p.category} · <a href={p.partner_license_source_url} target="_blank" className="text-[var(--xpay-primary)] hover:underline">{p.partner_license_status} LICENSED</a></p>
                <p className="text-sm mt-2">{isBn && p.coverage_summary_bn ? p.coverage_summary_bn : p.coverage_summary_en}</p>
                <p className="text-sm font-semibold mt-2">{p.premium_amount} {p.premium_currency}</p>
                <p className="text-xs text-[var(--xpay-text-muted)] mt-2">Full terms, conditions, exclusions and claim procedures are governed solely by the insurer. xPay facilitates purchase and premium payment only.</p>
                <button onClick={()=> buy(p)} className="mt-3 rounded-full bg-[var(--xpay-primary)] px-4 py-2 text-sm font-semibold text-white hover:bg-[var(--xpay-primary-hover)]">Buy policy</button>
              </Card>
            ))}
          </div>
        )}
        {buyError && <div role="alert" className="mt-4 rounded-lg bg-amber-50 border border-amber-200 px-3 py-2 text-sm text-amber-800">{buyError}</div>}

        <h2 className="mt-8 text-lg font-semibold text-[var(--xpay-ink)]">My policies</h2>
        {policies.length===0 ? <p className="text-sm text-[var(--xpay-text-muted)] mt-2">No policies yet</p> : (
          <div className="mt-3 space-y-3">
            {policies.map((pol:any)=>(
              <Card key={pol.policy_id} className="p-4 flex justify-between items-center">
                <div>
                  <p className="text-sm font-medium">{pol.policy_id?.slice(0,8)} · {pol.status} {pol.policy_number ? `· ${pol.policy_number}` : "(PENDING_PAYMENT)"}</p>
                  <p className="text-xs text-[var(--xpay-text-muted)]">{pol.status==="PENDING_PAYMENT" ? "Premium payment pending — policy activates once your insurer confirms" : pol.status==="ACTIVE" ? `Active ${pol.policy_number}` : pol.status}</p>
                </div>
                <button onClick={async ()=>{
                  const desc = prompt("Claim description");
                  if(!desc) return;
                  const res = await fetch(`${API_BASE}/api/insurance/policies/${pol.policy_id}/claims`, { method:"POST", headers:{"Content-Type":"application/json",...authHeaders()}, body:JSON.stringify({description:desc})});
                  if(res.ok) alert("Claim referral forwarded");
                  else alert("Claim failed");
                }} className="rounded-full border border-[var(--xpay-border)] px-3 py-1.5 text-sm">Refer a claim</button>
              </Card>
            ))}
          </div>
        )}
      </main>
    </div>
  );
}
