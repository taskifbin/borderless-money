"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useAuth } from "@/context/AuthContext";
import { useLang } from "@/app/providers/LanguageProvider";
import TopNav from "@/components/TopNav";
import { Card } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { Shield, Wallet, HeartPulse, PiggyBank, AlertTriangle } from "lucide-react";

export default function DashboardPage() {
  const { isAuthenticated, email, loading } = useAuth();
  const { lang } = useLang();
  const router = useRouter();
  const isBn = lang==="bn";
  const [stats, setStats] = useState({ sent: "--", plans: 0, flags: 0 });
  const [transfers, setTransfers] = useState<any[]>([]);
  const [protection, setProtection] = useState<any>(null);

  useEffect(()=>{
    if (!loading && !isAuthenticated) router.push("/auth/signin?next=/dashboard");
  },[loading,isAuthenticated,router]);

  useEffect(()=>{
    const base = process.env.NEXT_PUBLIC_API_BASE_URL || process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8000";
    const token = typeof window!=="undefined" ? localStorage.getItem("xpay_token") : null;
    const headers: any = token ? { Authorization:`Bearer ${token}` } : {};
    fetch(`${base}/api/planning/plans`, { headers }).then(r=>r.ok?r.json():[]).then(d=> setStats(s=>({...s, plans: Array.isArray(d)?d.length:0}))).catch(()=>{});
    fetch(`${base}/api/transfers`, { headers }).then(r=> r.ok ? r.json() : []).then(d=> { if(Array.isArray(d)) setTransfers(d.slice(0,5)); }).catch(()=>{});
    fetch(`${base}/api/protection/status`, { headers }).then(r=> r.ok? r.json(): null).then(d=> setProtection(d)).catch(()=>{});
  },[]);

  if (loading) return <div className="min-h-screen flex items-center justify-center">Loading...</div>;
  if (!isAuthenticated) return null;

  const greeting = isBn ? `স্বাগতম, ${email}` : `Welcome back, ${email}`;
  return (
    <div className="min-h-screen bg-[var(--xpay-bg-subtle)]">
      <TopNav />
      <main className="mx-auto max-w-[1400px] px-6 sm:px-8 lg:px-12 py-8">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-[var(--xpay-ink)]">{greeting}</h1>
            <p className="text-sm text-[var(--xpay-text-muted)]">{isBn ? "আপনার ড্যাশবোর্ড" : "Your dashboard"}</p>
          </div>
          <div className="flex gap-3">
            <Link href="/#calculator" className="rounded-full bg-[var(--xpay-primary)] px-6 py-2.5 text-sm font-semibold text-white hover:bg-[var(--xpay-primary-hover)]">Send money</Link>
            <Link href="/planning" className="rounded-full border border-[var(--xpay-border)] bg-white px-6 py-2.5 text-sm font-semibold text-[var(--xpay-ink)] hover:bg-[var(--xpay-bg-subtle)]">New plan</Link>
          </div>
        </div>

        <div className="mt-8 grid gap-6 sm:grid-cols-3">
          <Card className="p-6"><p className="text-xs font-semibold text-[var(--xpay-text-muted)]">{isBn ? "এই মাসে পাঠানো" : "Total sent this month"}</p><p className="mt-2 text-2xl font-bold text-[var(--xpay-ink)]">{stats.sent}</p></Card>
          <Card className="p-6"><p className="text-xs font-semibold text-[var(--xpay-text-muted)]">{isBn ? "সক্রিয় প্ল্যান" : "Active plans"}</p><p className="mt-2 text-2xl font-bold text-[var(--xpay-ink)]">{stats.plans}</p></Card>
          <Card className="p-6"><p className="text-xs font-semibold text-[var(--xpay-text-muted)]">{isBn ? "পর্যালোচনাধীন" : "Pending review"}</p><p className="mt-2 text-2xl font-bold text-[var(--xpay-ink)]">{stats.flags}</p></Card>
        </div>
        {protection && (
          <Card className="mt-6 p-6">
            <div className="flex justify-between items-center">
              <div>
                <p className="text-sm font-semibold text-[var(--xpay-ink)]">xPay Protection: {protection.lifetime_points} pts · {protection.current_tier || "none"} {protection.current_tier ? <span className="ml-2 rounded-full bg-[var(--xpay-accent)]/10 px-2 py-0.5 text-xs font-medium text-[var(--xpay-accent)]">{protection.current_tier}</span> : null}</p>
                <p className="text-xs text-[var(--xpay-text-muted)] mt-1">{protection.next_tier ? `${protection.points_to_next} pts to ${protection.next_tier}` : "Top tier reached"}</p>
              </div>
              <Link href="/insurance#my-benefits" className="rounded-full bg-[var(--xpay-primary)] px-4 py-2 text-xs font-semibold text-white hover:bg-[var(--xpay-primary-hover)]">View benefits</Link>
            </div>
            <div className="mt-3 h-2 rounded-full bg-slate-100">
              <div className="h-2 rounded-full bg-[var(--xpay-primary)]" style={{width: `${Math.min(100, (protection.lifetime_points / (protection.next_tier ? 300 : 300))*100)}%`}} />
            </div>
          </Card>
        )}

        <div className="mt-8">
          <h2 className="font-semibold text-[var(--xpay-ink)]">{isBn ? "সাম্প্রতিক কার্যকলাপ" : "Recent activity"}</h2>
          {transfers.length===0 ? (
            <Card className="mt-3 p-6 text-center text-sm text-[var(--xpay-text-muted)]">
              No transfers yet — <Link href="/#calculator" className="text-[var(--xpay-primary)] font-semibold hover:underline">send your first one →</Link>
            </Card>
          ) : (
            <Card className="mt-3 p-4">
              <div className="space-y-2">
                {transfers.map((t:any)=>(
                  <Link key={t.transfer_id} href={`/receipt/${t.transfer_id}`} className="flex justify-between items-center rounded-lg border border-[var(--xpay-border)] px-3 py-2 hover:bg-[var(--xpay-bg-subtle)]">
                    <span className="text-sm font-medium text-[var(--xpay-ink)] flex items-center gap-2">{t.reference_number} {t.is_xpay_pathway && <span className="rounded-full bg-[var(--xpay-primary)]/10 border border-[var(--xpay-primary)]/20 px-2 py-0.5 text-xs font-medium text-[var(--xpay-primary)]">xPay Pathway</span>} · {t.amount_sent} {t.currency_sent} → {t.amount_received} {t.currency_received}</span>
                    <span className="text-xs text-[var(--xpay-text-muted)]">{new Date(t.created_at).toLocaleDateString()}</span>
                  </Link>
                ))}
              </div>
            </Card>
          )}
        </div>

        <div className="mt-8 grid gap-6 sm:grid-cols-2 lg:grid-cols-5">
          <Link href="/planning" className="rounded-2xl border border-[var(--xpay-border)] bg-white p-6 hover:shadow-md transition"><Wallet className="text-[var(--xpay-primary)]" size={20}/><p className="mt-3 font-semibold text-[var(--xpay-ink)]">{isBn ? "প্ল্যানিং" : "Planning"}</p></Link>
          <Link href="/healthcare" className="rounded-2xl border border-[var(--xpay-border)] bg-white p-6 hover:shadow-md transition"><HeartPulse className="text-[var(--xpay-primary)]" size={20}/><p className="mt-3 font-semibold text-[var(--xpay-ink)]">{isBn ? "স্বাস্থ্যসেবা" : "Healthcare"}</p></Link>
          <Link href="/insurance" className="rounded-2xl border border-[var(--xpay-border)] bg-white p-6 hover:shadow-md transition"><Shield className="text-[var(--xpay-primary)]" size={20}/><p className="mt-3 font-semibold text-[var(--xpay-ink)]">{isBn ? "বীমা" : "Insurance"}</p></Link>
          <Link href="/savings" className="rounded-2xl border border-[var(--xpay-border)] bg-white p-6 hover:shadow-md transition"><PiggyBank className="text-[var(--xpay-primary)]" size={20}/><p className="mt-3 font-semibold text-[var(--xpay-ink)]">{isBn ? "ডিপিএস ও সঞ্চয়" : "DPS & Savings"}</p><p className="text-xs text-[var(--xpay-text-muted)] mt-1">{isBn ? "গ্রোথ ডিপিএস" : "Growth DPS"}</p></Link>
          <Link href="/fraud/review" className="rounded-2xl border border-[var(--xpay-border)] bg-white p-6 hover:shadow-md transition"><AlertTriangle className="text-[var(--xpay-primary)]" size={20}/><p className="mt-3 font-semibold text-[var(--xpay-ink)]">{isBn ? "প্রতারণা" : "Fraud review"}</p></Link>
        </div>
      </main>
    </div>
  );
}
