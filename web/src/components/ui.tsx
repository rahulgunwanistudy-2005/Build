import type { ButtonHTMLAttributes, ReactNode } from "react";

type Variant = "primary" | "chalk" | "quiet";

export function Button({
  variant = "primary",
  className = "",
  children,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant }) {
  const styles: Record<Variant, string> = {
    primary:
      "bg-violet text-paper shadow-[0_3px_0_0_#2e1b52] hover:-translate-y-0.5 active:translate-y-0.5 active:shadow-none",
    chalk: "border-2 border-chalk/70 text-chalk hover:bg-board-line",
    quiet: "text-violet underline decoration-grid decoration-2 underline-offset-[6px] hover:decoration-violet",
  };
  return (
    <button
      {...props}
      className={`inline-flex items-center justify-center gap-2 rounded-[var(--radius-key)] px-5 py-3 font-semibold transition-[transform,background-color] disabled:cursor-not-allowed disabled:opacity-50 ${styles[variant]} ${className}`}
    >
      {children}
    </button>
  );
}

export function Sheet({ children, className = "" }: { children: ReactNode; className?: string }) {
  return (
    <div
      className={`rounded-[var(--radius-sheet)] bg-paper shadow-[0_1px_0_0_var(--color-grid),0_12px_30px_-22px_rgb(29_27_36/0.45)] ${className}`}
    >
      {children}
    </div>
  );
}

export function ErrorNote({ children }: { children: ReactNode }) {
  return (
    <p role="alert" className="border-l-4 border-redpen bg-paper px-4 py-3 text-sm text-redpen">
      {children}
    </p>
  );
}

export function speak(text: string, lang = "en-US") {
  if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
  window.speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.lang = lang;
  u.rate = 0.85;
  window.speechSynthesis.speak(u);
}
