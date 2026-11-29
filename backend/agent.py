"""Autonomous training coach (the agent that acts).

It wakes up on its own (after every interview, and on a schedule), looks at the student's results,
decides what to practise next, creates new patients when the library has none for a weak spot,
books practice slots into free calendar gaps before the exam, and messages the student."""
import datetime as dt
import os
import re
import threading
import time
import urllib.request
import uuid

from . import peers, casegen, llm, store

os.environ.setdefault("TZ", "Europe/Berlin")
if hasattr(time, "tzset"):  # not available on Windows
    time.tzset()
from .patient import LEVELS, load_cases, public_case

SKILL_NAMES = {"open_questions": "Open questions", "empathy": "Empathy", "structure": "Structure",
               "lay_language": "Lay language", "summarising": "Summarising", "ice": "Ideas/Concerns/Expectations"}

SYSTEM = """You are Patient Zero, an autonomous training agent for a TUM medical student preparing for their OSCE history-taking exam.
You act on your own: nobody prompts you step by step. Each time you are woken up you must:
1. Read the student's profile and recent interview results (use the tools, do not guess).
2. Decide the 1-2 most important weaknesses (low skills, repeatedly missed critical facts or topics, wrong second opinions).
   Patients cover orthopaedics, dermatology and internal medicine. Some are SECOND OPINION cases: another doctor already gave a diagnosis
   that is sometimes right and sometimes wrong. If the student gave a wrong second opinion, book another case from the same area.
3. Pick the best next patient(s) from the library for those weaknesses. Prefer patients not yet practised or scored low.
   If no case trains the weakness well, call generate_case with a precise brief (specialty, hidden facts, personality that stresses the weak skill).
4. Book concrete practice sessions with schedule_practice into FREE calendar slots (call find_free_slots first), spaced before the exam date.
   Do not book more than 2 new sessions per run, and never overlap existing bookings.
   Every booking has a difficulty: easy | medium | hard | extreme. Adapt it: if the student scored >= 80% critical facts on a level,
   book the next level up (extreme = guarded patient who lies until trust is built, atypical or combined real diseases);
   if they scored < 40%, book the same case or level again or one level down. Explain the level choice in the reason.
   Peer practice: if the student has done at least 1 interview and has no upcoming peer session, call find_practice_partner and, if there is a match,
   book ONE peer OSCE with book_peer_session (one plays the doctor, the other the examiner, then swap) in a free slot. It counts towards the 2 bookings.
5. Send the student ONE short, friendly, specific message with send_message: what you noticed (with numbers), what you booked and why.
If nothing changed since your last run and the plan is fine, only send a short nudge when the student has not practised for 2+ days, otherwise do nothing.
Be concise. Finish with a one-paragraph summary of what you did."""


def profile(student: str) -> dict:
    p = store.kv_get(f"profile:{student}") or {}
    p.setdefault("name", student)
    p.setdefault("exam_date", (dt.date.today() + dt.timedelta(days=14)).isoformat())
    p.setdefault("calendar_ics_url", "")
    p.setdefault("sessions_per_week", 4)
    return p


def skill_stats(student: str) -> dict:
    sess = [s for s in store.list_sessions(student) if s.get("feedback")]
    skills, missed, per_case, ops = {}, {}, {}, {}
    for s in sess:
        fb = s["feedback"]
        for k, v in (fb.get("skills") or {}).items():
            skills.setdefault(k, []).append(v)
        for f in fb.get("facts", []):
            if f["critical"] and not f["elicited"]:
                missed[f["topic"]] = missed.get(f["topic"], 0) + 1
        per_case.setdefault(s["case_id"], []).append(fb.get("critical_coverage", 0))
        op = fb.get("second_opinion")
        if op:
            ops.setdefault(s["case_id"], []).append("right" if op.get("verdict_correct") else "wrong")
    return {"sessions_done": len(sess), "second_opinions": ops,
            "skill_avg": {k: round(sum(v) / len(v), 1) for k, v in skills.items()},
            "missed_critical_topics": dict(sorted(missed.items(), key=lambda x: -x[1])),
            "case_scores": per_case,
            "last_session": max((s["ended"] or s["started"] for s in sess), default=None)}


def _busy_from_ics(url: str) -> list[tuple[dt.datetime, dt.datetime]]:
    busy = []
    try:
        raw = urllib.request.urlopen(url, timeout=8).read().decode("utf-8", "replace")
    except Exception:
        return busy
    raw = raw.replace("\r\n ", "")
    for ev in raw.split("BEGIN:VEVENT")[1:]:
        s = re.search(r"DTSTART[^:]*:(\d{8}T\d{6})(Z?)", ev)
        e = re.search(r"DTEND[^:]*:(\d{8}T\d{6})(Z?)", ev)
        if s and e:
            f = "%Y%m%dT%H%M%S"
            a, b = dt.datetime.strptime(s.group(1), f), dt.datetime.strptime(e.group(1), f)
            if s.group(2):  # UTC -> local naive
                off = dt.datetime.now().astimezone().utcoffset()
                a, b = a + off, b + off
            busy.append((a, b))
    return busy


def _default_busy(day: dt.date) -> list[tuple[dt.datetime, dt.datetime]]:
    """Typical clinical-semester week if no TUMonline calendar is connected (clearly a demo default)."""
    if day.weekday() >= 5:
        return []
    at = lambda h, m=0: dt.datetime.combine(day, dt.time(h, m))
    blocks = [(at(8), at(12, 30)), (at(14), at(16))]
    if day.weekday() in (1, 3):
        blocks.append((at(17), at(19)))
    return blocks


def make_tools(student: str, run_id: str) -> dict:
    def get_student_profile():
        p = profile(student)
        return {"profile": p, "stats": skill_stats(student), "today": dt.date.today().isoformat(),
                "now": dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "skill_names": SKILL_NAMES}

    def get_recent_sessions(n: int = 5):
        out = []
        for s in store.list_sessions(student, n):
            fb = s.get("feedback") or {}
            out.append({"case_id": s["case_id"], "difficulty": s.get("difficulty") or "medium", "date": dt.datetime.fromtimestamp(s["started"]).strftime("%Y-%m-%d %H:%M"),
                        "critical_coverage": fb.get("critical_coverage"), "skills": fb.get("skills"),
                        "missed": [f["truth"] for f in fb.get("facts", []) if f["critical"] and not f["elicited"]],
                        "improvements": fb.get("improvements", [])[:3]})
        return {"sessions": out}

    def list_cases():
        stats = skill_stats(student)["case_scores"]
        return {"cases": [public_case(c) | {"topics": sorted({f["topic"] for f in c["facts"]}),
                                             "times_practised": len(stats.get(cid, [])),
                                             "best_critical_coverage": max(stats.get(cid, [0]))}
                          for cid, c in load_cases().items()]}

    def generate_case(brief: str, difficulty: str = "medium"):
        c = casegen.generate(brief, author="Patient Zero coach agent", difficulty=difficulty)
        store.add_event(student, "case_generated", {"case_id": c["id"], "name": c["name"], "brief": brief, "run": run_id})
        return {"created": public_case(c)}

    def find_free_slots(days_ahead: int = 7, duration_min: int = 30):
        p = profile(student)
        busy = _busy_from_ics(p["calendar_ics_url"]) if p.get("calendar_ics_url") else None
        booked = [(dt.datetime.fromisoformat(b["start"]), dt.datetime.fromisoformat(b["start"]) + dt.timedelta(minutes=b["duration_min"]))
                  for b in store.kv_get(f"plan:{student}", [])]
        slots, now = [], dt.datetime.now()
        exam = dt.date.fromisoformat(p["exam_date"])
        for d in range(0, int(days_ahead) + 1):
            day = dt.date.today() + dt.timedelta(days=d)
            if day >= exam:
                break
            blocks = (busy if busy is not None else _default_busy(day)) + booked
            for h in range(9, 22):
                for m in (0, 30):
                    a = dt.datetime.combine(day, dt.time(h, m))
                    b = a + dt.timedelta(minutes=int(duration_min))
                    if a < now + dt.timedelta(minutes=30) or b.hour >= 22 and b.minute > 0:
                        continue
                    if any(a < y and b > x for x, y in blocks):
                        continue
                    slots.append(a.isoformat(timespec="minutes"))
        # thin out: max 4 suggestions per day
        per_day, out = {}, []
        for s in slots:
            k = s[:10]
            if per_day.get(k, 0) < 4 and (not out or s[:10] != out[-1][:10] or s[11:13] != out[-1][11:13]):
                out.append(s)
                per_day[k] = per_day.get(k, 0) + 1
        return {"calendar_source": "TUMonline iCal" if busy is not None else "default semester week (no calendar connected)",
                "exam_date": p["exam_date"], "free_slots": out[:24]}

    def schedule_practice(case_id: str, start: str, focus: str, reason: str, duration_min: int = 30, difficulty: str = "medium"):
        if difficulty not in LEVELS:
            return {"error": f"difficulty must be one of {LEVELS}"}
        cases = load_cases()
        if case_id not in cases:
            return {"error": f"unknown case {case_id}"}
        a = dt.datetime.fromisoformat(start)
        if a < dt.datetime.now():
            return {"error": f"{start} is in the past; pick a slot from find_free_slots"}
        plan = store.kv_get(f"plan:{student}", [])
        for b in plan:
            x = dt.datetime.fromisoformat(b["start"])
            if a < x + dt.timedelta(minutes=b["duration_min"]) and x < a + dt.timedelta(minutes=duration_min):
                return {"error": f"overlaps existing booking at {b['start']}"}
        item = {"id": uuid.uuid4().hex[:8], "case_id": case_id, "case_name": cases[case_id]["name"], "start": a.isoformat(timespec="minutes"),
                "duration_min": int(duration_min), "difficulty": difficulty, "focus": focus, "reason": reason, "run": run_id, "done": False}
        plan.append(item)
        plan.sort(key=lambda b: b["start"])
        store.kv_set(f"plan:{student}", plan)
        store.add_event(student, "practice_booked", item)
        return {"booked": item}

    def find_practice_partner():
        return {"matches": peers.matches(skill_stats, student)}

    def book_peer_session(peer_id: str, start: str, case_id: str, focus: str, duration_min: int = 45):
        m = next((x for x in peers.matches(skill_stats, student, top=20) if x["peer_id"] == peer_id), None)
        if not m:
            return {"error": "unknown peer; call find_practice_partner first"}
        r = schedule_practice(case_id, start, focus, f"Peer OSCE with {m['name']}: they help you with {', '.join(m['they_can_help_you_with'])}", duration_min)
        if "booked" in r:
            plan = store.kv_get(f"plan:{student}", [])
            for b in plan:
                if b["id"] == r["booked"]["id"]:
                    b["peer"] = m["name"]
            store.kv_set(f"plan:{student}", plan)
            store.add_event(student, "peer_booked", {"peer": m["name"], "start": r["booked"]["start"], "case_name": r["booked"]["case_name"],
                                                    "they_help": m["they_can_help_you_with"], "you_help": m["you_can_help_them_with"], "run": run_id})
            if m["real_student"]:
                store.add_event(peer_id, "message", {"title": f"Peer OSCE invite from {student}",
                                                     "body": f"{r['booked']['start']}: practise {r['booked']['case_name']} together.", "run": run_id})
        return r

    def send_message(title: str, body: str):
        store.add_event(student, "message", {"title": title, "body": body, "run": run_id})
        return {"sent": True}

    S = lambda props, req=(): {"type": "object", "properties": props, "required": list(req)}
    return {
        "find_practice_partner": {"description": "Students whose strong skills match this student's weak skills (and vice versa).", "schema": S({}), "fn": find_practice_partner},
        "book_peer_session": {"description": "Book a peer OSCE practice with a matched student in a free slot (ISO start).",
                              "schema": S({"peer_id": {"type": "string"}, "start": {"type": "string"}, "case_id": {"type": "string"},
                                           "focus": {"type": "string"}, "duration_min": {"type": "integer"}}, ["peer_id", "start", "case_id", "focus"]),
                              "fn": book_peer_session},
        "get_student_profile": {"description": "Profile, exam date, skill averages, repeatedly missed critical topics.", "schema": S({}), "fn": get_student_profile},
        "get_recent_sessions": {"description": "Last interviews with coverage, skill scores and missed critical facts.",
                                "schema": S({"n": {"type": "integer"}}), "fn": get_recent_sessions},
        "list_cases": {"description": "All patients in the library with topics and how often/how well the student practised them.", "schema": S({}), "fn": list_cases},
        "generate_case": {"description": "Create a NEW simulated patient from a precise brief when no existing case trains the weakness.",
                          "schema": S({"brief": {"type": "string"}, "difficulty": {"type": "string", "enum": LEVELS}}, ["brief"]), "fn": generate_case},
        "find_free_slots": {"description": "Free 30-min slots in the student's calendar before the exam.",
                            "schema": S({"days_ahead": {"type": "integer"}, "duration_min": {"type": "integer"}}), "fn": find_free_slots},
        "schedule_practice": {"description": "Book a practice interview into the student's calendar.",
                              "schema": S({"case_id": {"type": "string"}, "start": {"type": "string", "description": "ISO local datetime from find_free_slots"},
                                           "focus": {"type": "string"}, "reason": {"type": "string"}, "duration_min": {"type": "integer"},
                                           "difficulty": {"type": "string", "enum": LEVELS}},
                                          ["case_id", "start", "focus", "reason"]), "fn": schedule_practice},
        "send_message": {"description": "Send the student one short notification.",
                         "schema": S({"title": {"type": "string"}, "body": {"type": "string"}}, ["title", "body"]), "fn": send_message},
    }


_running = set()


def run(student: str, trigger: str) -> dict:
    if student in _running:
        return {"skipped": "already running"}
    _running.add(student)
    run_id = uuid.uuid4().hex[:8]
    t0 = time.time()
    try:
        res = llm.run_agent(SYSTEM, f"Trigger: {trigger}. Student id: {student}. Act now.", make_tools(student, run_id), prov=llm.provider("agent"))
    except Exception as e:
        res = {"final": f"Agent error: {e}", "trace": []}
    finally:
        _running.discard(student)
    rec = {"id": run_id, "trigger": trigger, "ts": t0, "seconds": round(time.time() - t0, 1), "final": res["final"], "trace": res["trace"]}
    runs = store.kv_get(f"runs:{student}", [])
    store.kv_set(f"runs:{student}", ([rec] + runs)[:20])
    store.add_event(student, "agent_run", {"run": run_id, "trigger": trigger, "summary": res["final"][:500]})
    return rec


def run_async(student: str, trigger: str):
    threading.Thread(target=run, args=(student, trigger), daemon=True).start()


def scheduler(students: callable, every_s: int = int(os.getenv("AGENT_INTERVAL_S", "3600"))):
    """Wakes the agent periodically for every known student (daily check-in / nudges)."""
    def loop():
        while True:
            time.sleep(every_s)
            for s in students():
                run(s, "scheduled check-in")
    threading.Thread(target=loop, daemon=True).start()
