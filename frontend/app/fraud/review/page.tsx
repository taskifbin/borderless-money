"use client";
export default function FraudReviewPage() {
  return (
    <main className="mx-auto max-w-[1400px] px-6 sm:px-8 lg:px-12 py-8">
      <h1 className="text-2xl font-bold text-[#0C2340]">Fraud Review Queue</h1>
      <p className="mt-2 text-sm text-[#64748B]">Every flag has rule_id, rationale ≥20 chars, human reviewer. REPORT needs 2 reviewers.</p>
    </main>
  );
}
