"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { rememberRehearsal } from "@/lib/mine";
import { api, ApiError } from "@/lib/api";
import { PcmRecorder } from "@/lib/pcm-recorder";
import type {
  DirectorDecision,
  EngineEvent,
  LifelineResult,
  PersonaId,
  RehearsalStarted,
  TurnMetrics,
} from "@/lib/types";

export type Phase = "idle" | "starting" | "live" | "ending" | "error";
export type AgentState = "idle" | "listening" | "thinking" | "speaking" | "silent";
export type Caption = { key: string; speaker: "teacher" | PersonaId; text: string; final: boolean };
export type DecisionLog = DirectorDecision & { at: string; metrics?: TurnMetrics };
export type AgoraMetric = { type: string; name: string; value: number; at: number };
export type LifelineState =
  | { status: "idle" }
  | { status: "listening" }
  | { status: "thinking" }
  | { status: "done"; result: LifelineResult }
  | { status: "error"; message: string };

type Cleanup = () => unknown;

// Letters only: Agora's transcript drops spaces after punctuation ("morning,teacher!I"), while
// the Director's text keeps them, so spacing and punctuation must not affect the match.
function similar(a: string, b: string): boolean {
  const norm = (s: string) => s.toLowerCase().replace(/[^a-z0-9à-ỹ]/gi, "");
  const x = norm(a);
  const y = norm(b);
  if (!x || !y) return false;
  const n = Math.min(14, x.length, y.length);
  return x.slice(0, n) === y.slice(0, n);
}

/** Restores the space Agora's transcript drops after sentence punctuation. */
export function tidyCaption(text: string): string {
  return text.replace(/([.!?,;:])(?=[A-Za-zÀ-ỹ])/g, "$1 ");
}

export function useRehearsal(lessonId: string) {
  const [phase, setPhase] = useState<Phase>("idle");
  const [error, setError] = useState<string | null>(null);
  const [session, setSession] = useState<RehearsalStarted | null>(null);
  const [captions, setCaptions] = useState<Caption[]>([]);
  const [agentState, setAgentState] = useState<AgentState>("idle");
  const [speaking, setSpeaking] = useState<PersonaId | null>(null);
  const [decisions, setDecisions] = useState<DecisionLog[]>([]);
  const [agoraMetrics, setAgoraMetrics] = useState<AgoraMetric[]>([]);
  const [stageIndex, setStageIndex] = useState(0);
  const [level, setLevel] = useState(0);
  const [muted, setMuted] = useState(false);
  const [lifeline, setLifeline] = useState<LifelineState>({ status: "idle" });

  const cleanups = useRef<Cleanup[]>([]);
  const recorder = useRef<PcmRecorder | null>(null);
  const micTrack = useRef<{ setMuted: (m: boolean) => Promise<void> } | null>(null);
  const uploads = useRef<Promise<unknown>[]>([]);
  const utterances = useRef<{ persona: PersonaId; text: string }[]>([]);
  const pendingPersona = useRef<PersonaId | null>(null);
  // A caption's speaker, fixed once known, so later events never relabel earlier lines.
  const captionPersona = useRef(new Map<string, PersonaId>());
  const rehearsalId = useRef<string | null>(null);

  const teardown = useCallback(async () => {
    const fns = cleanups.current.splice(0).reverse();
    for (const fn of fns) {
      try {
        await fn();
      } catch {
        /* best effort: resources may already be gone */
      }
    }
  }, []);

  useEffect(() => () => void teardown(), [teardown]);

  const personaFor = useCallback((key: string, text: string, final: boolean): PersonaId => {
    const known = captionPersona.current.get(key);
    if (known) return known;
    const hit = [...utterances.current].reverse().find((u) => similar(u.text, text));
    const persona = hit?.persona ?? pendingPersona.current ?? "minh";
    if (hit || final) captionPersona.current.set(key, persona);
    return persona;
  }, []);

  const start = useCallback(async () => {
    setPhase("starting");
    setError(null);
    try {
      const started = await api.startRehearsal(lessonId);
      rehearsalId.current = started.rehearsal_id;
      setSession(started);

      // Engine events from the Classroom Director (our backend) over SSE.
      const es = new EventSource(api.eventsUrl(started.rehearsal_id));
      const onEvent = (e: MessageEvent<string>) => {
        const ev = JSON.parse(e.data) as EngineEvent;
        if (ev.type === "decision" && ev.decision) {
          const d = ev.decision;
          if (d.speak && d.persona) pendingPersona.current = d.persona;
          setDecisions((xs) => [{ ...d, at: ev.at }, ...xs].slice(0, 40));
        } else if (ev.type === "utterance" && ev.persona && ev.text) {
          utterances.current.push({ persona: ev.persona, text: ev.text });
        } else if (ev.type === "metrics" && ev.metrics) {
          const m = ev.metrics;
          setDecisions((xs) => (xs.length ? [{ ...xs[0], metrics: m }, ...xs.slice(1)] : xs));
        } else if (ev.type === "stage" && typeof ev.stage_index === "number") {
          setStageIndex(ev.stage_index);
        }
      };
      for (const t of ["decision", "utterance", "metrics", "stage", "error"]) es.addEventListener(t, onEvent);
      cleanups.current.push(() => es.close());

      // Local recorder: pronunciation segments + lifeline whispers.
      const rec = new PcmRecorder((seg) => {
        uploads.current.push(api.uploadAudio(started.rehearsal_id, seg.wav, seg.offsetMs).catch(() => null));
      });
      await rec.start();
      recorder.current = rec;
      cleanups.current.push(() => rec.stop());
      let raf = 0;
      const tick = () => {
        setLevel(rec.getLevel());
        raf = requestAnimationFrame(tick);
      };
      raf = requestAnimationFrame(tick);
      cleanups.current.push(() => cancelAnimationFrame(raf));

      // Agora RTC + RTM + Conversational AI toolkit.
      const [{ default: AgoraRTC }, { default: AgoraRTM }, toolkit] = await Promise.all([
        import("agora-rtc-sdk-ng"),
        import("agora-rtm"),
        import("agora-agent-client-toolkit"),
      ]);
      AgoraRTC.setLogLevel(3);
      const rtc = AgoraRTC.createClient({ mode: "rtc", codec: "vp8" });
      const rtm = new AgoraRTM.RTM(started.app_id, String(started.teacher_uid));
      await rtm.login({ token: started.rtc_token });
      cleanups.current.push(() => rtm.logout());
      await rtm.subscribe(started.channel);

      const ai = await toolkit.AgoraVoiceAI.init({
        rtcEngine: rtc,
        rtmEngine: rtm,
        renderMode: toolkit.TranscriptHelperMode.TEXT,
      });
      cleanups.current.push(() => ai.destroy());
      const E = toolkit.AgoraVoiceAIEvents;

      ai.on(E.TRANSCRIPT_UPDATED, (items) => {
        setCaptions(
          items.map((it) => {
            const isAgent = it.uid === String(started.agent_uid);
            const key = `${it.uid}-${it.turn_id}`;
            const final = it.status !== toolkit.TurnStatus.IN_PROGRESS;
            return {
              key,
              speaker: isAgent ? personaFor(key, it.text, final) : "teacher",
              text: tidyCaption(it.text),
              final,
            };
          }),
        );
      });
      ai.on(E.AGENT_STATE_CHANGED, (_uid, ev) => {
        const s = String(ev.state) as AgentState;
        setAgentState(s);
        if (s === "speaking") setSpeaking(pendingPersona.current);
        else setSpeaking(null);
      });
      ai.on(E.AGENT_METRICS, (_uid, m) => {
        setAgoraMetrics((xs) =>
          [{ type: String(m.type), name: m.name, value: m.value, at: m.timestamp }, ...xs].slice(0, 30),
        );
      });
      ai.on(E.AGENT_ERROR, (_uid, err) => {
        setDecisions((xs) => [
          {
            speak: false,
            persona: null,
            intent: null,
            trigger: "none",
            reason: `agent ${err.type} error ${err.code}: ${err.message}`,
            target_term: null,
            at: new Date().toISOString(),
          },
          ...xs,
        ]);
      });

      rtc.on("user-published", async (user, mediaType) => {
        await rtc.subscribe(user, mediaType);
        if (mediaType === "audio") user.audioTrack?.play();
      });

      await rtc.join(started.app_id, started.channel, started.rtc_token, started.teacher_uid);
      cleanups.current.push(() => rtc.leave());
      const mic = await AgoraRTC.createMicrophoneAudioTrack({ AEC: true, ANS: true, AGC: true });
      micTrack.current = mic;
      cleanups.current.push(() => mic.close());
      await rtc.publish([mic]);
      ai.subscribeMessage(started.channel);
      cleanups.current.push(() => ai.unsubscribe());

      await api.startAgent(started.rehearsal_id);
      setPhase("live");
    } catch (e) {
      await teardown();
      const message =
        e instanceof DOMException && e.name === "NotAllowedError"
          ? "mic-denied"
          : e instanceof ApiError
            ? e.message
            : e instanceof Error
              ? e.message
              : String(e);
      setError(message);
      setPhase("error");
    }
  }, [lessonId, personaFor, teardown]);

  const toggleMute = useCallback(async () => {
    const next = !muted;
    await micTrack.current?.setMuted(next);
    setMuted(next);
  }, [muted]);

  const changeStage = useCallback(async (index: number) => {
    setStageIndex(index);
    if (rehearsalId.current) await api.setStage(rehearsalId.current, index).catch(() => null);
  }, []);

  const helpDown = useCallback(async () => {
    if (!recorder.current || lifeline.status === "listening") return;
    await micTrack.current?.setMuted(true);
    recorder.current.beginWhisper();
    setLifeline({ status: "listening" });
  }, [lifeline.status]);

  const helpUp = useCallback(async () => {
    if (!recorder.current || lifeline.status !== "listening") return;
    const wav = recorder.current.endWhisper();
    await micTrack.current?.setMuted(muted);
    if (!wav || !rehearsalId.current) {
      setLifeline({ status: "idle" });
      return;
    }
    setLifeline({ status: "thinking" });
    try {
      const result = await api.lifeline(rehearsalId.current, { wav });
      setLifeline({ status: "done", result });
      if (result.audio_mp3_b64) {
        const audio = new Audio(`data:audio/mpeg;base64,${result.audio_mp3_b64}`);
        await audio.play().catch(() => null);
      } else if ("speechSynthesis" in window) {
        // No server voice (Groq speech): the browser reads the phrase, only on this device.
        const u = new SpeechSynthesisUtterance(result.phrase);
        u.lang = "en-US";
        u.rate = 0.95;
        const voices = window.speechSynthesis.getVoices().filter((v) => v.lang.startsWith("en"));
        u.voice = voices.find((v) => /natural|neural|google/i.test(v.name)) ?? voices[0] ?? null;
        window.speechSynthesis.speak(u);
      }
    } catch (e) {
      setLifeline({ status: "error", message: e instanceof Error ? e.message : String(e) });
    }
  }, [lifeline.status, muted]);

  const finish = useCallback(async (): Promise<string | null> => {
    const id = rehearsalId.current;
    if (!id) return null;
    setPhase("ending");
    recorder.current?.flush();
    await Promise.allSettled(uploads.current);
    await teardown();
    try {
      await api.finish(id);
      rememberRehearsal(id);
      return id;
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setPhase("error");
      return null;
    }
  }, [teardown]);

  return {
    phase,
    error,
    session,
    captions,
    agentState,
    speaking,
    decisions,
    agoraMetrics,
    stageIndex,
    level,
    muted,
    lifeline,
    start,
    finish,
    toggleMute,
    changeStage,
    helpDown,
    helpUp,
  };
}
