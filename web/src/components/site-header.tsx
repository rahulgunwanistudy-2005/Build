"use client";

import Link from "next/link";
import { Suspense } from "react";
import { usePathname } from "next/navigation";
import { useI18n } from "@/lib/i18n";
import { useAuth } from "@/lib/auth";

export function Wordmark({ onBoard = false }: { onBoard?: boolean }) {
  return (
    <span
      className={`inline-flex items-baseline gap-1.5 font-extrabold tracking-tight ${onBoard ? "text-chalk" : "text-ink"}`}
    >
      <svg aria-hidden viewBox="0 0 20 20" className="h-4 w-4 translate-y-0.5" fill="none">
        <path
          d="M3 11.5 7.5 16 17 4"
          stroke={onBoard ? "var(--color-sun)" : "var(--color-violet)"}
          strokeWidth="3"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
      <span className="text-lg">ClassAct</span>
    </span>
  );
}

export function LangToggle({ onBoard = false }: { onBoard?: boolean }) {
  const { lang, setLang, t } = useI18n();
  return (
    <button
      type="button"
      onClick={() => setLang(lang === "en" ? "vi" : "en")}
      aria-label={t("lang.toggle.label")}
      className={`rounded-full border px-3 py-1 text-sm font-medium transition-colors ${
        onBoard
          ? "border-chalk-dim/50 text-chalk hover:bg-board-line"
          : "border-ink/15 text-ink-soft hover:border-violet hover:text-violet"
      }`}
    >
      <span className="sm:hidden">{t("lang.toggle.short")}</span>
      <span className="hidden sm:inline">{t("lang.toggle")}</span>
    </button>
  );
}

// usePathname makes the header request-specific, so it streams in behind a Suspense boundary;
// the fallback is the same bar without the current-page highlight.
export function SiteHeader() {
  return (
    <Suspense fallback={<HeaderBar pathname="" />}>
      <CurrentHeader />
    </Suspense>
  );
}

function CurrentHeader() {
  return <HeaderBar pathname={usePathname()} />;
}

function HeaderBar({ pathname }: { pathname: string }) {
  const { t } = useI18n();
  const { session, signOut, configured } = useAuth();
  if (pathname.startsWith("/rehearse")) return null;

  const link = (href: string, label: string, short = label) => (
    <Link
      href={href}
      aria-current={pathname.startsWith(href) ? "page" : undefined}
      className="rounded px-1 text-sm font-medium text-ink-soft hover:text-violet aria-[current=page]:text-violet aria-[current=page]:underline aria-[current=page]:decoration-2 aria-[current=page]:underline-offset-8"
    >
      <span className="sm:hidden">{short}</span>
      <span className="hidden sm:inline">{label}</span>
    </Link>
  );

  return (
    <header className="border-b border-grid bg-paper/90 backdrop-blur-sm">
      <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-5 py-3">
        <Link href="/" className="rounded" aria-label="ClassAct home">
          <Wordmark />
        </Link>
        <nav className="flex items-center gap-3 text-right sm:gap-5" aria-label="Main">
          {link("/prepare", t("nav.prepare"), t("nav.prepare.short"))}
          {link("/school", t("nav.school"), t("nav.school.short"))}
          {configured &&
            (session ? (
              <button type="button" onClick={signOut} className="text-sm font-medium text-ink-soft hover:text-violet">
                {t("nav.signout")}
              </button>
            ) : (
              link("/login", t("nav.signin"))
            ))}
          <LangToggle />
        </nav>
      </div>
    </header>
  );
}
