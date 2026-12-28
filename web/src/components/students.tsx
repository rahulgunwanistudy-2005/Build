import type { PersonaId } from "@/lib/types";

export const STUDENTS: { id: PersonaId; name: string; initial: string; tone: string }[] = [
  { id: "minh", name: "Minh", initial: "M", tone: "#f2c94c" },
  { id: "lan", name: "Lan", initial: "L", tone: "#9fd3c7" },
  { id: "khoa", name: "Khoa", initial: "K", tone: "#f4a3a0" },
];

export function studentName(id: string | null | undefined): string {
  return STUDENTS.find((s) => s.id === id)?.name ?? "Student";
}

/** A chalk-drawn desk with the student's initial. */
export function StudentDesk({
  id,
  speaking = false,
  size = "md",
  caption,
}: {
  id: PersonaId;
  speaking?: boolean;
  size?: "sm" | "md" | "lg";
  caption?: string;
}) {
  const s = STUDENTS.find((x) => x.id === id)!;
  const dim = size === "lg" ? "h-24 w-24 text-5xl" : size === "sm" ? "h-12 w-12 text-2xl" : "h-16 w-16 text-3xl";
  return (
    <figure className="flex flex-col items-center gap-2" aria-label={`${s.name}${speaking ? ", speaking" : ""}`}>
      <div
        className={`chalk relative grid ${dim} place-items-center rounded-full border-2 transition-[transform,background-color] duration-200 ${
          speaking ? "speaking-ring scale-105" : ""
        }`}
        style={{
          borderColor: s.tone,
          color: speaking ? "var(--color-board-deep)" : s.tone,
          backgroundColor: speaking ? s.tone : "transparent",
        }}
      >
        <span aria-hidden>{s.initial}</span>
      </div>
      <figcaption className="text-center">
        <span className="chalk block text-xl leading-none text-chalk">{s.name}</span>
        {caption && <span className="mt-1 block max-w-[12rem] text-xs text-chalk-dim">{caption}</span>}
      </figcaption>
      <svg aria-hidden viewBox="0 0 80 10" className="w-20 text-chalk-dim/60">
        <path d="M2 6 Q40 2 78 6" stroke="currentColor" strokeWidth="2" fill="none" strokeLinecap="round" />
      </svg>
    </figure>
  );
}
