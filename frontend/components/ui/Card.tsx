import * as React from "react";
export function Card({ className="", ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={`rounded-2xl border border-[var(--xpay-border)] bg-[var(--xpay-bg)] shadow-[0_2px_8px_rgba(15,23,42,.06)] hover:shadow-[0_8px_24px_rgba(15,23,42,.08)] hover:-translate-y-0.5 transition ${className}`} {...props} />;
}
export default Card;
