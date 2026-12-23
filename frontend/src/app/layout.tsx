import type { Metadata } from "next";
import { Inter, Fraunces } from "next/font/google";
import Nav from "@/components/ui/Nav";
import "./globals.css";

// Body / UI — clean, neutral sans.
const inter = Inter({
  subsets: ["latin"],
  variable: "--font-sans",
  display: "swap",
});

// Headings / display — characterful scholarly serif.
const fraunces = Fraunces({
  subsets: ["latin"],
  variable: "--font-serif",
  display: "swap",
  axes: ["opsz"],
});

export const metadata: Metadata = {
  description: "Your AI-powered study companion",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className={`${inter.variable} ${fraunces.variable}`}>
      <body className="flex h-dvh flex-col overflow-clip md:flex-row bg-surface font-sans text-ink-soft antialiased">
        <a
          href="#main"
          className="sr-only focus:not-sr-only focus:absolute focus:left-3 focus:top-3 focus:z-50 focus:rounded-lg focus:bg-surface-card focus:px-4 focus:py-2 focus:shadow-lift"
        >
          Skip to content
        </a>
        <Nav />
        <main id="main" tabIndex={-1} className="relative min-h-0 min-w-0 flex-1 overflow-auto focus:outline-none">{children}</main>
      </body>
    </html>
  );
}
