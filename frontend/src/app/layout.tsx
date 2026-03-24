import type { Metadata } from "next";
import { Plus_Jakarta_Sans } from "next/font/google";
import "./globals.css";
import { AppShell } from "@/components/layout/AppShell";
import { AuthInitializer } from "@/components/layout/AuthInitializer";
import { Providers } from "./providers";

const plusJakartaSans = Plus_Jakarta_Sans({
  subsets: ["latin"],
  variable: "--font-plus-jakarta-sans",
  weight: ["300", "400", "500", "600", "700"],
  display: "swap",
});

export const metadata: Metadata = {
  title: "Slide Optimizer | AthenaRun",
  description:
    "AI-powered Google Slides pitch deck optimizer. Analyse existing slides and get structured visual layout suggestions.",
  icons: {
    icon: "/branding/favicons/german.svg",
    apple: "/branding/orange_whiteBackground.svg",
  },
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className={plusJakartaSans.variable} suppressHydrationWarning>
      <body>
        <Providers>
          <AuthInitializer>
            <AppShell>{children}</AppShell>
          </AuthInitializer>
        </Providers>
      </body>
    </html>
  );
}
