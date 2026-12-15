"use client";
import { createContext, useContext, useEffect, useState } from "react";
type Lang = "en" | "bn";
const Ctx = createContext<{ lang: Lang; setLang: (l: Lang) => void }>({ lang: "en", setLang: () => {} });
export function LanguageProvider({ children }: { children: React.ReactNode }) {
  const [lang, setLangState] = useState<Lang>("en");
  useEffect(() => {
    const stored = (localStorage.getItem("xpay.lang") as Lang | null) ?? "en";
    setLangState(stored);
    document.documentElement.lang = stored;
  }, []);
  const setLang = (l: Lang) => {
    setLangState(l);
    localStorage.setItem("xpay.lang", l);
    document.documentElement.lang = l;
  };
  return <Ctx.Provider value={{ lang, setLang }}>{children}</Ctx.Provider>;
}
export const useLang = () => useContext(Ctx);
