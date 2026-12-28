"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ErrorNote, Sheet, speak } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";
import { myRehearsals } from "@/lib/mine";
import type { Band, Dashboard, DashboardTeacher } from "@/lib/types";
import { BAND_COLOR, SegmentedBar, Sparkline, WeeklyChart } from "./charts";

const BANDS: Band[] = ["Practise", "Nearly", "Ready"];
const BAND_LABEL: Record<Band, "school.practise" | "school.nearly" | "school.ready"> = {
  Practise: "school.practise",
  Nearly: "school.nearly",
  Ready: "school.ready",
};
const GUEST_ID = "guest";

function BandSummary({ data }: { data: Dashboard }) {
  const { t } = useI18n();
  const total = data.teachers.length;
  const unrehearsed = total - BANDS.reduce((s, b) => s + data.counts[b], 0);
  return (
    <Sheet className="p-6 sm:p-8">
      <h2 className="sr-only">{t("school.teachers")}</h2>
      <dl className="grid grid-cols-2 gap-6 sm:grid-cols-4">
        {BANDS.map((b) => (
          <div key={b} className="border-l-4 pl-4" style={{ borderColor: BAND_COLOR[b] }}>
            <dt className="text-sm font-medium text-ink-soft">{t(BAND_LABEL[b])}</dt>
            <dd className="text-5xl font-extrabold tabular-nums tracking-tight">{data.counts[b]}</dd>
            <dd className="text-xs text-ink-soft">{t("school.of", { n: data.counts[b], total })}</dd>
          </div>
        ))}
        <div className="border-l-4 border-grid pl-4">
          <dt className="text-sm font-medium text-ink-soft">{t("school.unrehearsed")}</dt>
          <dd className="text-5xl font-extrabold tabular-nums tracking-tight text-ink-soft">{unrehearsed}</dd>
          <dd className="text-xs text-ink-soft">{t("school.of", { n: unrehearsed, total })}</dd>
        </div>
      </dl>
      <div className="mt-6">
        <SegmentedBar
          parts={[
            ...BANDS.map((b) => ({ key: b, value: data.counts[b], color: BAND_COLOR[b] })),
            { key: "none", value: unrehearsed, color: "var(--color-grid)" },
          ]}
        />
      </div>
    </Sheet>
  );
}

function HardestTerms({ terms }: { terms: Dashboard["hardest_terms"] }) {
  const { t } = useI18n();
  return (
    <Sheet className="p-6">
      <h2 className="text-xl font-bold">{t("school.hardest")}</h2>
      <ol className="mt-5 space-y-4">
        {terms.map((h) => (
          <li key={h.term}>
            <div className="flex items-baseline justify-between gap-3">
              <button
                type="button"
                onClick={() => speak(h.term)}
                className="rounded text-left text-lg font-semibold hover:text-violet"
              >
                {h.term}
              </button>
              <span className="text-lg font-semibold tabular-nums">{Math.round(h.accuracy)}</span>
            </div>
            <div className="mt-1.5 h-2 rounded-full bg-grid-faint">
              <div className="h-2 rounded-full bg-violet-soft" style={{ width: `${h.accuracy}%` }} />
            </div>
            <p className="mt-1 text-xs text-ink-soft">{t("school.hardest.detail", { n: h.teachers })}</p>
          </li>
        ))}
      </ol>
    </Sheet>
  );
}

function TeacherRow({ row }: { row: DashboardTeacher }) {
  const { t } = useI18n();
  const guest = row.id === GUEST_ID;
  return (
    <tr className={`border-t border-grid ${guest ? "bg-sun/25" : ""}`}>
      <th scope="row" className="py-3 pr-4 text-left font-semibold">
        {guest ? t("school.you") : row.name}
        <span className="block text-sm font-normal text-ink-soft sm:hidden">{row.subject}</span>
      </th>
      <td className="hidden py-3 pr-4 text-ink-soft sm:table-cell">{row.subject}</td>
      <td className="py-3 pr-4">
        {row.latest === null || row.band === null ? (
          <span className="text-sm text-ink-soft">{t("school.unrehearsed")}</span>
        ) : (
          <span className="inline-flex items-center gap-2">
            <span className="w-8 text-right text-lg font-bold tabular-nums">{Math.round(row.latest)}</span>
            <span className="inline-flex items-center gap-1.5 text-sm text-ink-soft">
              <span aria-hidden className="h-3 w-1 rounded-full" style={{ backgroundColor: BAND_COLOR[row.band] }} />
              {t(BAND_LABEL[row.band])}
            </span>
          </span>
        )}
      </td>
      <td className="py-3 pr-4">
        <Sparkline
          values={row.trend}
          label={t("school.trend.label", { values: row.trend.map(Math.round).join(", ") })}
        />
      </td>
      <td className="hidden py-3 pr-4 text-right tabular-nums md:table-cell">
        {row.english_ratio === null ? "–" : `${Math.round(row.english_ratio * 100)}%`}
      </td>
      <td className="hidden py-3 text-right tabular-nums md:table-cell">{row.rehearsals}</td>
    </tr>
  );
}

export function SchoolView() {
  const { t } = useI18n();
  const { token, role, ready, configured } = useAuth();
  const [data, setData] = useState<Dashboard | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (!ready) return;
    let live = true;
    const load = token && role === "principal" ? api.dashboard(token) : api.demoDashboard(myRehearsals());
    load
      .then((d) => {
        if (!live) return;
        setData(d);
        setError(null);
      })
      .catch(
        (e: unknown) => live && setError(t("common.error", { message: e instanceof Error ? e.message : String(e) })),
      );
    return () => {
      live = false;
    };
  }, [ready, token, role, t, attempt]);

  if (error)
    return (
      <div className="mx-auto max-w-3xl px-5 py-16">
        <ErrorNote>{error}</ErrorNote>
        <button
          type="button"
          className="mt-4 font-semibold text-violet underline"
          onClick={() => setAttempt((n) => n + 1)}
        >
          {t("common.retry")}
        </button>
      </div>
    );
  if (!data)
    return (
      <div className="notebook min-h-dvh" aria-busy="true">
        <span className="sr-only">{t("school.loading")}</span>
      </div>
    );

  return (
    <div className="notebook margin-rule">
      <div className="mx-auto max-w-6xl px-5 py-12">
        <div className="flex flex-wrap items-start justify-between gap-6">
          <div className="max-w-2xl bg-paper/80 pr-4">
            <p className="font-semibold text-violet">{data.school.name}</p>
            <h1 className="mt-1 text-4xl font-extrabold tracking-tight sm:text-5xl">{t("school.title")}</h1>
            <p className="mt-3 text-lg text-ink-soft">{t("school.lede")}</p>
          </div>
          {data.demo && (
            <aside className="w-full max-w-xs -rotate-1 bg-sun px-5 py-4 shadow-[0_10px_24px_-16px_rgb(29_27_36/0.6)] sm:w-72">
              <p className="font-semibold">{t("school.demo")}</p>
              {configured && (
                <p className="mt-2 text-sm">
                  {t("school.signin")}{" "}
                  <Link href="/login" className="font-semibold underline decoration-2 underline-offset-4">
                    {t("school.signin.link")}
                  </Link>
                </p>
              )}
            </aside>
          )}
        </div>

        <div className="mt-10">
          <BandSummary data={data} />
        </div>

        {data.weekly.length === 0 ? (
          <Sheet className="mt-8 p-6">
            <p className="text-ink-soft">{t("school.empty")}</p>
          </Sheet>
        ) : (
          <div className="mt-8 grid gap-8 lg:grid-cols-12 lg:items-start">
            <section className="board rounded-[var(--radius-sheet)] p-6 lg:col-span-7">
              <WeeklyChart weekly={data.weekly} />
            </section>
            <section className="lg:col-span-5">
              <HardestTerms terms={data.hardest_terms} />
            </section>
          </div>
        )}

        <Sheet className="mt-8 overflow-x-auto p-6">
          <h2 className="text-xl font-bold">{t("school.teachers")}</h2>
          <table className="mt-4 w-full border-collapse">
            <thead>
              <tr className="text-left text-xs text-ink-soft">
                <th scope="col" className="pb-2 font-medium">
                  {t("school.col.teacher")}
                </th>
                <th scope="col" className="hidden pb-2 font-medium sm:table-cell">
                  {t("school.col.subject")}
                </th>
                <th scope="col" className="pb-2 font-medium">
                  {t("school.col.latest")}
                </th>
                <th scope="col" className="pb-2 font-medium">
                  {t("school.col.trend")}
                </th>
                <th scope="col" className="hidden pb-2 text-right font-medium md:table-cell">
                  {t("school.col.english")}
                </th>
                <th scope="col" className="hidden pb-2 text-right font-medium md:table-cell">
                  {t("school.col.rehearsals")}
                </th>
              </tr>
            </thead>
            <tbody>
              {[...data.teachers]
                .sort((a, b) => Number(b.id === GUEST_ID) - Number(a.id === GUEST_ID))
                .map((row) => (
                  <TeacherRow key={row.id} row={row} />
                ))}
            </tbody>
          </table>
        </Sheet>
      </div>
    </div>
  );
}
