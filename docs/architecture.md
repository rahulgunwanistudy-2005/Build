# Architecture

```mermaid
flowchart LR
  subgraph Browser["Teacher's browser (Next.js on Vercel)"]
    UI[Board UI and engine panel]
    RTC[agora-rtc-sdk-ng<br/>mic and student audio]
    RTM[agora-rtm and toolkit<br/>live captions and agent state]
    REC[PCM recorder<br/>18 s, 16 kHz segments]
    HELP[Help key<br/>Vietnamese whisper]
  end

  subgraph Agora["Agora Conversational AI Engine"]
    AGENT[Agent<br/>ARES en-US ASR, semantic end of speech<br/>TTS voice per reply]
  end

  subgraph API["FastAPI on Render"]
    TOKEN[Token server<br/>RTC and RTM AccessToken2]
    LLM["/v1/llm/{id}/chat/completions<br/>OpenAI-compatible SSE"]
    DIR[Classroom Director<br/>rule policy]
    AUDIO[Audio scoring<br/>terms, phonemes, language]
    LIFE[Lifeline<br/>vi STT, phrase, en TTS]
    REPORT[Rubric and report]
    DASH[School dashboard]
  end

  CLAUDE[(LLM on Groq free tier<br/>Qwen 3.8 27B lines, lifeline, judge<br/>GPT-OSS 120B lesson packs)]
  AZURE[(Speech: Groq Whisper by default<br/>transcript, language, term clarity<br/>optional Azure: per-sound scores, TTS)]
  DB[(Supabase<br/>Postgres with RLS, Auth)]

  UI -- start, finish --> TOKEN
  TOKEN -- "/join with RTM, custom LLM" --> AGENT
  RTC <--> AGENT
  AGENT -- transcripts, state --> RTM
  AGENT -- teacher turn --> LLM
  LLM --> DIR
  DIR -- who speaks --> CLAUDE
  CLAUDE -- line --> LLM
  LLM -- "voice metadata, then text" --> AGENT
  REC --> AUDIO --> AZURE
  HELP --> LIFE --> AZURE
  LIFE --> CLAUDE
  REPORT --> CLAUDE
  REPORT --> DB
  DASH --> DB
  LLM -. engine events over SSE .-> UI
```

## One student turn

1. The teacher speaks. Agora's ASR transcribes in English and decides the teacher has finished
   (semantic end of speech).
2. Agora calls the backend's custom LLM endpoint with the conversation so far.
3. The Director records the teacher turn and decides, in microseconds, whether a student speaks
   and which one. If nobody should speak, it returns an empty completion and the class stays quiet.
4. Otherwise the first SSE packet carries that student's voice (`tts_params`), and the LLM streams
   the line behind it. The backend times the decision, first token and full line, and pushes them
   to the engine panel.
5. Agora speaks the line in the student's voice, and RTM delivers the caption to the browser.

## The lifeline

Holding Help mutes the teacher's mic in the Agora channel, so the class doesn't hear. A separate
local capture records the Vietnamese whisper. On release: Whisper (or Azure) Vietnamese speech-to-text, then Qwen 3.8
writes the English phrase, which the browser speaks only to the teacher (Azure TTS when configured). The UI shows
each stage's time.

## After the rehearsal

Audio segments have already been scored during the lesson: key-term clarity from the Whisper
transcript (or per-word and per-sound pronunciation with Azure), key-term attempts, pauses, and which language each segment was in. On finish, the LLM judges
whether each answer addressed the student's question, the rubric scores four dimensions, and
three drills are chosen from the weakest terms and sounds. The report, turns and term scores are
saved to Supabase, where the principal dashboard reads them.

See [decisions.md](decisions.md) for why each piece is built this way.
