"use client";
import { useEffect, useState } from "react";
import { Shield, Loader2, Check, Plus, Trash2, Upload, Bell, Wallet, LogOut, User, Menu, X, Settings } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { useRouter } from "next/navigation";
import { STRINGS, savedLang, applyDocLang, type Lang } from "@/lib/i18n";
import BrandMark from "@/components/BrandMark";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL || process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8000";

function authHeaders(): Record<string,string>{
  if(typeof window==="undefined") return {};
  const t=localStorage.getItem("xpay_token");
  return t?{Authorization:`Bearer ${t}`}:{};
}

// Bilingual strings for planning
const P = {
  en: {
   title: "Family Financial Planning",
   subtitle: "Co-create a household budget with joint consent — plan, allocate, and track together.",
   createPlan: "New Shared Plan",
   expected: "Expected monthly amount",
   currency: "Currency",
   recipient: "Recipient email (family member)",
   categories: "Budget categories",
   addCategory: "Add category",
   invite: "Invite & create plan",
   consentPending: "Waiting for recipient consent — expenses hidden from sender until ACTIVE",
   consentActive: "Shared plan active — both parties can view aggregates",
   consentRevoked: "Plan access revoked — expenses hidden and plan frozen",
   accept: "Accept consent",
   revoke: "Revoke consent",
   allocations: "Budget allocations",
   totalPct: "Total",
   saveAlloc: "Save allocations",
   expenseLog: "Log expense (recipient only)",
   amount: "Amount",
   desc: "Description",
   category: "Category",
   submitExpense: "Log expense",
   receipt: "Receipt (optional)",
   upload: "Upload receipt",
   report: "Monthly report — Planned vs Actual",
   planned: "Planned",
   spent: "Spent",
   remaining: "Remaining",
   utilization: "Utilization",
   summary: "Summary",
   notifications: "Alerts",
   noPlan: "No plans yet — create your first shared household budget above.",
   consentNote: "Recipient controls visibility — sender sees only aggregates when consent is ACTIVE.",
   overrun: "Category overrun",
   lowBalance: "Low balance",
   voiceHint: "Voice-friendly: say amounts in English or বাংলা",
   backToSend: "← Send money",
  },
  bn: {
   title: "পারিবারিক আর্থিক পরিকল্পনা",
   subtitle: "যৌথ সম্মতিতে পরিবারের বাজেট তৈরি — পরিকল্পনা, বরাদ্দ, এবং ট্র্যাক একসাথে।",
   createPlan: "নতুন যৌথ পরিকল্পনা",
   expected: "প্রত্যাশিত মাসিক পরিমাণ",
   currency: "মুদ্রা",
   recipient: "প্রাপকের ইমেইল (পরিবারের সদস্য)",
   categories: "বাজেট বিভাগ",
   addCategory: "বিভাগ যোগ করুন",
   invite: "আমন্ত্রণ ও পরিকল্পনা তৈরি",
   consentPending: "প্রাপকের সম্মণার অপেক্ষায় — ACTIVE না হওয়া পর্যন্ত প্রেরক খরচ দেখতে পাবেন না",
   consentActive: "যৌথ পরিকল্পনা সক্রিয় — উভয়ে মোট হিসাব দেখতে পাবেন",
   consentRevoked: "পরিকল্পনার অ্যাক্সেস প্রত্যাহার — খরচ লুকানো ও ফ্রিজ",
   accept: "সম্মতি দিন",
   revoke: "সম্মতি প্রত্যাহার",
   allocations: "বাজেট বরাদ্দ",
   totalPct: "মোট",
   saveAlloc: "বরাদ্দ সংরক্ষণ",
   expenseLog: "খরচ যোগ (শুধু প্রাপক)",
   amount: "পরিমাণ",
   desc: "বিবরণ",
   category: "বিভাগ",
   submitExpense: "খরচ যোগ করুন",
   receipt: "রসিদ (ঐচ্ছিক)",
   upload: "রসিদ আপলোড",
   report: "মাসিক রিপোর্ট — পরিকল্পিত বনাম প্রকৃত",
   planned: "পরিকল্পিত",
   spent: "খরচ",
   remaining: "অবশিষ্ট",
   utilization: "ব্যবহার",
   summary: "সারাংশ",
   notifications: "সতর্কতা",
   noPlan: "এখনো কোনো পরিকল্পনা নেই — উপরে প্রথম যৌথ বাজেট তৈরি করুন।",
   consentNote: "প্রাপক দৃশ্যমানতা নিয়ন্ত্রণ করেন — সম্মতি ACTIVE হলে প্রেরক কেবল মোট দেখেন।",
   overrun: "বাজেট অতিক্রম",
   lowBalance: "কম ব্যালেন্স",
   voiceHint: "ভয়েস-ফ্রেন্ডলি: ইংরেজি বা বাংলায় পরিমাণ বলুন",
   backToSend: "← টাকা পাঠান",
  }
};

function TopBar({lang,onLang}:{lang:Lang;onLang:(l:Lang)=>void}){
  const {isAuthenticated, role, email, logout}=useAuth();
  const router=useRouter();
  const t=STRINGS[lang];
  const [menuOpen,setMenuOpen]=useState(false);
  return (
    <header className="sticky top-0 z-50 bg-white border-b border-[#DCE3EC]">
      <div className="mx-auto w-full max-w-[1400px] px-6 sm:px-8 lg:px-12 h-16 flex items-center justify-between">
        <div className="flex items-center gap-6">
          <a href="/" className="flex items-center"><BrandMark/></a>
          <nav className="hidden sm:flex items-center gap-6 text-sm">
            <a href="/" className="text-[#64748B] hover:text-[#0C2340]">{t.navSend}</a>
            <a href="/planning" className="border-b-2 border-[#0070E0] text-[#0C2340] font-medium pb-1">Planning</a>
            <a href="/roi" className="text-[#64748B] hover:text-[#0C2340]">{t.navRoi}</a>
          </nav>
        </div>
        <div className="hidden sm:flex items-center gap-3">
          <div className="flex rounded-lg border border-[#DCE3EC] bg-[#F4F7FB] p-1 text-xs font-semibold">
            <button onClick={()=>onLang("en")} className={`rounded-md px-2.5 py-1 ${lang==="en"?"bg-white border border-[#DCE3EC] shadow-sm text-[#0C2340]":"text-[#64748B]"}`}>EN</button>
            <button onClick={()=>onLang("bn")} className={`rounded-md px-2.5 py-1 ${lang==="bn"?"bg-white border border-[#DCE3EC] shadow-sm text-[#0C2340]":"text-[#64748B]"}`}>বাং</button>
          </div>
          {isAuthenticated?(
            <div className="flex items-center gap-2">
              <span className="hidden lg:inline-flex items-center gap-1.5 rounded-full border border-[#DCE3EC] bg-[#F4F7FB] px-2.5 py-1 text-xs font-medium text-[#0C2340]"><User size={12}/>{email} · {role}</span>
              <button onClick={()=>{logout();router.push("/login");}} className="inline-flex items-center gap-1.5 rounded-lg border border-[#DCE3EC] bg-white px-3 py-1.5 text-xs font-semibold text-[#0C2340]"><LogOut size={14}/>Logout</button>
            </div>
          ):(<a href="/login" className="rounded-lg bg-[#0070E0] px-3 py-1.5 text-xs font-semibold text-white">Login</a>)}
        </div>
        <button className="sm:hidden flex h-9 w-9 items-center justify-center rounded-lg border border-[#DCE3EC]" onClick={()=>setMenuOpen(!menuOpen)}>{menuOpen?<X size={18}/>:<Menu size={18}/>}</button>
      </div>
      {menuOpen && <div className="sm:hidden border-t border-[#DCE3EC] bg-white p-4 space-y-3"><a href="/" className="block text-sm">Send</a><a href="/planning" className="block text-sm font-semibold">Planning</a><a href="/roi" className="block text-sm">ROI</a></div>}
    </header>
  );
}

function ConsentBanner({status, lang, onAccept, onRevoke, canAct}:{status:string;lang:Lang;onAccept:()=>void;onRevoke:()=>void;canAct:boolean}){
  const t=P[lang];
  const colors = status==="ACTIVE"? "bg-[#E7F6EE] border-[#067647]/20 text-[#067647]" : status==="REVOKED"? "bg-[#FDECEA] border-[#B42318]/20 text-[#B42318]" : "bg-[#FDF1E3] border-[#B45309]/20 text-[#B45309]";
  const label = status==="ACTIVE"? t.consentActive : status==="REVOKED"? t.consentRevoked : t.consentPending;
  return (
    <div className={`rounded-xl border p-4 flex items-start justify-between gap-4 ${colors}`}>
      <div className="flex gap-2.5"><Shield size={18} className="mt-0.5 shrink-0"/><div><p className="text-sm font-semibold">Consent: {status}</p><p className="text-xs opacity-80 mt-1">{label}</p><p className="text-xs opacity-60 mt-1">{t.consentNote}</p></div></div>
      {canAct && status!=="ACTIVE" && status!=="REVOKED" && <button onClick={onAccept} className="shrink-0 rounded-lg bg-[#0C2340] text-white px-3 py-1.5 text-xs font-semibold">{t.accept}</button>}
      {canAct && status==="ACTIVE" && <button onClick={onRevoke} className="shrink-0 rounded-lg border bg-white px-3 py-1.5 text-xs font-semibold">{t.revoke}</button>}
    </div>
  );
}

export default function PlanningPage(){
  const {isAuthenticated, loading:authLoading}=useAuth();
  const router=useRouter();
  const [lang,setLang]=useState<Lang>("en");
  useEffect(()=>{const l=savedLang();setLang(l);applyDocLang(l);},[]);
  const switchLang=(l:Lang)=>{setLang(l);localStorage.setItem("xpay-lang",l);applyDocLang(l);};
  const t=P[lang];

  // Auth guard
  useEffect(()=>{ if(!authLoading && !isAuthenticated) router.push("/login");},[authLoading,isAuthenticated,router]);

  // Data state
  const [plans,setPlans]=useState<any[]>([]);
  const [selected,setSelected]=useState<string|null>(null);
  const [detail,setDetail]=useState<any>(null);
  const [report,setReport]=useState<any>(null);
  const [notifs,setNotifs]=useState<any[]>([]);
  const [loading,setLoading]=useState(false);
  const [error,setError]=useState<string|null>(null);

  // Create form
  const [recipientEmail,setRecipientEmail]=useState("");
  const [monthlyAmount,setMonthlyAmount]=useState("50000");
  const [currency,setCurrency]=useState("BDT");
  const [cats,setCats]=useState<{name:string;pct:string}[]>([
    {name:"Education",pct:"30"},{name:"Medical",pct:"20"},{name:"Emergency Fund",pct:"25"},{name:"Construction",pct:"25"}
  ]);
  const totalPct = cats.reduce((s,c)=>s+Number(c.pct||0),0);
  // Expense form
  const [expCategory,setExpCategory]=useState("");
  const [expAmount,setExpAmount]=useState("");
  const [expDesc,setExpDesc]=useState("");
  const [receiptFile,setReceiptFile]=useState<File|null>(null);
  const [expWarning,setExpWarning]=useState<any>(null);

  const fetchPlans=async()=>{
    const res=await fetch(`${API_BASE}/api/planning/plans`,{headers:{...authHeaders()}});
    if(res.ok){const d=await res.json();setPlans(d); if(d.length && !selected) setSelected(d[0].plan_id);}
  };
  const fetchDetail=async(id:string)=>{
    const res=await fetch(`${API_BASE}/api/planning/plans/${id}`,{headers:{...authHeaders()}});
    if(res.ok){const d=await res.json();setDetail(d); if(d.categories?.[0]) setExpCategory(d.categories[0].category_id);}
  };
  const fetchReport=async(id:string)=>{
    const res=await fetch(`${API_BASE}/api/planning/plans/${id}/report`,{headers:{...authHeaders()}});
    if(res.ok) setReport(await res.json());
  };
  const fetchNotifs=async(id:string)=>{
    const res=await fetch(`${API_BASE}/api/planning/plans/${id}/notifications`,{headers:{...authHeaders()}});
    if(res.ok) setNotifs(await res.json());
  };

  useEffect(()=>{ if(isAuthenticated) fetchPlans();},[isAuthenticated]);
  useEffect(()=>{ if(selected){fetchDetail(selected);fetchReport(selected);fetchNotifs(selected);} },[selected]);

  const createPlan=async(e:React.FormEvent)=>{
    e.preventDefault(); setError(null); setLoading(true);
    try{
      const categories=cats.map(c=>({name:c.name, allocated_percentage:Number(c.pct)}));
      const res=await fetch(`${API_BASE}/api/planning/plans`,{method:"POST",headers:{"Content-Type":"application/json",...authHeaders()},body:JSON.stringify({recipient_email:recipientEmail, monthly_expected_amount:Number(monthlyAmount), currency, categories})});
      if(!res.ok){const er=await res.json(); throw new Error(er.detail||res.statusText);}
      const d=await res.json();
      setPlans([d,...plans]); setSelected(d.plan_id);
      setRecipientEmail(""); 
    }catch(e:any){setError(e.message);} finally{setLoading(false);}
  };

  const updateAllocs=async()=>{
    if(!selected||!detail) return;
    setLoading(true);
    // cats from detail editable — reuse BudgetAllocator state
    const allocs = detail.categories.map((c:any)=>({name:c.name, allocated_percentage:c.allocated_percentage}));
    // Actually take from detail edited via inputs — for simplicity send current detail categories
    try{
      const res=await fetch(`${API_BASE}/api/planning/plans/${selected}/allocations`,{method:"PUT",headers:{"Content-Type":"application/json",...authHeaders()},body:JSON.stringify(allocs)});
      if(!res.ok){const er=await res.json(); throw new Error(er.detail);}
      await fetchDetail(selected);await fetchReport(selected);
    }catch(e:any){setError(e.message);} finally{setLoading(false);}
  };

  const submitExpense=async(e:React.FormEvent)=>{
    e.preventDefault(); if(!selected) return;
    setExpWarning(null);setError(null);
    try{
      const res=await fetch(`${API_BASE}/api/planning/plans/${selected}/expenses`,{method:"POST",headers:{"Content-Type":"application/json",...authHeaders()},body:JSON.stringify({category_id:expCategory, amount:Number(expAmount), description:expDesc})});
      if(!res.ok){const er=await res.json(); throw new Error(er.detail||res.statusText);}
      const d=await res.json();
      if(d.warning) setExpWarning(d.warning);
      // receipt upload if file
      if(receiptFile && d.expense_id){
        const fd=new FormData(); fd.append("file",receiptFile); fd.append("expense_id",d.expense_id);
        await fetch(`${API_BASE}/api/planning/plans/${selected}/receipts`,{method:"POST",headers:{...authHeaders()},body:fd});
      }
      setExpAmount("");setExpDesc("");setReceiptFile(null);
      await fetchDetail(selected);await fetchReport(selected);await fetchNotifs(selected);
    }catch(e:any){setError(e.message);}
  };

  const handleConsent=async(action:string)=>{
    if(!selected||!detail) return;
    const role=detail.role;
    const res=await fetch(`${API_BASE}/api/planning/plans/${selected}/consent`,{method:"POST",headers:{"Content-Type":"application/json",...authHeaders()},body:JSON.stringify({action, role})});
    if(res.ok){await fetchDetail(selected);await fetchReport(selected);}
    else {const er=await res.json(); setError(er.detail);}
  };

  const handleAllocChange=(idx:number,field:string,val:string)=>{
    const nd=[...cats]; (nd[idx] as any)[field]=val; setCats(nd);
  };
  const handleDetailAllocChange=(idx:number,pct:number)=>{
    const nd={...detail, categories: detail.categories.map((c:any,i:number)=> i===idx? {...c, allocated_percentage:pct}:c)};
    setDetail(nd);
  };

  if(authLoading) return <div className="min-h-screen flex items-center justify-center bg-[#F4F7FB]"><Loader2 className="animate-spin text-[#0070E0]" size={32}/></div>;
  if(!isAuthenticated) return null;

  const monthlyD=Number(monthlyAmount||0);

  return (
    <div className="xpay-shell min-h-screen flex flex-col">
      <TopBar lang={lang} onLang={switchLang}/>
      <main className="flex-1 xpay-container py-6 space-y-6">
        <div className="flex items-start justify-between gap-4">
          <div>
            <a href="/" className="text-sm text-[#0070E0]">{t.backToSend}</a>
            <h1 className="mt-2 text-[28px] font-bold tracking-tight text-[#0C2340]">{t.title}</h1>
            <p className="mt-1 text-sm text-[#64748B] max-w-[640px]">{t.subtitle} <span className="hidden sm:inline">· {t.voiceHint}</span></p>
          </div>
          <div className="hidden sm:flex items-center gap-2 rounded-full border border-[#DCE3EC] bg-white px-3 py-1.5 text-xs"><Wallet size={14} className="text-[#0070E0]"/>{t.consentNote.slice(0,40)}…</div>
        </div>

        {error && <div className="rounded-xl border border-[#B42318]/20 bg-[#FDECEA] p-3 text-sm text-[#B42318]">{error}</div>}

        {/* Plan Setup Wizard */}
        <section className="xpay-card p-6">
          <h2 className="text-[16px] font-bold text-[#0C2340] flex items-center gap-2"><Plus size={16}/> {t.createPlan}</h2>
          <form onSubmit={createPlan} className="mt-4 grid gap-4 sm:grid-cols-2">
            <label className="text-sm font-medium text-[#0C2340]">{t.recipient} <input value={recipientEmail} onChange={e=>setRecipientEmail(e.target.value)} placeholder="recipient@example.com" required className="mt-1 w-full rounded-lg border border-[#DCE3EC] px-3 py-2.5 text-sm outline-none focus:border-[#0070E0] focus:ring-2 focus:ring-[#0070E0]/20"/></label>
            <div className="grid grid-cols-2 gap-3">
              <label className="text-sm font-medium text-[#0C2340]">{t.expected}<input value={monthlyAmount} onChange={e=>setMonthlyAmount(e.target.value)} inputMode="decimal" className="mt-1 w-full rounded-lg border border-[#DCE3EC] px-3 py-2.5 text-sm xpay-mono text-right outline-none"/></label>
              <label className="text-sm font-medium text-[#0C2340]">{t.currency}<select value={currency} onChange={e=>setCurrency(e.target.value)} className="mt-1 w-full rounded-lg border border-[#DCE3EC] px-3 py-2.5 text-sm"><option>BDT</option><option>AED</option><option>USD</option></select></label>
            </div>
            <div className="sm:col-span-2">
              <p className="text-sm font-semibold text-[#0C2340] mb-2">{t.categories} — {t.totalPct}: <span className={totalPct===100?"text-[#067647]":"text-[#B42318]"}>{totalPct.toFixed(2)}%</span></p>
              <div className="space-y-2">
                {cats.map((c,i)=>(
                  <div key={i} className="flex gap-2 items-center">
                    <input value={c.name} onChange={e=>handleAllocChange(i,"name",e.target.value)} placeholder="Category" className="flex-1 rounded-lg border border-[#DCE3EC] px-3 py-2 text-sm"/>
                    <input value={c.pct} onChange={e=>handleAllocChange(i,"pct",e.target.value)} className="w-24 rounded-lg border border-[#DCE3EC] px-3 py-2 text-sm xpay-mono text-right" placeholder="%"/>
                    <span className="w-28 text-xs text-[#64748B] xpay-mono text-right">≈ {(monthlyD*Number(c.pct||0)/100).toFixed(2)} {currency}</span>
                    <button type="button" onClick={()=>setCats(cats.filter((_,j)=>j!==i))} className="h-8 w-8 flex items-center justify-center rounded-lg border border-[#DCE3EC] text-[#B42318]"><Trash2 size={14}/></button>
                  </div>
                ))}
              </div>
              <div className="mt-2 flex gap-2">
                <button type="button" onClick={()=>setCats([...cats,{name:"",pct:"0"}])} className="rounded-lg border border-[#DCE3EC] bg-white px-3 py-1.5 text-xs font-semibold">{t.addCategory}</button>
                <span className="text-xs text-[#64748B] self-center">{totalPct!==100 && "Allocations must sum to 100.00"}</span>
              </div>
            </div>
            <div className="sm:col-span-2"><button type="submit" disabled={loading||totalPct!==100} className="h-10 rounded-lg bg-[#0070E0] px-5 text-sm font-semibold text-white hover:bg-[#005FC2] disabled:opacity-40 flex items-center gap-2">{loading&&<Loader2 size={14} className="animate-spin"/>}{t.invite}</button></div>
          </form>
        </section>

        {/* Plan selector + detail */}
        {plans.length===0? <div className="xpay-card p-8 text-center text-sm text-[#64748B]">{t.noPlan}</div> : (
          <>
            <div className="flex gap-2 overflow-x-auto pb-2">
              {plans.map(p=>(
                <button key={p.plan_id} onClick={()=>setSelected(p.plan_id)} className={`shrink-0 rounded-full border px-4 py-1.5 text-sm font-medium ${selected===p.plan_id?"bg-[#0070E0] text-white border-[#0070E0]":"bg-white border-[#DCE3EC] text-[#0C2340]"}`}>
                  {p.plan_id.slice(0,8)} · {p.currency} {p.monthly_expected_amount} · {p.consent_status}
                </button>
              ))}
            </div>

            {detail && (
              <>
                <ConsentBanner status={detail.consent_status} lang={lang} onAccept={()=>handleConsent("GRANTED")} onRevoke={()=>handleConsent("REVOKED")} canAct={!!detail.role}/>

                {/* Budget Allocator */}
                <section className="xpay-card p-6">
                  <h3 className="text-sm font-bold text-[#0C2340]">{t.allocations}</h3>
                  <div className="mt-3 space-y-3">
                    {detail.categories.map((c:any,i:number)=>(
                      <div key={c.category_id} className="grid grid-cols-[1fr_120px_120px] items-center gap-3 rounded-lg border border-[#F4F7FB] bg-[#F4F7FB] px-3 py-2">
                        <span className="text-sm font-medium text-[#0C2340]">{c.name}</span>
                        <div className="flex items-center gap-2">
                          <input type="range" min={0} max={100} value={c.allocated_percentage} onChange={e=>handleDetailAllocChange(i, Number(e.target.value))} className="w-full accent-[#0070E0]"/>
                          <input value={c.allocated_percentage} onChange={e=>handleDetailAllocChange(i, Number(e.target.value))} className="w-14 rounded border border-[#DCE3EC] px-2 py-1 text-xs xpay-mono text-right" />
                          <span className="text-xs text-[#64748B]">%</span>
                        </div>
                        <span className="text-xs xpay-mono text-right text-[#0C2340]">{c.allocated_amount} {detail.currency}</span>
                      </div>
                    ))}
                  </div>
                  <button onClick={updateAllocs} className="mt-3 rounded-lg bg-[#0C2340] px-4 py-2 text-xs font-semibold text-white">{t.saveAlloc}</button>
                </section>

                {/* Expense Log — recipient only */}
                {detail.role==="RECIPIENT" ? (
                  <section className="xpay-card p-6">
                    <h3 className="text-sm font-bold text-[#0C2340]">{t.expenseLog}</h3>
                    <form onSubmit={submitExpense} className="mt-3 grid gap-3 sm:grid-cols-2">
                      <label className="text-xs font-medium text-[#0C2340]">{t.category}
                        <select value={expCategory} onChange={e=>setExpCategory(e.target.value)} className="mt-1 w-full rounded-lg border border-[#DCE3EC] px-3 py-2 text-sm">
                          {detail.categories.map((c:any)=><option key={c.category_id} value={c.category_id}>{c.name}</option>)}
                        </select>
                      </label>
                      <label className="text-xs font-medium text-[#0C2340]">{t.amount}
                        <input value={expAmount} onChange={e=>setExpAmount(e.target.value)} inputMode="decimal" className="mt-1 w-full rounded-lg border border-[#DCE3EC] px-3 py-2 text-sm xpay-mono" required/>
                      </label>
                      <label className="sm:col-span-2 text-xs font-medium text-[#0C2340]">{t.desc}
                        <input value={expDesc} onChange={e=>setExpDesc(e.target.value)} className="mt-1 w-full rounded-lg border border-[#DCE3EC] px-3 py-2 text-sm"/>
                      </label>
                      <label className="text-xs font-medium text-[#0C2340]">{t.receipt}
                        <input type="file" accept="image/*,application/pdf" onChange={e=>setReceiptFile(e.target.files?.[0]||null)} className="mt-1 w-full text-xs"/>
                      </label>
                      <div className="flex items-end"><button type="submit" className="h-10 rounded-lg bg-[#0070E0] px-5 text-sm font-semibold text-white flex items-center gap-2"><Upload size={14}/>{t.submitExpense}</button></div>
                    </form>
                    {expWarning && <div className="mt-3 rounded-lg border border-[#B45309]/20 bg-[#FDF1E3] p-3 text-xs text-[#B45309]">{t.overrun}: {expWarning.message}</div>}
                    {/* Sender-hidden individual records shown here only for recipient */}
                    {detail.expenses && detail.expenses.length>0 && (
                      <div className="mt-4 space-y-2">
                        <p className="text-xs font-semibold text-[#0C2340]">Recent expenses (recipient view)</p>
                        {detail.expenses.slice(0,5).map((e:any)=><div key={e.expense_id} className="flex justify-between rounded-lg border border-[#DCE3EC] px-3 py-2 text-xs"><span>{e.description || "—"} · {e.amount} {detail.currency}</span><span className="text-[#64748B]">{e.recorded_at.slice(0,10)}</span></div>)}
                      </div>
                    )}
                  </section>
                ): (
                  <div className="rounded-xl border border-[#DCE3EC] bg-white p-4 text-xs text-[#64748B]">Expense logging is recipient-only. As sender you see only aggregated totals when consent is ACTIVE.</div>
                )}

                {/* Notifications */}
                <section className="xpay-card p-6">
                  <h3 className="text-sm font-bold text-[#0C2340] flex items-center gap-2"><Bell size={14}/> {t.notifications} {notifs.filter(n=>!n.is_read).length>0 && <span className="rounded-full bg-[#B42318] text-white px-1.5 py-0.5 text-xs">{notifs.filter(n=>!n.is_read).length}</span>}</h3>
                  <div className="mt-3 space-y-2">
                    {notifs.length===0? <p className="text-xs text-[#64748B]">No alerts — budget is on track.</p> : notifs.map(n=>(
                      <div key={n.notification_id} className={`rounded-lg border px-3 py-2 text-xs flex justify-between ${n.type==="LOW_BALANCE"?"border-[#B45309]/20 bg-[#FDF1E3] text-[#B45309]":"border-[#0070E0]/20 bg-[#E8F1FC] text-[#0C2340]"}`}>
                        <span>{n.message}</span><span className="text-[10px] opacity-60">{n.created_at.slice(0,16).replace("T"," ")}</span>
                      </div>
                    ))}
                  </div>
                </section>

                {/* Plan vs Actual Chart + Monthly Report Card */}
                {report && (
                  <section className="grid gap-6 lg:grid-cols-2">
                    <div className="xpay-card p-6">
                      <h3 className="text-sm font-bold text-[#0C2340]">{t.report}</h3>
                      <p className="text-xs text-[#64748B] mt-1">{report.summary_en}</p>
                      <p className="text-xs text-[#64748B] mt-1" lang="bn">{report.summary_bn}</p>
                      <div className="mt-4 space-y-3">
                        {report.per_category.map((r:any)=>(
                          <div key={r.category_id} className="space-y-1">
                            <div className="flex justify-between text-xs"><span className="font-medium text-[#0C2340]">{r.name}</span><span className="xpay-mono text-[#64748B]">{r.spent} / {r.planned} {r.currency} · {r.utilization_pct}%</span></div>
                            <div className="h-2 rounded-full bg-[#F4F7FB] overflow-hidden flex">
                              <div className="h-full bg-[#0070E0]" style={{width: `${Math.min(100, r.utilization_pct)}%`}}/>
                              {r.utilization_pct>100 && <div className="h-full bg-[#B42318]" style={{width: `${Math.min(100, r.utilization_pct-100)}%`}}/>}
                            </div>
                            <div className="flex justify-between text-[11px] text-[#94A3B8]"><span>{t.planned}: {r.planned_exact}</span><span>{t.remaining}: {r.remaining_exact}</span></div>
                          </div>
                        ))}
                      </div>
                      <div className="mt-4 flex justify-between rounded-lg bg-[#F4F7FB] px-3 py-2 text-xs font-semibold"><span>Total {t.spent}: {report.total_spent} {report.currency}</span><span>{t.remaining}: {report.remaining} {report.currency}</span></div>
                    </div>
                    {/* MonthlyReportCard printable */}
                    <div className="xpay-card p-6 print:shadow-none">
                      <div className="flex items-center justify-between"><span className="text-xs font-semibold tracking-wide uppercase text-[#64748B]">Monthly Report Card</span><button onClick={()=>window.print()} className="rounded-lg border border-[#DCE3EC] bg-white px-3 py-1 text-xs">Print / Share</button></div>
                      <h4 className="mt-2 text-[18px] font-bold text-[#0C2340]">{report.currency} {report.monthly_expected_amount} household budget</h4>
                      <p className="text-xs text-[#64748B]">Plan {report.plan_id.slice(0,8)} · {report.consent_status} · {new Date(report.generated_at).toLocaleDateString()}</p>
                      <div className="mt-4 divide-y divide-[#DCE3EC] border-t border-[#DCE3EC]">
                        {report.per_category.map((r:any)=><div key={r.category_id} className="flex justify-between py-2 text-xs"><span className="text-[#64748B]">{r.name}</span><span className="xpay-mono font-medium text-[#0C2340]">{r.spent_exact} / {r.planned_exact}</span></div>)}
                      </div>
                      <div className="mt-3 rounded-lg bg-[#E8F1FC] p-3 text-xs text-[#0C2340]">{report.summary_en}</div>
                      <p className="text-xs text-[#64748B] mt-1" lang="bn">{report.summary_bn}</p>
                    </div>
                  </section>
                )}
              </>
            )}
          </>
        )}
      </main>
      <footer className="border-t border-[#DCE3EC] bg-white"><div className="xpay-container py-4 text-center text-xs text-[#64748B]">© 2026 xPay · Simulated demo · Family planning consent-driven</div></footer>
    </div>
  );
}
