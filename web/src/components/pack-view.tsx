"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type { StoredPack } from "@/lib/types";
import { studentName } from "./students";
import { ErrorNote, Sheet, speak } from "./ui";

export function PackView({ id }: { id: string }) {
  const { t } = useI18n();
  const [stored, setStored] = useState<StoredPack | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    api
      .getLesson(id)
      .then((s) => live && setStored(s))
      .catch((e: unknown) => live && setError(e instanceof ApiError ? e.message : String(e)));
    return () => {
      live = false;
    };
  }, [id]);

  if (error)
    return (
      <div className="mx-auto max-w-3xl px-5 py-16">
        <ErrorNote>{t("common.error", { message: error })}</ErrorNote>
      </div>
    );
  if (!stored) return <div className="notebook min-h-dvh" aria-busy="true" />;

  const { pack } = stored;
  return (
    <div className="notebook margin-rule">
      <div className="mx-auto max-w-6xl px-5 py-12">
        <div className="flex flex-wrap items-end justify-between gap-6">
          <div className="max-w-2xl bg-paper/85">
            <p className="text-sm font-medium text-violet">
              {pack.subject}, {pack.grade}
            </p>
            <h1 className="mt-1 text-4xl font-extrabold tracking-tight">{pack.title}</h1>
            <p className="mt-3 text-lg leading-8 text-ink-soft">{pack.summary}</p>
          </div>
          <div className="flex flex-col items-start gap-2 bg-paper/85 sm:items-end">
            <Link
              href={`/rehearse/${stored.lesson_id}`}
              className="rounded-[var(--radius-key)] bg-board px-6 py-3.5 font-semibold text-chalk shadow-[0_3px_0_0_var(--color-board-deep)] transition-transform hover:-translate-y-0.5"
            >
              {t("pack.start")}
            </Link>
            <span className="max-w-xs text-sm text-ink-soft">{t("pack.start.note")}</span>
          </div>
        </div>

        <div className="mt-12 grid gap-8 lg:grid-cols-[1.1fr_1fr] lg:items-start">
          <Sheet className="p-6">
            <h2 className="text-xl font-bold">{t("pack.terms")}</h2>
            <p className="mt-1 text-sm text-ink-soft">{t("pack.terms.hint")}</p>
            <table className="mt-5 w-full border-collapse text-left">
              <tbody>
                {pack.terms.map((term) => (
                  <tr key={term.term} className="border-t border-grid align-top">
                    <td className="py-3 pr-3">
                      <button
                        type="button"
                        onClick={() => speak(term.term)}
                        aria-label={t("pack.play", { term: term.term })}
                        className="grid h-8 w-8 place-items-center rounded-full border border-violet/40 text-violet hover:bg-violet hover:text-paper"
                      >
                        <svg aria-hidden viewBox="0 0 12 12" className="ml-0.5 h-3 w-3" fill="currentColor">
                          <path d="M2 1v10l9-5z" />
                        </svg>
                      </button>
                    </td>
                    <td className="py-3 pr-4">
                      <span className="block text-lg font-semibold">{term.term}</span>
                      <span className="ipa block text-violet">{term.ipa}</span>
                    </td>
                    <td className="py-3">
                      <span lang="vi" className="block font-medium">
                        {term.vietnamese}
                      </span>
                      <span className="mt-1 block text-sm leading-6 text-ink-soft">{term.definition}</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Sheet>

          <div className="space-y-8">
            <Sheet className="p-6">
              <h2 className="text-xl font-bold">{t("pack.stages")}</h2>
              <ol className="mt-5 space-y-6">
                {pack.stages.map((stage, i) => (
                  <li key={stage.name} className="grid grid-cols-[2rem_1fr] gap-3">
                    <span className="chalk text-3xl leading-none text-violet" aria-hidden>
                      {i + 1}
                    </span>
                    <div>
                      <p className="font-semibold">
                        {stage.name}{" "}
                        <span className="font-normal text-ink-soft">({t("pack.min", { n: stage.minutes })})</span>
                      </p>
                      <ul className="mt-2 space-y-1.5">
                        {stage.phrases.map((p) => (
                          <li key={p}>
                            <button
                              type="button"
                              onClick={() => speak(p)}
                              className="text-left leading-6 text-ink hover:text-violet"
                            >
                              “{p}”
                            </button>
                          </li>
                        ))}
                      </ul>
                    </div>
                  </li>
                ))}
              </ol>
            </Sheet>

            <Sheet className="board p-6">
              <h2 className="chalk text-2xl text-chalk">{t("pack.questions")}</h2>
              <ul className="mt-4 space-y-4">
                {pack.likely_questions.map((q) => (
                  <li key={q.question} className="grid grid-cols-[3.5rem_1fr] gap-3">
                    <span className="text-sm text-chalk-dim">{studentName(q.persona)}</span>
                    <div>
                      <p className="chalk text-xl leading-snug">{q.question}</p>
                      <p className="mt-1 text-sm text-chalk-dim">{q.answer_hint}</p>
                    </div>
                  </li>
                ))}
              </ul>
            </Sheet>

            <Sheet className="p-6">
              <h2 className="text-xl font-bold">{t("pack.misconceptions")}</h2>
              <ul className="mt-4 space-y-3">
                {pack.misconceptions.map((m) => (
                  <li key={m.misconception} className="leading-6">
                    <span className="text-redpen line-through decoration-redpen/60">{m.misconception}</span>
                    <span className="block text-ink-soft">{m.correction}</span>
                  </li>
                ))}
              </ul>
            </Sheet>
          </div>
        </div>
      </div>
    </div>
  );
}
