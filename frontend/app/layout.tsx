import type { Metadata } from "next";
import "./globals.css";
import { AuthProvider } from "@/context/AuthContext";
import { LanguageProvider } from "@/app/providers/LanguageProvider";
import { BackendStatus } from "@/app/components/BackendStatus";

export const metadata: Metadata = {
  title: "xPay — Send more home",
  description: "See the exact amount that arrives in Bangladesh before you send.",
  icons: { icon: "/favicon.ico" },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: `try{var l=localStorage.getItem("xpay.lang");if(l)document.documentElement.lang=l}catch(e){}` }} />
      </head>
      <body className="antialiased">
        <BackendStatus />
        <LanguageProvider>
          <AuthProvider>{children}</AuthProvider>
        </LanguageProvider>
      </body>
    </html>
  );
}
