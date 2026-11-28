"""Patient voice for non-realtime audio (in-character feedback): ElevenLabs if configured, else OpenAI TTS."""
import os
from pathlib import Path

import httpx

CACHE = Path(__file__).resolve().parent.parent / "data" / "tts"
TAGS = {"scared": "[nervous] ", "anxious": "[nervous] ", "sad": "[sad] ", "annoyed": "[annoyed] ", "relieved": "[relieved] ",
        "embarrassed": "[hesitant] ", "guarded": "[hesitant] "}
EL_VOICES = {"female": "hpp4J3VqNfWAUOO0d1Us", "male": "iP95p4xoKVk53GoZ742B",
             "gerd_brandl": "iP95p4xoKVk53GoZ742B", "sabine_hoffmann": "XrExE9yKIg1WjnnlVkGX", "helga_wimmer": "pFZP5JQG7iQjIQuC4Bku",
             "lukas_meier": "bIHbv24MWmeRgasZH58o", "jonas_becker": "SAz9YHcvj6GT2YYXdXww", "tobias_huber": "cjVigY5qzO86Huf0OWal",
             "claudia_wagner": "hpp4J3VqNfWAUOO0d1Us"}


def speak(key: str, text: str, case: dict, emotion: str = "") -> tuple[bytes, str]:
    CACHE.mkdir(parents=True, exist_ok=True)
    f = CACHE / f"{key}.mp3"
    if f.exists():
        return f.read_bytes(), "cache"
    style = f"{case['personality']['speech_style']} Feeling: {emotion or case['personality']['emotion']}"
    if os.getenv("ELEVENLABS_API_KEY"):
        voice = voice_for(case)
        r = httpx.post("https://api.elevenlabs.io/v1/text-to-dialogue", params={"output_format": "mp3_44100_128"},
                       headers={"xi-api-key": os.environ["ELEVENLABS_API_KEY"]},
                       json={"inputs": [{"text": TAGS.get(emotion, "") + text, "voice_id": voice}],
                             "model_id": os.getenv("ELEVENLABS_MODEL", "eleven_v4"), "settings": {"stability": 0.0}}, timeout=90)
        r.raise_for_status()
        audio, src = r.content, "elevenlabs"
    else:
        from openai import OpenAI
        r = OpenAI().audio.speech.create(model="gpt-4o-mini-tts", voice=case.get("voice", "alloy"), input=text,
                                         instructions=f"You are {case['name']}, a patient, {case['age']}. {style}", response_format="mp3")
        audio, src = r.content, "openai"
    f.write_bytes(audio)
    return audio, src


def voice_for(case: dict) -> str:
    return EL_VOICES.get(case.get("id")) or EL_VOICES.get(case.get("sex"), EL_VOICES["female"])


def stream(text: str, case: dict):
    """Live patient voice: ElevenLabs v4 Turbo over the text-to-dialogue websocket, yields mp3 chunks (~100 ms model latency)."""
    import base64
    import json
    from websockets.sync.client import connect
    voice = voice_for(case)
    uri = f"wss://api.elevenlabs.io/v1/text-to-dialogue/stream-input?model_id={os.getenv('ELEVENLABS_LIVE_MODEL', 'eleven_v4_turbo')}&output_format=mp3_44100_128"
    with connect(uri, open_timeout=10) as ws:
        ws.send(json.dumps({"voices": [voice], "xi_api_key": os.environ["ELEVENLABS_API_KEY"]}))
        ws.send(json.dumps({"inputs": [{"text": text + " ", "voice_id": voice, "new_turn": False}]}))
        ws.send(json.dumps({"close_socket": True}))
        while True:
            msg = json.loads(ws.recv(timeout=30))
            if msg.get("error"):
                raise RuntimeError(str(msg)[:200])
            if msg.get("audio"):
                yield base64.b64decode(msg["audio"])
            if msg.get("is_final"):
                break
