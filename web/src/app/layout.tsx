import type { Metadata, Viewport } from "next";
import { Be_Vietnam_Pro, Noto_Sans, Patrick_Hand } from "next/font/google";
import { I18nProvider } from "@/lib/i18n";
import { AuthProvider } from "@/lib/auth";
import { SiteHeader } from "@/components/site-header";
import "./globals.css";

const beVietnam = Be_Vietnam_Pro({
  subsets: ["latin", "latin-ext", "vietnamese"],
  weight: ["400", "500", "600", "800"],
  variable: "--font-be-vietnam",
  display: "swap",
});
const patrick = Patrick_Hand({
  subsets: ["latin", "latin-ext", "vietnamese"],
  weight: "400",
  variable: "--font-patrick",
  display: "swap",
});
const noto = Noto_Sans({
  subsets: ["latin", "latin-ext"],
  weight: ["400", "500"],
  variable: "--font-noto",
  display: "swap",
});

export const metadata: Metadata = {
  title: "ClassAct: rehearse tomorrow's lesson in English, tonight",
  description:
    "EMI rehearsal coach for Vietnamese subject teachers: an English prep pack from your lesson plan, a live voice class of three AI students, and a readiness report.",
};

export const viewport: Viewport = { themeColor: "#1f4d3a" };

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" className={`${beVietnam.variable} ${patrick.variable} ${noto.variable}`}>
      <body className="min-h-dvh">
        <I18nProvider>
          <AuthProvider>
            <a
              href="#main"
              className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:bg-paper focus:px-4 focus:py-2"
            >
              Skip to content
            </a>
            <SiteHeader />
            <main id="main">{children}</main>
          </AuthProvider>
        </I18nProvider>
      </body>
    </html>
  );
}
