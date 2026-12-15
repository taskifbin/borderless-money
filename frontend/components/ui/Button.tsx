"use client";
import * as React from "react";

type Variant = "primary" | "secondary" | "ghost" | "danger";
type Size = "sm" | "md" | "lg";

const base = "inline-flex items-center justify-center rounded-xl font-semibold transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:opacity-40 disabled:pointer-events-none";
const variants: Record<Variant, string> = {
  primary: "bg-[var(--xpay-primary)] text-white hover:bg-[var(--xpay-primary-hover)] shadow-sm hover:shadow-md hover:-translate-y-px",
  secondary: "bg-white border border-[var(--xpay-border)] text-[var(--xpay-ink)] hover:bg-[var(--xpay-bg-subtle)]",
  ghost: "text-[var(--xpay-text-muted)] hover:text-[var(--xpay-ink)]",
  danger: "bg-[#B42318] text-white hover:bg-[#8A1A12]",
};
const sizes: Record<Size, string> = {
  sm: "px-3 py-1.5 text-xs",
  md: "px-5 py-2.5 text-sm",
  lg: "px-7 py-3.5 text-sm",
};

export function Button({ variant="primary", size="md", className="", ...props }: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; size?: Size }) {
  return <button className={`${base} ${variants[variant]} ${sizes[size]} ${className}`} {...props} />;
}
export default Button;
