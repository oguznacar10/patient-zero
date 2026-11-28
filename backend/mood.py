"""Live patient state: trust (0-100) and emotion, updated after every student turn.

The state is fed back into the patient (text prompt / realtime system item) so tone and openness follow the student's behaviour."""
import os
import time

from . import llm, store

START = {"easy": 70, "medium": 55, "hard": 40, "extreme": 25}
EMOTIONS = ["calm", "anxious", "scared", "annoyed", "sad", "embarrassed", "relieved", "guarded", "angry"]

SYSTEM = f"""You track the emotional state of a simulated patient during a medical interview.
Given the patient's personality, the current trust in the student (0-100) and emotion, the patient's previous line and the student's latest turn,
return JSON {{"delta": integer -15..15, "emotion": one of {EMOTIONS}, "reason": "max 5 words, e.g. 'acknowledged her fear', 'used jargon', 'two questions at once'"}}.
Raise trust for: empathy, acknowledging feelings, explaining why they ask, non-judgemental wording, open questions, checking understanding, introducing themselves, patience.
Emotion 'angry' when the student is dismissive, judgemental, blames the patient, argues, ignores a complaint or keeps rushing after being asked to slow down
(an already angry patient stays angry until the anger is acknowledged). An angry patient calms down step by step (angry -> annoyed -> calm) when the student sincerely
apologises, names the anger without being defensive ("I can see you're really frustrated"), listens, and explains what happens next.
Lower trust for: jargon, judgemental or blunt wording, several questions at once, ignoring an emotion the patient just expressed, coldness, rushing, talking about the patient instead of to them.
Plain neutral factual questions: delta 0 to +2. Breaking bad news well (warning shot, plain words, pauses) is GOOD practice: positive delta,
even though the patient becomes sad or scared because of the news itself. Emotion = how the patient feels right now (after bad news usually scared or sad, not calm). Emotion follows personality and what is being discussed (embarrassing topics can make them embarrassed or guarded)."""


def init(sid: str, difficulty: str, emotion: str = "anxious") -> dict:
    st = {"trust": START.get(difficulty, 55), "emotion": emotion, "history": []}
    store.kv_set(f"mood:{sid}", st)
    return st


def get(sid: str) -> dict:
    return store.kv_get(f"mood:{sid}", None) or {"trust": 55, "emotion": "anxious", "history": []}


def update(sid: str, case: dict, student_text: str, last_patient: str = "") -> dict:
    st = get(sid)
    user = (f"Patient: {case['name']}, {case['personality']['summary']} Emotion baseline: {case['personality']['emotion']}\n"
            f"Current trust: {st['trust']}, emotion: {st['emotion']}\n"
            f"Patient's previous line: {last_patient or '(none)'}\nStudent's latest turn: {student_text}")
    try:
        prov = llm.override("mood") or "openai"
        model = os.getenv("MOOD_MODEL") or ("gpt-4.1-mini" if prov == "openai" else llm._model(prov))
        r = llm.chat_json(SYSTEM, [{"role": "user", "content": user}], max_tokens=80, prov=prov, model=model)
        delta = max(-15, min(15, int(r.get("delta", 0))))
        emo = r.get("emotion") if r.get("emotion") in EMOTIONS else st["emotion"]
        reason = str(r.get("reason", ""))[:60]
    except Exception:
        delta, emo, reason = 0, st["emotion"], ""
    st["trust"] = max(0, min(100, st["trust"] + delta))
    st["emotion"] = emo
    st["history"].append({"ts": time.time(), "trust": st["trust"], "delta": delta, "emotion": emo, "reason": reason, "said": student_text[:120]})
    store.kv_set(f"mood:{sid}", st)
    return st | {"delta": delta, "reason": reason, "state_text": state_text(st)}


def state_text(st: dict) -> str:
    t, e = st["trust"], st["emotion"]
    if t < 35:
        band = ("You do not trust this student right now: short, tense answers; for Hidden facts give only the FIRST ANSWER even if asked "
                "specifically, until they show empathy or explain why they ask.")
    elif t < 65:
        band = "You are cautiously neutral: follow your disclosure rules as written."
    else:
        band = "You trust this student: you are warmer and more open; reveal a Hidden fact after one specific question on its topic."
    if e == "angry":
        band += (" You are ANGRY: raised voice, sharp short sentences, you may interrupt or challenge the student ('Are you even listening to me?'), "
                 "no insults or strong swearing. Facts stay true. You calm down only when your anger is acknowledged without defensiveness.")
    return (f"[Patient state update, do not mention it: trust in the student {t}/100, you feel {e}. {band} "
            f"Let feeling '{e}' be clearly audible in HOW you speak (pace, breathing, pitch, hesitations). Never invent facts.]")
