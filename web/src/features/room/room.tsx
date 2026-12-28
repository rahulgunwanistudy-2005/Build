"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { LangToggle, Wordmark } from "@/components/site-header";
import { STUDENTS, StudentDesk, studentName } from "@/components/students";
import { api } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type { StoredPack } from "@/lib/types";
import { EnginePanel } from "./engine-panel";
import { useRehearsal } from "./use-rehearsal";

function MicMeter({
  level,
  muted,
  onToggle,
  label,
  muteLabel,
}: {
  level: number;
  muted: boolean;
  onToggle: () => void;
  label: string;
  muteLabel: string;
}) {
  const bars = 12;
  const lit = Math.round(level * bars);
  return (
    <div className="flex items-center gap-3">
      <button
        type="button"
        onClick={onToggle}
        aria-pressed={muted}
        aria-label={muteLabel}
        className={`grid h-11 w-11 place-items-center rounded-full border-2 ${muted ? "border-redpen bg-redpen text-chalk" : "border-chalk/60 text-chalk hover:bg-board-line"}`}
      >
        <svg
          aria-hidden
          viewBox="0 0 24 24"
          className="h-5 w-5"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
        >
          <rect x="9" y="3" width="6" height="11" rx="3" />
          <path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
          {muted && <path d="M4 4l16 16" />}
        </svg>
      </button>
      <div
        role="meter"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(level * 100)}
        className="flex h-8 items-end gap-1"
      >
        {Array.from({ length: bars }, (_, i) => (
          <span
            key={i}
            className="w-1.5 rounded-sm transition-[background-color] duration-75"
            style={{
              height: `${30 + i * 6}%`,
              backgroundColor:
                !muted && i < lit ? (i > 9 ? "var(--color-redpen)" : "var(--color-chalk)") : "rgb(238 242 234 / 0.15)",
            }}
          />
        ))}
      </div>
    </div>
  );
}

export function Room({ lessonId }: { lessonId: string }) {
  const { t } = useI18n();
  const router = useRouter();
  const r = useRehearsal(lessonId);
  const [stored, setStored] = useState<StoredPack | null>(null);
  const [showEngine, setShowEngine] = useState(false);
  const captionsEnd = useRef<HTMLDivElement>(null);
  const { helpDown, helpUp, phase } = r;

  useEffect(() => {
    api
      .getLesson(lessonId)
      .then(setStored)
      .catch(() => null);
  }, [lessonId]);

  useEffect(() => {
    captionsEnd.current?.scrollIntoView({ block: "end", behavior: "smooth" });
  }, [r.captions]);

  useEffect(() => {
    if (phase !== "live") return;
    const isTyping = (e: KeyboardEvent) =>
      e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement;
    const down = (e: KeyboardEvent) => {
      if ((e.key === "h" || e.key === "H") && !e.repeat && !isTyping(e)) void helpDown();
    };
    const up = (e: KeyboardEvent) => {
      if ((e.key === "h" || e.key === "H") && !isTyping(e)) void helpUp();
    };
    window.addEventListener("keydown", down);
    window.addEventListener("keyup", up);
    return () => {
      window.removeEventListener("keydown", down);
      window.removeEventListener("keyup", up);
    };
  }, [phase, helpDown, helpUp]);

  const pack = stored?.pack;
  const live = phase === "live";

  async function end() {
    const id = await r.finish();
    if (id) router.push(`/report/${id}`);
  }

  return (
    <div className="board flex min-h-dvh flex-col">
      <header className="flex flex-wrap items-center gap-x-6 gap-y-3 border-b border-board-line px-5 py-3">
        <Link href={`/lessons/${lessonId}`} className="rounded" aria-label="Back to the lesson pack">
          <Wordmark onBoard />
        </Link>
        <p className="chalk text-xl">{pack ? `${pack.title}, ${pack.grade}` : ""}</p>
        {pack && (
          <nav aria-label={t("room.stage")} className="order-last w-full md:order-none md:ml-auto md:w-auto">
            <ol className="flex flex-wrap gap-1">
              {pack.stages.map((s, i) => (
                <li key={s.name}>
                  <button
                    type="button"
                    disabled={!live}
                    onClick={() => r.changeStage(i)}
                    aria-current={i === r.stageIndex ? "step" : undefined}
                    className="rounded-full px-3 py-1 text-sm text-chalk-dim transition-colors hover:text-chalk disabled:hover:text-chalk-dim aria-[current=step]:bg-chalk aria-[current=step]:font-semibold aria-[current=step]:text-board-deep"
                  >
                    {i + 1}. {s.name}
                  </button>
                </li>
              ))}
            </ol>
          </nav>
        )}
        <div className="flex items-center gap-3">
          <button
            type="button"
            aria-pressed={showEngine}
            aria-label={showEngine ? t("room.engine.hide") : t("room.engine.show")}
            onClick={() => setShowEngine((v) => !v)}
            className="rounded-full border border-chalk-dim/50 px-3 py-1 text-sm text-chalk hover:bg-board-line aria-pressed:bg-chalk aria-pressed:text-board-deep"
          >
            {t("room.engine")}
          </button>
          <LangToggle onBoard />
        </div>
      </header>

      <div className={`grid flex-1 ${showEngine ? "lg:grid-cols-[1fr_22rem]" : ""}`}>
        <section className="flex min-h-0 flex-col px-5 pb-4 pt-8">
          <div className="flex justify-center gap-[clamp(2rem,8vw,7rem)]">
            {STUDENTS.map((s) => (
              <StudentDesk key={s.id} id={s.id} speaking={r.speaking === s.id} />
            ))}
          </div>

          {phase === "idle" || phase === "error" || phase === "starting" ? (
            <div className="mx-auto mt-12 max-w-xl text-center">
              {phase === "error" && (
                <p role="alert" className="mb-6 rounded bg-redpen/90 px-4 py-3 text-chalk">
                  {r.error === "mic-denied" ? t("room.mic.denied") : t("room.start.failed", { reason: r.error ?? "" })}
                </p>
              )}
              <p className="chalk text-3xl leading-snug">{t("room.captions.empty")}</p>
              <p className="mt-3 text-chalk-dim">{t("pack.start.note")}</p>
              <button
                type="button"
                onClick={() => void r.start()}
                disabled={phase === "starting"}
                className="mt-8 rounded-[var(--radius-key)] bg-sun px-7 py-4 text-lg font-bold text-board-deep shadow-[0_4px_0_0_#a8862a] transition-transform hover:-translate-y-0.5 active:translate-y-0.5 active:shadow-none disabled:opacity-60"
              >
                {phase === "starting" ? t("room.connecting") : t("pack.start")}
              </button>
            </div>
          ) : (
            <div className="mx-auto mt-8 w-full max-w-3xl flex-1 overflow-y-auto" aria-label={t("room.captions")}>
              <ol className="space-y-4 pb-4" aria-live="polite">
                {r.captions.map((c) => (
                  <li key={c.key} className="grid grid-cols-[4rem_1fr] items-baseline gap-4">
                    <span className="text-right text-sm text-chalk-dim">
                      {c.speaker === "teacher" ? t("room.you") : studentName(c.speaker)}
                    </span>
                    <span
                      className={`chalk text-2xl leading-snug ${c.final ? "" : "opacity-70"}`}
                      style={{
                        color:
                          c.speaker === "teacher"
                            ? "var(--color-chalk)"
                            : STUDENTS.find((s) => s.id === c.speaker)?.tone,
                      }}
                    >
                      {c.text}
                    </span>
                  </li>
                ))}
              </ol>
              <div ref={captionsEnd} />
            </div>
          )}

          {r.lifeline.status !== "idle" && (
            <div
              className="mx-auto mb-2 w-full max-w-3xl rounded-[var(--radius-sheet)] border-2 border-sun/80 bg-board-deep/80 px-5 py-4"
              role="status"
              aria-live="assertive"
            >
              {r.lifeline.status === "listening" && (
                <p className="chalk text-2xl text-sun">{t("room.help.listening")}</p>
              )}
              {r.lifeline.status === "thinking" && <p className="chalk text-2xl text-sun">{t("room.help.thinking")}</p>}
              {r.lifeline.status === "error" && <p className="text-chalk">{r.lifeline.message}</p>}
              {r.lifeline.status === "done" && (
                <div className="flex flex-wrap items-baseline justify-between gap-3">
                  <div>
                    <p lang="vi" className="text-sm text-chalk-dim">
                      “{r.lifeline.result.heard}”
                    </p>
                    <p className="chalk mt-1 text-3xl leading-snug text-sun">{r.lifeline.result.phrase}</p>
                  </div>
                  <span className="tabular-nums text-sm text-chalk-dim">
                    {t("room.help.latency", { ms: Math.round(r.lifeline.result.total_ms) })}
                  </span>
                </div>
              )}
            </div>
          )}
        </section>

        {showEngine && (
          <div className="border-l border-board-line lg:max-h-[calc(100dvh-8rem)]">
            <EnginePanel
              agentState={r.agentState}
              decisions={r.decisions}
              agoraMetrics={r.agoraMetrics}
              voiceMode={r.session?.voice_mode ?? null}
            />
          </div>
        )}
      </div>

      <footer className="flex flex-wrap items-center justify-between gap-4 border-t-8 border-[#5a3d22] bg-board-deep px-5 py-4">
        <MicMeter
          level={r.level}
          muted={r.muted}
          onToggle={() => void r.toggleMute()}
          label={t("room.mic")}
          muteLabel={r.muted ? t("room.unmute") : t("room.mute")}
        />

        <button
          type="button"
          disabled={!live}
          onPointerDown={(e) => {
            e.currentTarget.setPointerCapture(e.pointerId);
            void helpDown();
          }}
          onPointerUp={() => void helpUp()}
          onPointerCancel={() => void helpUp()}
          onKeyDown={(e) => {
            if ((e.key === " " || e.key === "Enter") && !e.repeat) {
              e.preventDefault();
              void helpDown();
            }
          }}
          onKeyUp={(e) => {
            if (e.key === " " || e.key === "Enter") void helpUp();
          }}
          aria-describedby="help-hint"
          className={`flex select-none items-center gap-3 rounded-[var(--radius-key)] border-2 px-6 py-3 font-bold transition-[transform,background-color] disabled:opacity-40 ${
            r.lifeline.status === "listening"
              ? "scale-95 border-sun bg-sun text-board-deep"
              : "border-sun text-sun hover:bg-sun/10"
          }`}
        >
          <kbd className="rounded border border-current px-2 py-0.5 text-sm">H</kbd>
          {t("room.help")}
        </button>
        <span id="help-hint" className="sr-only">
          {t("room.help.hint")}
        </span>

        <button
          type="button"
          disabled={!live}
          onClick={() => void end()}
          className="rounded-[var(--radius-key)] bg-chalk px-5 py-3 font-semibold text-board-deep disabled:opacity-40"
        >
          {phase === "ending" ? t("room.ending") : t("room.end")}
        </button>
      </footer>
      <p className="bg-board-deep px-5 pb-3 text-center text-xs text-chalk-dim">{t("room.help.hint")}</p>
    </div>
  );
}
