"use client";
import { useState } from "react";
export default function HealthcarePage() {
  return (
    <main className="mx-auto max-w-[1400px] px-6 sm:px-8 lg:px-12 py-8">
      <h1 className="text-2xl font-bold text-[#0C2340]">Healthcare — Verified Providers</h1>
      <p className="mt-2 text-sm text-[#64748B]">Verified providers only (VERIFIED + source_url). Pendings never appear. Default consent RECIPIENT_ONLY.</p>
      <div className="mt-6 rounded-xl border border-[#DCE3EC] bg-white p-5">
        <p className="text-sm text-[#0C2340]">Provider search and quote lifecycle — see API /api/healthcare/*</p>
      </div>
    </main>
  );
}
