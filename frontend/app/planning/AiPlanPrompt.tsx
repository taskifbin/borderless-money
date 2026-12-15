"use client";
import { useState } from "react";
import { Mic, MicOff } from "lucide-react";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL || process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8000";
function authHeaders(): Record<string,string>{
  if(typeof window==="undefined") return {};
  const t=localStorage.getItem("xpay_token");
  return t?{Authorization:`Bearer ${t}`}:{};
}
export type PlanDraft = {
  monthly_amount: string;
  currency: string;
  categories: { name_en: string; name_bn: string; percentage: number; rationale_en: string; rationale_bn: string }[];
  amounts: string[];
  assumptions_en: string[];
  assumptions_bn: string[];
  warnings_en: string[];
  warnings_bn: string[];
};

export function AiPlanPrompt({ onDraft }: { onDraft: (d: PlanDraft | null) => void }) {
  const [prompt, setPrompt] = useState("");
  const [loading, setLoading] = useState(false);
  const [questions, setQuestions] = useState<any[]|null>(null);
  const [rejected, setRejected] = useState<string|null>(null);
  const [error, setError] = useState<string|null>(null);
  const [infeasible, setInfeasible] = useState<any|null>(null);
  const [listening, setListening] = useState(false);
  const isBn = typeof document !== "undefined" && document.documentElement.lang === "bn";

  function startVoice(){
    const SR: any = (window as any).webkitSpeechRecognition || (window as any).SpeechRecognition;
    if(!SR){ setError("Voice not supported in this browser"); return; }
    const rec = new SR();
    rec.lang = isBn ? "bn-BD" : "en-US";
    rec.interimResults = false;
    rec.maxAlternatives = 1;
    rec.onstart = () => setListening(true);
    rec.onend = () => setListening(false);
    rec.onerror = () => setListening(false);
    rec.onresult = (e:any)=>{ const t=e.results[0][0].transcript; setPrompt(p=> (p? p+" " : "")+t); };
    try{ rec.start(); }catch(e:any){ setError(String(e)); }
  }

  async function submit(text: string) {
    if (!text.trim()) return;
    setLoading(true);
    setError(null);
    setQuestions(null);
    setRejected(null);
    setInfeasible(null);
    try {
      const res = await fetch(`${API_BASE}/api/planning/plans/draft`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...authHeaders() },
        body: JSON.stringify({ prompt: text, locale: isBn ? "bn" : "en" }),
      });
      if (!res.ok) {
        const errBody = await res.json().catch(()=>({ detail: res.statusText }));
        const detail = errBody.detail ?? errBody.msg ?? JSON.stringify(errBody);
        const msg = Array.isArray(detail) ? detail.map((d:any)=> d.msg || d.detail || JSON.stringify(d)).join(", ") : String(detail);
        throw new Error(msg);
      }
      const data = await res.json();
      if (data.status === "needs_clarification") { setQuestions(data.questions); return; }
      if (data.status === "rejected") { setRejected(isBn ? (data.reason_bn ?? data.reason_en) : (data.reason_en ?? data.reason_bn)); return; }
      if (data.status === "infeasible" && data.infeasible) { setInfeasible(data.infeasible); return; }
      if (data.status === "draft_ready" && data.draft) { onDraft(data.draft); return; }
      if (data.draft) { onDraft(data.draft); return; }
      setError("The planner returned an unexpected response. Please try again.");
    } catch (e: any) {
      const msg = e?.message ?? "Network error";
      setError(`Could not create a plan: ${msg}. Please try again or fill it in manually.`);
      console.error("[planner] draft failed", e);
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="rounded-xl border border-[#DCE3EC] bg-white p-5">
      <h2 className="text-[16px] font-bold text-[#0C2340]">Tell us about your household</h2>
      <p className="mt-1 text-sm text-[#64748B]">
        Describe your monthly amount and priorities — in English or বাংলা. Our AI will draft the allocations, you confirm.
      </p>
      <div className="relative mt-3">
        <textarea
          className="w-full rounded-lg border border-[#DCE3EC] p-3 pr-12 text-sm focus:border-[var(--xpay-primary)] focus:ring-2 focus:ring-[var(--xpay-primary)]/20 outline-none"
          rows={4}
          placeholder={'Example: "I send 50,000 taka. My son is in class 8, my mother has diabetes." / "আমি ৫০,০০০ টাকা পাঠাই, ছেলে অষ্টম শ্রেণিতে, মায়ের ডায়াবেটিস"'}
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
        />
        <button type="button" onClick={startVoice} title={listening?"Listening…":"Voice input"} className={`absolute right-2 top-2 h-8 w-8 rounded-full border flex items-center justify-center ${listening?"bg-[#B42318] text-white border-[#B42318] animate-pulse":"bg-white border-[#DCE3EC] text-[#64748B] hover:text-[#0C2340]"}`}>
          {listening? <MicOff size={14}/>: <Mic size={14}/>}
        </button>
      </div>
      <p className="mt-1 text-xs text-[#94A3B8]">Voice-friendly: {isBn?"বাংলা বা ইংরেজিতে বলুন":"say amounts in English or বাংলা"} — tap mic</p>
      <div className="mt-3 flex items-center gap-2">
        <button
          onClick={() => submit(prompt)}
          disabled={!prompt.trim() || loading}
          className="rounded-lg bg-[var(--xpay-primary)] px-4 py-2 text-sm font-semibold text-white disabled:opacity-50 hover:bg-[var(--xpay-primary-hover)] flex items-center gap-2"
        >
          {loading && <span className="h-3 w-3 rounded-full border-2 border-white border-t-transparent animate-spin" />}
          {loading ? "Planning…" : "Create a draft plan"}
        </button>
        <button
          onClick={() => onDraft(null)}
          className="text-sm text-[#64748B] hover:text-[#0C2340] px-3 py-2"
        >
          Or fill it manually
        </button>
      </div>
      {error && <div role="alert" className="mt-3 rounded-lg bg-amber-50 border border-amber-200 px-3 py-2 text-sm text-amber-800 flex justify-between gap-2"><span>{error}</span><button onClick={() => setError(null)} className="ml-2 underline shrink-0">dismiss</button></div>}
      {questions?.length ? (
        <ul className="mt-4 space-y-2 text-sm text-[#0C2340] rounded-lg bg-[#FDF1E3] border border-[#B45309]/20 p-3">
          {questions.map((q:any) => (
            <li key={q.id} className="flex flex-wrap items-center gap-2">
              <span>{isBn ? q.text_bn : q.text_en}</span>
              <button
                onClick={() => submit(`${prompt}\n${q.id}: ${q.default_hint_en}`)}
                className="text-xs text-[var(--xpay-primary)] underline"
              >
                {isBn ? q.default_hint_bn : q.default_hint_en}
              </button>
            </li>
          ))}
        </ul>
      ) : null}
      {rejected && <div className="mt-3 rounded-lg bg-[#FDECEA] border border-[#B42318]/20 p-3 text-sm text-[#B42318]">{rejected}</div>}
      {infeasible && (
        <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-4">
          <h3 className="text-sm font-bold text-amber-900">{isBn ? infeasible.reason_bn : infeasible.reason_en}</h3>
          <ul className="mt-3 space-y-2">
            {(infeasible.tradeoffs ? infeasible.tradeoffs.map((t:any)=> isBn ? t.title_bn : t.title_en) : (isBn ? infeasible.tradeoffs_bn : infeasible.tradeoffs_en))?.map((t:string,i:number)=>(
              <li key={i}>
                <button
                  onClick={()=>{
                    const draft = infeasible.tradeoffs ? infeasible.tradeoffs[i].tradeoff_draft : infeasible.editable_draft;
                    if(draft) onDraft(draft);
                    else setError(isBn ? "No editable draft" : "No editable draft");
                  }}
                  className="w-full text-left rounded-lg border border-amber-200 bg-white px-3 py-2 text-sm hover:bg-amber-100 text-[#0C2340]"
                >
                  {t}
                </button>
              </li>
            ))}
          </ul>
          {infeasible.editable_draft && <p className="mt-2 text-xs text-amber-800">Click an option to pre-fill the draft with that tradeoff and jump to review.</p>}
        </div>
      )}
    </section>
  );
}
