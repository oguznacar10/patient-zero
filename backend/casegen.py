"""Case creator: turns a one-line teacher brief into a validated patient case."""
import json
import re
import time

from . import llm
from .patient import CASE_DIRS

VOICES = ["alloy", "ash", "ballad", "coral", "echo", "sage", "shimmer", "verse", "marin", "cedar"]
DISCLOSURES = {"volunteer", "ask", "ask_specific"}
REQUIRED = ["name", "age", "sex", "occupation", "setting", "opening_line", "personality", "facts", "diagnosis"]

SYSTEM = """You design realistic simulated patients for medical students practising history-taking in English.
Given a brief, return ONE case as JSON with exactly this shape:
{"name": str, "age": int, "sex": "male"|"female", "occupation": str (Munich-based life), "voice": one of %s,
 "avatar": one emoji, "setting": str, "opening_line": str (what the patient says first, lay language, in character),
 "personality": {"summary": str, "speech_style": str, "emotion": str, "quirks": [str, str]},
 "facts": [{"id": short_snake, "topic": str, "critical": bool, "truth": clinical fact, "lay": how the patient says it (lay words, in character),
            "first_answer": optional vague/downplayed answer, "disclosure": "volunteer"|"ask"|"ask_specific"}],
 "pertinent_negatives": [str], "diagnosis": str (examiner only), "learning_objectives": [str]}
Rules: 12-16 facts covering presenting complaint, SOCRATES as relevant, associated symptoms, past history, medications, allergies,
family history, social history (smoking/alcohol/occupation), and ideas/concerns/expectations. At least 3 facts are "ask_specific"
hidden facts that a good student must actively dig for. Medically coherent, no contradictions. The personality must clearly shape the lay wording.""" % VOICES


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:40]


def validate(c: dict) -> list[str]:
    errs = [f"missing {k}" for k in REQUIRED if k not in c]
    facts = c.get("facts") or []
    if len(facts) < 6:
        errs.append("too few facts")
    ids = set()
    for f in facts:
        for k in ("id", "topic", "truth", "lay", "disclosure"):
            if not f.get(k):
                errs.append(f"fact missing {k}")
        if f.get("disclosure") not in DISCLOSURES:
            errs.append(f"bad disclosure {f.get('disclosure')}")
        if f.get("id") in ids:
            errs.append(f"duplicate fact id {f.get('id')}")
        ids.add(f.get("id"))
    p = c.get("personality") or {}
    for k in ("summary", "speech_style", "emotion"):
        if not p.get(k):
            errs.append(f"personality missing {k}")
    return errs


LEVEL_BRIEF = {
    "easy": "Classic textbook presentation of a common condition.",
    "medium": "Typical presentation of a common condition.",
    "hard": "Common condition with one benign, real distracting complaint (a red herring fact) and a guarded patient.",
    "overkill": "Make it very hard but medically REAL: a rare disease, an atypical presentation, or two real concurrent conditions whose "
                "symptoms overlap, plus one benign red herring fact and one embarrassing hidden fact the patient lies about at first. "
                "Never invent diseases or physiologically impossible symptoms.",
}


def generate(brief: str, author: str = "teacher", difficulty: str = "medium") -> dict:
    difficulty = difficulty if difficulty in LEVEL_BRIEF else "medium"
    last_err = None
    for _ in range(2):
        try:
            c = llm.chat_json(SYSTEM, [{"role": "user", "content": f"Brief: {brief}\nDifficulty: {difficulty}. {LEVEL_BRIEF[difficulty]}"}], max_tokens=6000, prov=llm.provider("casegen"))
        except ValueError as e:
            last_err = [f"bad JSON: {e}"]
            continue
        errs = validate(c)
        if not errs:
            break
        last_err = errs
    else:
        raise ValueError(f"generated case invalid: {last_err}")
    for f in c["facts"]:
        f["critical"] = bool(f.get("critical"))
        f["id"] = slug(f["id"])
    if c.get("voice") not in VOICES:
        c["voice"] = "alloy"
    c.setdefault("pertinent_negatives", [])
    c.setdefault("learning_objectives", [])
    c["id"] = f"gen_{slug(c['name'])}_{int(time.time()) % 100000}"
    c["recommended_level"] = difficulty
    c["generated"] = {"by": author, "brief": brief, "difficulty": difficulty, "ts": time.time()}
    out = CASE_DIRS[1]
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{c['id']}.json").write_text(json.dumps(c, indent=2))
    return c
