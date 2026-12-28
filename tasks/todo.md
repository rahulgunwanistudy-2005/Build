## Task: ClassAct, Agora Edtech Sprint (HCM) submission
## Goal: a deployed EMI rehearsal coach where a teacher rehearses tomorrow's lesson to three AI students over a real Agora voice agent, gets a readiness report, and a principal sees school readiness; plus video, deck and Devpost page.

### Architecture
- `backend/` FastAPI (Python 3.12, async, pydantic v2) on Render. Agora calls back into it.
  - `api/` routes, `engine/` director, personas, pack builder, rubric, lifeline, SSE, `integrations/` Agora, Anthropic, Azure Speech, Supabase, `models/`, `tests/`.
- `web/` Next.js App Router, TS strict, Tailwind, agora-rtc-sdk-ng + agora-rtm + agent toolkit. Vercel.
- `supabase/` migrations, RLS, seed (about 30 teachers).
- One Agora agent, custom LLM = Classroom Director. Per-persona voice via first-packet `tts_params` metadata (spike). Fallback: 3 agents or one voice.

### Steps
- [ ] S1 token server (RTC+RTM AccessToken2) + tests
- [ ] S1 Agora REST adapter (/join, /leave, Basic auth, enable_rtm, data_channel rtm)
- [ ] S1 Anthropic adapter + OpenAI SSE translation + contract test
- [ ] S1 Director (decide speak/silent, persona, question) + unit tests
- [ ] S1 lesson pack builder (structured output, cache) + PDF/DOCX text extraction
- [ ] S1 web: landing, upload + pack, live room with captions, basic report
- [ ] S1 deploy backend (Render) + web (Vercel); rough video + skeleton deck
- [ ] S2 three-voice spike, record in docs/decisions.md
- [ ] S2 pronunciation: client WAV segments -> Azure pronunciation assessment -> term scores
- [ ] S2 whisper lifeline: vi-VN STT -> Claude phrase -> Azure TTS, local playback, latency shown
- [ ] S2 rubric v1 + full readiness report
- [ ] S3 Supabase schema, RLS, auth, seed; principal dashboard
- [ ] S3 engine panel (latency, persona reason, agent state)
- [ ] S3 bilingual UI, a11y, design critique + accessibility review fixes
- [ ] S3 CI (lint, types, tests), Playwright e2e with fake adapters
- [ ] S4 final video, deck PDF, README judge map, Devpost page

### Risks / open questions
- Does `tts_params` metadata switch voice per response for managed MiniMax and for Azure TTS? (spike)
- Is an empty completion truly silent? (spike)
- Agora sessions run in the US region; latency from VN/India unverified. Measure.
- Accented English through ARES; use keyword biasing with lesson terms.
- Free tier 300 ConvoAI minutes; budget test sessions.
- Render free instances sleep; keep warm before demos.

### Done criteria
- [ ] Live URL works end to end with a real voice rehearsal
- [ ] Error paths handled, timeouts on every external call, rate limits on public endpoints
- [ ] CI green: ruff, mypy, pytest, tsc, eslint, playwright
- [ ] Self-reviewed
- [ ] Video, deck, Devpost submitted (user presses Submit)

### Review
(filled after completion)
