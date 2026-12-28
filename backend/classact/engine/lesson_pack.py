"""Lesson plan (any language, text/PDF/DOCX) -> EMI prep pack via Claude structured output."""

import hashlib
import io

import structlog
from docx import Document
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from classact.integrations.llm import LLMClient
from classact.models.lesson import LessonInput, LessonPack

log = structlog.get_logger(__name__)

MAX_UPLOAD_BYTES = 8 * 1024 * 1024

SYSTEM = """You prepare Vietnamese subject teachers to teach tomorrow's lesson in English (English-medium instruction, EMI) under Vietnam's Decision 2371.
The lesson plan may be in Vietnamese, English or both. Produce an EMI prep pack in English:
- terms: the 8-14 subject terms the teacher must say in English, with General American IPA between slashes, the Vietnamese term Vietnamese textbooks use, a student-friendly definition and a classroom example sentence.
- stages: the lesson's stages in order with realistic minutes and 3-5 natural classroom English phrases each (instructions, checking understanding, praise, transitions). Phrases must be short and sayable.
- likely_questions: 6-10 questions real Grade 6-9 students ask, spread across the personas: minh (curious 'why'), lan (confused, needs simpler words), khoa (cheeky, off-topic or slips into Vietnamese). Write them as a 12-year-old would say them.
- misconceptions: 3-5 common student misconceptions for this topic with a one-line correction.
Be accurate to the subject. Do not invent content outside the lesson's topic."""


class UnsupportedFile(ValueError):
    pass


def source_hash(lesson: LessonInput) -> str:
    h = hashlib.sha256()
    for part in (lesson.title, lesson.subject, lesson.grade, lesson.text):
        h.update(part.strip().encode())
        h.update(b"\x00")
    return h.hexdigest()[:32]


def extract_text(filename: str, data: bytes) -> str:
    if len(data) > MAX_UPLOAD_BYTES:
        raise UnsupportedFile("file is larger than 8 MB")
    name = filename.lower()
    if name.endswith(".pdf"):
        try:
            reader = PdfReader(io.BytesIO(data))
            text = "\n".join(page.extract_text() or "" for page in reader.pages)
        except PdfReadError as e:
            raise UnsupportedFile(f"could not read PDF: {e}") from e
    elif name.endswith(".docx"):
        try:
            doc = Document(io.BytesIO(data))
        except Exception as e:  # python-docx raises several unrelated types for corrupt files
            raise UnsupportedFile(f"could not read DOCX: {e}") from e
        text = "\n".join(p.text for p in doc.paragraphs)
        for table in doc.tables:
            for row in table.rows:
                text += "\n" + " | ".join(cell.text for cell in row.cells)
    elif name.endswith((".txt", ".md")):
        text = data.decode("utf-8", errors="replace")
    else:
        raise UnsupportedFile("upload a .pdf, .docx, .txt or .md file")
    text = text.strip()
    if len(text) < 20:
        raise UnsupportedFile("the file has no readable text (scanned PDFs are not supported yet)")
    return text


# Models often write non-breaking or Unicode hyphens ("light‑dependent"); plain ASCII keeps term
# matching, speech-recognition keywords and fonts predictable.
_TYPOGRAPHY = str.maketrans({"\u2010": "-", "\u2011": "-", "\u2012": "-", "\u00a0": " ", "\u202f": " "})


def normalize_typography(pack: LessonPack) -> LessonPack:
    return LessonPack.model_validate_json(pack.model_dump_json().translate(_TYPOGRAPHY))


async def build_pack(llm: LLMClient, model: str, lesson: LessonInput) -> LessonPack:
    user = (
        f"Title: {lesson.title}\nSubject: {lesson.subject}\nGrade: {lesson.grade}\n\n"
        f"LESSON PLAN:\n{lesson.text}"
    )
    pack = await llm.structured(model=model, system=SYSTEM, user=user, schema=LessonPack, max_tokens=8000)
    pack = normalize_typography(pack)
    pack.title, pack.subject, pack.grade = lesson.title, lesson.subject, lesson.grade
    log.info("pack.built", title=lesson.title, terms=len(pack.terms), questions=len(pack.likely_questions))
    return pack
