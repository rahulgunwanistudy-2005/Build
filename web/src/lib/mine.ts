// Rehearsals finished on this device, so the demo school view can include the visitor's own row.
const KEY = "classact.mine";
const MAX = 12;

export function myRehearsals(): string[] {
  if (typeof window === "undefined") return [];
  try {
    const parsed: unknown = JSON.parse(window.localStorage.getItem(KEY) ?? "[]");
    return Array.isArray(parsed) ? parsed.filter((x): x is string => typeof x === "string").slice(-MAX) : [];
  } catch {
    return [];
  }
}

export function rememberRehearsal(id: string): void {
  if (typeof window === "undefined") return;
  const next = [...myRehearsals().filter((x) => x !== id), id].slice(-MAX);
  window.localStorage.setItem(KEY, JSON.stringify(next));
}
