"""Feedback coach: grades a finished interview against the case's ground truth."""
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


REFLECT = """You are an OSCE examiner. After the interview, the student answered short reflection questions in their own words.
You get the patient's hidden case record, the examiner diagnosis, how the patient felt at the end, the transcript, and the student's reflection answers (each with an id).
For each answer, judge the student's own view against what really happened in the transcript and the case record, in 1-2 short sentences addressed to the student ("you").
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
