"use client";
import { Suspense, useState, useEffect } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useAuth } from "@/context/AuthContext";
import { Card } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { useLang } from "@/app/providers/LanguageProvider";

function SignInContent() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const { login, isAuthenticated, loading: authLoading } = useAuth() as any;
  const router = useRouter();
  const params = useSearchParams();
  const next = params.get("next") || "/dashboard";
  const { lang } = useLang();
  const isBn = lang==="bn";
  const t = {
    title: isBn ? "সাইন ইন" : "Sign In",
    subtitle: isBn ? "আপনার অ্যাকাউন্টে প্রবেশ করুন" : "Sign in to your account",
    email: "Email",
    password: "Password",
    submit: isBn ? "প্রবেশ" : "Sign In",
    noAccount: isBn ? "অ্যাকাউন্ট নেই?" : "Don't have an account?",
    signup: isBn ? "সাইন আপ" : "Sign up",
  };
  // Redirect if already signed in — ONLY to next or /dashboard
  useEffect(() => {
    if (!authLoading && isAuthenticated) {
      const target = next && next.startsWith("/") ? next : "/dashboard";
      router.replace(target);
    }
  }, [isAuthenticated, authLoading, next, router]);

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault(); setError(null); setLoading(true);
    try { await login(email, password); }
    catch (err: any) { setError(err.message || "Login failed"); }
    finally { setLoading(false); }
  };
  return (
    <main className="min-h-screen bg-[var(--xpay-bg-subtle)] flex items-center justify-center px-6 py-12">
      <Card className="w-full max-w-md p-8">
        <h1 className="text-2xl font-bold text-[var(--xpay-ink)]">{t.title}</h1>
        <p className="mt-2 text-sm text-[var(--xpay-text-muted)]">{t.subtitle}</p>
        <form onSubmit={onSubmit} className="mt-6 space-y-4">
          <div><label className="text-sm font-medium text-[var(--xpay-ink)]">{t.email}</label><input type="email" required value={email} onChange={e=>setEmail(e.target.value)} className="mt-1 w-full rounded-xl border border-[var(--xpay-border)] px-3 py-2.5 text-sm outline-none focus:border-[var(--xpay-primary)] focus:ring-2 focus:ring-[var(--xpay-primary)]/20" /></div>
          <div><label className="text-sm font-medium text-[var(--xpay-ink)]">{t.password}</label><input name="password" type="password" required value={password} onChange={e=>setPassword(e.target.value)} className="mt-1 w-full rounded-xl border border-[var(--xpay-border)] px-3 py-2.5 text-sm outline-none focus:border-[var(--xpay-primary)] focus:ring-2 focus:ring-[var(--xpay-primary)]/20" /></div>
          {error && <p className="rounded-lg bg-red-50 border border-red-200 px-3 py-2 text-sm text-red-700">{error}</p>}
          <Button type="submit" variant="primary" size="lg" className="w-full bg-[var(--xpay-primary)] hover:bg-[var(--xpay-primary-hover)]" disabled={loading}>{loading ? "..." : t.submit}</Button>
        </form>
        <p className="mt-6 text-center text-sm text-[var(--xpay-text-muted)]">{t.noAccount} <Link href="/auth/signup" className="font-semibold text-[var(--xpay-primary)] hover:underline">{t.signup}</Link></p>
      </Card>
    </main>
  );
}

export default function SignInPage() {
  return (
    <Suspense fallback={<div className="min-h-screen flex items-center justify-center text-sm text-slate-500">Loading...</div>}>
      <SignInContent />
    </Suspense>
  );
}
