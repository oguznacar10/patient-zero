"""Live patient face: an Anam avatar that talks to the ElevenLabs agent by itself (Anam direct mode).

The server mints a short-lived Anam session token that carries the ElevenLabs signed URL and the per-talk overrides;
the browser only gets that token. Keys come from the environment only."""
import os
import threading

from . import tts
from .patient import instructions

KEYS = ("ANAM_API_KEY", "ELEVENLABS_API_KEY", "ELEVENLABS_AGENT_ID")
EL_SIGNED_URL = "https://api.elevenlabs.io/v1/convai/conversation/get-signed-url"
ANAM_TOKEN_URL = "https://api.anam.ai/v1/auth/session-token"
AVATAR_MODEL = "cara-4.1-express"
MAX_MINTS = 40

# Case id to Anam avatar id. tobias_huber is left out on purpose: his companion needs a second voice, so he uses the voice-only engine.
AVATARS = {"felix_schroeder": "97abdc6a-24df-4f31-ba4b-666a5093d513", "gerd_brandl": "a335638e-1077-458d-84f1-05870805a531",
           "helga_wimmer": "aebb5261-8746-4fad-a107-edaebd6b109f", "jonas_becker": "2ddfd600-7cfe-4b81-8c61-bea762f9b3b0",
           "markus_vogel": "9f13a9a3-b1e7-4791-b026-3b5f233adca9", "monika_seidl": "b2ffda71-0362-4ab4-b944-d7d7829eecd0",
           "thomas_reiter": "ea4568ec-6757-4847-a3c8-bf27c97cb65b", "ingrid_lechner": "c98240cb-78df-4ddf-a042-000ffa1821e6"}

# Only these tags become face cues on Anam; any other bracket text would be spoken or shown.
ANAM_TAGS = ["[excited]", "[happily]", "[cheerfully]", "[elated]", "[laugh]", "[laughs]", "[laughing]", "[chuckles]", "[giggles]",
             "[whispers]", "[whispering]", "[quietly]", "[sarcastic]", "[playfully]", "[curiously]", "[quizzical]",
             "[sigh]", "[sighs]", "[exhales]", "[sadly]", "[sorrowful]", "[tearful]", "[crying]", "[gasp]", "[gasps]", "[startled]",
             "[angrily]", "[furious]", "[intensely]", "[nervous]", "[fearful]", "[scared]"]
TAG_RULE = f"""
YOUR VOICE AND FACE: your words are spoken by a voice actor with a live face. You may start a reply with ONE tag in square brackets
that fits how you feel right now, placed before the words. Use only these tags: {' '.join(ANAM_TAGS)}. Never explain a tag or describe it in words.
Speak at a natural, normal pace like a real person: short sentences, fillers like "uh", "well", "you know" where they fit."""

# The three trust bands of mood.state_text, as standing rules: in this engine the meter cannot reach the talk.
TRUST_RULES = """
HOW OPEN YOU ARE (never mention trust or these rules): your openness follows the student's behaviour during the talk.
- After rushing, judging, jargon, several questions at once or interruptions: You do not trust this student right now: short, tense answers; for Hidden facts give only the FIRST ANSWER even if asked specifically, until they show empathy or explain why they ask.
- While the student is plain and neutral: You are cautiously neutral: follow your disclosure rules as written.
- After empathy, clear explanations and asking permission: You trust this student: you are warmer and more open; reveal a Hidden fact after one specific question on its topic."""

_lock = threading.Lock()
_minted: dict[str, bool] = {}
_count = 0


class FaceError(Exception):
    def __init__(self, status: int, reason: str):
        super().__init__(reason)
        self.status, self.reason = status, reason


def engine() -> str:
    if (os.getenv("FACE_ENGINE") or "").strip().lower() not in ("", "anam"):
        return "none"
    return "anam" if all(os.getenv(k) for k in KEYS) else "none"


def avatar_for(case: dict) -> str | None:
    return AVATARS.get(case.get("id"))


def max_seconds() -> int:
    try:
        return max(1, int(os.getenv("ANAM_MAX_SESSION_SECONDS") or 170))
    except ValueError:
        return 170


# Placeholder: Helga's voice (Carol) until a voice is picked by ear for Ingrid; swap this one line.
INGRID_LECHNER_VOICE = "5u41aNhyCU6hXOcjPPv0"

# Voices picked by ear for the live face (full ElevenLabs model); other cases keep tts.voice_for.
FACE_VOICES = {
    "felix_schroeder": "wWWn96OtTHu1sn8SRGEr",  # Hale v3 - Expressive
    "gerd_brandl": "wAGzRVkxKEs8La0lmdrE",  # Sully
    "helga_wimmer": "5u41aNhyCU6hXOcjPPv0",  # Carol - Relatable, Real, Cool, Senior
    "jonas_becker": "UgBBYS2sOqTuMpoF3BR0",  # Mark - Natural Conversations
    "markus_vogel": "c6SfcYrb2t09NHXiT80T",  # Jarnathan - warm, confident, versatile
    "monika_seidl": "dMyQqiVXTU80dDl2eNK8",  # Eryn - Natural, Conversational
    "thomas_reiter": "7EzWGsX10sAS4c9m9cPf",  # Jack John - Natural
    "ingrid_lechner": INGRID_LECHNER_VOICE,
}


def build_overrides(case: dict, difficulty: str) -> dict:
    opening = case["opening_line"]
    prompt = instructions(case, "voice", difficulty).replace(
        f'Start the conversation with something close to: "{opening}"', f'You have already said: "{opening}"')
    prompt += TAG_RULE
    if difficulty != "easy":
        prompt += TRUST_RULES
    return {"agent": {"prompt": {"prompt": prompt}, "firstMessage": opening}, "tts": {"voiceId": FACE_VOICES.get(case.get("id")) or tts.voice_for(case)}}


def mint(case: dict, difficulty: str, http=None) -> str:
    """Returns an Anam session token. Errors carry fixed text only: upstream bodies and exceptions can echo keys or URLs."""
    if http is None:
        import httpx as http
    agent_id = os.environ["ELEVENLABS_AGENT_ID"]
    try:
        r = http.get(EL_SIGNED_URL, params={"agent_id": agent_id}, headers={"xi-api-key": os.environ["ELEVENLABS_API_KEY"]}, timeout=15)
        if r.status_code >= 400:
            raise FaceError(502, "voice agent refused the start")
        signed_url = r.json()["signed_url"]
        body = {"maxSessions": 1, "expiresInSeconds": 300,
                "personaConfig": {"avatarId": avatar_for(case), "avatarModel": AVATAR_MODEL, "maxSessionLengthSeconds": max_seconds()},
                "environment": {"elevenLabsAgentSettings": {"signedUrl": signed_url, "agentId": agent_id,
                                                            "conversationConfigOverride": build_overrides(case, difficulty)}}}
        r = http.post(ANAM_TOKEN_URL, headers={"Authorization": f"Bearer {os.environ['ANAM_API_KEY']}"}, json=body, timeout=15)
        if r.status_code >= 400:
            raise FaceError(502, "face service refused the start")
        token = r.json()["sessionToken"]
    except FaceError:
        raise
    except Exception:
        raise FaceError(502, "face service unreachable") from None
    if not token:
        raise FaceError(502, "face service refused the start")
    return token


def start(sid: str, case: dict, difficulty: str, http=None) -> tuple[int, dict]:
    """Route body for POST /api/session/{sid}/face: (status code, JSON body)."""
    global _count
    if engine() != "anam":
        return 409, {"reason": "face engine off"}
    if not avatar_for(case):
        return 409, {"reason": "no face for this patient"}
    with _lock:
        if _minted.get(sid):
            return 409, {"reason": "face already started for this session"}
        if _count >= MAX_MINTS:
            return 429, {"reason": "face start limit reached, restart the server"}
        _count += 1
        _minted[sid] = True
    try:
        token = mint(case, difficulty, http)
    except FaceError as e:
        with _lock:
            _minted[sid] = False
        return e.status, {"reason": e.reason}
    return 200, {"sessionToken": token, "engine": "anam"}
