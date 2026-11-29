"""Feedback coach: grades a finished interview against the case's ground truth."""
import math
import re

from . import llm

SKILLS = ["open_questions", "empathy", "structure", "lay_language", "summarising", "ice"]

SYSTEM = """You are an experienced clinical communication examiner (OSCE) grading a medical student's history-taking interview with a simulated patient.
You get the patient's hidden case record (ground truth facts with ids) and the transcript.
Be strict and evidence-based: a fact counts as ELICITED only if the student asked about that topic and the patient revealed it in the transcript. Quote the student's question. If the patient only gave a vague, downplayed or false answer (e.g. 'just a glass on special occasions' when the record says a bottle a day), the fact is NOT elicited.
Return JSON:
{
 "facts": [{"id": "<fact id>", "elicited": true|false, "evidence": "<short quote of the student question or empty>"}],
 "skills": {"open_questions": 0-5, "empathy": 0-5, "structure": 0-5, "lay_language": 0-5, "summarising": 0-5, "ice": 0-5},
 "skill_comments": {"<skill>": "<one sentence with a concrete example from the transcript>"},
 "strengths": ["..."], "improvements": ["... concrete, actionable ..."],
 "missed_red_flags": ["..."],
 "history": {"presenting_complaint": "", "history_of_presenting_complaint": "", "past_medical_history": "", "medications": "", "allergies": "", "family_history": "", "social_history": "", "ice": "", "working_diagnosis": "what a student should suspect from what was elicited"},
 "summary": "2 sentences, encouraging but honest",
 "patient_voice": "2-3 sentences spoken BY THE PATIENT in first person and in character (their personality and lay words), telling the student how the conversation felt to them, like a real simulated patient does after an OSCE (e.g. 'When you asked about my drinking so quickly, I felt judged... but when you said it stays between us, I could finally tell you.')",
 "cues": [{"patient_said": "<exact short quote from a PATIENT line>", "missed": "<the cue the student did not follow up>", "better": "<a better question the student could have asked>"}]
}
missed_red_flags and improvements must agree with "facts": never list a finding as missed, not recognised or not explored when you marked its fact elicited. This is a history-taking station: judge what the student asked and what the patient said, never a physical examination the student could not do.
cues: up to 4 verbal or emotional cues (hints, emotions, worries, vague answers) that the student did NOT follow up. Quote the patient exactly.
Skills: open_questions = starts open, uses open questions before closed; empathy = acknowledges feelings; structure = logical flow (e.g. SOCRATES, PMH, meds, FH, SH); lay_language = avoids jargon; summarising = summarises back to the patient; ice = explores ideas, concerns, expectations."""


SKILLS_BBN = ["setting", "perception", "invitation", "knowledge", "emotions", "strategy"]
BBN = """
This is a BREAKING BAD NEWS station. Grade the SPIKES protocol instead of the history skills, each 0-5, in "skills" and "skill_comments":
setting = introduces themselves, privacy, sits down, asks who should be present; perception = asks what the patient already knows/thinks before telling;
invitation = asks how much the patient wants to know; knowledge = warning shot, then clear lay words in small chunks, no jargon, pauses, checks understanding;
emotions = notices, names and validates emotions, allows silence, does not rush to treatment while the patient is upset;
strategy = summarises, explains next steps, checks the patient's questions, safety-nets and arranges follow-up/support. Facts are what the student should explore about the patient."""


def skills_for(case: dict) -> list[str]:
    base = SKILLS_BBN if case.get("scenario") == "breaking_bad_news" else SKILLS
    return base + (["adapted_communication"] if case.get("communication_needs") else []) + case.get("extra_skills", [])


EXTRA = {"de_escalation": "de_escalation = acknowledges the anger early and sincerely, apologises for the wait/experience without blaming colleagues or being defensive, "
                          "does not argue, stays calm, explains what happens next, and then still refocuses on the medical problem and its red flags."}


def grade(case: dict, transcript: list[dict]) -> dict:
    facts = "\n".join(f"- id={f['id']} topic={f['topic']} critical={f['critical']}: {f['truth']}" for f in case["facts"])
    convo = "\n".join(f"{'STUDENT' if t['role'] == 'user' else 'PATIENT'}: {t['text']}" for t in transcript if t.get("text"))
    if not convo.strip():
        return empty(case)
    needs = case.get("communication_needs")
    sys = SYSTEM + (BBN if case.get("scenario") == "breaking_bad_news" else "") + (f"\nThis patient has communication needs ({needs['label']}): {needs['behaviour']}\n"
                    f"Also grade \"adapted_communication\" 0-5 (with a skill_comment): {needs['good_practice']}" if needs else "")
    for k in case.get("extra_skills", []):
        sys += f"\nAlso grade \"{k}\" 0-5 (with a skill_comment): {EXTRA.get(k, k)}"
    user = f"CASE RECORD ({case['name']}):\n{facts}\nDiagnosis (examiner only): {case['diagnosis']}\n\nTRANSCRIPT:\n{convo}"
    try:
        g = llm.chat_json(sys, [{"role": "user", "content": user}], max_tokens=3000, prov=llm.provider("feedback"))
    except Exception as e:
        return empty(case) | {"error": f"grading failed: {e}"}
    return finalize(case, g)


OPINION = """You are an OSCE examiner. A student took a history from a patient who was referred with a previous doctor's diagnosis and then gave a SECOND OPINION.
Compare the student's opinion with the examiner's true diagnosis. Return JSON:
{"diagnosis_score": 0-5 (5 = names the true diagnosis or an equivalent, 3 = right direction / it is on the differential, 0 = wrong or none),
 "reasoning_score": 0-5 (did the student ASK about the key findings in the interview transcript that decide whether the previous diagnosis is right? 5 = all of them, 0 = none),
 "comment": "2 sentences to the student: what was right, what key finding or step was missing",
 "key_findings": ["the 3-4 history findings that decide whether the previous diagnosis is right"]}"""


def grade_opinion(case: dict, opinion: dict, transcript: list | None = None) -> dict | None:
    ref = case.get("referral")
    if not ref or not opinion or not opinion.get("verdict"):
        return None
    agreed = opinion["verdict"] == "agree"
    out = {"verdict": opinion["verdict"], "student_diagnosis": opinion.get("diagnosis", ""), "reasoning": opinion.get("reasoning", ""),
           "prior_diagnosis": ref["prior_diagnosis"], "prior_correct": ref["correct"], "verdict_correct": agreed == ref["correct"]}
    user = (f"Previous diagnosis: {ref['prior_diagnosis']} (this previous diagnosis is {'CORRECT' if ref['correct'] else 'WRONG'})\n"
            f"True diagnosis (examiner): {case['diagnosis']}\n\nStudent verdict: {'agrees' if agreed else 'disagrees'} with the previous diagnosis\n"
            f"Student's diagnosis: {opinion.get('diagnosis') or '(none given)'}\n"
            + (f"Student's reasoning: {opinion['reasoning']}\n" if opinion.get("reasoning") else "")
            + "\nInterview transcript:\n" + "\n".join(f"{'STUDENT' if t['role'] == 'user' else 'PATIENT'}: {t['text']}" for t in (transcript or [])))
    try:
        g = llm.chat_json(OPINION, [{"role": "user", "content": user}], max_tokens=800, prov=llm.provider("feedback"))
    except Exception as e:
        return out | {"error": str(e)}
    for k in ("diagnosis_score", "reasoning_score"):
        out[k] = max(0, min(5, int(g.get(k, 0) or 0)))
    if agreed and ref["correct"]:
        out["diagnosis_score"] = max(out["diagnosis_score"], 4)
    out["comment"], out["key_findings"] = g.get("comment", ""), g.get("key_findings", [])[:4]
    return out


REFLECT = """You are an OSCE examiner. After the interview, the student may have answered a short reflection question in their own words: their working diagnosis (or second opinion) and the one finding that decides it.
You get the patient's hidden case record, the examiner diagnosis, how the patient felt at the end, the transcript, and the student's reflection answer (with an id). Older sessions can carry a few more answers: judge each one the same way.
For each answer, compare the diagnosis and deciding finding the student names with what really happened. Judge the student's own view against what really happened in the transcript and the case record, in 1-2 short sentences addressed to the student ("you").
Start with a clear judgement (Correct, Partly correct, or Not quite), then name the concrete evidence (a fact they missed or found, a quote, the patient's trust or emotion).
Example: "You wished you had asked about numbness. Correct: that was the missed warning sign."
Never rewrite, rephrase, extend or improve the student's answer, and never write a model answer for them. Judge only.
Return JSON: {"items": [{"id": "<answer id>", "verdict": "correct" | "partly" | "not_quite", "comparison": "<1-2 sentences>"}]}"""

REFLECT_MAX_ITEMS = 3
REFLECT_MAX_CHARS = 1000
COMPARISON_MAX_CHARS = 400


def clean_reflection(items) -> list[dict]:
    """Keep what the student wrote, bounded; drop empty answers and unknown shapes."""
    out = []
    for it in (items or [])[:REFLECT_MAX_ITEMS]:
        if not isinstance(it, dict):
            continue
        answer = str(it.get("answer") or "").strip()[:REFLECT_MAX_CHARS]
        if answer:
            out.append({"id": str(it.get("id") or f"q{len(out) + 1}")[:40], "question": str(it.get("question") or "").strip()[:300], "answer": answer})
    return out


def reflect(case: dict, transcript: list[dict], reflection: list[dict], end_mood: dict | None = None) -> dict | None:
    """Compare the student's reflection with the transcript. The student's text is copied from the input, never from the model."""
    items = clean_reflection(reflection)
    if not items:
        return None
    out = {"items": [dict(it, verdict=None, comparison="") for it in items]}
    facts = "\n".join(f"- {f['topic']} (critical={f['critical']}): {f['truth']}" for f in case["facts"])
    convo = "\n".join(f"{'STUDENT' if t['role'] == 'user' else 'PATIENT'}: {t['text']}" for t in transcript if t.get("text"))
    m = end_mood or {}
    feel = f"trust {m['trust']}/100, feels {m.get('emotion', 'unknown')}" if m.get("trust") is not None else "not recorded"
    answers = "\n".join(f"[{it['id']}] Question: {it['question']}\nStudent answer: {it['answer']}" for it in items)
    user = (f"CASE RECORD ({case['name']}):\n{facts}\nDiagnosis (examiner only): {case['diagnosis']}\n"
            + (f"Referral diagnosis: {case['referral']['prior_diagnosis']} ({'correct' if case['referral']['correct'] else 'wrong'})\n" if case.get("referral") else "")
            + f"Patient at the end: {feel}\n\nTRANSCRIPT:\n{convo or '(empty)'}\n\nREFLECTION:\n{answers}")
    try:
        g = llm.chat_json(REFLECT, [{"role": "user", "content": user}], max_tokens=800, prov=llm.provider("feedback"))
    except Exception as e:
        return out | {"error": f"reflection check failed: {e}"}
    by_id = {str(r.get("id")): r for r in g.get("items", []) if isinstance(r, dict)}
    for it in out["items"]:
        r = by_id.get(it["id"], {})
        it["comparison"] = str(r.get("comparison") or "").strip()[:COMPARISON_MAX_CHARS]
        it["verdict"] = r.get("verdict") if r.get("verdict") in ("correct", "partly", "not_quite") else None
    if not any(it["comparison"] for it in out["items"]):
        out["error"] = "reflection check returned no comparison"
    return out


def finalize(case: dict, g: dict) -> dict:
    by_id = {f["id"]: f for f in g.get("facts", []) if isinstance(f, dict) and "id" in f}
    facts = []
    for f in case["facts"]:
        r = by_id.get(f["id"], {})
        facts.append({"id": f["id"], "topic": f["topic"], "truth": f["truth"], "critical": f["critical"],
                      "elicited": bool(r.get("elicited")), "evidence": r.get("evidence", "")})
    crit = [f for f in facts if f["critical"]]
    g["facts"] = facts
    g["coverage"] = round(100 * sum(f["elicited"] for f in facts) / max(1, len(facts)))
    g["critical_coverage"] = round(100 * sum(f["elicited"] for f in crit) / max(1, len(crit)))
    skills = g.get("skills") or {}
    keys = skills_for(case)
    g["skills"] = {s: max(0, min(5, int(skills.get(s, 0) or 0))) for s in keys}
    g["diagnosis"] = case["diagnosis"]
    return g


def empty(case: dict) -> dict:
    return finalize(case, {"facts": [], "skills": {}, "strengths": [], "improvements": ["No conversation recorded."],
                           "summary": "No conversation recorded.", "history": {}})


# ---------------- Debrief: what the patient held back, and why (built from the saved transcript, no model call) ----------------

STOP = set("""a an the and or but if so of to in on at by for with from up down out off over under about into than then there here this that these those
it its is are was were be been being am do does did done have has had having i me my mine you your yours he him his she her hers we us our they them their
what which who whom when where why how all any both each few more most other some such no nor not only own same too very can will just should now
oh uh um er ah yeah yes ok okay well like really bit sort kind know mean think thing things get got go going gone one ever also still yet doc doctor
let lot lots much many way would could might must shall may come came say said tell told see""".split()) - {"down"}

BLAME_EVENTS = {"need_violated", "rupture", "cue_missed"}
NEUTRAL_CAUSE = "You did not ask a specific question about this."
COVER_CAUSE = "You asked, but {name} did not tell the rest."
STATUS_LABEL = {"full": "Told you in full", "cover": "Gave the cover answer only", "door": "Raised it himself at the door", "none": "Never came up",
                "hint": "{name} dropped a hint"}
NOTE = re.compile(r"\b(not asked|would say)\b", re.I)
WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"]


def _tokens(s) -> set:
    out = set()
    for w in re.findall(r"[a-z0-9]+(?:'[a-z]+)?", str(s or "").lower()):
        if "'" in w:
            base, suf = w.split("'", 1)
            if suf != "s":
                continue
            w = base
        if len(w) < 3 or w in STOP:
            continue
        if len(w) > 4 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        out.add(w)
    return out


def _enough(ref: set, line: set, share: float, floor: int) -> bool:
    if not ref:
        return False
    return len(ref & line) >= max(min(floor, len(ref)), math.ceil(share * len(ref)))


def _hidden(f: dict) -> bool:
    return f.get("disclosure") == "ask_specific" and bool(f.get("half_truth") and f.get("first_answer"))


def first_name(case: dict) -> str:
    m = re.search(r'"([^"]+)"', case.get("name", ""))
    return m.group(1) if m else (case.get("name") or "The patient").split()[0]


def _pronoun(case: dict) -> str:
    return {"male": "he", "female": "she"}.get(case.get("sex"), "they")


def _short(s: str, n: int = 90) -> str:
    s = " ".join(str(s or "").split())
    return s if len(s) <= n else s[:n].rstrip(" ,.;:") + "..."


def _lower_first(s: str) -> str:
    return s[:1].lower() + s[1:] if s else s


SPOKEN = ("first_answer", "half_truth", "lay", "door_handle")


def _others(case: dict | None, f: dict, keys) -> set:
    """Words used for the other facts of the case or in the opening line: they cannot tell this fact apart."""
    if not case:
        return set()
    out = _tokens(case.get("opening_line"))
    for g in case.get("facts") or []:
        if g is not f and g.get("id") != f.get("id"):
            for k in keys:
                out |= _tokens(str(g.get(k) or "").replace("_", " "))
    return out


def _tiers(f: dict, case: dict | None = None) -> dict:
    first, half, lay, door = (_tokens(f.get(k)) for k in SPOKEN)
    common = _others(case, f, SPOKEN)
    raw = {"first": first, "half": (half - first) or half, "full": (lay - first - half) or lay}
    # A tier with fewer than two words of its own falls back to its raw words; such a match then needs the line to be owned by this fact.
    t = {k: (v - common) if len(v - common) >= 2 else v for k, v in raw.items()}
    t["weak"] = {k for k, v in raw.items() if v and len(v - common) < 2}
    # The door line also names the full fact: only its own words mark it, or a full answer to a real question reads as "door".
    t["door"], t["door_all"] = door - lay - half - first - common, door
    return t


def _owner(case: dict | None, line: set):
    """The fact whose spoken lines share the most words with a patient line; None on a tie or when the opening line wins."""
    if not case:
        return None
    scores = {"_opening": len(line & _tokens(case.get("opening_line")))}
    for g in case.get("facts") or []:
        scores[g["id"]] = len(line & set().union(*(_tokens(g.get(k)) for k in SPOKEN)))
    best = max(scores.values(), default=0)
    top = [k for k, v in scores.items() if v == best]
    return top[0] if best and len(top) == 1 and top[0] != "_opening" else None


def line_tier(f: dict, text: str, tiers: dict | None = None, case: dict | None = None) -> str | None:
    """Which answer tier of fact f a patient line matches: door, full, half, cover, or None. Order matters: the door line also
    names the full fact, so it is checked first."""
    t = tiers or _tiers(f, case)
    line = _tokens(text)
    owned = lambda: case is None or _owner(case, line) == f.get("id")
    if _enough(t["door"], line, 0.5, 1) and _enough(t["door_all"], line, 0.5, 2):
        return "door"
    for tier, key, share, floor in (("full", "full", 0.4, 2), ("half", "half", 0.5, 1), ("cover", "first", 0.6, 1)):
        if _enough(t[key], line, share, floor) and (key not in t.get("weak", ()) or owned()):
            return tier
    return None


def _about_words(f: dict, case: dict | None) -> set:
    keys = SPOKEN + ("truth", "topic", "lifted_by")
    own = set().union(*(_tokens(str(f.get(k) or "").replace("_", " ")) for k in keys))
    return own - _others(case, f, keys)


def _same_line(a: str, b: str) -> bool:
    ta, tb = _tokens(a), _tokens(b)
    return bool(ta and tb) and len(ta & tb) >= math.ceil(0.6 * min(len(ta), len(tb)))


def is_about(f: dict, student_text: str, case: dict | None = None, evidence: str = "") -> bool:
    """A student line is about fact f when it shares a word only this fact uses, or the grader quoted it as the question."""
    if evidence and _same_line(evidence, student_text):
        return True
    return bool(_tokens(student_text) & _about_words(f, case))


def fact_status(f: dict, transcript: list[dict], case: dict | None = None, evidence: str = "") -> dict:
    """Deterministic status of one fact from the saved transcript: full, cover (tier cover or half), hint, door, or none.
    hint: the only match is a line the patient gave while the student was talking about something else."""
    t = _tiers(f, case)
    rows = [r for r in transcript if r.get("text")]
    prev_user = lambda i: next((j for j in range(i - 1, -1, -1) if rows[j].get("role") == "user"), None)
    about = lambda j: j is not None and is_about(f, rows[j]["text"], case, evidence)
    found, quote = [], {}
    rank = {"door": 0, "full": 1, "half": 2, "cover": 3}
    for i, r in enumerate(rows):
        if r.get("role") != "patient":
            continue
        # One reply can touch several facts: each sentence is also judged alone, and the matching sentence is the quote.
        parts = [r["text"]] + [s for s in re.split(r"(?<=[.!?])\s+", r["text"]) if s.strip()]
        hits = [(rank[k], len(p), p, k) for p in parts if (k := line_tier(f, p, t, case))]
        tier = min(hits)[3] if hits else None
        if hits:
            quote[i] = min(hits)[2] if tier != "full" else r["text"]
        # The door line comes when the talk ends: a match before the student said anything is the opening.
        if tier == "door" and prev_user(i) is None:
            tier = None
        if tier:
            found.append((i, tier))
    first = lambda *ts: next((i for i, k in found if k in ts), None)
    door, full = first("door"), first("full")
    covers = [i for i, k in found if k in ("half", "cover")]
    if door is not None and (full is None or door <= full):
        status, at = "door", door
    elif full is not None:
        status, at = "full", full
    elif covers:
        asked = [i for i in covers if about(prev_user(i))]
        status, at = ("cover", asked[0]) if asked else ("hint", covers[0])
    else:
        status, at = "none", None
    tier = ("half" if dict(found)[at] == "half" else "cover") if status in ("cover", "hint") else status
    out = {"status": status, "tier": tier, "at": at,
           "patient_said": _short(quote.get(at, rows[at]["text"])) if at is not None else "", "student_before": "", "student_at": None,
           "asked_later": status == "hint" and any(rows[j].get("role") == "user" and about(j) for j in range(at + 1, len(rows)))}
    prev = prev_user(at) if at is not None else None
    # Door: the line before is the student closing the talk, shown as is. Otherwise only a line about this fact is shown.
    if prev is not None and (status == "door" or about(prev)):
        out["student_before"], out["student_at"] = _short(rows[prev]["text"]), prev
    return out


def _turn_rows(transcript: list[dict], history: list[dict]) -> dict:
    """Map the index of each student line (in the text rows of the transcript) to its mood history row, matched by the text the
    scorer stored; history rows that match no line are left out."""
    rows = [r for r in transcript if r.get("text")]
    users = [i for i, r in enumerate(rows) if r.get("role") == "user"]
    out, k = {}, 0
    for j, h in enumerate(history or []):
        said = " ".join(str(h.get("said") or "").split())
        for p in range(k, len(users)):
            if " ".join(rows[users[p]]["text"][:120].split()) == said:
                out[users[p]] = dict(h, turn=j + 1)
                k = p + 1
                break
    return out


def _need_for(case: dict, row: dict | None):
    """Only a need the mood history recorded as broken near that row; a guessed need would repeat under unrelated facts."""
    by_id = {n["id"]: n for n in case.get("needs") or []}
    for nid in (row or {}).get("needs_violated") or []:
        if nid in by_id and by_id[nid].get("met_by"):
            return by_id[nid]
    return None


def fact_title(f: dict) -> str:
    t = " ".join(str(f.get("topic") or f.get("id") or "").replace("_", " ").split())
    return t[:1].upper() + t[1:] if t else "Finding"


def fact_detail(f: dict) -> str:
    """The case truth, unless it is an author's note instead of a finding."""
    t = str(f.get("truth") or "").strip()
    return "" if NOTE.search(t) else t


def _cause(case: dict, row: dict) -> str:
    name, by_id = first_name(case), {n["id"]: n for n in case.get("needs") or []}
    ev = row.get("event")
    if row.get("needs_violated") or ev == "need_violated":
        n = next((by_id[x] for x in row.get("needs_violated") or [] if x in by_id), None)
        return f"Just before, your line broke what {name} needed: {_lower_first(n['need'])}." if n else f"Just before, your line broke what {name} needed."
    if ev == "rupture":
        return "Just before, the talk broke down" + (f" ({row['reason']})." if row.get("reason") else ".")
    return f"Just before, {name} dropped a hint and you moved on."


def held_back(case: dict, transcript: list[dict], history: list[dict], graded: list[dict] | None = None) -> list[dict]:
    name, he = first_name(case), _pronoun(case)
    turns = _turn_rows(transcript, history)
    grader = {g["id"]: g for g in graded or [] if isinstance(g, dict) and g.get("id")}
    self_word = {"she": "herself", "they": "themself"}.get(he, "himself")
    out, seen = [], set()
    for f in case["facts"]:
        if not _hidden(f):
            continue
        g = grader.get(f["id"], {})
        evidence = str(g.get("evidence") or "") if g.get("elicited") else ""
        st = fact_status(f, transcript, case, evidence)
        if st["status"] in ("cover", "hint", "none") and g.get("elicited"):
            st.update(status="full", tier="full", source="grader")
            # The grader's evidence is sometimes its own comment: only a real student line from the transcript is quoted.
            said = next((t["text"] for t in transcript if t.get("role") == "user" and t.get("text") and evidence and _same_line(evidence, t["text"])), "")
            if said and not st["student_before"]:
                st["student_before"] = _short(said)
        row = None
        if st["status"] == "cover" and st["at"] is not None:
            for ui in sorted((u for u in turns if u < st["at"]), reverse=True)[:2]:
                r = turns[ui]
                if r.get("event") in BLAME_EVENTS or r.get("needs_violated"):
                    row = r
                    break
        if st["status"] == "full":
            cause = ""
        elif st["status"] == "door":
            cause = f"You learned this only because {he} raised it."
        elif st["status"] == "hint":
            cause = f"{name} mentioned this {self_word}." + ("" if st["asked_later"] else " You did not follow it up.")
        elif row:
            cause = _cause(case, row)
        else:
            cause = COVER_CAUSE.format(name=name) if st["status"] == "cover" else NEUTRAL_CAUSE
        need = None if st["status"] == "full" else _need_for(case, row)
        lifted = f"Try instead: {_lower_first(f['lifted_by']).rstrip('.')}." if f.get("lifted_by") else ""
        by_need = f"Try instead: {name} opens to a doctor who {need['met_by'].rstrip('.')}." if need else ""
        try_instead = "" if st["status"] == "full" else (by_need if by_need and by_need not in seen else lifted)
        if try_instead in seen and try_instead != lifted:
            try_instead = ""
        seen.add(try_instead)
        reason = f"Why {name} held back: {_lower_first(f.get('barrier', '')).rstrip('.')}." if f.get("barrier") else ""
        out.append({"id": f["id"], "topic": f["topic"], "title": fact_title(f), "detail": fact_detail(f), "truth": fact_detail(f) or fact_title(f),
                    "critical": f["critical"], "status": st["status"],
                    "label": STATUS_LABEL[st["status"]].format(name=name).replace("himself", self_word),
                    "tier": st["tier"], "patient_said": st["patient_said"], "student_before": st["student_before"],
                    "reason": reason, "cause": cause, "blamed": bool(row), "try_instead": try_instead,
                    "source": st.get("source", "transcript")})
    return out


def needs_report(case: dict, history: list[dict]) -> list[dict]:
    h = history or []
    unscored = any(r.get("scored") is not True for r in h)
    out = []
    for n in case.get("needs") or []:
        met = [j + 1 for j, r in enumerate(h) if n["id"] in (r.get("needs_met") or [])]
        bad = [j + 1 for j, r in enumerate(h) if n["id"] in (r.get("needs_violated") or [])]
        if met or bad:
            parts = [(ts[0], f"{word} at {_turn_list(ts)}.") for word, ts in (("Met", met), ("Broken", bad)) if ts]
            status = "met" if met and (not bad or met[-1] > bad[-1]) else "violated"
            text = " ".join(p for _, p in sorted(parts))
        elif unscored or not h:
            status, text = "not_scored", "Not scored."
        else:
            status, text = "none", "Did not come up."
        out.append({"id": n["id"], "need": n["need"], "status": status, "text": text, "met_turns": met, "violated_turns": bad})
    return out


def _turn_list(ts: list[int]) -> str:
    ts = [str(t) for t in ts]
    if len(ts) == 1:
        return f"turn {ts[0]}"
    return f"turns {', '.join(ts[:-1])} and {ts[-1]}"


def _turns_word(n: int) -> str:
    w = WORDS[n] if n < len(WORDS) else str(n)
    return f"{w} turn{'s' if n != 1 else ''}"


def ruptures(case: dict, history: list[dict]) -> list[str]:
    he = _pronoun(case).capitalize()
    obj = {"He": "him", "She": "her"}.get(he, "them")
    h = history or []
    lines = []
    for j, r in enumerate(h):
        if r.get("rupture") != j + 1:
            continue
        what = f"you cut {obj} off" if r.get("interrupted") else (f"you said “{_short(r.get('said'), 70)}”" if r.get("said") else "your line")
        line = f"{he} closed after {what}."
        k = next((k for k in range(j + 1, len(h)) if h[k].get("event") == "repair" and h[k].get("rupture") is None), None)
        line += f" You repaired it {_turns_word(k - j)} later." if k is not None else " It was never repaired."
        lines.append(line)
    return lines


def debrief(case: dict, transcript: list[dict], history: list[dict], graded: list[dict] | None = None) -> dict:
    h = history or []
    unscored = sum(1 for r in h if r.get("scored") is not True)
    return {"name": first_name(case), "held_back": held_back(case, transcript, h, graded), "needs": needs_report(case, h),
            "ruptures": ruptures(case, h), "turns": len(h), "unscored": unscored}


def _answered(case: dict, fb: dict, transcript: list[dict], d: dict) -> set:
    door = {r["id"] for r in d["held_back"] if r["status"] == "door"}
    ids = {r["id"] for r in d["held_back"] if r["status"] == "full"}
    ids |= {f["id"] for f in fb.get("facts") or [] if f.get("elicited") and f["id"] not in door}
    for f in case["facts"]:
        if not _hidden(f) and fact_status(f, transcript, case)["status"] == "full":
            ids.add(f["id"])
    return ids


def prune_do_better(case: dict, items: list, answered: set) -> list:
    """Drop items that only name findings the transcript shows were asked and answered; an item that also names an open finding stays."""
    text = lambda f: _tokens(f"{f['truth']} {f.get('lay', '')} {f['topic'].replace('_', ' ')}")
    got = set().union(*[text(f) for f in case["facts"] if f["id"] in answered])
    rest = set().union(*[text(f) for f in case["facts"] if f["id"] not in answered])
    only_got, only_rest = got - rest, rest - got
    keep = []
    for it in items or []:
        t = _tokens(it)
        if t & only_got and not t & only_rest:
            continue
        keep.append(it)
    return keep


def apply_debrief(case: dict, fb: dict, transcript: list[dict], history: list[dict]) -> dict:
    """Adds fb["debrief"]; a fact the patient raised at the door no longer counts as found; do-better lists drop answered findings."""
    # A failed grading run leaves every fact unelicited: that is no evidence, so the rows then rest on the transcript alone.
    graded = None if fb.get("error") else fb.get("facts")
    d = debrief(case, transcript, history, graded)
    d["grader"] = graded is not None
    fb["debrief"] = d
    door = {r["id"] for r in d["held_back"] if r["status"] == "door"}
    facts = fb.get("facts") or []
    for f in facts:
        if f["id"] in door:
            f["elicited"], f["door"] = False, True
    if facts:
        crit = [f for f in facts if f["critical"]]
        fb["coverage"] = round(100 * sum(f["elicited"] for f in facts) / max(1, len(facts)))
        fb["critical_coverage"] = round(100 * sum(f["elicited"] for f in crit) / max(1, len(crit)))
    answered = _answered(case, fb, transcript, d)
    for k in ("missed_red_flags", "improvements"):
        if fb.get(k):
            fb[k] = prune_do_better(case, fb[k], answered)
    return fb
