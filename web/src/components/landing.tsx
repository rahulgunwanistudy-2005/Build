"use client";

import Link from "next/link";
import { useI18n } from "@/lib/i18n";
import { StudentDesk } from "./students";

/** The hero board: an illustration of a rehearsal moment, written on in chalk line by line. */
function HeroBoard() {
  const lines: { who: string; text: string; tone: string; vi?: boolean }[] = [
    { who: "You", text: "So plants use chlo… chloro…", tone: "var(--color-chalk)" },
    { who: "Khoa", text: "Thầy ơi, can plants play football?", tone: "#f4a3a0", vi: true },
    { who: "Help", text: "“diệp lục nói thế nào?”", tone: "var(--color-sun)", vi: true },
    { who: "", text: "Chlorophyll is the green pigment that catches sunlight.", tone: "var(--color-sun)" },
    { who: "Lan", text: "Sorry teacher, what is pigment?", tone: "#9fd3c7" },
  ];
  return (
    <div className="board relative overflow-hidden rounded-[var(--radius-sheet)] border-[10px] border-[#6b4a2b] shadow-[0_18px_40px_-24px_rgb(23_59_44/0.8)]">
      <div className="flex items-center justify-between border-b border-board-line px-6 py-3 text-xs text-chalk-dim">
        <span className="chalk text-base text-chalk">Biology 7: Photosynthesis</span>
        <span>Presentation, 12:04</span>
      </div>
      <ol className="space-y-3 px-6 py-6" aria-label="Example rehearsal moment">
        {lines.map((l, i) => (
          <li
            key={i}
            className="chalk-write grid grid-cols-[4.5rem_1fr] items-baseline gap-3"
            style={{ animationDelay: `${300 + i * 750}ms` }}
          >
            <span className="text-right text-sm text-chalk-dim">{l.who}</span>
            <span lang={l.vi ? "vi" : "en"} className="chalk text-2xl leading-snug" style={{ color: l.tone }}>
              {l.text}
            </span>
          </li>
        ))}
      </ol>
      <div className="flex justify-around border-t border-board-line px-6 pb-4 pt-5">
        <StudentDesk id="minh" size="sm" />
        <StudentDesk id="lan" size="sm" speaking />
        <StudentDesk id="khoa" size="sm" />
      </div>
      <div aria-hidden className="h-3 bg-[#5a3d22]" />
    </div>
  );
}

export function Landing() {
  const { t } = useI18n();
  const steps = [1, 2, 3, 4] as const;
  return (
    <>
      <section className="notebook margin-rule">
        <div className="mx-auto grid max-w-6xl items-center gap-12 px-5 py-16 md:grid-cols-12 md:py-20">
          <div className="md:col-span-6">
            <p className="max-w-lg rounded-[var(--radius-sheet)] bg-paper/85 text-[15px] leading-7 text-violet">
              {t("landing.policy")}
            </p>
            <h1 className="mt-6 text-[clamp(2.5rem,4.6vw,4rem)] font-extrabold leading-[1.02] tracking-[-0.03em] text-ink">
              {t("landing.title")}
            </h1>
            <p className="mt-6 max-w-[34rem] bg-paper/85 text-lg leading-8 text-ink-soft">{t("landing.lede")}</p>
            <div className="mt-9 flex flex-wrap items-center gap-4">
              <Link
                href="/prepare"
                className="rounded-[var(--radius-key)] bg-violet px-6 py-3.5 text-base font-semibold text-paper shadow-[0_3px_0_0_#2e1b52] transition-transform hover:-translate-y-0.5 active:translate-y-0.5 active:shadow-none"
              >
                {t("landing.cta")}
              </Link>
              <Link
                href="/school"
                className="rounded px-2 py-3 font-medium text-violet underline decoration-grid decoration-2 underline-offset-[6px] hover:decoration-violet"
              >
                {t("landing.cta.secondary")}
              </Link>
            </div>
          </div>
          <div className="md:col-span-6">
            <HeroBoard />
          </div>
        </div>
      </section>

      <section className="bg-paper">
        <div className="mx-auto max-w-6xl px-5 py-20">
          <h2 className="text-3xl font-extrabold tracking-tight">{t("landing.how.title")}</h2>
          <ol className="mt-10 grid gap-x-10 gap-y-12 md:grid-cols-4">
            {steps.map((n) => (
              <li key={n} className="border-t-2 border-violet pt-5">
                <span className="chalk text-4xl text-violet" aria-hidden>
                  {n}
                </span>
                <h3 className="mt-2 text-lg font-semibold">{t(`landing.how.${n}.title`)}</h3>
                <p className="mt-2 leading-7 text-ink-soft">{t(`landing.how.${n}.body`)}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      <section className="board">
        <div className="mx-auto max-w-6xl px-5 py-16">
          <h2 className="chalk text-4xl">{t("landing.class.title")}</h2>
          <div className="mt-10 grid gap-10 sm:grid-cols-3">
            <StudentDesk id="minh" size="lg" caption={t("landing.minh")} />
            <StudentDesk id="lan" size="lg" caption={t("landing.lan")} />
            <StudentDesk id="khoa" size="lg" caption={t("landing.khoa")} />
          </div>
        </div>
      </section>

      <footer className="bg-paper-deep">
        <div className="mx-auto grid max-w-6xl gap-4 px-5 py-10 text-sm leading-6 text-ink-soft md:grid-cols-2">
          <p>{t("landing.honest")}</p>
          <p>{t("landing.built")}</p>
        </div>
      </footer>
    </>
  );
}
