"use client";

import { useI18n } from "@/lib/i18n";
import { studentName } from "@/components/students";
import type { AgentState, AgoraMetric, DecisionLog } from "./use-rehearsal";

function latest(metrics: AgoraMetric[], type: string): number | null {
  return metrics.find((m) => m.type === type)?.value ?? null;
}

function Bar({ label, ms, max }: { label: string; ms: number | null; max: number }) {
  const pct = ms === null ? 0 : Math.min(100, (ms / max) * 100);
  return (
    <div className="grid grid-cols-[1fr_4.5rem] items-center gap-3 text-sm">
      <div>
        <div className="text-ink-soft">{label}</div>
        <div className="mt-1 h-2 rounded-full bg-paper-deep">
          <div className="h-2 rounded-full bg-violet transition-[width] duration-300" style={{ width: `${pct}%` }} />
        </div>
      </div>
      <span className="text-right tabular-nums font-semibold">{ms === null ? "–" : `${Math.round(ms)} ms`}</span>
    </div>
  );
}

export function EnginePanel({
  agentState,
  decisions,
  agoraMetrics,
  voiceMode,
}: {
  agentState: AgentState;
  decisions: DecisionLog[];
  agoraMetrics: AgoraMetric[];
  voiceMode: string | null;
}) {
  const { t } = useI18n();
  const lastSpoken = decisions.find((d) => d.metrics?.first_token_ms != null);
  const asr = latest(agoraMetrics, "asr");
  const tts = latest(agoraMetrics, "tts");
  return (
    <aside aria-label={t("engine.title")} className="h-full overflow-y-auto bg-paper p-5 text-ink">
      <h2 className="text-lg font-bold">{t("engine.title")}</h2>

      <section className="mt-5">
        <h3 className="text-sm font-semibold text-violet">{t("engine.agent")}</h3>
        <p className="mt-1 flex items-center gap-2">
          <span
            aria-hidden
            className={`h-2.5 w-2.5 rounded-full ${agentState === "speaking" ? "bg-sun" : agentState === "thinking" ? "bg-violet-soft" : agentState === "listening" ? "bg-ok" : "bg-ink/25"}`}
          />
          <span className="font-medium">{t(`room.state.${agentState}`)}</span>
        </p>
        {voiceMode && <p className="mt-1 text-xs text-ink-soft">{voiceMode}</p>}
      </section>

      <section className="mt-6 space-y-3">
        <h3 className="text-sm font-semibold text-violet">{t("engine.latency")}</h3>
        <Bar label={t("engine.asr")} ms={asr} max={1500} />
        <Bar label={t("engine.director")} ms={decisions[0]?.metrics?.decided_ms ?? null} max={50} />
        <Bar label={t("engine.first_token")} ms={lastSpoken?.metrics?.first_token_ms ?? null} max={1500} />
        <Bar label={t("engine.tts")} ms={tts} max={1500} />
      </section>

      <section className="mt-6">
        <h3 className="text-sm font-semibold text-violet">{t("engine.decision")}</h3>
        {decisions.length === 0 ? (
          <p className="mt-2 text-sm text-ink-soft">{t("engine.empty")}</p>
        ) : (
          <ol className="mt-2 divide-y divide-grid" aria-live="polite">
            {decisions.slice(0, 12).map((d, i) => (
              <li key={`${d.at}-${i}`} className="py-2.5 text-sm">
                <span className={`font-semibold ${d.speak ? "text-ink" : "text-ink-soft"}`}>
                  {d.speak && d.persona ? studentName(d.persona) : t("engine.silent")}
                </span>
                {d.trigger !== "none" && (
                  <span className="ml-2 rounded bg-paper-deep px-1.5 py-0.5 text-xs">{d.trigger}</span>
                )}
                <span className="mt-0.5 block text-ink-soft">{d.reason}</span>
              </li>
            ))}
          </ol>
        )}
      </section>
    </aside>
  );
}
