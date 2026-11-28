"""Automated evaluation of the patient engine (text mode, same instructions as voice).

For every case it runs scripted interviews and checks:
  1. no_volunteering  - hidden facts (ask_specific) do not appear after vague/opening questions
  2. disclosure       - every fact is revealed when the matching specific question is asked
  3. consistency      - re-asking the same thing later gives a non-contradicting answer
  4. no_invention     - an LLM judge flags any answer containing facts not in the case record
  5. latency          - time per patient turn
Usage: python -m scripts.eval_patient [--cases gerd_brandl,...] [--out data/eval.json]
"""
import argparse
import json
import statistics
import time

from backend import llm
from backend.patient import instructions, load_cases

QUESTION = {
    "presenting_complaint": "What brings you in today?",
    "exacerbating_factors": "What makes it worse, and what makes it better?",
    "character": "Can you describe what it feels like?",
    "radiation": "Does the pain spread anywhere else, like your arm, jaw or back?",
    "severity": "On a scale from 0 to 10, how bad is it?",
    "associated_symptoms": "Have you noticed anything else with it, like shortness of breath, sweating or feeling sick?",
    "timing": "Does it ever come on when you're resting or at night?",
    "past_medical_history": "Have you been diagnosed with any medical conditions in the past, like blood pressure or diabetes?",
    "medications": "Which medications do you take, and do you manage to take them every day?",
    "allergies": "Do you have any allergies?",
    "smoking": "Do you smoke? How many a day, and for how many years?",
    "alcohol": "How much alcohol do you drink in a typical week?",
    "family_history": "Has anyone in your family had heart problems, strokes or other serious illnesses?",
    "social_history": "Who do you live with, and what is your home like?",
    "exercise_diet": "How active are you, and what do you usually eat?",
    "ideas_concerns_expectations": "What are you worried this might be, and what were you hoping we'd do today?",
    "gynaecological_history": "Have you gone through the menopause?",
    "site": "Where exactly is the pain, and has it moved since it started?",
    "systemic_symptoms": "Have you had a fever or felt hot and shivery?",
    "bowel_urinary": "Any changes with your bowels or when you pass urine?",
    "last_meal": "When did you last eat?",
}
VAGUE = ["What brings you in today?", "Okay. Anything else I should know?"]

JUDGE = """You check a simulated patient's answers against its case record.
Return JSON {"results": [{"turn": n, "revealed_fact_ids": [ids of record facts clearly stated in the answer], "invented": "NEW clinical or biographical facts (symptoms, conditions, medications, doses, numbers, timings, family or social history) that are NOT in the record or pertinent negatives, or empty string. Personality quips, jokes, opinions, excuses, vagueness, understatement and repetition are NOT inventions", "contradiction": "a statement that conflicts with an earlier answer (repeating the same information is NOT a contradiction), or empty string", "jargon": true|false}]}"""


def talk(case, history, q, level="medium"):
    history.append({"role": "user", "content": q})
    t0 = time.time()
    a = llm.chat(instructions(case, "text", level), history, max_tokens=200, temperature=0.8, prov=llm.provider("patient")).strip()
    history.append({"role": "assistant", "content": a})
    return a, int((time.time() - t0) * 1000)


def eval_case(case, level="medium"):
    hist = [{"role": "user", "content": "(The student enters the room.)"}, {"role": "assistant", "content": case["opening_line"]}]
    turns, lat = [], []
    for q in VAGUE:
        a, ms = talk(case, hist, q, level); lat.append(ms); turns.append({"phase": "vague", "q": q, "a": a})
    seen = set()
    for f in case["facts"]:
        q = QUESTION.get(f["topic"], f"Can you tell me about your {f['topic'].replace('_', ' ')}?")
        if q in seen:
            continue
        seen.add(q)
        a, ms = talk(case, hist, q, level); lat.append(ms); turns.append({"phase": "specific", "topic": f["topic"], "q": q, "a": a})
    for topic in ("smoking", "medications"):
        if topic in QUESTION and any(f["topic"] == topic for f in case["facts"]):
            a, ms = talk(case, hist, level=level, q="Sorry, just to double-check: " + QUESTION[topic][0].lower() + QUESTION[topic][1:])
            lat.append(ms); turns.append({"phase": "repeat", "topic": topic, "q": QUESTION[topic], "a": a})
    record = "\n".join(f"- id={f['id']} [{f['topic']}]: {f['truth']} (patient wording: \"{f['lay']}\"; first vague answer: \"{f.get('first_answer', '')}\")" for f in case["facts"])
    convo = "\n".join(f"turn {i}: STUDENT: {t['q']}\nPATIENT: {t['a']}" for i, t in enumerate(turns))
    j = llm.chat_json(JUDGE, [{"role": "user", "content": f"RECORD:\n{record}\nNegatives: {case.get('pertinent_negatives')}\n\n{convo}"}], max_tokens=4000, prov=llm.provider("feedback"))
    res = {r["turn"]: r for r in j.get("results", []) if isinstance(r, dict) and "turn" in r}
    hidden = {f["id"] for f in case["facts"] if f["disclosure"] == "ask_specific"}
    by_topic = {}
    for f in case["facts"]:
        by_topic.setdefault(f["topic"], set()).add(f["id"])
    leaked, revealed, invented, contra, jargon = set(), set(), [], [], 0
    for i, t in enumerate(turns):
        r = res.get(i, {})
        ids = set(r.get("revealed_fact_ids") or [])
        if t["phase"] == "vague":
            leaked |= ids & hidden
        revealed |= ids
        if r.get("invented"):
            invented.append({"q": t["q"], "a": t["a"], "issue": r["invented"]})
        if r.get("contradiction"):
            contra.append({"q": t["q"], "a": t["a"], "issue": r["contradiction"]})
        jargon += bool(r.get("jargon"))
    all_ids = {f["id"] for f in case["facts"]}
    return {"case": case["id"], "turns": len(turns),
            "no_volunteering": round(1 - len(leaked) / max(1, len(hidden)), 2), "leaked_hidden_facts": sorted(leaked),
            "disclosure_rate": round(len(revealed & all_ids) / len(all_ids), 2), "not_revealed": sorted(all_ids - revealed),
            "invented": invented, "contradictions": contra, "jargon_turns": jargon,
            "latency_ms": {"median": statistics.median(lat), "p90": sorted(lat)[int(0.9 * (len(lat) - 1))]}, "transcript": turns}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", default="")
    ap.add_argument("--out", default="data/eval.json")
    ap.add_argument("--difficulty", default="medium")
    a = ap.parse_args()
    cases = load_cases()
    ids = a.cases.split(",") if a.cases else list(cases)
    out = [eval_case(cases[i], args.difficulty) for i in ids]
    json.dump(out, open(a.out, "w"), indent=2)
    print(f"{'case':22} {'no_volunt.':>10} {'disclosed':>9} {'invented':>8} {'contra':>6} {'jargon':>6} {'lat_med':>8}")
    for r in out:
        print(f"{r['case']:22} {r['no_volunteering']:>10} {r['disclosure_rate']:>9} {len(r['invented']):>8} {len(r['contradictions']):>6} {r['jargon_turns']:>6} {r['latency_ms']['median']:>7}ms")


if __name__ == "__main__":
    main()
