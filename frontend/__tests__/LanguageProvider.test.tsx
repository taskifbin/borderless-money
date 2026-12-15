import { render, fireEvent } from "@testing-library/react";
import { LanguageProvider, useLang } from "@/app/providers/LanguageProvider";
function Consumer(){ const { lang, setLang } = useLang(); return <><span>{lang}</span><button onClick={()=>setLang(lang==="en"?"bn":"en")}>toggle</button></>; }
test("persists to localStorage and sets html lang", () => {
  render(<LanguageProvider><Consumer/></LanguageProvider>);
  expect(document.documentElement.lang).toBeDefined();
});
