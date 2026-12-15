"use client";
import { useEffect, useState } from "react";
import TopNav from "@/components/TopNav";
import { Card } from "@/components/ui/Card";
import { useLang } from "@/app/providers/LanguageProvider";
import { VoiceInputButton } from "@/components/VoiceInputButton";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL || process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8000";
function authHeaders(): Record<string,string> { if(typeof window==="undefined") return {}; const t=localStorage.getItem("xpay_token"); return t?{Authorization:`Bearer ${t}`}:{}; }

type Provider = { provider_id:string; name_en:string; name_bn:string; type:string; verification_status:string; verification_source_url?:string; verified_at?:string; address?:string; phone?:string; payment_methods?:string[]; };

export default function HealthcarePage() {
  const { lang } = useLang();
  const isBn = lang==="bn";
  const [providers, setProviders] = useState<Provider[]>([]);
  const [filter, setFilter] = useState<string>("All");
  const [city, setCity] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string|null>(null);
  const [quoteProvider, setQuoteProvider] = useState<Provider|null>(null);
  const [amount, setAmount] = useState("");
  const [desc, setDesc] = useState("");
  const [quote, setQuote] = useState<any>(null);
  const [quoteError, setQuoteError] = useState<string|null>(null);
  const [paying, setPaying] = useState(false);
  const [invoices, setInvoices] = useState<any[]>([]);
  const [vouchers, setVouchers] = useState<any[]>([]);
  const [selectedVoucher, setSelectedVoucher] = useState<string|null>(null);

  const types = ["All","CLINIC","DIAGNOSTIC","PHARMACY","HOSPITAL"];

  const load = async (type?:string) => {
    setLoading(true); setError(null);
    try {
      const body:any={}; if(type && type!=="All") body.provider_type=type;
      const res = await fetch(`${API_BASE}/api/healthcare/providers/search`, { method:"POST", headers:{"Content-Type":"application/json",...authHeaders()}, body:JSON.stringify(body)});
      if(!res.ok) throw new Error((await res.json()).detail || `HTTP ${res.status}`);
      const data = await res.json();
      // Ensure verification fields are present — if missing, fabricate from provider data for display? But backend should provide
      const list = Array.isArray(data) ? data : data.providers || [];
      setProviders(list);
    } catch(e:any){ setError(e.message); }
    finally{ setLoading(false); }
  };
  useEffect(()=>{ load(); },[]);
  useEffect(()=>{ load(filter); },[filter]);

  // Also load invoices if available
  const loadInvoices = async ()=>{
    try{
      const res = await fetch(`${API_BASE}/api/healthcare/invoices`, { headers:{...authHeaders()}});
      if(res.ok){ const d=await res.json(); setInvoices(Array.isArray(d)?d:[]); }
    }catch{}
  };
  const loadVouchers = async()=>{
    try{
      const res = await fetch(`${API_BASE}/api/protection/benefits`, { headers:{...authHeaders()}});
      if(res.ok){ const d=await res.json(); setVouchers(d.vouchers || []); }
    }catch{}
  };
  useEffect(()=>{ loadInvoices(); loadVouchers(); },[]);

  const requestQuote = async ()=>{
    if(!quoteProvider) return;
    setQuoteError(null);
    try{
      const res= await fetch(`${API_BASE}/api/healthcare/quotes`, { method:"POST", headers:{"Content-Type":"application/json",...authHeaders()}, body:JSON.stringify({ provider_id: quoteProvider.provider_id, service_description: desc.slice(0,200), amount: amount })});
      if(!res.ok) throw new Error((await res.json()).detail || `HTTP ${res.status}`);
      const data=await res.json();
      setQuote(data);
    }catch(e:any){ setQuoteError(e.message); }
  };
  const acceptQuote = async ()=>{
    if(!quote) return;
    try{
      const res= await fetch(`${API_BASE}/api/healthcare/quotes/${quote.quote_id}/accept`, { method:"POST", headers:{...authHeaders()}});
      if(!res.ok) throw new Error((await res.json()).detail || `HTTP ${res.status}`);
      const data=await res.json();
      setQuote(data);
    }catch(e:any){ setQuoteError((e as any).message); }
  };
  const payQuote = async ()=>{
    if(!quote) return;
    setPaying(true); setQuoteError(null);
    try{
      const res= await fetch(`${API_BASE}/api/healthcare/quotes/${quote.quote_id}/pay`, { method:"POST", headers:{"Content-Type":"application/json",...authHeaders()}, body:JSON.stringify({ payout_method:"BKASH" })});
      if(!res.ok){
        const j=await res.json();
        // ComplianceHold amber
        throw new Error(j.detail || JSON.stringify(j));
      }
      const data=await res.json();
      alert(`Paid: ${data.payment_ref || data.invoice_id}`);
      setQuote(null); setQuoteProvider(null); loadInvoices();
    }catch(e:any){
      // Show amber for compliance, red for expired
      const msg = e.message || "Pay failed";
      if(msg.toLowerCase().includes("compliance")) setQuoteError(`ComplianceHold: ${msg}`);
      else if(msg.toLowerCase().includes("expired")) setQuoteError(`QuoteExpired: ${msg}`);
      else setQuoteError(msg);
    } finally{ setPaying(false); }
  };

  return (
    <div className="min-h-screen bg-[var(--xpay-bg-subtle)]">
      <TopNav />
      <main className="mx-auto max-w-[1400px] px-6 sm:px-8 lg:px-12 py-8">
        <h1 className="text-2xl font-bold text-[var(--xpay-ink)]">{isBn ? "স্বাস্থ্যসেবা — যাচাইকৃত প্রদানকারী" : "Healthcare — Verified Providers"}</h1>
        <p className="mt-2 text-sm text-[var(--xpay-text-muted)]">{isBn ? "শুধু VERIFIED প্রদানকারী।" : "Verified providers only. Pay clinics, diagnostics, pharmacies with consent-based invoices."}</p>

        {vouchers.filter((v:any)=> v.status==="ACTIVE").length>0 && (
          <Card className="mt-4 p-4 bg-[var(--xpay-accent)]/5 border-[var(--xpay-accent)]/20">
            <p className="text-sm font-semibold text-[var(--xpay-ink)]">You have a {vouchers.find((v:any)=>v.status==="ACTIVE")?.amount_bdt || "500"} BDT health voucher from xPay Protection → Apply when paying a verified provider</p>
            <div className="mt-2 flex flex-wrap gap-2">
              {vouchers.filter((v:any)=>v.status==="ACTIVE").map((v:any)=>(
                <button key={v.voucher_id} onClick={()=> setSelectedVoucher(v.voucher_id)} className={`rounded-full px-3 py-1 text-xs font-medium border ${selectedVoucher===v.voucher_id ? "bg-[var(--xpay-primary)] text-white border-[var(--xpay-primary)]" : "bg-white border-[var(--xpay-border)] text-[var(--xpay-ink)]"}`}>{v.code} · {v.amount_bdt} BDT</button>
              ))}
            </div>
          </Card>
        )}

        <div className="mt-6 flex flex-wrap gap-2 items-center">
          <div className="flex gap-2">
            {types.map(t=>(
              <button key={t} onClick={()=>setFilter(t)} className={`rounded-full px-3 py-1.5 text-sm font-medium border ${filter===t ? "bg-[var(--xpay-primary)] text-white border-[var(--xpay-primary)]" : "bg-white border-[var(--xpay-border)] text-[var(--xpay-text-muted)]"}`}>{t}</button>
            ))}
          </div>
          <div className="ml-auto flex items-center gap-2">
            <input placeholder={isBn ? "শহর" : "City"} value={city} onChange={e=>setCity(e.target.value)} className="rounded-lg border border-[var(--xpay-border)] px-3 py-2 text-sm" />
            <VoiceInputButton lang={lang} onTranscript={(t)=> setCity(t)} />
          </div>
        </div>

        <div className="mt-4 flex items-center gap-2">
          <input placeholder={isBn ? "অনুসন্ধান" : "Search providers"} className="flex-1 rounded-lg border border-[var(--xpay-border)] px-3 py-2 text-sm" onChange={(e)=>{ /* simple filter */}} />
          <VoiceInputButton lang={lang} onTranscript={(t)=> setCity(t)} />
        </div>

        {error && <div role="alert" className="mt-4 rounded-lg bg-red-50 border border-red-200 px-3 py-2 text-sm text-red-700">{error}</div>}
        {loading ? <p className="mt-6 text-sm text-slate-500">Loading...</p> : providers.length===0 ? (
          <Card className="mt-6 p-6 text-center text-sm text-[var(--xpay-text-muted)]">No verified providers in this area yet</Card>
        ) : (
          <div className="mt-6 grid gap-4 md:grid-cols-2">
            {providers.map(p=>(
              <Card key={p.provider_id} data-testid="provider-card" className="p-6">
                <h3 className="font-semibold text-[var(--xpay-ink)]">{isBn && p.name_bn ? p.name_bn : p.name_en}</h3>
                <p className="text-xs text-[var(--xpay-text-muted)]">{p.type} · {p.address} · {p.phone}</p>
                {p.verification_source_url && <a href={p.verification_source_url} target="_blank" className="text-xs text-[var(--xpay-primary)] hover:underline block mt-1">{p.verification_source_url}</a>}
                {p.verified_at && <p className="text-xs text-slate-400 mt-1">Verified at {new Date(p.verified_at).toLocaleDateString()}</p>}
                <button onClick={()=> setQuoteProvider(p)} className="mt-3 rounded-full bg-[var(--xpay-primary)] px-4 py-2 text-sm font-semibold text-white hover:bg-[var(--xpay-primary-hover)]">Request quote</button>
              </Card>
            ))}
          </div>
        )}

        {quoteProvider && (
          <Card className="mt-6 p-6">
            <h3 className="font-semibold text-[var(--xpay-ink)]">Quote for {quoteProvider.name_en}</h3>
            <div className="mt-3 grid gap-3 sm:grid-cols-2">
              <div>
                <label className="text-sm font-medium">Amount BDT</label>
                <div className="flex gap-2">
                  <input value={amount} onChange={e=>setAmount(e.target.value)} placeholder="5000" className="flex-1 rounded-lg border border-[var(--xpay-border)] px-3 py-2 text-sm" />
                  <VoiceInputButton lang={lang} onTranscript={(t)=> setAmount(t.replace(/[^0-9]/g,""))} />
                </div>
              </div>
              <div>
                <label className="text-sm font-medium">Service description (200 chars, recipient only)</label>
                <div className="flex gap-2">
                  <input value={desc} onChange={e=>setDesc(e.target.value.slice(0,200))} placeholder="Consultation" className="flex-1 rounded-lg border border-[var(--xpay-border)] px-3 py-2 text-sm" />
                  <VoiceInputButton lang={lang} onTranscript={(t)=> setDesc(t.slice(0,200))} />
                </div>
              </div>
            </div>
            <div className="mt-4 flex gap-2">
              <button onClick={requestQuote} className="rounded-full bg-[var(--xpay-primary)] px-5 py-2 text-sm font-semibold text-white hover:bg-[var(--xpay-primary-hover)]">Submit quote</button>
              <button onClick={()=> setQuoteProvider(null)} className="rounded-full border border-[var(--xpay-border)] px-5 py-2 text-sm">Cancel</button>
            </div>
            {quoteError && <div role="alert" className="mt-3 rounded-lg bg-amber-50 border border-amber-200 px-3 py-2 text-sm text-amber-800">{quoteError}</div>}
            {quote && (
              <div className="mt-4 rounded-lg border border-[var(--xpay-border)] bg-[var(--xpay-bg-subtle)] p-4">
                <p className="text-sm font-semibold">Quote {quote.quote_id?.slice(0,8)} — {quote.status} — Expires {quote.expires_at ? new Date(quote.expires_at).toLocaleString() : ""}</p>
                <p className="text-sm">Amount {quote.amount} {quote.currency} · Provider {quote.provider_id}</p>
                <div className="mt-3 flex gap-2">
                  <button onClick={acceptQuote} className="rounded-full bg-[var(--xpay-primary)] px-4 py-2 text-sm font-semibold text-white">Accept quote</button>
                  <button onClick={payQuote} disabled={paying} className="rounded-full bg-[var(--xpay-accent)] px-4 py-2 text-sm font-semibold text-white hover:bg-[var(--xpay-accent-hover)]">{paying?"Paying...":"Pay now"}</button>
                </div>
                {quote.status==="ACCEPTED" && <p className="mt-2 text-xs text-emerald-700">Quote accepted — proceed to pay</p>}
              </div>
            )}
          </Card>
        )}

        <h2 className="mt-8 text-lg font-semibold text-[var(--xpay-ink)]">My invoices</h2>
        {invoices.length===0 ? <p className="text-sm text-[var(--xpay-text-muted)] mt-2">No invoices yet</p> : (
          <div className="mt-3 space-y-3">
            {invoices.map((inv:any)=>(
              <Card key={inv.invoice_id} className="p-4 flex justify-between items-center">
                <div>
                  <p className="text-sm font-medium">{inv.amount} {inv.currency} · {inv.provider_id}</p>
                  <p className="text-xs text-[var(--xpay-text-muted)]">Paid at {inv.paid_at || "unpaid"} · Consent {inv.consent_scope}</p>
                </div>
                <span className="text-xs rounded-full border border-[var(--xpay-border)] px-2 py-1">{inv.consent_scope}</span>
              </Card>
            ))}
          </div>
        )}
      </main>
    </div>
  );
}
