"use client";
import { useState, useEffect, Suspense } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Card } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { useLang } from "@/app/providers/LanguageProvider";
import { useAuth } from "@/context/AuthContext";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL || process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8000";

function SignUpContent() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const router = useRouter();
  const params = useSearchParams();
  const next = params.get("next") || "/dashboard";
  const { isAuthenticated, loading: authLoading } = useAuth();
  const { lang } = useLang();
  const isBn = lang==="bn";
  const t = {
    title: isBn ? "অ্যাকাউন্ট তৈরি" : "Create Account",
    subtitle: isBn ? "নতুন অ্যাকাউন্ট খুলুন" : "Create your xPay account",
    email: "Email",
    password: isBn ? "পাসওয়ার্ড" : "Password",
    confirm: isBn ? "পাসওয়ার্ড নিশ্চিত করুন" : "Confirm Password",
    submit: isBn ? "তৈরি করুন" : "Create Account",
    hasAccount: isBn ? "অ্যাকাউন্ট আছে?" : "Already have an account?",
    signin: isBn ? "সাইন ইন" : "Sign in",
  };
  useEffect(() => {
    if (!authLoading && isAuthenticated) {
      const target = next && next.startsWith("/") ? next : "/dashboard";
      router.replace(target);
    }
  }, [isAuthenticated, authLoading, next, router]);

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault(); setError(null);
    if (password !== confirm) { setError(isBn ? "পাসওয়ার্ড মিলছে না" : "Passwords do not match"); return; }
    setLoading(true);
    try {
      const res = await fetch(`${API_BASE}/api/auth/register`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email, password }) });
      if (!res.ok) { const j=await res.json().catch(()=>({detail:"Failed"})); throw new Error(j.detail || "Failed"); }
      const data = await res.json();
      localStorage.setItem("xpay_token", data.access_token);
      localStorage.setItem("xpay_role", data.role);
      localStorage.setItem("xpay_email", data.email);
      document.cookie = `xpay_token=${data.access_token}; path=/; max-age=${60*60*24*7}`;
      // useEffect will redirect when isAuthenticated becomes true after reload or via context
      window.location.href = next.startsWith("/") ? next : "/dashboard";
    } catch (err:any) { setError(err.message || "Signup failed"); }
    finally { setLoading(false); }
  };
  return (
    <main className="min-h-screen bg-[var(--xpay-bg-subtle)] flex items-center justify-center px-6 py-12">
      <Card className="w-full max-w-md p-8">
        <h1 className="text-2xl font-bold text-[var(--xpay-ink)]">{t.title}</h1>
        <p className="mt-2 text-sm text-[var(--xpay-text-muted)]">{t.subtitle}</p>
        <form onSubmit={onSubmit} className="mt-6 space-y-4">
          <div><label className="text-sm font-medium text-[var(--xpay-ink)]">{t.email}</label><input type="email" required value={email} onChange={e=>setEmail(e.target.value)} className="mt-1 w-full rounded-xl border border-[var(--xpay-border)] px-3 py-2.5 text-sm outline-none focus:border-[var(--xpay-primary)] focus:ring-2 focus:ring-[var(--xpay-primary)]/20" /></div>
          <div><label className="text-sm font-medium text-[var(--xpay-ink)]">{t.password}</label><input type="password" required value={password} onChange={e=>setPassword(e.target.value)} className="mt-1 w-full rounded-xl border border-[var(--xpay-border)] px-3 py-2.5 text-sm outline-none focus:border-[var(--xpay-primary)] focus:ring-2 focus:ring-[var(--xpay-primary)]/20" /></div>
          <div><label className="text-sm font-medium text-[var(--xpay-ink)]">{t.confirm}</label><input type="password" required value={confirm} onChange={e=>setConfirm(e.target.value)} className="mt-1 w-full rounded-xl border border-[var(--xpay-border)] px-3 py-2.5 text-sm outline-none focus:border-[var(--xpay-primary)] focus:ring-2 focus:ring-[var(--xpay-primary)]/20" /></div>
          {error && <p className="rounded-lg bg-red-50 border border-red-200 px-3 py-2 text-sm text-red-700">{error}</p>}
          <Button type="submit" variant="primary" size="lg" className="w-full bg-[var(--xpay-primary)] hover:bg-[var(--xpay-primary-hover)]" disabled={loading}>{loading ? "..." : t.submit}</Button>
        </form>
        <p className="mt-6 text-center text-sm text-[var(--xpay-text-muted)]">{t.hasAccount} <Link href="/auth/signin" className="font-semibold text-[var(--xpay-primary)] hover:underline">{t.signin}</Link></p>
      </Card>
    </main>
  );
}

export default function SignUpPage() {
  return (
    <Suspense fallback={<div className="min-h-screen flex items-center justify-center text-sm text-slate-500">Loading...</div>}>
      <SignUpContent />
    </Suspense>
  );
}
