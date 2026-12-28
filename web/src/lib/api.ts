import type { Dashboard, FinishResponse, LifelineResult, RehearsalStarted, StoredPack } from "./types";

// A bare host (as Render's fromService gives) means https://host.
const RAW_API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "");
export const API_URL = RAW_API_URL.includes("://") ? RAW_API_URL : `https://${RAW_API_URL}`;

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

async function request<T>(
  path: string,
  init: RequestInit & { token?: string | null; timeoutMs?: number } = {},
): Promise<T> {
  const { token, timeoutMs = 60_000, headers, ...rest } = init;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const res = await fetch(`${API_URL}${path}`, {
      ...rest,
      signal: controller.signal,
      headers: {
        ...(rest.body && !(rest.body instanceof FormData) ? { "Content-Type": "application/json" } : {}),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...headers,
      },
    });
    if (!res.ok) {
      let detail = res.statusText;
      try {
        const body = (await res.json()) as { detail?: unknown };
        if (typeof body.detail === "string") detail = body.detail;
        else if (Array.isArray(body.detail)) detail = "Please check the form fields.";
      } catch {
        /* non-JSON error body */
      }
      throw new ApiError(detail, res.status);
    }
    return (await res.json()) as T;
  } catch (e) {
    if (e instanceof DOMException && e.name === "AbortError") throw new ApiError("The request timed out.", 408);
    if (e instanceof TypeError) throw new ApiError("Cannot reach the ClassAct server.", 0);
    throw e;
  } finally {
    clearTimeout(timer);
  }
}

export const api = {
  createLesson: (body: { title: string; subject: string; grade: string; text: string }, token?: string | null) =>
    request<StoredPack>("/v1/lessons", { method: "POST", body: JSON.stringify(body), token, timeoutMs: 120_000 }),

  uploadLesson: (form: FormData, token?: string | null) =>
    request<StoredPack>("/v1/lessons/upload", { method: "POST", body: form, token, timeoutMs: 120_000 }),

  getLesson: (id: string) => request<StoredPack>(`/v1/lessons/${encodeURIComponent(id)}`),

  startRehearsal: (lessonId: string, token?: string | null) =>
    request<RehearsalStarted>("/v1/rehearsals", {
      method: "POST",
      body: JSON.stringify({ lesson_id: lessonId }),
      token,
      timeoutMs: 30_000,
    }),

  startAgent: (id: string) =>
    request<{ agent_id: string }>(`/v1/rehearsals/${id}/agent`, { method: "POST", timeoutMs: 30_000 }),

  setStage: (id: string, index: number) =>
    request<{ stage_index: number }>(`/v1/rehearsals/${id}/stage`, { method: "POST", body: JSON.stringify({ index }) }),

  uploadAudio: (id: string, wav: Blob, offsetMs: number) => {
    const form = new FormData();
    form.append("file", wav, "segment.wav");
    return request<{ assessed: boolean }>(`/v1/rehearsals/${id}/audio?offset_ms=${Math.round(offsetMs)}`, {
      method: "POST",
      body: form,
      timeoutMs: 45_000,
    });
  },

  lifeline: (id: string, input: { wav?: Blob; text?: string }) => {
    const form = new FormData();
    if (input.wav) form.append("file", input.wav, "whisper.wav");
    if (input.text) form.append("text", input.text);
    return request<LifelineResult>(`/v1/rehearsals/${id}/lifeline`, { method: "POST", body: form, timeoutMs: 15_000 });
  },

  finish: (id: string) => request<FinishResponse>(`/v1/rehearsals/${id}/finish`, { method: "POST", timeoutMs: 90_000 }),

  getReport: (id: string) => request<FinishResponse>(`/v1/rehearsals/${encodeURIComponent(id)}`),

  dashboard: (token?: string | null) => request<Dashboard>("/v1/school/dashboard", { token }),

  demoDashboard: (mine: string[]) =>
    request<Dashboard>(`/v1/school/demo${mine.length ? `?mine=${mine.map(encodeURIComponent).join(",")}` : ""}`),

  eventsUrl: (id: string) => `${API_URL}/v1/rehearsals/${id}/events`,
};
