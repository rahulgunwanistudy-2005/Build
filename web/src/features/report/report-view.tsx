"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { studentName } from "@/components/students";
import { ErrorNote, Sheet, speak } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type { ReadinessReport } from "@/lib/types";

function scoreColor(acc: number): string {
  if (acc >= 80) return "var(--color-ok)";
  if (acc >= 60) return "#b7791f";
  return "var(--color-redpen)";
}

function RedPenScore({ value, band }: { value: number; band: string }) {
  return (
    <div className="relative grid h-40 w-52 place-items-center">
      <svg aria-hidden viewBox="0 0 200 150" className="absolute inset-0 h-full w-full text-redpen">
        <path
          d="M30 80 C 25 30, 160 18, 178 62 C 196 108, 70 140, 34 104 C 20 90, 40 60, 80 50"
          fill="none"
          stroke="currentColor"
          strokeWidth="4"
          strokeLinecap="round"
        />
      </svg>
      <div className="text-center">
        <span className="chalk block text-6xl leading-none text-redpen">{Math.round(value)}</span>
        <span className="chalk text-xl text-redpen">{band}</span>
      </div>
    </div>
  );
}

export function ReportView({ id }: { id: string }) {
  const { t } = useI18n();
  const [report, setReport] = useState<ReadinessReport | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    api
      .getReport(id)
      .then((r) => live && setReport(r.report))
      .catch(
        (e: unknown) => live && setError(e instanceof ApiError && e.status === 404 ? t("report.notfound") : String(e)),
      );
    return () => {
      live = false;
    };
  }, [id, t]);

  if (error)
    return (
      <div className="mx-auto max-w-3xl px-5 py-16">
        <ErrorNote>{error}</ErrorNote>
      </div>
    );
  if (!report) return <div className="notebook min-h-dvh" aria-busy="true" />;

  const pct = (x: number | null) => (x === null ? "–" : `${Math.round(x * 100)}%`);
  const stats: { label: string; value: string }[] = [
    { label: t("report.english"), value: pct(report.english_ratio) },
    { label: t("report.pace"), value: report.wpm ? `${Math.round(report.wpm)} wpm` : "–" },
    { label: t("report.fillers"), value: report.fillers_per_100 === null ? "–" : report.fillers_per_100.toFixed(1) },
    { label: t("report.pauses"), value: String(report.long_pauses) },
    { label: t("report.lifeline"), value: String(report.lifeline_uses) },
  ];

  return (
    <div className="notebook margin-rule">
      <div className="mx-auto max-w-5xl px-5 py-12">
        <Sheet className="p-6 sm:p-10">
          <div className="flex flex-wrap items-center justify-between gap-8">
            <div>
              <h1 className="text-4xl font-extrabold tracking-tight">{t("report.title")}</h1>
              <p className="mt-2 text-lg text-ink-soft">
                {t("report.overall")}: <strong className="text-ink">{t(`report.band.${report.band}`)}</strong>
              </p>
              <dl className="mt-6 grid grid-cols-2 gap-x-8 gap-y-3 sm:grid-cols-5">
                {stats.map((s) => (
                  <div key={s.label}>
                    <dt className="text-xs text-ink-soft">{s.label}</dt>
                    <dd className="text-xl font-semibold tabular-nums">{s.value}</dd>
                  </div>
                ))}
              </dl>
            </div>
            <RedPenScore value={report.overall} band={t(`report.band.${report.band}`)} />
          </div>

          <ul className="mt-10 space-y-4">
            {report.dimensions.map((d) => (
              <li key={d.key} className="grid gap-2 sm:grid-cols-[12rem_1fr_3.5rem] sm:items-center">
                <span className="font-semibold">
                  {d.label} <span className="text-sm font-normal text-ink-soft">({d.weight}%)</span>
                </span>
                <div>
                  <div className="h-3 rounded-full bg-paper-deep">
                    <div
                      className="h-3 rounded-full"
                      style={{ width: `${d.score}%`, backgroundColor: scoreColor(d.score) }}
                    />
                  </div>
                  <p className="mt-1 text-sm text-ink-soft">{d.detail}</p>
                </div>
                <span className="text-right text-lg font-semibold tabular-nums">{Math.round(d.score)}</span>
              </li>
            ))}
          </ul>
        </Sheet>

        <div className="mt-8 grid gap-8 lg:grid-cols-2">
          <Sheet className="p-6">
            <h2 className="text-xl font-bold">{t("report.terms")}</h2>
            {report.term_scores.length === 0 ? (
              <p className="mt-3 text-ink-soft">{t("report.terms.empty")}</p>
            ) : (
              <table className="mt-4 w-full border-collapse text-left">
                <thead>
                  <tr className="text-xs text-ink-soft">
                    <th scope="col" className="pb-2 font-medium">
                      {t("report.col.term")}
                    </th>
                    <th scope="col" className="pb-2 font-medium">
                      {t("report.phonemes")}
                    </th>
                    <th scope="col" className="pb-2 text-right font-medium">
                      {t("report.col.score")}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {report.term_scores.map((s) => (
                    <tr key={s.term} className="border-t border-grid">
                      <td className="py-3 pr-3">
                        <button
                          type="button"
                          onClick={() => speak(s.term)}
                          className="text-left font-semibold hover:text-violet"
                        >
                          {s.term}
                        </button>
                        <span className="block text-xs text-ink-soft">×{s.attempts}</span>
                      </td>
                      <td className="py-3">
                        <div className="flex flex-wrap gap-1.5">
                          {s.weak_phonemes.length === 0 ? (
                            <span className="text-sm text-ok">✓</span>
                          ) : (
                            s.weak_phonemes.map((p) => (
                              <span
                                key={p.phoneme}
                                className="ipa rounded px-2 py-0.5 text-sm font-medium text-paper"
                                style={{ backgroundColor: scoreColor(p.accuracy) }}
                                title={`${Math.round(p.accuracy)}`}
                              >
                                /{p.phoneme}/ {Math.round(p.accuracy)}
                              </span>
                            ))
                          )}
                        </div>
                      </td>
                      <td
                        className="py-3 text-right text-lg font-semibold tabular-nums"
                        style={{ color: scoreColor(s.accuracy) }}
                      >
                        {Math.round(s.accuracy)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </Sheet>

          <Sheet className="p-6">
            <h2 className="text-xl font-bold">{t("report.questions")}</h2>
            <p className="mt-1 text-sm text-ink-soft">
              {report.questions_answered_in_english}/{report.questions_asked} {t("report.answered")}
            </p>
            <ul className="mt-4 space-y-4">
              {report.question_outcomes.map((q, i) => {
                const ok = q.answer !== null && (q.english_ratio ?? 0) >= 0.7 && (q.relevance ?? 0) >= 1;
                return (
                  <li key={i} className="grid grid-cols-[1.5rem_1fr] gap-2">
                    <span
                      aria-label={ok ? t("report.answered") : t("report.unanswered")}
                      className={`chalk text-2xl leading-none ${ok ? "text-ok" : "text-redpen"}`}
                    >
                      {ok ? "✓" : "✗"}
                    </span>
                    <div>
                      <p className="font-medium">
                        {studentName(q.persona)}: “{q.question}”
                      </p>
                      {q.answer && <p className="mt-1 text-sm leading-6 text-ink-soft">{q.answer}</p>}
                    </div>
                  </li>
                );
              })}
            </ul>
          </Sheet>
        </div>

        <Sheet className="board mt-8 p-6 sm:p-8">
          <h2 className="chalk text-3xl text-chalk">{t("report.drills")}</h2>
          <ol className="mt-6 grid gap-6 md:grid-cols-3">
            {report.drills.map((d, i) => (
              <li key={i}>
                <span className="chalk text-4xl text-sun" aria-hidden>
                  {i + 1}
                </span>
                <p className="mt-1 text-lg font-semibold text-chalk">{d.title}</p>
                <p className="mt-2 leading-7 text-chalk-dim">{d.body}</p>
              </li>
            ))}
          </ol>
        </Sheet>

        <div className="mt-8 flex flex-wrap items-center justify-between gap-4">
          <p className="max-w-2xl bg-paper/85 text-sm text-ink-soft">
            {t("report.rubric", { version: report.rubric_version })}
          </p>
          <Link href="/prepare" className="rounded-[var(--radius-key)] bg-violet px-5 py-3 font-semibold text-paper">
            {t("report.again")}
          </Link>
        </div>
      </div>
    </div>
  );
}
