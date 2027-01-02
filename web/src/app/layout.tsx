import type { Metadata, Viewport } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";
import { TenantProvider } from "@/components/TenantProvider";
import { ConsoleShell } from "@/components/ConsoleShell";

const geist = Geist({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-ui",
  display: "swap",
});

const geistMono = Geist_Mono({
  subsets: ["latin"],
  weight: ["400", "500", "600"],
  variable: "--font-code",
  display: "swap",
});

export const metadata: Metadata = {
  title: "PayBoundary — Payroll Governance Workbench",
  description:
    "Governed payroll exception handling for South African employers: SARS 2026/27 PAYE & UIF, BCEA s6(3), s10, s16 and s18.",
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#f4f5f7" },
    { media: "(prefers-color-scheme: dark)", color: "#090908" },
  ],
};

const FOUC_SCRIPT =
  'try{var s=localStorage.getItem("color-scheme");var m=document.querySelector(\'meta[name="color-scheme"]\');if(m){if(s==="light")m.content="light";else if(s==="system")m.content="light dark";else m.content="dark";}}catch(e){}';

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en-ZA" className={`${geist.variable} ${geistMono.variable}`} suppressHydrationWarning>
      <head>
        <meta name="color-scheme" content="dark" />
        <script dangerouslySetInnerHTML={{ __html: FOUC_SCRIPT }} />
      </head>
      <body>
        <TenantProvider>
          <ConsoleShell>{children}</ConsoleShell>
        </TenantProvider>
      </body>
    </html>
  );
}
