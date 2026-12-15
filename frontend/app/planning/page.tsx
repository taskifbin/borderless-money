"use client";
import { useEffect, useState } from "react";
import { Shield, Loader2, Plus, Trash2, Upload, Bell, Wallet, LogOut, User, Menu, X } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { useRouter } from "next/navigation";
import { STRINGS, savedLang, applyDocLang, type Lang } from "@/lib/i18n";
import BrandMark from "@/components/BrandMark";
import { AiPlanPrompt } from "./AiPlanPrompt";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL || process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8000";
function authHeaders(): Record<string,string>{
  if(typeof window==="undefined") return {};
  const t=localStorage.getItem("xpay_token");
  return t?{Authorization:`Bearer ${t}`}:{};
}
const P = {
  en: {
   title: "Family Financial Planning",
   subtitle: "Co-create a household budget with joint consent — plan, allocate, and track together.",
   createPlan: "New Shared Plan",
   expected: "Expected monthly amount",
   currency: "Currency",
   recipient: "Family member email",
   recipientOptional: "optional — leave blank for personal budget",
   recipientHint: "If email is not registered, we’ll create an invite link. You can share the plan later.",
   categories: "Budget categories",
   addCategory: "Add category",
   invite: "Create plan",
   consentPending: "Waiting for recipient consent — expenses hidden from sender until ACTIVE",
   consentActive: "Shared plan active — both parties can view aggregates",
   consentRevoked: "Plan access revoked — expenses hidden and plan frozen",
   consentSolo: "Personal budget — you own this plan (no joint consent needed)",
   accept: "Accept consent",
   revoke: "Revoke consent",
   allocations: "Budget allocations",
   totalPct: "Total",
   saveAlloc: "Save allocations",
   expenseLog: "Log expense",
   expenseLogHint: "Only the recipient (or owner for solo) can log — sender sees only aggregates when ACTIVE",
   amount: "Amount",
   desc: "Description",
   category: "Category",
   submitExpense: "Log expense",
   receipt: "Receipt (optional)",
   report: "Monthly report — Planned vs Actual",
   planned: "Planned",
   spent: "Spent",
   remaining: "Remaining",
   utilization: "Utilization",
   notifications: "Alerts",
   noPlan: "No plans yet — create your first household budget above. You can start without a family member and invite later.",
   consentNote: "Recipient controls visibility — sender sees only aggregates when consent is ACTIVE. Solo budgets are always visible to you.",
   overrun: "Category overrun",
   voiceHint: "Voice-friendly: say amounts in English or বাংলা",
   backToSend: "← Send money",
   interactiveHint: "Hover bars or donut segments for details • Drag sliders to re-allocate",
  },
  bn: {
   title: "পারিবারিক আর্থিক পরিকল্পনা",
   subtitle: "যৌথ সম্মতিতে পরিবারের বাজেট তৈরি — পরিকল্পনা, বরাদ্দ, এবং ট্র্যাক একসাথে।",
   createPlan: "নতুন যৌথ পরিকল্পনা",
   expected: "প্রত্যাশিত মাসিক পরিমাণ",
   currency: "মুদ্রা",
   recipient: "পরিবারের সদস্যের ইমেইল",
   recipientOptional: "ঐচ্ছিক — ব্যক্তিগত বাজেটের জন্য ফাঁকা রাখুন",
   recipientHint: "ইমেইল নিবন্ধিত না হলে আমন্ত্রণ লিংক তৈরি হবে, পরে শেয়ার করতে পারবেন।",
   categories: "বাজেট বিভাগ",
   addCategory: "বিভাগ যোগ করুন",
   invite: "পরিকল্পনা তৈরি",
   consentPending: "প্রাপকের সম্মতির অপেক্ষায় — ACTIVE না হওয়া পর্যন্ত প্রেরক খরচ দেখতে পাবেন না",
   consentActive: "যৌথ পরিকল্পনা সক্রিয় — উভয়ে মোট দেখতে পাবেন",
   consentRevoked: "অ্যাক্সেস প্রত্যাহার — খরচ লুকানো ও ফ্রিজ",
   consentSolo: "ব্যক্তিগত বাজেট — আপনি এই পরিকল্পনার মালিক",
   accept: "সম্মতি দিন",
   revoke: "সম্মতি প্রত্যাহার",
   allocations: "বাজেট বরাদ্দ",
   totalPct: "মোট",
   saveAlloc: "বরাদ্দ সংরক্ষণ",
   expenseLog: "খরচ যোগ",
   expenseLogHint: "শুধু প্রাপক (solo হলে মালিক) খরচ যোগ করতে পারেন",
   amount: "পরিমাণ",
   desc: "বিবরণ",
   category: "বিভাগ",
   submitExpense: "খরচ যোগ করুন",
   receipt: "রসিদ (ঐচ্ছিক)",
   report: "মাসিক রিপোর্ট — পরিকল্পিত বনাম প্রকৃত",
   planned: "পরিকল্পিত",
   spent: "খরচ",
   remaining: "অবশিষ্ট",
   notifications: "সতর্কতা",
   noPlan: "এখনো কোনো পরিকল্পনা নেই — উপরে প্রথম বাজেট তৈরি করুন। সদস্য ছাড়াই শুরু করতে পারেন।",
   consentNote: "প্রাপক দৃশ্যমানতা নিয়ন্ত্রণ করেন। Solo বাজেট সবসময় আপনার কাছে দৃশ্যমান।",
   overrun: "বাজেট অতিক্রম",
   voiceHint: "ভয়েস-ফ্রেন্ডলি: ইংরেজি বা বাংলায় পরিমাণ বলুন",
   backToSend: "← টাকা পাঠান",
   interactiveHint: "বার বা ডোনাটে হোভার করুন • স্লাইডার টেনে পুনঃবরাদ্দ করুন",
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
            <a href="/planning" className="border-b-2 border-[var(--xpay-primary)] text-[#0C2340] font-medium pb-1">Planning</a>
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
          ):(<a href="/login" className="rounded-lg bg-[var(--xpay-primary)] px-3 py-1.5 text-xs font-semibold text-white">Login</a>)}
        </div>
        <button className="sm:hidden flex h-9 w-9 items-center justify-center rounded-lg border border-[#DCE3EC]" onClick={()=>setMenuOpen(!menuOpen)}>{menuOpen?<X size={18}/>:<Menu size={18}/>}</button>
      </div>
      {menuOpen && <div className="sm:hidden border-t border-[#DCE3EC] bg-white p-4 space-y-3"><a href="/" className="block text-sm">Send</a><a href="/planning" className="block text-sm font-semibold">Planning</a><a href="/roi" className="block text-sm">ROI</a></div>}
    </header>
  );
}

function ConsentBanner({status, lang, onAccept, onRevoke, canAct, isSolo}:{status:string;lang:Lang;onAccept:()=>void;onRevoke:()=>void;canAct:boolean;isSolo:boolean}){
  const t=P[lang];
  if(isSolo) return <div className="rounded-xl border bg-[#E7F6EE] border-[#067647]/20 text-[#067647] p-4 flex gap-2.5"><Shield size={18} className="mt-0.5"/><div><p className="text-sm font-semibold">Personal budget</p><p className="text-xs opacity-80">{t.consentSolo}</p></div></div>;
  const colors = status==="ACTIVE"? "bg-[#E7F6EE] border-[#067647]/20 text-[#067647]" : status==="REVOKED"? "bg-[#FDECEA] border-[#B42318]/20 text-[#B42318]" : "bg-[#FDF1E3] border-[#B45309]/20 text-[#B45309]";
  const label = status==="ACTIVE"? t.consentActive : status==="REVOKED"? t.consentRevoked : t.consentPending;
  return (
    <div className={`rounded-xl border p-4 flex items-start justify-between gap-4 ${colors}`}>
      <div className="flex gap-2.5"><Shield size={18} className="mt-0.5 shrink-0"/><div><p className="text-sm font-semibold">Consent: {status}</p><p className="text-xs opacity-80 mt-1">{label}</p><p className="text-xs opacity-60 mt-1">{t.consentNote}</p></div></div>
      {canAct && status!=="ACTIVE" && status!=="REVOKED" && <button onClick={onAccept} className="shrink-0 rounded-lg bg-[#0C2340] text-white px-3 py-1.5 text-xs font-semibold">{t.accept}</button>}
      {canAct && status==="ACTIVE" && <button onClick={onRevoke} className="shrink-0 rounded-lg border bg-white px-3 py-1.5 text-xs font-semibold text-[#0C2340]">{t.revoke}</button>}
    </div>
  );
}

// Interactive Donut for allocations
function AllocationDonut({categories, currency}:{categories:{name:string; allocated_percentage:number; allocated_amount:number}[]; currency:string}){
  const colors=["var(--xpay-primary)","#10B981","#F59E0B","#EF4444","#8B5CF6","#06B6D4","#EC4899","#84CC16"];
  const [hover,setHover]=useState<number|null>(null);
  const total = categories.reduce((s,c)=>s+c.allocated_percentage,0) || 100;
  let acc=0;
  const segments = categories.map((c,i)=>{
    const start = (acc/total)*360; acc+=c.allocated_percentage; const end=(acc/total)*360;
    return { ...c, start, end, color: colors[i%colors.length]};
  });
  const r=52, R=72, cx=80, cy=80;
  const polar=(a:number, rad:number)=>{ const radA=(a-90)*Math.PI/180; return [cx+rad*Math.cos(radA), cy+rad*Math.sin(radA)]; };
  const arcPath=(start:number,end:number)=>{
    const large = end-start>180?1:0;
    const [x1,y1]=polar(start,R); const [x2,y2]=polar(end,R);
    const [x3,y3]=polar(end,r); const [x4,y4]=polar(start,r);
    return `M ${x1} ${y1} A ${R} ${R} 0 ${large} 1 ${x2} ${y2} L ${x3} ${y3} A ${r} ${r} 0 ${large} 0 ${x4} ${y4} Z`;
  };
  const hovered = hover!==null? segments[hover]: null;
  return (
    <div className="flex flex-col items-center">
      <svg width={160} height={160} viewBox="0 0 160 160" className="shrink-0">
        {segments.map((s,i)=>(
          <path key={i} d={arcPath(s.start,s.end)} fill={s.color} opacity={hover===null||hover===i?1:0.4} stroke="white" strokeWidth={2} onMouseEnter={()=>setHover(i)} onMouseLeave={()=>setHover(null)} className="cursor-pointer transition-opacity"/>
        ))}
        <circle cx={cx} cy={cy} r={r-2} fill="white"/>
        <text x={cx} y={cy-6} textAnchor="middle" className="text-[11px] fill-[#64748B] font-semibold">{hovered? hovered.name : "Total"}</text>
        <text x={cx} y={cy+8} textAnchor="middle" className="text-[13px] fill-[#0C2340] font-bold xpay-mono">{hovered? `${hovered.allocated_percentage.toFixed(1)}%` : `${total.toFixed(1)}%`}</text>
        <text x={cx} y={cy+22} textAnchor="middle" className="text-[10px] fill-[#64748B] xpay-mono">{hovered? `${hovered.allocated_amount.toFixed(0)} ${currency}` : ""}</text>
      </svg>
      <div className="mt-2 flex flex-wrap justify-center gap-2 max-w-[260px]">
        {segments.map((s,i)=><span key={i} onMouseEnter={()=>setHover(i)} onMouseLeave={()=>setHover(null)} className={`inline-flex items-center gap-1.5 rounded-full border px-2 py-1 text-xs cursor-pointer ${hover===i?"bg-blue-50 border-[var(--xpay-primary)] text-[#0C2340]":"bg-white border-[#DCE3EC] text-[#64748B]"}`}><span className="h-2 w-2 rounded-full" style={{background:s.color}}/>{s.name} {s.allocated_percentage.toFixed(0)}%</span>)}
      </div>
    </div>
  );
}

// Interactive grouped bar chart for planned vs actual
function InteractiveBarChart({data}:{data:{name:string;planned:number;spent:number;remaining:number;utilization_pct:number;currency:string}[]}){
  const [hover,setHover]=useState<number|null>(null);
  const max = Math.max(...data.map(d=>Math.max(d.planned,d.spent)),1);
  return (
    <div className="space-y-3">
      {data.map((r,i)=>(
        <div key={r.name} className={`rounded-lg border p-3 transition ${hover===i?"border-[var(--xpay-primary)] bg-blue-50":"border-[#DCE3EC] bg-white"}`} onMouseEnter={()=>setHover(i)} onMouseLeave={()=>setHover(null)}>
          <div className="flex justify-between text-xs"><span className="font-semibold text-[#0C2340]">{r.name}</span><span className={`xpay-mono ${r.utilization_pct>100?"text-[#B42318] font-bold": r.utilization_pct>80?"text-[#B45309]":"text-[#64748B]"}`}>{r.utilization_pct.toFixed(1)}% used • {r.spent}/{r.planned} {r.currency}</span></div>
          <div className="mt-2 relative h-6 rounded-full bg-[#F4F7FB] overflow-hidden flex p-1 gap-1">
            <div className="h-full rounded-full bg-[#DCE3EC] transition-all" style={{width: `${(r.planned/max)*100}%`}} title={`Planned ${r.planned}`} />
            <div className={`absolute left-1 top-1 bottom-1 rounded-full transition-all ${r.utilization_pct>100?"bg-[#B42318]": r.utilization_pct>80?"bg-[#F59E0B]":"bg-[var(--xpay-primary)]"}`} style={{width: `calc(${(r.spent/max)*100}% - 4px)`}} />
          </div>
          <div className="mt-1.5 flex justify-between text-[11px] text-[#94A3B8] xpay-mono"><span>Planned {r.planned.toFixed(2)}</span><span>Spent {r.spent.toFixed(2)} • Rem {r.remaining.toFixed(2)}</span></div>
          {hover===i && <div className="mt-2 rounded-lg bg-[#0C2340] text-white px-3 py-2 text-xs flex justify-between"><span>{r.name}: spent {r.spent.toFixed(2)} of {r.planned.toFixed(2)} {r.currency}</span><span className={r.utilization_pct>100?"text-[#FCA5A5]":"text-[#93C5FD]"}>{r.remaining>=0? `${r.remaining.toFixed(2)} left` : `over by ${Math.abs(r.remaining).toFixed(2)}`}</span></div>}
        </div>
      ))}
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
  useEffect(()=>{ if(!authLoading && !isAuthenticated) router.push("/login");},[authLoading,isAuthenticated,router]);
  const [plans,setPlans]=useState<any[]>([]);
  const [selected,setSelected]=useState<string|null>(null);
  const [detail,setDetail]=useState<any>(null);
  const [report,setReport]=useState<any>(null);
  const [notifs,setNotifs]=useState<any[]>([]);
  const [loading,setLoading]=useState(false);
  const [error,setError]=useState<string|null>(null);
  const [recipientEmail,setRecipientEmail]=useState("");
  const [monthlyAmount,setMonthlyAmount]=useState("50000");
  const [currency,setCurrency]=useState("BDT");
  const [cats,setCats]=useState<{name:string;pct:string}[]>([
    {name:"Household Expenses",pct:"35"},{name:"Education",pct:"20"},{name:"Medical",pct:"15"},{name:"Emergency Fund",pct:"15"},{name:"Long-term Savings",pct:"15"}
  ]);
  const totalPct = cats.reduce((s,c)=>s+Number(c.pct||0),0);
  const [wizard, setWizard]=useState<{step:"entry"}|{step:"review",draft:any}|{step:"manual"}>({step:"entry"});
  const [draftAssumptions,setDraftAssumptions]=useState<string[]|null>(null);
  const [draftWarnings,setDraftWarnings]=useState<string[]|null>(null);
  const [expCategory,setExpCategory]=useState("");
  const [expAmount,setExpAmount]=useState("");
  const [expDesc,setExpDesc]=useState("");
  const [receiptFile,setReceiptFile]=useState<File|null>(null);
  const [expWarning,setExpWarning]=useState<any>(null);
  const [inviteEmail,setInviteEmail]=useState("");
  const fetchPlans=async()=>{
    try{
      const res=await fetch(`${API_BASE}/api/planning/plans`,{headers:{...authHeaders()}});
      if(res.ok){
        const d=await res.json();
        const arr = Array.isArray(d) ? d : (d.plans || []);
        setPlans(arr); if(arr.length && !selected) setSelected(arr[0].plan_id);
      } else {
        // Try current endpoint for empty state — should return 200 {"plan":null}, not 404
        const cur=await fetch(`${API_BASE}/api/planning/plans/current`,{headers:{...authHeaders()}});
        if(cur.ok){
          const cj=await cur.json();
          if(cj.plan===null){ setPlans([]); return; }
        }
        // Don't toast 404 for empty collection
        if(res.status!==404) { const j=await res.json().catch(()=>({})); if(j.detail) setError(j.detail); }
      }
    }catch(e:any){ /* silent — don't poison toast for network */ }
  };
  const fetchDetail=async(id:string)=>{
    const res=await fetch(`${API_BASE}/api/planning/plans/${id}`,{headers:{...authHeaders()}});
    if(res.ok){const d=await res.json();setDetail(d); if(d.categories?.[0]) setExpCategory(d.categories[0].category_id);}
    else if(res.status===404){ setError(null); /* suppress Not Found toast for missing resource */ }
    else {const j=await res.json().catch(()=>({detail:res.statusText})); setError(j.detail||"Failed to load plan");}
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
      const categories=cats.map(c=>({name:c.name.trim()||"Unnamed", allocated_percentage:Number(c.pct)}));
      if(categories.some(c=>!c.name)) throw new Error("Category name required");
      const body:any={monthly_expected_amount:Number(monthlyAmount), currency, categories};
      const trimmedEmail=recipientEmail.trim();
      if(trimmedEmail) body.recipient_email=trimmedEmail;
      // allow empty for solo
      const res=await fetch(`${API_BASE}/api/planning/plans`,{method:"POST",headers:{"Content-Type":"application/json",...authHeaders()},body:JSON.stringify(body)});
      if(!res.ok){const er=await res.json().catch(()=>({detail:res.statusText})); throw new Error(er.detail||`Failed (${res.status})`);}
      const d=await res.json();
      setPlans([d,...plans]); setSelected(d.plan_id); setRecipientEmail("");
      // refresh detail to show interactive graphs
      setTimeout(()=>{fetchDetail(d.plan_id); fetchReport(d.plan_id);}, 300);
    }catch(e:any){setError(e.message);} finally{setLoading(false);}
  };
  const updateAllocs=async()=>{
    if(!selected||!detail) return;
    setLoading(true); setError(null);
    const allocs = detail.categories.map((c:any)=>({name:c.name, allocated_percentage:Number(c.allocated_percentage)}));
    try{
      const res=await fetch(`${API_BASE}/api/planning/plans/${selected}/allocations`,{method:"PUT",headers:{"Content-Type":"application/json",...authHeaders()},body:JSON.stringify(allocs)});
      if(!res.ok){const er=await res.json(); throw new Error(er.detail||res.statusText);}
      await fetchDetail(selected);await fetchReport(selected);
    }catch(e:any){setError(e.message);} finally{setLoading(false);}
  };
  const submitExpense=async(e:React.FormEvent)=>{
    e.preventDefault(); if(!selected) return;
    setExpWarning(null);setError(null);
    try{
      const res=await fetch(`${API_BASE}/api/planning/plans/${selected}/expenses`,{method:"POST",headers:{"Content-Type":"application/json",...authHeaders()},body:JSON.stringify({category_id:expCategory, amount:Number(expAmount), description:expDesc})});
      if(!res.ok){const er=await res.json().catch(()=>({detail:res.statusText})); throw new Error(er.detail||res.statusText);}
      const d=await res.json();
      if(d.warning) setExpWarning(d.warning);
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
    else {const er=await res.json().catch(()=>({detail:res.statusText})); setError(er.detail||"Consent failed");}
  };
  const handleInvite=async()=>{
    if(!selected||!inviteEmail.trim()) return;
    setError(null);
    try{
      const res=await fetch(`${API_BASE}/api/planning/plans/${selected}/recipient`,{method:"PUT",headers:{"Content-Type":"application/json",...authHeaders()},body:JSON.stringify({email: inviteEmail.trim()})});
      if(!res.ok){const er=await res.json().catch(()=>({detail:res.statusText})); throw new Error(er.detail||"Invite failed");}
      setInviteEmail("");
      await fetchDetail(selected);
      await fetchPlans();
    }catch(e:any){setError(e.message);}
  };
  const handleCancelInvite=async()=>{
    if(!selected) return;
    setError(null);
    try{
      const res=await fetch(`${API_BASE}/api/planning/plans/${selected}/recipient`,{method:"DELETE",headers:{...authHeaders()}});
      if(!res.ok){const er=await res.json().catch(()=>({detail:res.statusText})); throw new Error(er.detail||"Cancel failed");}
      await fetchDetail(selected);
      await fetchPlans();
    }catch(e:any){setError(e.message);}
  };
  const handleAllocChange=(idx:number,field:string,val:string)=>{
    const nd=[...cats]; (nd[idx] as any)[field]=val; setCats(nd);
  };
  const handleDetailAllocChange=(idx:number,pct:number)=>{
    const nd={...detail, categories: detail.categories.map((c:any,i:number)=> i===idx? {...c, allocated_percentage:pct, allocated_amount: (Number(detail.monthly_expected_amount)*pct/100).toFixed(2)}:c)};
    setDetail(nd);
  };
  if(authLoading) return <div className="min-h-screen flex items-center justify-center bg-[#F4F7FB]"><Loader2 className="animate-spin text-[var(--xpay-primary)]" size={32}/></div>;
  if(!isAuthenticated) return null;
  const monthlyD=Number(monthlyAmount||0);
  const isSolo = detail && (detail.recipient_id===null || detail.recipient_id===undefined) && !detail.recipient_email;
  const canLogExpense = detail && (detail.role==="RECIPIENT" || isSolo);
  return (
    <div className="xpay-shell min-h-screen flex flex-col">
      <TopBar lang={lang} onLang={switchLang}/>
      <main className="flex-1 xpay-container py-6 space-y-6">
        <div className="flex flex-col lg:flex-row lg:items-start justify-between gap-4">
          <div>
            <a href="/" className="text-sm text-[var(--xpay-primary)] hover:underline">{t.backToSend}</a>
            <h1 className="mt-2 text-[28px] font-bold tracking-tight text-[#0C2340]">{t.title}</h1>
            <p className="mt-1 text-sm text-[#64748B] max-w-[640px]">{t.subtitle} <span className="hidden sm:inline">· {t.voiceHint}</span></p>
            <p className="mt-1 text-xs text-[#94A3B8]">{t.interactiveHint}</p>
          </div>
          <div className="hidden lg:flex items-center gap-2 rounded-full border border-[#DCE3EC] bg-white px-3 py-1.5 text-xs text-[#64748B]"><Wallet size={14} className="text-[var(--xpay-primary)]"/>Personal or shared — your choice</div>
        </div>
        {error && <div className="rounded-xl border border-[#B42318]/20 bg-[#FDECEA] p-3 text-sm text-[#B42318] flex justify-between gap-2"><span>{error}</span><button onClick={()=>setError(null)} className="text-xs underline">dismiss</button></div>}
        {/* AI-first wizard: entry → review (AI-filled) → manual */}
        {wizard.step==="entry" && (
          <AiPlanPrompt onDraft={(d)=>{
            if(!d){ setWizard({step:"manual"}); return; }
            const isBn = lang==="bn";
            // seed sliders from AI draft (server amounts are authoritative)
            setCats(d.categories.map((c:any)=>({name: isBn? c.name_bn : c.name_en, pct: String(c.percentage)})));
            setMonthlyAmount(String(Number(d.monthly_amount).toFixed(0)));
            setCurrency(d.currency || "BDT");
            setDraftAssumptions(isBn? d.assumptions_bn : d.assumptions_en);
            setDraftWarnings(isBn? d.warnings_bn : d.warnings_en);
            // store rationale for review rendering via draft
            (window as any).__aiDraft = d;
            setWizard({step:"review", draft:d});
          }}/>
        )}
        {wizard.step==="review" && (
          <section className="xpay-card p-6 border-[var(--xpay-primary)]/20">
            <div className="flex items-start justify-between gap-2">
              <h2 className="text-[16px] font-bold text-[#0C2340]">Review your AI draft — edit if needed</h2>
              <button onClick={()=>setWizard({step:"entry"})} className="text-xs text-[var(--xpay-primary)] underline">← Back to prompt</button>
            </div>
            {draftAssumptions && draftAssumptions.length>0 && (
              <div className="mt-3 flex flex-wrap gap-2">
                {draftAssumptions.map((a,i)=><span key={i} className="inline-flex items-center gap-1 rounded-full bg-blue-50 border border-[var(--xpay-primary)]/20 px-2.5 py-1 text-xs text-[#0C2340]">{a} ✎</span>)}
              </div>
            )}
            {draftWarnings && draftWarnings.length>0 && (
              <div className="mt-3 rounded-lg bg-[#FDF1E3] border border-[#B45309]/20 p-3 text-xs text-[#B45309]">{draftWarnings.join(" • ")}</div>
            )}
            <form onSubmit={createPlan} className="mt-4 grid gap-4 sm:grid-cols-2">
              <label className="text-sm font-medium text-[#0C2340]">{t.recipient} <span className="text-xs font-normal text-[#94A3B8]">({t.recipientOptional})</span>
                <input value={recipientEmail} onChange={e=>setRecipientEmail(e.target.value)} placeholder="family@example.com" className="mt-1 w-full rounded-lg border border-[#DCE3EC] px-3 py-2.5 text-sm outline-none focus:border-[var(--xpay-primary)] focus:ring-2 focus:ring-[var(--xpay-primary)]/20" type="email"/>
                <span className="mt-1 block text-xs text-[#94A3B8]">{t.recipientHint}</span>
              </label>
              <div className="grid grid-cols-2 gap-3">
                <label className="text-sm font-medium text-[#0C2340]">{t.expected}<input value={monthlyAmount} onChange={e=>setMonthlyAmount(e.target.value)} inputMode="decimal" className="mt-1 w-full rounded-lg border border-[#DCE3EC] px-3 py-2.5 text-sm xpay-mono text-right outline-none"/></label>
                <label className="text-sm font-medium text-[#0C2340]">{t.currency}<select value={currency} onChange={e=>setCurrency(e.target.value)} className="mt-1 w-full rounded-lg border border-[#DCE3EC] px-3 py-2.5 text-sm"><option>BDT</option><option>AED</option><option>USD</option></select></label>
              </div>
              <div className="sm:col-span-2">
                <p className="text-sm font-semibold text-[#0C2340] mb-2">{t.categories} — {t.totalPct}: <span className={totalPct===100?"text-[#067647]":"text-[#B42318]"}>{totalPct.toFixed(2)}%</span> <span className="text-xs font-normal text-[#94A3B8] ml-2">AI-filled — edit freely</span></p>
                <div className="grid lg:grid-cols-[1fr_300px] gap-6">
                  <div className="space-y-2">
                    {cats.map((c,i)=>{
                      const draftCat = (wizard as any).draft?.categories?.[i];
                      const rationale = draftCat ? (lang==="bn"? draftCat.rationale_bn : draftCat.rationale_en) : "";
                      return (
                        <div key={i} className="rounded-lg border border-[#E8F1FC] bg-[#F4F7FB] p-2">
                          <div className="flex gap-2 items-center">
                            <input value={c.name} onChange={e=>handleAllocChange(i,"name",e.target.value)} placeholder="Category" className="flex-1 rounded-lg border border-[#DCE3EC] px-3 py-2 text-sm"/>
                            <input value={c.pct} onChange={e=>handleAllocChange(i,"pct",e.target.value)} className="w-24 rounded-lg border border-[#DCE3EC] px-3 py-2 text-sm xpay-mono text-right" placeholder="%"/>
                            <span className="w-28 text-xs text-[#64748B] xpay-mono text-right">≈ {(monthlyD*Number(c.pct||0)/100).toFixed(2)} {currency}</span>
                            <button type="button" onClick={()=>setCats(cats.filter((_,j)=>j!==i))} className="h-8 w-8 flex items-center justify-center rounded-lg border border-[#DCE3EC] text-[#B42318]"><Trash2 size={14}/></button>
                          </div>
                          {rationale && <p className="mt-1 text-xs text-[#64748B] pl-1">{rationale}</p>}
                        </div>
                      );
                    })}
                    <div className="mt-2 flex gap-2">
                      <button type="button" onClick={()=>setCats([...cats,{name:"",pct:"0"}])} className="rounded-lg border border-[#DCE3EC] bg-white px-3 py-1.5 text-xs font-semibold">{t.addCategory}</button>
                      <span className="text-xs text-[#64748B] self-center">{totalPct!==100 && "Allocations must sum to 100.00"}</span>
                    </div>
                  </div>
                  <div className="rounded-xl border border-[#DCE3EC] bg-[#F4F7FB] p-4 flex flex-col items-center">
                    <p className="text-xs font-semibold text-[#0C2340] mb-2">Live allocation preview</p>
                    <AllocationDonut categories={cats.map(c=>({name:c.name||"Unnamed", allocated_percentage:Number(c.pct||0), allocated_amount: monthlyD*Number(c.pct||0)/100}))} currency={currency}/>
                    <p className="mt-2 text-xs text-[#94A3B8] text-center">Interactive — hover segments</p>
                  </div>
                </div>
              </div>
              <div className="sm:col-span-2 flex gap-2">
                <button type="submit" disabled={loading||totalPct!==100} className="h-10 rounded-lg bg-[var(--xpay-primary)] px-5 text-sm font-semibold text-white hover:bg-[var(--xpay-primary-hover)] disabled:opacity-40 flex items-center gap-2">{loading&&<Loader2 size={14} className="animate-spin"/>}Confirm & create plan</button>
                <button type="button" onClick={()=>setWizard({step:"manual"})} className="h-10 rounded-lg border border-[#DCE3EC] bg-white px-5 text-sm font-semibold text-[#0C2340]">✎ Edit manually</button>
              </div>
            </form>
          </section>
        )}
        {wizard.step==="manual" && (
          <section className="xpay-card p-6">
            <div className="flex items-center justify-between">
              <h2 className="text-[16px] font-bold text-[#0C2340] flex items-center gap-2"><Plus size={16}/> {t.createPlan} (manual)</h2>
              <button onClick={()=>setWizard({step:"entry"})} className="text-xs text-[var(--xpay-primary)] underline">← Back to AI prompt</button>
            </div>
            <form onSubmit={createPlan} className="mt-4 grid gap-4 sm:grid-cols-2">
              <label className="text-sm font-medium text-[#0C2340]">{t.recipient} <span className="text-xs font-normal text-[#94A3B8]">({t.recipientOptional})</span>
                <input value={recipientEmail} onChange={e=>setRecipientEmail(e.target.value)} placeholder="family@example.com" className="mt-1 w-full rounded-lg border border-[#DCE3EC] px-3 py-2.5 text-sm outline-none focus:border-[var(--xpay-primary)] focus:ring-2 focus:ring-[var(--xpay-primary)]/20" type="email"/>
                <span className="mt-1 block text-xs text-[#94A3B8]">{t.recipientHint}</span>
              </label>
              <div className="grid grid-cols-2 gap-3">
                <label className="text-sm font-medium text-[#0C2340]">{t.expected}<input value={monthlyAmount} onChange={e=>setMonthlyAmount(e.target.value)} inputMode="decimal" className="mt-1 w-full rounded-lg border border-[#DCE3EC] px-3 py-2.5 text-sm xpay-mono text-right outline-none"/></label>
                <label className="text-sm font-medium text-[#0C2340]">{t.currency}<select value={currency} onChange={e=>setCurrency(e.target.value)} className="mt-1 w-full rounded-lg border border-[#DCE3EC] px-3 py-2.5 text-sm"><option>BDT</option><option>AED</option><option>USD</option></select></label>
              </div>
              <div className="sm:col-span-2">
                <p className="text-sm font-semibold text-[#0C2340] mb-2">{t.categories} — {t.totalPct}: <span className={totalPct===100?"text-[#067647]":"text-[#B42318]"}>{totalPct.toFixed(2)}%</span></p>
                <div className="grid lg:grid-cols-[1fr_300px] gap-6">
                  <div className="space-y-2">
                    {cats.map((c,i)=>(
                      <div key={i} className="flex gap-2 items-center">
                        <input value={c.name} onChange={e=>handleAllocChange(i,"name",e.target.value)} placeholder="Category" className="flex-1 rounded-lg border border-[#DCE3EC] px-3 py-2 text-sm"/>
                        <input value={c.pct} onChange={e=>handleAllocChange(i,"pct",e.target.value)} className="w-24 rounded-lg border border-[#DCE3EC] px-3 py-2 text-sm xpay-mono text-right" placeholder="%"/>
                        <span className="w-28 text-xs text-[#64748B] xpay-mono text-right">≈ {(monthlyD*Number(c.pct||0)/100).toFixed(2)} {currency}</span>
                        <button type="button" onClick={()=>setCats(cats.filter((_,j)=>j!==i))} className="h-8 w-8 flex items-center justify-center rounded-lg border border-[#DCE3EC] text-[#B42318]"><Trash2 size={14}/></button>
                      </div>
                    ))}
                    <div className="mt-2 flex gap-2">
                      <button type="button" onClick={()=>setCats([...cats,{name:"",pct:"0"}])} className="rounded-lg border border-[#DCE3EC] bg-white px-3 py-1.5 text-xs font-semibold">{t.addCategory}</button>
                      <span className="text-xs text-[#64748B] self-center">{totalPct!==100 && "Allocations must sum to 100.00"}</span>
                    </div>
                  </div>
                  <div className="rounded-xl border border-[#DCE3EC] bg-[#F4F7FB] p-4 flex flex-col items-center">
                    <p className="text-xs font-semibold text-[#0C2340] mb-2">Live allocation preview</p>
                    <AllocationDonut categories={cats.map(c=>({name:c.name||"Unnamed", allocated_percentage:Number(c.pct||0), allocated_amount: monthlyD*Number(c.pct||0)/100}))} currency={currency}/>
                    <p className="mt-2 text-xs text-[#94A3B8] text-center">Interactive — hover segments</p>
                  </div>
                </div>
              </div>
              <div className="sm:col-span-2"><button type="submit" disabled={loading||totalPct!==100} className="h-10 rounded-lg bg-[var(--xpay-primary)] px-5 text-sm font-semibold text-white hover:bg-[var(--xpay-primary-hover)] disabled:opacity-40 flex items-center gap-2">{loading&&<Loader2 size={14} className="animate-spin"/>}{t.invite}</button></div>
            </form>
          </section>
        )}
        {plans.length===0? <div className="xpay-card p-8 text-center text-sm text-[#64748B]">{t.noPlan}</div> : (
          <>
            <div className="flex gap-2 overflow-x-auto pb-2">
              {plans.map((p:any)=>(
                <button key={p.plan_id} onClick={()=>setSelected(p.plan_id)} className={`shrink-0 rounded-full border px-4 py-1.5 text-sm font-medium ${selected===p.plan_id?"bg-[var(--xpay-primary)] text-white border-[var(--xpay-primary)]":"bg-white border-[#DCE3EC] text-[#0C2340]"}`}>
                  {p.plan_id.slice(0,8)} · {p.currency} {p.monthly_expected_amount} · {p.consent_status}{p.recipient_email? ` · ${p.recipient_email.slice(0,12)}`: p.recipient_id? "" : " · solo"}
                </button>
              ))}
            </div>
            {detail && (
              <>
                <ConsentBanner status={detail.consent_status} lang={lang} onAccept={()=>handleConsent("GRANTED")} onRevoke={()=>handleConsent("REVOKED")} canAct={!!detail.role} isSolo={!!isSolo}/>
                {isSolo && (
                  <section className="xpay-card p-4 border-dashed">
                    <h3 className="text-sm font-bold text-[#0C2340]">Share this plan with family</h3>
                    <p className="text-xs text-[#64748B] mt-1">You created a personal budget. Invite a family member to co-manage — this will reset consent to <span className="font-semibold">PENDING</span> until they accept. The copy below will then be accurate.</p>
                    <div className="mt-3 flex gap-2">
                      <input value={inviteEmail} onChange={e=>setInviteEmail(e.target.value)} placeholder="wife@example.com" className="flex-1 rounded-lg border border-[#DCE3EC] px-3 py-2 text-sm" type="email"/>
                      <button onClick={handleInvite} className="rounded-lg bg-[var(--xpay-primary)] px-4 py-2 text-sm font-semibold text-white hover:bg-[var(--xpay-primary-hover)]">Invite & share</button>
                    </div>
                  </section>
                )}
                {!isSolo && detail.consent_status==="PENDING" && detail.role==="SENDER" && detail.recipient_email && (
                  <section className="xpay-card p-4 border-[#B45309]/20 bg-[#FDF1E3]">
                    <p className="text-xs text-[#B45309]">Invite sent to <span className="font-semibold">{detail.recipient_email}</span> — plan is PENDING and categories are hidden. Typo? Cancel to restore.</p>
                    <button onClick={handleCancelInvite} className="mt-2 rounded-lg bg-white border border-[#B45309]/20 px-3 py-1.5 text-xs font-semibold text-[#B45309]">Cancel invite & restore</button>
                  </section>
                )}
                <section className="xpay-card p-6">
                  <h3 className="text-sm font-bold text-[#0C2340]">{t.allocations}</h3>
                  <p className="text-xs text-[#94A3B8]">{t.interactiveHint}</p>
                  <div className="mt-4 grid lg:grid-cols-[1fr_300px] gap-6">
                    <div className="space-y-3">
                      {detail.categories.map((c:any,i:number)=>(
                        <div key={c.category_id} className="grid grid-cols-[1fr_140px_120px] items-center gap-3 rounded-lg border border-[#F4F7FB] bg-[#F4F7FB] px-3 py-2">
                          <span className="text-sm font-medium text-[#0C2340] truncate">{c.name}</span>
                          <div className="flex items-center gap-2">
                            <input type="range" min={0} max={100} value={c.allocated_percentage} onChange={e=>handleDetailAllocChange(i, Number(e.target.value))} className="w-full accent-[var(--xpay-primary)]"/>
                            <input value={c.allocated_percentage} onChange={e=>handleDetailAllocChange(i, Number(e.target.value))} className="w-14 rounded border border-[#DCE3EC] px-2 py-1 text-xs xpay-mono text-right" />
                            <span className="text-xs text-[#64748B]">%</span>
                          </div>
                          <span className="text-xs xpay-mono text-right text-[#0C2340]">{c.allocated_amount} {detail.currency}</span>
                        </div>
                      ))}
                      <button onClick={updateAllocs} className="mt-2 rounded-lg bg-[#0C2340] px-4 py-2 text-xs font-semibold text-white">{t.saveAlloc}</button>
                    </div>
                    <div className="rounded-xl border border-[#DCE3EC] bg-[#F4F7FB] p-4 flex flex-col items-center">
                      <p className="text-xs font-semibold text-[#0C2340] mb-2">Allocation map</p>
                      <AllocationDonut categories={detail.categories.map((c:any)=>({name:c.name, allocated_percentage:Number(c.allocated_percentage), allocated_amount:Number(c.allocated_amount)}))} currency={detail.currency}/>
                    </div>
                  </div>
                </section>
                {canLogExpense ? (
                  <section className="xpay-card p-6">
                    <h3 className="text-sm font-bold text-[#0C2340]">{t.expenseLog}</h3>
                    <p className="text-xs text-[#94A3B8]">{t.expenseLogHint}</p>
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
                        <input value={expDesc} onChange={e=>setExpDesc(e.target.value)} className="mt-1 w-full rounded-lg border border-[#DCE3EC] px-3 py-2 text-sm" placeholder="e.g. school fees"/>
                      </label>
                      <label className="text-xs font-medium text-[#0C2340]">{t.receipt}
                        <input type="file" accept="image/*,application/pdf" onChange={e=>setReceiptFile(e.target.files?.[0]||null)} className="mt-1 w-full text-xs"/>
                      </label>
                      <div className="flex items-end"><button type="submit" className="h-10 rounded-lg bg-[var(--xpay-primary)] px-5 text-sm font-semibold text-white flex items-center gap-2"><Upload size={14}/>{t.submitExpense}</button></div>
                    </form>
                    {expWarning && <div className="mt-3 rounded-lg border border-[#B45309]/20 bg-[#FDF1E3] p-3 text-xs text-[#B45309]">{t.overrun}: {expWarning.message} — over by {expWarning.overrun_by} {detail.currency}</div>}
                    {detail.expenses && detail.expenses.length>0 && (
                      <div className="mt-4 space-y-2">
                        <p className="text-xs font-semibold text-[#0C2340]">Recent expenses</p>
                        {detail.expenses.slice(0,5).map((e:any)=><div key={e.expense_id} className="flex justify-between rounded-lg border border-[#DCE3EC] px-3 py-2 text-xs"><span>{e.description || "—"} · {e.amount} {detail.currency}</span><span className="text-[#64748B]">{e.recorded_at.slice(0,10)}</span></div>)}
                      </div>
                    )}
                  </section>
                ): (
                  <div className="rounded-xl border border-[#DCE3EC] bg-white p-4 text-xs text-[#64748B]">Expense logging is recipient-only (solo budgets allow owner). As sender you see only aggregated totals when consent is ACTIVE to prevent surveillance.</div>
                )}
                <section className="xpay-card p-6">
                  <h3 className="text-sm font-bold text-[#0C2340] flex items-center gap-2"><Bell size={14}/> {t.notifications} {notifs.filter((n:any)=>!n.is_read).length>0 && <span className="rounded-full bg-[#B42318] text-white px-1.5 py-0.5 text-xs">{notifs.filter((n:any)=>!n.is_read).length}</span>}</h3>
                  <div className="mt-3 space-y-2">
                    {notifs.length===0? <p className="text-xs text-[#64748B]">No alerts — budget is on track.</p> : notifs.map((n:any)=>(
                      <div key={n.notification_id} className={`rounded-lg border px-3 py-2 text-xs flex justify-between ${n.type==="LOW_BALANCE"?"border-[#B45309]/20 bg-[#FDF1E3] text-[#B45309]":"border-[var(--xpay-primary)]/20 bg-blue-50 text-[#0C2340]"}`}>
                        <span>{n.message}</span><span className="text-[10px] opacity-60">{n.created_at.slice(0,16).replace("T"," ")}</span>
                      </div>
                    ))}
                  </div>
                </section>
                {report && (
                  <section className="grid gap-6 lg:grid-cols-2">
                    <div className="xpay-card p-6">
                      <h3 className="text-sm font-bold text-[#0C2340]">{t.report}</h3>
                      <p className="text-xs text-[#64748B] mt-1">{report.summary_en}</p>
                      <p className="text-xs text-[#64748B] mt-1" lang="bn">{report.summary_bn}</p>
                      <div className="mt-4">
                        <InteractiveBarChart data={report.per_category}/>
                      </div>
                      <div className="mt-4 flex justify-between rounded-lg bg-[#F4F7FB] px-3 py-2 text-xs font-semibold"><span>Total {t.spent}: {report.total_spent} {report.currency}</span><span>{t.remaining}: {report.remaining} {report.currency}</span></div>
                    </div>
                    <div className="xpay-card p-6 print:shadow-none">
                      <div className="flex items-center justify-between"><span className="text-xs font-semibold tracking-wide uppercase text-[#64748B]">Monthly Report Card</span><button onClick={()=>window.print()} className="rounded-lg border border-[#DCE3EC] bg-white px-3 py-1 text-xs">Print / Share</button></div>
                      <h4 className="mt-2 text-[18px] font-bold text-[#0C2340]">{report.currency} {report.monthly_expected_amount} household budget</h4>
                      <p className="text-xs text-[#64748B]">Plan {report.plan_id.slice(0,8)} · {report.consent_status} · {new Date(report.generated_at).toLocaleDateString()}</p>
                      <div className="mt-3 flex justify-center">
                        <AllocationDonut categories={report.per_category.map((r:any)=>({name:r.name, allocated_percentage: (r.planned / report.total_planned * 100) || 0, allocated_amount: r.planned}))} currency={report.currency}/>
                      </div>
                      <div className="mt-4 divide-y divide-[#DCE3EC] border-t border-[#DCE3EC]">
                        {report.per_category.map((r:any)=><div key={r.category_id} className="flex justify-between py-2 text-xs"><span className="text-[#64748B]">{r.name}</span><span className="xpay-mono font-medium text-[#0C2340]">{r.spent_exact} / {r.planned_exact} {r.currency} • {r.utilization_pct.toFixed(1)}%</span></div>)}
                      </div>
                      <div className="mt-3 rounded-lg bg-blue-50 p-3 text-xs text-[#0C2340]">{report.summary_en}</div>
                      <p className="text-xs text-[#64748B] mt-1" lang="bn">{report.summary_bn}</p>
                    </div>
                  </section>
                )}
              </>
            )}
          </>
        )}
      </main>
      <footer className="border-t border-[#DCE3EC] bg-white"><div className="xpay-container py-4 text-center text-xs text-[#64748B]">© 2026 xPay · Simulated demo · Family planning consent-driven — sender sees aggregates only when ACTIVE</div></footer>
    </div>
  );
}
