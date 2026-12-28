"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useId, useState, type FormEvent } from "react";
import { Button, ErrorNote, Sheet } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";

const input =
  "mt-2 block w-full rounded-[var(--radius-sheet)] border border-ink/15 bg-paper px-3 py-2.5 text-base font-normal focus-visible:border-violet";

export function LoginForm() {
  const { t } = useI18n();
  const { signIn, configured } = useAuth();
  const router = useRouter();
  const ids = { email: useId(), password: useId() };
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const failure = await signIn(email.trim(), password);
    setBusy(false);
    if (failure) setError(t("login.error"));
    else router.push("/school");
  }

  return (
    <div className="notebook margin-rule min-h-[calc(100dvh-57px)]">
      <div className="mx-auto max-w-md px-5 py-16">
        <h1 className="text-4xl font-extrabold tracking-tight">{t("login.title")}</h1>
        <Sheet className="mt-8 p-6 sm:p-8">
          {!configured ? (
            <div className="space-y-4">
              <p className="text-ink-soft">{t("login.unconfigured")}</p>
              <Link href="/school" className="font-semibold text-violet underline decoration-2 underline-offset-4">
                {t("login.demo.open")}
              </Link>
            </div>
          ) : (
            <form onSubmit={onSubmit} className="space-y-5" aria-busy={busy}>
              <label htmlFor={ids.email} className="block text-sm font-semibold">
                {t("login.email")}
                <input
                  id={ids.email}
                  type="email"
                  autoComplete="username"
                  required
                  className={input}
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                />
              </label>
              <label htmlFor={ids.password} className="block text-sm font-semibold">
                {t("login.password")}
                <input
                  id={ids.password}
                  type="password"
                  autoComplete="current-password"
                  required
                  className={input}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
              </label>
              {error && <ErrorNote>{error}</ErrorNote>}
              <Button type="submit" disabled={busy} className="w-full">
                {t("login.submit")}
              </Button>
              <p className="text-sm text-ink-soft">{t("login.demo")}</p>
            </form>
          )}
        </Sheet>
      </div>
    </div>
  );
}
