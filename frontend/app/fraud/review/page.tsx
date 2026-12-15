"use client";
import TopNav from "@/components/TopNav";
import { Card } from "@/components/ui/Card";
import { useLang } from "@/app/providers/LanguageProvider";
export default function FraudReviewPage() {
  const { lang } = useLang();
  const isBn = lang==="bn";
  return (
    <div className="min-h-screen bg-[var(--xpay-bg-subtle)]">
      <TopNav />
      <main className="mx-auto max-w-[1400px] px-6 sm:px-8 lg:px-12 py-8">
        <h1 className="text-2xl font-bold text-[var(--xpay-ink)]">{isBn ? "প্রতারণা পর্যালোচনা" : "Fraud Review Queue"}</h1>
        <p className="mt-2 text-sm text-[var(--xpay-text-muted)]">{isBn ? "প্রতিটি ফ্ল্যাগে rule_id এবং ২০+ অক্ষরের ব্যাখ্যা।" : "Every flag has rule_id, rationale ≥20 chars, human reviewer. REPORT needs 2 reviewers."}</p>
        <Card className="mt-6 p-6 text-sm text-[var(--xpay-text-muted)]">No flags — queue empty (demo). Use API /api/fraud/flags</Card>
      </main>
    </div>
  );
}
