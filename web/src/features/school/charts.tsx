"use client";

import { useId, useState, type KeyboardEvent, type PointerEvent } from "react";
import { useI18n } from "@/lib/i18n";
import type { Band } from "@/lib/types";

export const BAND_COLOR: Record<Band, string> = {
  Ready: "var(--color-ok)",
  Nearly: "#b7791f",
  Practise: "var(--color-redpen)",
};

export function useShortDate() {
  const { lang } = useI18n();
  const fmt = new Intl.DateTimeFormat(lang === "vi" ? "vi-VN" : "en-GB", { day: "numeric", month: "short" });
  return (iso: string) => fmt.format(new Date(`${iso}T00:00:00`));
}

/** One whole (all teachers) split into bands. Thin figure, no text: the counts beside it carry the numbers. */
export function SegmentedBar({ parts }: { parts: { key: string; value: number; color: string }[] }) {
  const total = parts.reduce((s, p) => s + p.value, 0) || 1;
  return (
    <div aria-hidden className="flex h-2 w-full gap-[2px] overflow-hidden rounded-full">
      {parts
        .filter((p) => p.value > 0)
        .map((p) => (
          <div
            key={p.key}
            className="h-full first:rounded-l-full last:rounded-r-full"
            style={{ width: `${(p.value / total) * 100}%`, backgroundColor: p.color }}
          />
        ))}
    </div>
  );
}

export function Sparkline({ values, label }: { values: number[]; label: string }) {
  const w = 96;
  const h = 28;
  if (values.length === 0) return <span className="text-sm text-ink-soft">–</span>;
  const x = (i: number) => (values.length === 1 ? w / 2 : 4 + (i * (w - 8)) / (values.length - 1));
  // Each row's own range (at least 20 points wide), so a teacher's direction is visible at this size.
  const lo = Math.max(0, Math.min(...values) - 5);
  const hi = Math.min(100, Math.max(lo + 20, Math.max(...values) + 5));
  const y = (v: number) => h - 3 - ((v - lo) / (hi - lo)) * (h - 6);
  const points = values.map((v, i) => `${x(i)},${y(v)}`).join(" ");
  const last = values.length - 1;
  return (
    <svg role="img" aria-label={label} viewBox={`0 0 ${w} ${h}`} className="h-7 w-24 overflow-visible">
      <polyline
        points={points}
        fill="none"
        stroke="var(--color-violet-soft)"
        strokeWidth="2"
        strokeLinejoin="round"
        strokeLinecap="round"
      />
      <circle
        cx={x(last)}
        cy={y(values[last])}
        r="3.5"
        fill="var(--color-violet)"
        stroke="var(--color-paper)"
        strokeWidth="2"
      />
    </svg>
  );
}

type WeekPoint = { week: string; average: number; rehearsals: number };

/** Average readiness by week, drawn in chalk on the board. Crosshair snaps to the nearest week;
 *  arrow keys move it when the chart has focus. The table view below holds every value. */
export function WeeklyChart({ weekly }: { weekly: WeekPoint[] }) {
  const { t } = useI18n();
  const shortDate = useShortDate();
  const titleId = useId();
  const [active, setActive] = useState<number | null>(null);

  const W = 640;
  const H = 280;
  const pad = { l: 40, r: 56, t: 20, b: 36 };
  const n = weekly.length;
  const x = (i: number) => pad.l + (n <= 1 ? (W - pad.l - pad.r) / 2 : (i * (W - pad.l - pad.r)) / (n - 1));
  const y = (v: number) => pad.t + (1 - v / 100) * (H - pad.t - pad.b);
  const path = weekly.map((p, i) => `${i === 0 ? "M" : "L"}${x(i).toFixed(1)},${y(p.average).toFixed(1)}`).join(" ");

  const nearest = (e: PointerEvent<SVGSVGElement>) => {
    const box = e.currentTarget.getBoundingClientRect();
    const px = ((e.clientX - box.left) / box.width) * W;
    let best = 0;
    for (let i = 1; i < n; i++) if (Math.abs(x(i) - px) < Math.abs(x(best) - px)) best = i;
    setActive(best);
  };
  const onKey = (e: KeyboardEvent<SVGSVGElement>) => {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight" && e.key !== "Home" && e.key !== "End") return;
    e.preventDefault();
    const cur = active ?? n - 1;
    const next =
      e.key === "Home"
        ? 0
        : e.key === "End"
          ? n - 1
          : Math.min(n - 1, Math.max(0, cur + (e.key === "ArrowRight" ? 1 : -1)));
    setActive(next);
  };

  const a = active === null ? null : weekly[active];
  return (
    <div>
      <h2 id={titleId} className="text-xl font-bold text-chalk">
        {t("school.trend")}
      </h2>
      <div className="relative mt-4">
        <svg
          viewBox={`0 0 ${W} ${H}`}
          className="w-full touch-none select-none outline-none focus-visible:ring-2 focus-visible:ring-sun"
          role="img"
          aria-labelledby={titleId}
          tabIndex={n > 0 ? 0 : -1}
          onPointerMove={n > 0 ? nearest : undefined}
          onPointerLeave={() => setActive(null)}
          onFocus={() => setActive((v) => v ?? n - 1)}
          onBlur={() => setActive(null)}
          onKeyDown={onKey}
        >
          {[0, 20, 40, 60, 80, 100].map((v) => (
            <g key={v}>
              <line x1={pad.l} x2={W - pad.r} y1={y(v)} y2={y(v)} stroke="var(--color-board-line)" strokeWidth="1" />
              <text x={pad.l - 10} y={y(v) + 4} textAnchor="end" className="fill-chalk-dim text-[12px] tabular-nums">
                {v}
              </text>
            </g>
          ))}
          {(
            [
              [80, t("school.threshold.ready")],
              [60, t("school.threshold.nearly")],
            ] as const
          ).map(([v, label]) => (
            <g key={v}>
              <line
                x1={pad.l}
                x2={W - pad.r}
                y1={y(v)}
                y2={y(v)}
                stroke="var(--color-chalk-dim)"
                strokeDasharray="6 6"
                strokeWidth="1.5"
              />
              <text x={pad.l + 6} y={y(v) - 6} className="chalk fill-chalk-dim text-[15px]">
                {label}
              </text>
            </g>
          ))}
          {weekly.map((p, i) =>
            i % Math.ceil(n / 6) === 0 || i === n - 1 ? (
              <text key={p.week} x={x(i)} y={H - 12} textAnchor="middle" className="fill-chalk-dim text-[12px]">
                {shortDate(p.week)}
              </text>
            ) : null,
          )}
          {a && active !== null && (
            <line x1={x(active)} x2={x(active)} y1={pad.t} y2={H - pad.b} stroke="var(--color-sun)" strokeWidth="1" />
          )}
          <path
            d={path}
            fill="none"
            stroke="var(--color-chalk)"
            strokeWidth="2.5"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          {weekly.map((p, i) => (
            <circle
              key={p.week}
              cx={x(i)}
              cy={y(p.average)}
              r={i === active ? 6 : 4}
              fill={i === active ? "var(--color-sun)" : "var(--color-chalk)"}
              stroke="var(--color-board)"
              strokeWidth="2"
            />
          ))}
          {n > 0 && (
            <text x={x(n - 1) + 10} y={y(weekly[n - 1].average) - 10} className="chalk fill-chalk text-[22px]">
              {Math.round(weekly[n - 1].average)}
            </text>
          )}
        </svg>
        {a && active !== null && (
          <div
            role="status"
            className="pointer-events-none absolute top-2 rounded-[var(--radius-sheet)] bg-paper px-3 py-2 text-ink shadow-lg"
            style={{ left: `clamp(0px, calc(${(x(active) / W) * 100}% - 4.5rem), calc(100% - 9rem))` }}
          >
            <strong className="block text-xl tabular-nums">{a.average.toFixed(1)}</strong>
            <span className="block text-xs text-ink-soft">{t("school.week", { date: shortDate(a.week) })}</span>
            <span className="block text-xs text-ink-soft">{t("school.weekly.detail", { n: a.rehearsals })}</span>
          </div>
        )}
      </div>
      <details className="mt-3 text-chalk">
        <summary className="cursor-pointer rounded text-sm text-chalk-dim hover:text-chalk">
          {t("school.table")}
        </summary>
        <table className="mt-2 w-full text-left text-sm">
          <thead>
            <tr className="text-chalk-dim">
              <th scope="col" className="py-1 font-medium">
                {t("school.week", { date: "" }).trim()}
              </th>
              <th scope="col" className="py-1 text-right font-medium">
                {t("school.col.average")}
              </th>
              <th scope="col" className="py-1 text-right font-medium">
                {t("school.col.rehearsals")}
              </th>
            </tr>
          </thead>
          <tbody>
            {weekly.map((p) => (
              <tr key={p.week} className="border-t border-board-line">
                <td className="py-1">{shortDate(p.week)}</td>
                <td className="py-1 text-right tabular-nums">{p.average.toFixed(1)}</td>
                <td className="py-1 text-right tabular-nums">{p.rehearsals}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </div>
  );
}
