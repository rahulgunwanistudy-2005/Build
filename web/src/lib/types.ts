export type PersonaId = "minh" | "lan" | "khoa";
export type Band = "Ready" | "Nearly" | "Practise";

export interface Term {
  term: string;
  ipa: string;
  vietnamese: string;
  definition: string;
  example: string;
}
export interface Stage {
  name: string;
  minutes: number;
  goal: string;
  phrases: string[];
}
export interface LikelyQuestion {
  persona: PersonaId;
  stage: string;
  question: string;
  answer_hint: string;
}
export interface LessonPack {
  title: string;
  subject: string;
  grade: string;
  summary: string;
  stages: Stage[];
  terms: Term[];
  likely_questions: LikelyQuestion[];
  misconceptions: { misconception: string; correction: string }[];
}
export interface StoredPack {
  lesson_id: string;
  pack: LessonPack;
  source_hash: string;
}

export interface RehearsalStarted {
  rehearsal_id: string;
  channel: string;
  app_id: string;
  teacher_uid: number;
  agent_uid: number;
  rtc_token: string;
  agent_id: string | null;
  voice_mode: string;
}

export interface DirectorDecision {
  speak: boolean;
  persona: PersonaId | null;
  intent: string | null;
  trigger: string;
  reason: string;
  target_term: string | null;
}
export interface TurnMetrics {
  agora_turn_id: number | null;
  decided_ms: number;
  first_token_ms: number | null;
  total_ms: number | null;
  model: string | null;
}
export interface EngineEvent {
  type: "decision" | "utterance" | "metrics" | "stage" | "error";
  rehearsal_id: string;
  at: string;
  decision?: DirectorDecision | null;
  persona?: PersonaId | null;
  text?: string | null;
  metrics?: TurnMetrics | null;
  stage_index?: number | null;
  message?: string | null;
}

export interface LifelineResult {
  heard: string;
  phrase: string;
  audio_mp3_b64: string | null;
  stt_ms: number;
  llm_ms: number;
  tts_ms: number;
  total_ms: number;
}

export interface Phoneme {
  phoneme: string;
  accuracy: number;
}
export interface TermScore {
  term: string;
  attempts: number;
  accuracy: number;
  best: number;
  worst: number;
  weak_phonemes: Phoneme[];
  heard?: string[];
}
export interface DimensionScore {
  key: string;
  label: string;
  score: number;
  weight: number;
  detail: string;
  neutral?: boolean;
}
export interface QuestionOutcome {
  persona: string;
  question: string;
  answer: string | null;
  english_ratio: number | null;
  relevance: number | null;
}
export interface Drill {
  title: string;
  body: string;
  kind: "pronunciation" | "question" | "english" | "delivery";
}
export interface ReadinessReport {
  rubric_version: string;
  overall: number;
  band: Band;
  dimensions: DimensionScore[];
  term_scores: TermScore[];
  terms_clear: number;
  terms_total: number;
  questions_asked: number;
  questions_answered_in_english: number;
  english_ratio: number | null;
  english_source: "audio" | "transcript";
  term_source?: "pronunciation" | "clarity";
  wpm: number | null;
  fillers_per_100: number | null;
  long_pauses: number;
  lifeline_uses: number;
  question_outcomes: QuestionOutcome[];
  drills: Drill[];
}
export interface FinishResponse {
  rehearsal_id: string;
  report: ReadinessReport;
}

export interface DashboardTeacher {
  id: string;
  name: string;
  subject: string;
  latest: number | null;
  band: Band | null;
  english_ratio: number | null;
  rehearsals: number;
  trend: number[];
}
export interface Dashboard {
  school: { id: string; name: string; city: string };
  demo: boolean;
  counts: Record<Band, number>;
  teachers: DashboardTeacher[];
  weekly: { week: string; average: number; rehearsals: number }[];
  hardest_terms: { term: string; accuracy: number; teachers: number }[];
}
