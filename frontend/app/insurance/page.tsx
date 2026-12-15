"use client";
import TopNav from "@/components/TopNav";
import { Card } from "@/components/ui/Card";
import { useLang } from "@/app/providers/LanguageProvider";
import Link from "next/link";
export default function InsurancePage() {
  const { lang } = useLang();
  const isBn = lang==="bn";
  return (
    <div className="min-h-screen bg-[var(--xpay-bg-subtle)]">
      <TopNav />
      <main className="mx-auto max-w-[1400px] px-6 sm:px-8 lg:px-12 py-8">
        <h1 className="text-2xl font-bold text-[var(--xpay-ink)]">{isBn ? "বীমা — লাইসেন্সপ্রাপ্ত পার্টনার" : "Insurance — Licensed Partners"}</h1>
        <p className="mt-2 text-sm text-[var(--xpay-text-muted)]">{isBn ? "শুধু লাইসেন্সপ্রাপ্ত পার্টনার।" : "Licensed partners only. Full terms governed solely by insurer."}</p>
        <Card className="mt-6 p-6">
          <p className="text-sm text-[var(--xpay-ink)]">Product catalog — see API /api/insurance/*</p>
          <Link href="/dashboard" className="mt-4 inline-flex rounded-full bg-[var(--xpay-primary)] px-5 py-2.5 text-sm font-semibold text-white hover:bg-[var(--xpay-primary-hover)]">View products</Link>
        </Card>
      </main>
    </div>
  );
}
