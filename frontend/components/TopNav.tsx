"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import { Menu, X, User, LogOut } from "lucide-react";
import BrandMark from "@/components/BrandMark";
import { useLang } from "@/app/providers/LanguageProvider";
import { useAuth } from "@/context/AuthContext";

type LinkItem = { href: string; label: { en: string; bn: string }; external?: boolean };

const LINKS: LinkItem[] = [
  { href: "/#how-it-works", label: { en: "How it Works", bn: "কীভাবে কাজ করে" }, external: true },
  { href: "/planning", label: { en: "Plan", bn: "প্ল্যান" } },
  { href: "/savings", label: { en: "Savings", bn: "সঞ্চয়" } },
  { href: "/healthcare", label: { en: "Healthcare", bn: "স্বাস্থ্যসেবা" } },
  { href: "/insurance", label: { en: "Insurance", bn: "বীমা" } },
];

function LangToggleBtn() {
  const { lang, setLang } = useLang();
  return (
    <div role="group" aria-label="Language" className="inline-flex rounded-lg border border-[var(--xpay-border)] bg-white p-0.5">
      <button
        onClick={() => setLang("en")}
        aria-pressed={lang === "en"}
        className={`rounded-md px-3 py-1.5 text-sm font-medium transition ${lang === "en" ? "bg-[var(--xpay-primary)] text-white" : "text-[var(--xpay-text-muted)] hover:text-[var(--xpay-ink)]"}`}
      >
        EN
      </button>
      <button
        onClick={() => setLang("bn")}
        aria-pressed={lang === "bn"}
        className={`rounded-md px-3 py-1.5 text-sm font-medium transition ${lang === "bn" ? "bg-[var(--xpay-primary)] text-white" : "text-[var(--xpay-text-muted)] hover:text-[var(--xpay-ink)]"}`}
      >
        বাংলা
      </button>
    </div>
  );
}

export default function TopNav() {
  const pathname = usePathname();
  const { lang } = useLang();
  const { isAuthenticated, email, role, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const isHome = pathname === "/";

  const renderLink = (l: LinkItem) => {
    const label = lang === "bn" ? l.label.bn : l.label.en;
    const isActive = !l.external && pathname === l.href;
    const cls = `text-sm font-medium transition ${isActive ? "text-[var(--xpay-primary)] font-semibold" : "text-[var(--xpay-text-muted)] hover:text-[var(--xpay-ink)]"}`;
    if (l.external) {
      // hard nav if not on home, because anchor doesn't work across routes
      if (!isHome) return <a key={l.href} href={l.href} className={cls}>{label}</a>;
      return <a key={l.href} href={l.href} className={cls}>{label}</a>;
    }
    return <Link key={l.href} href={l.href} className={cls}>{label}</Link>;
  };

  return (
    <header className="sticky top-0 z-50 bg-white/80 backdrop-blur-md border-b border-[var(--xpay-border)]">
      <div className="mx-auto max-w-[1400px] px-6 sm:px-8 lg:px-12 h-[64px] flex items-center justify-between gap-4">
        <Link href="/" className="flex items-center"><BrandMark /></Link>
        <nav className="hidden lg:flex items-center gap-8">
          {LINKS.map(renderLink)}
        </nav>
        <div className="hidden lg:flex items-center gap-3">
          <LangToggleBtn />
          {isAuthenticated ? (
            <div className="flex items-center gap-2">
              <span className="inline-flex items-center gap-1.5 rounded-full border border-[var(--xpay-border)] bg-[var(--xpay-bg-subtle)] px-3 py-1.5 text-xs font-medium text-[var(--xpay-ink)]">
                <User size={12} /> {email} <span className="text-[var(--xpay-text-muted)]">· {role}</span>
              </span>
              <button onClick={logout} className="inline-flex items-center gap-1.5 rounded-full border border-[var(--xpay-border)] bg-white px-3 py-1.5 text-xs font-semibold hover:bg-[var(--xpay-bg-subtle)]"><LogOut size={14}/> Sign out</button>
            </div>
          ) : (
            <>
              <Link href="/auth/signin" className="text-sm font-medium text-[var(--xpay-text-muted)] hover:text-[var(--xpay-ink)]">Sign In</Link>
              <Link href="/auth/signup" className="inline-flex items-center rounded-full bg-[var(--xpay-primary)] px-5 py-2.5 text-sm font-semibold text-white hover:bg-[var(--xpay-primary-hover)] shadow-sm">Get Started</Link>
            </>
          )}
        </div>
        <button type="button" className="lg:hidden flex h-9 w-9 items-center justify-center rounded-xl border border-[var(--xpay-border)]" onClick={()=>setOpen(!open)} aria-label="Menu">{open ? <X size={18}/> : <Menu size={18}/>}</button>
      </div>
      {open && (
        <div className="lg:hidden border-t border-[var(--xpay-border)] bg-white px-6 py-4 space-y-3">
          <nav className="flex flex-col gap-3">{LINKS.map(renderLink)}</nav>
          <div className="flex items-center gap-3 pt-3 border-t border-[var(--xpay-border)]">
            <LangToggleBtn />
            {isAuthenticated ? (
              <button onClick={logout} className="ml-auto text-sm font-medium text-[#B42318]">Sign out ({email})</button>
            ) : (
              <>
                <Link href="/auth/signin" className="text-sm font-medium">Sign In</Link>
                <Link href="/auth/signup" className="ml-auto rounded-full bg-[var(--xpay-primary)] px-4 py-2 text-sm font-semibold text-white">Get Started</Link>
              </>
            )}
          </div>
        </div>
      )}
    </header>
  );
}
