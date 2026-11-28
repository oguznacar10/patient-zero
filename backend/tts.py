"""Patient voice for non-realtime audio (in-character feedback): ElevenLabs if configured, else OpenAI TTS."""
import os
from pathlib import Path

import httpx

CACHE = Path(__file__).resolve().parent.parent / "data" / "tts"
TAGS = {"scared": "[nervous] ", "anxious": "[nervous] ", "sad": "[sad] ", "annoyed": "[annoyed] ", "relieved": "[relieved] ",
        "embarrassed": "[hesitant] ", "guarded": "[hesitant] "}
EL_VOICES = {"female": os.getenv("ELEVENLABS_VOICE_FEMALE", "21m00Tcm4TlvDq8ikWAM"),
             "male": os.getenv("ELEVENLABS_VOICE_MALE", "pNInz6obpgDQGcFmaJgB")}


def speak(key: str, text: str, case: dict, emotion: str = "") -> tuple[bytes, str]:
    CACHE.mkdir(parents=True, exist_ok=True)
    f = CACHE / f"{key}.mp3"
    if f.exists():
        return f.read_bytes(), "cache"
    style = f"{case['personality']['speech_style']} Feeling: {emotion or case['personality']['emotion']}"
    if os.getenv("ELEVENLABS_API_KEY"):
        r = httpx.post(f"https://api.elevenlabs.io/v1/text-to-speech/{EL_VOICES.get(case.get('sex'), EL_VOICES['female'])}",
                       params={"output_format": "mp3_44100_128"}, headers={"xi-api-key": os.environ["ELEVENLABS_API_KEY"]},
                       json={"text": TAGS.get(emotion, "") + text, "model_id": os.getenv("ELEVENLABS_MODEL", "eleven_v3")}, timeout=60)
        r.raise_for_status()
        audio, src = r.content, "elevenlabs"
    else:
        from openai import OpenAI
        r = OpenAI().audio.speech.create(model="gpt-4o-mini-tts", voice=case.get("voice", "alloy"), input=text,
                                         instructions=f"You are {case['name']}, a patient, {case['age']}. {style}", response_format="mp3")
        audio, src = r.content, "openai"
    f.write_bytes(audio)
    return audio, src
