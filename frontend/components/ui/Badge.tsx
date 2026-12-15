import * as React from "react";
export function Badge({ children, variant="default", className="" }: { children: React.ReactNode; variant?: "default"|"live"|"best"; className?: string }) {
  const v = variant==="live" ? "bg-emerald-50 border-emerald-200 text-emerald-700" : variant==="best" ? "bg-white border-emerald-200 text-emerald-700" : "bg-[var(--xpay-bg-subtle)] border-[var(--xpay-border)] text-[var(--xpay-text-muted)]";
  return <span className={`inline-flex items-center rounded-full border px-2.5 py-1 text-xs font-semibold ${v} ${className}`}>{children}</span>;
}
export default Badge;
