import type { Metadata, Viewport } from "next";
import { Geist, Geist_Mono, Instrument_Serif } from "next/font/google";
import "./globals.css";
import { TenantProvider } from "@/components/TenantProvider";
import { ConsoleShell } from "@/components/ConsoleShell";

const geist = Geist({
  subsets: ["latin"],
  variable: "--font-ui",
  display: "swap",
});

const geistMono = Geist_Mono({
  subsets: ["latin"],
  variable: "--font-code",
  display: "swap",
});

const instrumentSerif = Instrument_Serif({
  subsets: ["latin"],
  weight: "400",
  variable: "--font-display",
  display: "swap",
});

export const metadata: Metadata = {
  title: "PayBoundary — Payroll Exceptions",
  description:
    "Governed payroll exception handling for South African employers: SARS 2026/27 PAYE & UIF, BCEA s6(3), s10, s16 and s18.",
};

export const viewport: Viewport = {
  themeColor: "#f6f5f1",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html
      lang="en-ZA"
      className={`${geist.variable} ${geistMono.variable} ${instrumentSerif.variable}`}
    >
      <body>
        <TenantProvider>
          <ConsoleShell>{children}</ConsoleShell>
        </TenantProvider>
      </body>
    </html>
  );
}
