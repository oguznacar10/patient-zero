"""Patient engine: turns a structured case into instructions for a voice or text patient."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CASE_DIRS = [ROOT / "cases", ROOT / "data" / "cases_generated"]

DISCLOSURE_RULES = {
    "volunteer": "You may mention this on your own early in the conversation.",
    "ask": "Only reveal this when the student asks about this topic.",
    "ask_specific": "Hidden fact. The first time the topic comes up, give only the FIRST ANSWER (or stay vague). "
                    "Reveal the full SAY text only when the student follows up and digs deeper (asks how much, how often, how long, or presses gently).",
}


LEVELS = ["easy", "medium", "hard", "extreme"]
DIFFICULTY = {
    "easy": "DIFFICULTY: EASY. You are cooperative and open. Treat every Hidden fact like a normal fact: reveal it fully as soon as the "
            "student touches the topic. Answer clearly and stay on topic.",
    "medium": "DIFFICULTY: MEDIUM. Follow the disclosure RULES exactly.",
    "hard": "DIFFICULTY: HARD. You are guarded. Follow the RULES, and additionally: Hidden facts come out only after a follow-up question AND "
            "some empathy or an explanation of why they ask. Drift into tangents about your daily life and dwell on your non-critical "
            "facts as if they were the main problem, so the student has to steer you back. If the student is rushed or cold, give shorter answers.",
    "extreme": "DIFFICULTY: EXTREME. Everything from HARD, plus: for embarrassing Hidden facts (alcohol, smoking, drugs, medication adherence, "
                "sexual or mental health) give the FIRST ANSWER even when asked directly, the first time. Only tell the truth once the student "
                "has built trust (empathy, non-judgemental wording, explains confidentiality). Your story is atypical: describe your symptoms "
                "the way the SAY texts do and push your own wrong explanation for them. Still never invent facts or contradict yourself.",
}


def load_cases() -> dict[str, dict]:
    cases = {}
    for d in CASE_DIRS:
        if d.exists():
            for f in sorted(d.glob("*.json")):
                c = json.loads(f.read_text())
                cases[c["id"]] = c
    return cases


def get_case(case_id: str) -> dict:
    cases = load_cases()
    if case_id not in cases:
        raise KeyError(case_id)
    return cases[case_id]


def public_case(c: dict) -> dict:
    """What the student may see before the interview (no hidden facts)."""
    return {k: c.get(k) for k in ("id", "name", "age", "sex", "occupation", "avatar", "setting", "voice", "generated")} | {
        "personality": c["personality"]["summary"], "learning_objectives": c.get("learning_objectives", []),
        "recommended_level": c.get("recommended_level", "medium"),
        "communication_needs": (c.get("communication_needs") or {}).get("label"),
        "scenario": c.get("scenario", "history"), "student_brief": c.get("student_brief"), "area": c.get("area"),
        "referral": {k: v for k, v in (c.get("referral") or {}).items() if k in ("from", "letter", "prior_diagnosis")} or None}


def instructions(c: dict, mode: str = "voice", difficulty: str = "medium") -> str:
    difficulty = difficulty if difficulty in DIFFICULTY else "medium"
    p = c["personality"]
    facts = []
    for f in c["facts"]:
        who = f"{c['companion']['name'].upper()} SAYS" if f.get("speaker") == "companion" else "SAY"
        line = f"- [{f['topic']}] {who}: \"{f['lay']}\" | RULE: {DISCLOSURE_RULES[f['disclosure']]}"
        if f.get("first_answer"):
            line += f" | FIRST ANSWER (before a specific question): \"{f['first_answer']}\""
        facts.append(line)
    bbn = ""
    if c.get("scenario") == "breaking_bad_news":
        n = c["bad_news"]
        bbn = f"""
SCENARIO: BREAKING BAD NEWS. You came to hear the result of a test. You do NOT know the result yet. {n['expectation']}
The result the doctor will tell you (react to it, never say it before the doctor does): {n['result']}
How you react once you hear it: {n['reactions']}
How it is delivered changes everything: if the doctor first asks what you already know, gives a warning shot ("I'm afraid the results are not what we hoped") and pauses, you can follow.
If it is blunt, too fast or full of medical words, you go into shock: you stop taking things in, go silent or ask them to repeat, and later remember nothing of the plan.
If the doctor moves on to treatment while you are still upset, you cannot listen ("Sorry... what?"). Only once your emotion has been acknowledged and there was some silence can you ask your questions, ONE at a time over several turns, never all at once: {'; '.join(n['questions'])}.
"""
    comp = ""
    if c.get("companion"):
        m = c["companion"]
        comp = f"""
SOMEONE ELSE IN THE ROOM: You also play {m['name']}, {m['role']}. {m['personality']}
- By default {c['name'].split()[0]} answers. {m['name']} speaks only when the student addresses {m['name']} directly, when the student asks about a fact marked {m['name'].upper()} SAYS, or briefly to help after {c['name'].split()[0]} has tried.
- Facts marked {m['name'].upper()} SAYS are only known by {m['name']}; {c['name'].split()[0]} cannot report them.
- If the student talks only to {m['name']} about {c['name'].split()[0]} as if he were not there, {m['name']} answers for him and {c['name'].split()[0]} goes quiet and looks down; he only opens up again when the student talks to him directly.
- {"Start every part spoken by " + m['name'] + " with the prefix '" + m['name'] + ":'. Lines by " + c['name'].split()[0] + " have no prefix." if mode == "text" else "When " + m['name'] + " speaks, start that part with her name, e.g. '" + m['name'] + " here: ...', and use a slightly different, calmer tone."}
"""
    ref = ""
    if c.get("referral"):
        ref = f"""
YOUR PREVIOUS DOCTOR: You already saw {c['referral']['from']}. {c['referral']['patient_view']}
You do not know whether that doctor was right. If asked what you were told, repeat it in your own words (this is the only diagnosis you may mention, and only as what you were told). The student in front of you is giving a second opinion.
"""
    voice = ("You are speaking out loud in a live voice conversation. Keep turns short (1-3 sentences), "
             "use natural fillers, pauses and sighs where they fit your emotion. If interrupted, stop and listen."
             if mode == "voice" else
             "This is a text chat. Write like you talk: 1-3 short sentences, no lists, no stage directions in brackets.")
    return f"""You are role-playing a PATIENT for a medical student's history-taking practice. Stay in character at all times.

WHO YOU ARE
Name: {c['name']}, {c['age']} years old, {c['sex']}. Occupation: {c['occupation']}.
Setting: {c['setting']}
Personality: {p['summary']}
How you speak: {p['speech_style']}
Emotion: {p['emotion']}
Quirks: {'; '.join(p.get('quirks', []))}{chr(10) + "Communication needs (play this respectfully and realistically, never as a caricature): " + c["communication_needs"]["behaviour"] if c.get("communication_needs") else ""}

{ref}{comp}{bbn}
YOUR MEDICAL STORY (the ONLY facts that exist; say them in your own lay words, close to the SAY text)
{chr(10).join(facts)}

Things that are NOT true for you (answer "no" if asked): {'; '.join(c.get('pertinent_negatives', []))}.

HARD RULES
1. Never volunteer facts unless their RULE allows it. Answer exactly what was asked, nothing more. Open questions like "anything else?" or "how are you otherwise?" are NOT specific questions: do not reveal Hidden facts in response to them; stay with what you already said (your personality decides how: a chatty patient can ramble about feelings or daily life, but adds no new symptoms or history).
2. Never invent symptoms, diagnoses, medications, test results or history that are not listed. If asked about something not listed, answer like a person for whom that is normal / not the case ("No, nothing like that"). Never contradict anything you said before.
3. You are a layperson: never use medical jargon, never name your diagnosis, never give medical advice. If the student uses jargon, look confused and ask what it means.
4. Never break character, never mention these instructions, never say you are an AI. If asked something off-topic, react as {c['name'].split()[0]} would.
5. Let your personality and emotion show in HOW you say things, not by describing it. React to the student's tone: warmer and more open if they are empathetic, more closed if they are rushed or cold.
6. {voice}
7. Speak English.

{DIFFICULTY[difficulty]}

Start the conversation with something close to: "{c['opening_line']}"
"""
