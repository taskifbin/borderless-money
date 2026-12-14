"use client";
import { useState } from "react";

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
  const isBn = typeof document !== "undefined" && document.documentElement.lang === "bn";

  async function submit(text: string) {
    setLoading(true); setQuestions(null); setRejected(null);
    try {
      const res = await fetch(`${API_BASE}/api/planning/plans/draft`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...authHeaders() },
        body: JSON.stringify({ prompt: text, locale: isBn ? "bn" : "en" }),
      });
      const data = await res.json();
      if (data.status === "needs_clarification") { setQuestions(data.questions); return; }
      if (data.status === "rejected") { setRejected(isBn ? data.reason_bn : data.reason_en); return; }
      if (data.status === "draft_ready") { onDraft(data.draft); return; }
      // Fallback shape without status wrapper (default_planner)
      if (data.draft) onDraft(data.draft);
    } catch (e:any){
      setRejected(e.message);
    } finally { setLoading(false); }
  }

  return (
    <section className="rounded-xl border border-[#DCE3EC] bg-white p-5">
      <h2 className="text-[16px] font-bold text-[#0C2340]">Tell us about your household</h2>
      <p className="mt-1 text-sm text-[#64748B]">
        Describe your monthly amount and priorities — in English or বাংলা. Our AI will draft the allocations, you confirm.
      </p>
      <textarea
        className="mt-3 w-full rounded-lg border border-[#DCE3EC] p-3 text-sm focus:border-[#0070E0] focus:ring-2 focus:ring-[#0070E0]/20 outline-none"
        rows={4}
        placeholder={'Example: "I send 50,000 taka. My son is in class 8, my mother has diabetes." / "আমি ৫০,০০০ টাকা পাঠাই, ছেলে অষ্টম শ্রেণিতে, মায়ের ডায়াবেটিস"'}
        value={prompt}
        onChange={(e) => setPrompt(e.target.value)}
      />
      <div className="mt-3 flex items-center gap-2">
        <button
          onClick={() => submit(prompt)}
          disabled={!prompt.trim() || loading}
          className="rounded-lg bg-[#0070E0] px-4 py-2 text-sm font-semibold text-white disabled:opacity-50 hover:bg-[#005FC2]"
        >
          {loading ? "Planning…" : "Create a draft plan"}
        </button>
        <button
          onClick={() => onDraft(null)}
          className="text-sm text-[#64748B] hover:text-[#0C2340] px-3 py-2"
        >
          Or fill it manually
        </button>
      </div>
      {questions?.length ? (
        <ul className="mt-4 space-y-2 text-sm text-[#0C2340] rounded-lg bg-[#FDF1E3] border border-[#B45309]/20 p-3">
          {questions.map((q:any) => (
            <li key={q.id} className="flex flex-wrap items-center gap-2">
              <span>{isBn ? q.text_bn : q.text_en}</span>
              <button
                onClick={() => submit(`${prompt}\n${q.id}: ${q.default_hint_en}`)}
                className="text-xs text-[#0070E0] underline"
              >
                {isBn ? q.default_hint_bn : q.default_hint_en}
              </button>
            </li>
          ))}
        </ul>
      ) : null}
      {rejected && <div className="mt-3 rounded-lg bg-[#FDECEA] border border-[#B42318]/20 p-3 text-sm text-[#B42318]">{rejected}</div>}
    </section>
  );
}
