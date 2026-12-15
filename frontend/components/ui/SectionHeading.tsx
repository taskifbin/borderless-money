"use client";
import { useLang } from "@/app/providers/LanguageProvider";
export function SectionHeading({ titleEn, titleBn, subtitleEn, subtitleBn }: { titleEn: string; titleBn: string; subtitleEn: string; subtitleBn: string }) {
  const { lang } = useLang();
  const isBn = lang==="bn";
  return (
    <div className="text-center max-w-2xl mx-auto">
      <h2 className="text-3xl font-bold tracking-tight text-[var(--xpay-ink)]">{isBn ? titleBn : titleEn}</h2>
      <p className="mt-3 text-[var(--xpay-text-muted)]">{isBn ? subtitleBn : subtitleEn}</p>
    </div>
  );
}
export default SectionHeading;
