import type { Metadata } from "next";
import { JetBrains_Mono, Plus_Jakarta_Sans } from "next/font/google";
import "./globals.css";
import { TenantProvider } from "@/components/TenantProvider";
import { ConsoleShell } from "@/components/ConsoleShell";

const plusJakarta = Plus_Jakarta_Sans({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-sans",
  display: "swap",
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: "PayBoundary — SA Payroll Operations Console",
  description:
    "Eval-gated South African payroll and statutory exception console (SARS 2026/2027 & BCEA s6(3)/s10/s16/s18).",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${plusJakarta.variable} ${jetbrainsMono.variable}`}>
      <body>
        <TenantProvider>
          <ConsoleShell>{children}</ConsoleShell>
        </TenantProvider>
      </body>
    </html>
  );
}
