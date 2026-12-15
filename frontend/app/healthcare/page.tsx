"use client";
import TopNav from "@/components/TopNav";
import { Card } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { useLang } from "@/app/providers/LanguageProvider";
import Link from "next/link";
export default function HealthcarePage() {
  const { lang } = useLang();
  const isBn = lang==="bn";
  return (
    <div className="min-h-screen bg-[var(--xpay-bg-subtle)]">
      <TopNav />
      <main className="mx-auto max-w-[1400px] px-6 sm:px-8 lg:px-12 py-8">
        <h1 className="text-2xl font-bold text-[var(--xpay-ink)]">{isBn ? "স্বাস্থ্যসেবা — যাচাইকৃত প্রদানকারী" : "Healthcare — Verified Providers"}</h1>
        <p className="mt-2 text-sm text-[var(--xpay-text-muted)]">{isBn ? "শুধু VERIFIED প্রদানকারী। PENDING কখনো দেখায় না।" : "Verified providers only (VERIFIED + source_url). Pendings never appear. Default consent RECIPIENT_ONLY."}</p>
        <Card className="mt-6 p-6">
          <p className="text-sm text-[var(--xpay-ink)]">{isBn ? "প্রদানকারী অনুসন্ধান এবং কোট" : "Provider search and quote lifecycle — see API /api/healthcare/*"}</p>
          <Link href="/dashboard" className="mt-4 inline-flex rounded-full bg-[var(--xpay-primary)] px-5 py-2.5 text-sm font-semibold text-white hover:bg-[var(--xpay-primary-hover)]">Browse providers</Link>
        </Card>
      </main>
    </div>
  );
}
