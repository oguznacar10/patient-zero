"""Live patient state: trust (0-100), emotion and a four-step guard, updated after every student turn.

The patient's openness lives in its own prompt (patient.guard_block); this module drives the on-screen meter and judges by the
same per-patient needs, so meter and patient follow one rule."""
import concurrent.futures as cf
import os
import time

from . import llm, store

START = {"easy": 70, "medium": 55, "hard": 40, "extreme": 25}
EMOTIONS = ["calm", "anxious", "scared", "annoyed", "sad", "embarrassed", "relieved", "guarded", "angry"]
STEPS = ["closed", "wary", "neutral", "open"]
START_STEP = {"easy": "open", "medium": "neutral", "hard": "wary", "extreme": "closed"}
EVENTS = ["cue_picked_up", "cue_missed", "need_met", "need_violated", "rupture", "repair", "none"]
NEGATIVE = {"need_violated", "rupture"}
POSITIVE = {"need_met", "cue_picked_up"}
_pool = cf.ThreadPoolExecutor(max_workers=4)

SYSTEM = f"""You track the emotional state of a simulated patient during a medical interview.
Given the patient's personality and needs, the current trust in the student (0-100), emotion and guard, the patient's previous line and the student's latest turn,
return JSON {{"delta": integer -15..15, "emotion": one of {EMOTIONS}, "reason": "max 5 words, e.g. 'acknowledged her fear', 'used jargon', 'two questions at once'",
"needs_met": [ids of THIS patient's needs the latest turn clearly meets], "needs_violated": [ids it clearly breaks], "event": one of {EVENTS}}}.
Judge by THIS patient's needs first: they say what opens and what closes this person. A formula ("I understand how you feel", flattery) without the named behaviour meets no need.
event: cue_picked_up = the student follows up the patient's unprompted cue; cue_missed = the patient just dropped the cue and the student ignored it;
rupture = dismissive, rude, blaming or insulting turn; repair = after a rupture the student names what went wrong or apologises plainly; else need_met, need_violated or none.
Raise trust for: empathy, acknowledging feelings, explaining why they ask, non-judgemental wording, open questions, checking understanding, introducing themselves, patience.
Emotion 'angry' when the student is dismissive, judgemental, blames the patient, argues, ignores a complaint or keeps rushing after being asked to slow down
(an already angry patient stays angry until the anger is acknowledged). An angry patient calms down step by step (angry -> annoyed -> calm) when the student sincerely
apologises, names the anger without being defensive ("I can see you're really frustrated"), listens, and explains what happens next.
Lower trust for: jargon, judgemental or blunt wording, several questions at once, ignoring an emotion the patient just expressed, coldness, rushing, talking about the patient instead of to them.
Plain neutral factual questions: delta 0 to +2. Breaking bad news well (warning shot, plain words, pauses) is GOOD practice: positive delta,
even though the patient becomes sad or scared because of the news itself. Emotion = how the patient feels right now (after bad news usually scared or sad, not calm). Emotion follows personality and what is being discussed (embarrassing topics can make them embarrassed or guarded)."""


def timeout_s() -> float:
    try:
        return max(0.5, float(os.getenv("MOOD_TIMEOUT_S") or 6))
    except ValueError:
        return 6.0


def new_guard(difficulty: str) -> dict:
    return {"step": START_STEP.get(difficulty, "neutral"), "rupture": None, "credit": 0.0}


def step_guard(g: dict, event: str, needs_met: list, needs_violated: list, turn: int) -> dict:
    """Pure guard transition. A violation or rupture moves one step toward closed and opens a rupture record; while it is open the
    guard stays at or below wary and positive moves count half; a repair, or the second sincere turn (the patient prompt's
    rule), closes the record."""
    g = {"step": g.get("step", "neutral"), "rupture": g.get("rupture"), "credit": float(g.get("credit", 0.0))}
    i = STEPS.index(g["step"]) if g["step"] in STEPS else STEPS.index("neutral")
    if event == "repair" and g["rupture"]:
        g["rupture"], g["credit"] = None, 0.0
    negative = event in NEGATIVE or bool(needs_violated)
    positive = not negative and (event in POSITIVE or bool(needs_met))
    if negative:
        i, g["credit"] = max(0, i - 1), 0.0
        if not g["rupture"]:
            g["rupture"] = {"turn": turn, "event": event if event in NEGATIVE else "need_violated"}
    elif positive:
        g["credit"] += 0.5 if g["rupture"] else 1.0
        if g["rupture"] and g["credit"] >= 1:
            g["rupture"] = None
        while g["credit"] >= 1:
            i, g["credit"] = i + 1, g["credit"] - 1
    cap = STEPS.index("wary") if g["rupture"] else len(STEPS) - 1
    if i > cap or (i == cap and not g["rupture"]):
        i, g["credit"] = cap, 0.0
    g["step"] = STEPS[i]
    return g


def init(sid: str, difficulty: str, emotion: str = "anxious") -> dict:
    st = {"trust": START.get(difficulty, 55), "emotion": emotion, "history": [], "difficulty": difficulty, "guard": new_guard(difficulty)}
    store.kv_set(f"mood:{sid}", st)
    return st


def get(sid: str) -> dict:
    st = store.kv_get(f"mood:{sid}", None) or {"trust": 55, "emotion": "anxious", "history": []}
    st.setdefault("guard", new_guard(st.get("difficulty", "medium")))
    return st


def _needs_text(case: dict) -> str:
    needs = case.get("needs") or []
    if not needs:
        return "Patient's needs: (none listed; use the general rules)"
    lines = "\n".join(f"- {n['id']}: {n['need']} | met: {n['met_by']} | broken: {n['violated_by']}" for n in needs)
    return f"Patient's needs (id: need | met | broken):\n{lines}\nPatient's unprompted cue: {case.get('cue') or '(none)'}"


def _score(user: str) -> dict:
    prov = llm.override("mood") or "openai"
    model = os.getenv("MOOD_MODEL") or ("gpt-4.1-mini" if prov == "openai" else llm._model(prov))
    return llm.chat_json(SYSTEM, [{"role": "user", "content": user}], max_tokens=160, prov=prov, model=model)


def update(sid: str, case: dict, student_text: str, last_patient: str = "") -> dict:
    st = get(sid)
    g = st["guard"]
    user = (f"Patient: {case['name']}, {case['personality']['summary']} Emotion baseline: {case['personality']['emotion']}\n"
            f"{_needs_text(case)}\n"
            f"Current trust: {st['trust']}, emotion: {st['emotion']}, guard: {g['step']}, rupture open: {'yes' if g.get('rupture') else 'no'}\n"
            f"Patient's previous line: {last_patient or '(none)'}\nStudent's latest turn: {student_text}")
    ids = {n["id"] for n in case.get("needs") or []}
    try:
        r = _pool.submit(_score, user).result(timeout=timeout_s())
        delta = max(-15, min(15, int(r.get("delta", 0))))
        emo = r.get("emotion") if r.get("emotion") in EMOTIONS else st["emotion"]
        reason = str(r.get("reason", ""))[:60]
        met = [x for x in r.get("needs_met") or [] if x in ids]
        violated = [x for x in r.get("needs_violated") or [] if x in ids]
        event = r.get("event") if r.get("event") in EVENTS else "none"
        scored = True
    except Exception:
        delta, emo, reason, met, violated, event, scored = 0, st["emotion"], "", [], [], "none", False
    turn = len(st["history"]) + 1
    if scored:
        g = step_guard(g, event, met, violated, turn)
    st["trust"] = max(0, min(100, st["trust"] + delta))
    st["emotion"] = emo
    st["guard"] = g
    st["history"].append({"ts": time.time(), "trust": st["trust"], "delta": delta, "emotion": emo, "reason": reason, "said": student_text[:120],
                          "guard": g["step"], "rupture": (g["rupture"] or {}).get("turn"), "needs_met": met, "needs_violated": violated,
                          "event": event, "scored": scored})
    store.kv_set(f"mood:{sid}", st)
    return st | {"delta": delta, "reason": reason, "state_text": state_text(st), "guard_step": g["step"], "event": event,
                 "needs_met": met, "needs_violated": violated, "scored": scored}


def state_text(st: dict) -> str:
    """Emotion only: openness is decided by the patient's own HOW OPEN YOU ARE rules, so this note never contradicts them."""
    e = st["emotion"]
    if st.get("difficulty") == "easy":
        band = "You are open and cooperative."
    else:
        band = "How open you are follows HOW OPEN YOU ARE in your instructions."
    if e == "angry":
        band += (" You are ANGRY: let it show in your own way, you may challenge the student ('Are you even listening to me?'), "
                 "no insults or strong swearing. Facts stay true. You calm down only when your anger is acknowledged without defensiveness.")
    return (f"[Patient state update, do not mention it: you feel {e}. {band} "
            f"Let feeling '{e}' be clearly audible in HOW you speak (pace, breathing, pitch, hesitations). Never invent facts.]")
