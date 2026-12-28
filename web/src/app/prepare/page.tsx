"use client";

import { useRouter } from "next/navigation";
import { useId, useRef, useState, type FormEvent } from "react";
import { Button, ErrorNote, Sheet } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";
import { SAMPLE_LESSON } from "@/lib/sample-lesson";

export default function PreparePage() {
  const { t } = useI18n();
  const { token } = useAuth();
  const router = useRouter();
  const ids = { title: useId(), subject: useId(), grade: useId(), plan: useId(), planHint: useId(), file: useId() };
  const [form, setForm] = useState({ title: "", subject: "", grade: "", text: "" });
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (!form.title.trim() || (!file && form.text.trim().length < 20)) {
      setError(t("prep.error.short"));
      return;
    }
    setBusy(true);
    try {
      let stored;
      if (file) {
        const fd = new FormData();
        fd.append("file", file);
        fd.append("title", form.title);
        fd.append("subject", form.subject);
        fd.append("grade", form.grade);
        stored = await api.uploadLesson(fd, token);
      } else {
        stored = await api.createLesson(form, token);
      }
      router.push(`/lessons/${stored.lesson_id}`);
    } catch (err) {
      setError(t("common.error", { message: err instanceof ApiError ? err.message : String(err) }));
      setBusy(false);
    }
  }

  const input =
    "mt-2 w-full rounded-[var(--radius-sheet)] border border-ink/15 bg-paper px-3 py-2.5 text-base outline-none focus:border-violet";

  return (
    <div className="notebook margin-rule min-h-[calc(100dvh-57px)]">
      <div className="mx-auto max-w-3xl px-5 py-14">
        <h1 className="text-4xl font-extrabold tracking-tight">{t("prep.title")}</h1>
        <p className="mt-3 max-w-xl bg-paper/85 text-lg text-ink-soft">{t("prep.lede")}</p>

        <Sheet className="mt-10 p-6 sm:p-8">
          <form onSubmit={onSubmit} className="space-y-6" aria-busy={busy}>
            <div className="grid gap-5 sm:grid-cols-[2fr_1fr_1fr]">
              <label htmlFor={ids.title} className="block text-sm font-semibold">
                {t("prep.field.title")}
                <input
                  id={ids.title}
                  className={input}
                  value={form.title}
                  maxLength={200}
                  required
                  onChange={(e) => setForm({ ...form, title: e.target.value })}
                />
              </label>
              <label htmlFor={ids.subject} className="block text-sm font-semibold">
                {t("prep.field.subject")}
                <input
                  id={ids.subject}
                  className={input}
                  value={form.subject}
                  placeholder={t("prep.placeholder.subject")}
                  maxLength={80}
                  onChange={(e) => setForm({ ...form, subject: e.target.value })}
                />
              </label>
              <label htmlFor={ids.grade} className="block text-sm font-semibold">
                {t("prep.field.grade")}
                <input
                  id={ids.grade}
                  className={input}
                  value={form.grade}
                  placeholder={t("prep.placeholder.grade")}
                  maxLength={40}
                  onChange={(e) => setForm({ ...form, grade: e.target.value })}
                />
              </label>
            </div>

            <label htmlFor={ids.plan} className="block text-sm font-semibold">
              {t("prep.field.plan")}
              <span id={ids.planHint} className="ml-2 font-normal text-ink-soft">
                {t("prep.field.plan.hint")}
              </span>
              <textarea
                id={ids.plan}
                aria-describedby={ids.planHint}
                className={`${input} min-h-64 font-normal leading-7`}
                value={form.text}
                maxLength={40000}
                disabled={Boolean(file)}
                onChange={(e) => setForm({ ...form, text: e.target.value })}
              />
            </label>

            <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
              <input
                ref={fileRef}
                id={ids.file}
                type="file"
                accept=".pdf,.docx,.txt,.md"
                className="sr-only"
                onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              />
              <label
                htmlFor={ids.file}
                className="cursor-pointer rounded-[var(--radius-key)] border-2 border-dashed border-violet/50 px-4 py-2.5 text-sm font-semibold text-violet hover:border-violet"
              >
                {file ? t("prep.upload.chosen", { name: file.name }) : t("prep.upload")}
              </label>
              {file && (
                <button
                  type="button"
                  aria-label="Remove file"
                  className="text-sm text-ink-soft underline"
                  onClick={() => {
                    setFile(null);
                    if (fileRef.current) fileRef.current.value = "";
                  }}
                >
                  ✕
                </button>
              )}
              <Button
                type="button"
                variant="quiet"
                className="px-1"
                onClick={() => {
                  setFile(null);
                  setForm(SAMPLE_LESSON);
                }}
              >
                {t("prep.sample")}
              </Button>
            </div>

            {error && <ErrorNote>{error}</ErrorNote>}

            <div className="flex items-center gap-4 border-t border-grid pt-6">
              <Button type="submit" disabled={busy}>
                {busy ? t("prep.building") : t("prep.submit")}
              </Button>
              {busy && (
                <span className="chalk text-xl text-violet" aria-live="polite">
                  …
                </span>
              )}
            </div>
          </form>
        </Sheet>
      </div>
    </div>
  );
}
