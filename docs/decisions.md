# Decisions log

Each entry says what we chose, what we rejected and why, and whether it has been checked against
the live services. "Verified" means run against real Agora / Anthropic / Azure, not just the fakes.

## D1. Three student voices from one Agora agent

**Choice.** One Conversational AI agent per rehearsal. Its LLM is ClassAct's own
OpenAI-compatible endpoint (`/v1/llm/{rehearsal}/chat/completions`, Agora custom LLM mode). The
first SSE packet of each reply is a `chat.completion.custom_metadata` chunk carrying `tts_params`
for the persona speaking, so Minh, Lan and Khoa each get their own voice from the same agent.

**Rejected.**
- *Three agents in the channel.* Three times the cost, and three independent turn-takers talk over
  each other. Classroom turn-taking is the whole product, so it needs a single owner.
- *Audio-output mode* (the backend returns PCM and does its own TTS). Full control over voices,
  but it adds our own TTS round trip to every student line. It's the fallback if per-reply voice
  switching doesn't hold for the chosen TTS vendor.

**Status.** Verified live on 2026-12-29 on the deployed site, with Chromium using a recorded teacher
as its microphone (`web/scripts/live-voice.mjs`):
1. Per-reply voice switching works: Minh, Lan and Khoa each spoke in their own MiniMax voice from
   one agent.
2. Empty completions keep the class quiet ("teacher is mid-explanation" turns produced no speech).
3. The first voice IDs were guesses and one didn't exist (`English_Sweet_Girl`, agent TTS error
   2054), so Lan's lines were silent. Voices now come from MiniMax's published system list:
   `English_Strong-WilledBoy` (Minh), `English_Soft-spokenGirl` (Lan), `English_SadTeen` (Khoa).
4. Measured per turn: speech recognition about 220 ms, Director decision under 1 ms, first LLM
   token 190-260 ms, voice synthesis 330-470 ms.

The live runs also showed English speech recognition respelling "Khoa" as "Koa". The students'
names are now ASR keywords, and the Director accepts common respellings.

## D2. The Classroom Director is a rule policy; the LLM writes the words

**Choice.** `engine/director.py` decides *whether* a student speaks and *who*, using plain rules:
answer a student by name, greet once, invite questions, follow up on answers, react to a new key
term, ask when the teacher asks, and break long silences. Timing constants: 8 s minimum gap, 18 s
before reacting to a new term, 55 s silence before Khoa goes off-topic, 100 s Khoa cooldown.
The LLM (Qwen 3.8 27B on Groq with thinking off, 200 max tokens; see D9) only writes the chosen student's line.

**Why.** Rehearsal needs predictable pressure. A teacher must be able to finish a sentence
without three students jumping in, and "Khoa heckles about once every couple of minutes" has to
be true every time. Rules make that testable (11 Director tests) and keep the decision in
microseconds, so the only model latency on a turn is the line itself.

**Rejected.** Letting the LLM choose the speaker. That's more natural in theory, but behaviour
drifts between runs, it can't be unit-tested, and it adds a full model call before any audio.

## D3. Realtime ASR is English-only, so English use is measured from the audio

**Choice.** Agora ARES runs `en-US` with the lesson's key terms as keywords and semantic
end-of-speech (400 ms silence, 2.5 s max wait). Separately, the browser records the teacher's mic
in 18 s, 16 kHz segments. With Azure, each segment goes to it twice: once as en-US with pronunciation
assessment (word and phoneme scores) and once as vi-VN recognition. The segment's speaking time is
attributed to Vietnamese only when the vi-VN model is clearly more confident *and* its transcript
looks Vietnamese. The vi-VN model writes English speech as unaccented English words, so a
confident but unaccented transcript counts as English.

**Why.** Semantic end-of-speech only works with a single English or Chinese language, and it's
what makes the students wait for the teacher to finish. Multi-language ARES (en-US + vi-VN)
would turn it off. But an English-only transcript never contains Vietnamese, so an "English
ratio" computed from it would always read close to 100%. An earlier build did exactly that. It
was caught in review and replaced (commit `b877cbb`). The report states its source: "of your
speaking time" from audio, or "of transcribed words (no audio assessed)" when speech is off. With Whisper (D10)
one call per segment detects the language instead.

**Limits.** Attribution is per 18 s segment, so a short Vietnamese aside inside an English
segment is missed. The thresholds (0.05 confidence margin, 40% Vietnamese-looking words) are
first guesses that need tuning on real recordings.

## D4. FastAPI backend, separate from Next.js

**Choice.** Python FastAPI on Render; Next.js on Vercel only renders the UI.

**Why.** The custom LLM endpoint must hold a streaming response open while the LLM streams, and
Agora calls it from its own servers, so it needs a stable public HTTPS host with no serverless
cold-start or duration cap. Python also has the most direct path to the audio work (WAV handling,
Azure REST, alignment). Dependency injection (`deps.Container`) lets every test run on fakes.

## D5. Live rehearsal state stays in memory, results go to Postgres

**Choice.** A rehearsal in progress (turns, Director state, audio summary) lives in process
memory (`engine/store.py`), with a lock per rehearsal. On finish, the report, turns and term
scores are written to Supabase, and the memory is dropped.

**Why.** The Director runs on every utterance, and a database round trip there is pure latency.
A rehearsal lasts about 10 minutes and is worthless half-finished. **Trade-off:** a backend
restart loses rehearsals in progress, and the API must run as one instance. That's fine at demo
scale; Redis is the next step.

## D6. Lesson packs are structured output, cached by content hash

**Choice.** The pack model (GPT-OSS 120B on Groq, see D9) turns the lesson plan into a typed `LessonPack` (terms with IPA,
phrases per stage, likely questions, misconceptions) via structured output. Packs are keyed by a
SHA-256 of the normalised input, so re-uploading the same plan returns instantly and costs nothing.

## D7. ClassAct's own rubric, versioned

**Choice.** `engine/rubric.py` (`classact-emi-rubric/1.0`) weights key terms 35, answering student
questions in English 25, English use 20 and delivery 20. Bands: Ready ≥ 80, Nearly ≥ 60,
Practise below 60, using the whole-number score shown to the teacher. Every report carries the
rubric version.

**Honesty.** This is ClassAct's own rubric, *inspired by* Decision 2371/QĐ-TTg. It is not an
official MoET standard, and the app says so on every report.

## D8. Security model

- Browsers only read from Supabase. Row Level Security limits a teacher to their own rows and a
  principal to their own school; every write goes through the backend's service role. Policies
  are tested on plain Postgres (`supabase/tests/rls.sql`), including a principal from another
  school seeing nothing.
- The custom LLM endpoint checks a shared bearer secret in constant time. An unknown rehearsal id
  gets a silent completion, not an error, so Agora never reads out an error message.
- Supabase tokens are verified with the legacy HS256 secret or the project's JWKS (ES256/RS256).
- Rate limits on lesson generation, the lifeline and the demo dashboard; timeouts on every
  external call; JSON structured logs.
- Reports are readable by anyone holding their id (16 random hex characters), so a teacher can
  share a link. That suits a demo; signed-in-only reports are a small change.

## D9. Free open-weight models on Groq by default; Claude optional

**Choice.** Every LLM call goes through one interface (`integrations/llm.py`). By default it's
served by Groq's free tier through its OpenAI-compatible API (`integrations/openai_compat.py`):
- **Qwen 3.8 27B** (`qwen/qwen3.8-27b`, thinking switched off) writes student lines, lifeline
  phrases and judges answers. Measured on the free tier: first token in about 260 ms, against
  300-600 ms for GPT-OSS with low reasoning. (Llama 3.3 70B, the first choice, has been retired
  from Groq.)
- **GPT-OSS 120B** (`openai/gpt-oss-120b`) builds lesson packs with strict JSON-schema decoding. If
  strict mode rejects the schema, the adapter falls back to JSON mode and validates the reply itself.

Setting `LLM_PROVIDER=anthropic` switches back to Claude with no engine changes.

**Why.** The project should run at zero cost for a hackathon demo and for teachers trying it.
Groq is free with a sign-up, needs no card, and is among the fastest hosts for first-token latency,
which is what a live classroom turn waits on.

**Trade-offs.** Free-tier rate limits are per minute and per day, so a busy demo can be throttled.
A throttled student turn stays silent and the engine panel shows the error, rather than failing the
rehearsal. A 27B model is less nuanced than a frontier model at staying in character. Packs are
cached by content hash, so each lesson plan costs one pack call.

## D10. Free speech on Groq Whisper by default; Azure optional for per-sound scores

**Choice.** `SPEECH_PROVIDER=auto` uses Azure AI Speech when its key is set, and otherwise Groq's
free Whisper endpoint on the same `GROQ_API_KEY` as the LLM (`integrations/whisper.py`):
- Each lesson segment is transcribed once by `whisper-large-v3-turbo` with no language hint.
  Whisper's detected language, checked against Vietnamese-looking words in the transcript, decides
  whether the segment's speaking time counts as English or Vietnamese.
- Key terms are scored by **clarity**: how closely the transcript matches the term, compared by
  sound-alike spelling (`engine/alignment.py`). Heard exactly scores 100. A near miss such as
  "chlorofil" counts as an attempt with a lower score, and the report shows what was heard.
  Terms under six letters must match exactly, so "night" is never taken for "light".
- The lifeline whisper goes to `whisper-large-v3` with the language pinned to Vietnamese, and the
  browser's own speech synthesis reads the English phrase on the teacher's device only.

**Why.** Azure needs an Azure subscription, which needs card verification or a student account.
Whisper is free with the Groq key the project already uses, so the whole product runs with
three free accounts (Agora, Groq, Supabase).

**Trade-offs.** Whisper gives no per-sound scores, so the report's "Weakest sounds" column
becomes "Heard as" and a note says per-sound scores need Azure. Clarity measures whether speech
recognition understood the term, which is close to, but not the same as, correct pronunciation:
Whisper is tolerant of accents, so clarity runs higher than Azure's accuracy for the same speech.
The rubric version is unchanged because the weights are, but the two sources are labelled in
every report (`term_source`) and should not be compared directly.

## D11. The principal dashboard reads as the principal

**Choice.** `/v1/school/dashboard` queries Supabase with the public anon key and the principal's
own access token, not the service role. Row Level Security then decides what comes back, so the
backend can't leak another school's data even if its own filter had a bug. The service-role key
is used only to write new rehearsals.

**Why.** Defence in depth, and the deployed app's sign-in and dashboard work without the most
powerful key being present.
