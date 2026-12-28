from typing import Literal

from pydantic import BaseModel, Field

PersonaId = Literal["minh", "lan", "khoa"]


class LessonInput(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    subject: str = Field(default="Science", max_length=80)
    grade: str = Field(default="Grade 7", max_length=40)
    text: str = Field(min_length=20, max_length=40_000)


class Term(BaseModel):
    term: str = Field(description="English subject term as the teacher will say it")
    ipa: str = Field(description="IPA transcription, General American, between slashes")
    vietnamese: str = Field(description="Vietnamese equivalent used in Vietnamese schools")
    definition: str = Field(description="One-sentence student-friendly definition in English")
    example: str = Field(description="One sentence using the term the way a teacher would in class")


class Stage(BaseModel):
    name: str = Field(description="Lesson stage, e.g. Warm-up, Presentation, Practice, Check, Wrap-up")
    minutes: int = Field(ge=1, le=60)
    goal: str
    phrases: list[str] = Field(description="3-5 classroom English phrases a teacher can say in this stage")


class LikelyQuestion(BaseModel):
    persona: PersonaId = Field(description="minh=curious why-asker, lan=confused, khoa=cheeky/off-topic")
    stage: str
    question: str = Field(description="What the student would actually say, in short spoken English")
    answer_hint: str = Field(description="One-line hint for a good teacher answer")


class Misconception(BaseModel):
    misconception: str
    correction: str


class LessonPack(BaseModel):
    # Copied from the teacher's input after generation, so a reply that leaves them out still parses.
    title: str = ""
    subject: str = ""
    grade: str = ""
    summary: str = Field(description="Two sentences: what students learn in this lesson")
    stages: list[Stage]
    terms: list[Term]
    likely_questions: list[LikelyQuestion]
    misconceptions: list[Misconception]


class StoredPack(BaseModel):
    lesson_id: str
    pack: LessonPack
    source_hash: str
