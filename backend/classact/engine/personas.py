"""The AI class. Voices are chosen so the three students are distinguishable by ear."""

from dataclasses import dataclass

from classact.models.lesson import PersonaId


@dataclass(frozen=True)
class Persona:
    id: PersonaId
    name: str
    trait: str
    style: str
    azure_voice: str
    minimax_voice: str


PERSONAS: dict[PersonaId, Persona] = {
    "minh": Persona(
        id="minh",
        name="Minh",
        trait="keen and curious; always wants to know WHY or HOW something works",
        style=(
            "Eager, quick, polite. Asks one sharp 'why' or 'what if' question that pushes the idea further. "
            "Sometimes connects it to everyday life in Vietnam."
        ),
        azure_voice="en-US-AnaNeural",
        minimax_voice="English_Strong-WilledBoy",
    ),
    "lan": Persona(
        id="lan",
        name="Lan",
        trait="shy and confused; lost the thread and needs a simpler explanation",
        style=(
            "Hesitant, short sentences, a little apologetic. Asks the teacher to repeat or explain more simply, "
            "or says which word she did not understand. Never sarcastic."
        ),
        azure_voice="en-GB-MaisieNeural",
        minimax_voice="English_Soft-spokenGirl",
    ),
    "khoa": Persona(
        id="khoa",
        name="Khoa",
        trait="cheeky class joker; drifts off-topic or slips into Vietnamese",
        style=(
            "Playful, cheeky but harmless. Makes a joke, asks an off-topic question loosely linked to the lesson "
            "(football, games, food, phones), or slips a short Vietnamese phrase into English, testing whether "
            "the teacher keeps the class in English."
        ),
        azure_voice="en-US-RogerNeural",
        minimax_voice="English_SadTeen",
    ),
}


def tts_params_for(persona: Persona, vendor: str) -> dict[str, object]:
    if vendor == "microsoft":
        return {"voice_name": persona.azure_voice}
    return {"voice_setting": {"voice_id": persona.minimax_voice}}
