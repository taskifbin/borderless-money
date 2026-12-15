"use client";
import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/context/AuthContext";
import TopNav from "@/components/TopNav";
export default function ProtectedLayout({ children }: { children: React.ReactNode }) {
  const { isAuthenticated, loading } = useAuth();
  const router = useRouter();
  useEffect(() => {
    if (!loading && !isAuthenticated) {
      const next = typeof window !== "undefined" ? window.location.pathname : "/";
      router.push(`/auth/signin?next=${encodeURIComponent(next)}`);
    }
  }, [loading, isAuthenticated, router]);
  if (loading) return <div className="min-h-screen flex items-center justify-center text-sm text-slate-500">Loading...</div>;
  if (!isAuthenticated) return null;
  return <><TopNav />{children}</>;
}
