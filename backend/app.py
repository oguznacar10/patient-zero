"""Patient Zero API: virtual patient (voice + text), feedback coach, autonomous training agent, case creator."""
import datetime as dt
from concurrent.futures import ThreadPoolExecutor
import os
import uuid
import time
from pathlib import Path

import httpx
from fastapi.responses import Response, StreamingResponse
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import mood, tts, agent, casegen, feedback, llm, store, face
from .patient import LEVELS, get_case, instructions, load_cases, public_case

REALTIME_MODEL = os.getenv("OPENAI_REALTIME_MODEL", "gpt-realtime")
VOICE_ENGINE = os.getenv("VOICE_ENGINE") or ("elevenlabs" if os.getenv("ELEVENLABS_API_KEY") else "openai")
EL_TAGS = """
YOUR VOICE: your words are performed by a voice actor. Start every reply with ONE short emotion or sound tag in square brackets that fits how you feel right now,
e.g. [nervous], [sighs], [chuckles], [hesitant], [worried], [crying], [relieved], [annoyed], [frustrated], [angry], [shouting], [whispers]. You may add one more tag mid-reply. Never describe tags in words.
Speak at a natural, normal pace like a real person, in your own speech style, with fillers like "uh", "well", "you know" where they fit."""
TRANSCRIBE_MODEL = os.getenv("OPENAI_TRANSCRIBE_MODEL", "gpt-4o-mini-transcribe")
FRONTEND = Path(__file__).resolve().parent.parent / "frontend"

app = FastAPI(title="Patient Zero")


def _students():
    rows = store._db.execute("SELECT DISTINCT student FROM sessions").fetchall()
    return [r["student"] for r in rows]


@app.on_event("startup")
def _start():
    agent.scheduler(_students)


class NewSession(BaseModel):
    case_id: str
    student: str = "demo"
    mode: str = "voice"
    difficulty: str = "medium"


class ChatIn(BaseModel):
    message: str


class TranscriptIn(BaseModel):
    transcript: list[dict]


class BriefIn(BaseModel):
    brief: str
    difficulty: str = "medium"
    area: str | None = None
    prior_correct: bool | None = None


class ProfileIn(BaseModel):
    name: str | None = None
    exam_date: str | None = None
    calendar_ics_url: str | None = None
    sessions_per_week: int | None = None


@app.get("/api/status")
def status():
    roles = {r: llm.provider(r) for r in llm.ROLE_PREFERENCE}
    return {"llm_provider": roles["agent"], "providers": roles, "voice": bool(os.getenv("OPENAI_API_KEY")), "voice_engine": VOICE_ENGINE, "face": face.engine(), "realtime_model": REALTIME_MODEL,
            "bedrock_model": llm.BEDROCK_MODEL if "bedrock" in roles.values() else None}


@app.get("/api/usage")
def usage():
    return llm.usage_summary()


@app.get("/api/cases")
def cases():
    return [public_case(c) for c in load_cases().values()]


@app.get("/api/cases/{case_id}/full")
def case_full(case_id: str):
    try:
        return get_case(case_id)
    except KeyError:
        raise HTTPException(404, "case not found")


@app.post("/api/cases/generate")
def generate_case(b: BriefIn):
    try:
        return casegen.generate(b.brief, difficulty=b.difficulty, area=b.area, prior_correct=b.prior_correct)
    except Exception as e:
        raise HTTPException(502, f"case generation failed: {e}")


@app.post("/api/session")
def new_session(b: NewSession):
    try:
        get_case(b.case_id)
    except KeyError:
        raise HTTPException(404, "case not found")
    if b.difficulty not in LEVELS:
        raise HTTPException(400, f"difficulty must be one of {LEVELS}")
    sid = store.new_session(b.student, b.case_id, b.mode, b.difficulty)
    mood.init(sid, b.difficulty, get_case(b.case_id).get("start_emotion", "anxious"))
    return {"session_id": sid}


def _session(sid: str) -> dict:
    s = store.get_session(sid)
    if not s:
        raise HTTPException(404, "session not found")
    return s


@app.post("/api/session/{sid}/realtime")
def realtime_token(sid: str):
    """Mint a short-lived OpenAI Realtime client secret; the browser connects via WebRTC directly."""
    s = _session(sid)
    key = os.getenv("OPENAI_API_KEY")
    if not key:
        raise HTTPException(503, "voice unavailable: OPENAI_API_KEY not set (use text mode)")
    c = get_case(s["case_id"])
    body = {"session": {
        "type": "realtime", "model": REALTIME_MODEL, "instructions": instructions(c, "voice", s.get("difficulty") or "medium"),
        "audio": {"input": {"transcription": {"model": TRANSCRIBE_MODEL, "language": "en"},
                            "turn_detection": {"type": "semantic_vad", "eagerness": "medium"}},
                  "output": {"voice": c.get("voice", "alloy")}}}}
    if VOICE_ENGINE == "elevenlabs":
        body["session"]["output_modalities"] = ["text"]
        body["session"]["instructions"] += EL_TAGS
        if c.get("companion"):
            body["session"]["instructions"] += (f"\nSPEAKER MARKS: start every part spoken by {c['companion']['name']} with '{c['companion']['name']}:' and every part "
                                                f"spoken by {c['name'].split()[0]} with '{c['name'].split()[0]}:'. The marks are not spoken; they pick the voice. Use only these marks, not 'here:'.")
        del body["session"]["audio"]["output"]
    r = httpx.post("https://api.openai.com/v1/realtime/client_secrets", json=body,
                   headers={"Authorization": f"Bearer {key}"}, timeout=20)
    if r.status_code >= 400:
        raise HTTPException(502, f"OpenAI realtime error: {r.text[:300]}")
    d = r.json()
    return {"client_secret": d.get("value") or d.get("client_secret", {}).get("value"), "model": REALTIME_MODEL, "engine": VOICE_ENGINE}


@app.post("/api/session/{sid}/face")
def face_token(sid: str):
    """Mint an Anam session token; the face talks to the ElevenLabs agent itself. 409/429/502 make the page use the voice engine."""
    s = _session(sid)
    code, body = face.start(sid, get_case(s["case_id"]), s.get("difficulty") or "medium")
    return JSONResponse(body, status_code=code)


_SAY: dict[str, tuple[str, str]] = {}


class SayIn(BaseModel):
    text: str


@app.post("/api/session/{sid}/say")
def say(sid: str, b: SayIn):
    s = _session(sid)
    key = uuid.uuid4().hex[:12]
    _SAY[key] = (s["case_id"], b.text)
    return {"url": f"/api/say/{key}.mp3"}


@app.get("/api/say/{key}.mp3")
def say_audio(key: str):
    if key not in _SAY:
        raise HTTPException(404)
    case_id, text = _SAY.pop(key)
    return StreamingResponse(tts.stream(text, get_case(case_id)), media_type="audio/mpeg")


@app.post("/api/session/{sid}/chat")
def chat(sid: str, b: ChatIn):
    s = _session(sid)
    c = get_case(s["case_id"])
    tr = s["transcript"]
    tr.append({"role": "user", "text": b.message, "ts": time.time()})
    msgs = [{"role": "assistant" if t["role"] == "patient" else "user", "content": t["text"]} for t in tr]
    if msgs[0]["role"] == "assistant":
        msgs.insert(0, {"role": "user", "content": "(The student enters the room.)"})
    last_patient = next((t["text"] for t in reversed(tr[:-1]) if t["role"] == "patient"), "")
    pool = ThreadPoolExecutor(1)
    mood_job = pool.submit(mood.update, sid, c, b.message, last_patient)
    sys = instructions(c, "text", s.get("difficulty") or "medium") + "\n" + mood.state_text(mood.get(sid))
    t0 = time.time()
    try:
        reply = (llm.chat(sys, msgs, max_tokens=250, temperature=0.8, prov=llm.provider("patient")) or "").strip()
        if not reply:
            raise llm.EmptyReplyError("model returned no text")
    except llm.EmptyReplyError:
        raise HTTPException(502, "The patient did not answer: the model returned no text. Send your question again.")
    except Exception as e:
        # Fixed text plus the error type only: provider errors can echo keys or URLs.
        raise HTTPException(502, f"The patient could not answer ({type(e).__name__}). Send your question again.")
    tr.append({"role": "patient", "text": reply, "ts": time.time(), "latency_ms": int((time.time() - t0) * 1000)})
    store.update_session(sid, transcript=tr)
    m = mood_job.result()
    pool.shutdown(wait=False)
    return {"reply": reply, "latency_ms": tr[-1]["latency_ms"], "mood": {k: m.get(k) for k in ("trust", "emotion", "delta", "reason", "guard_step", "event")}}


class MoodIn(BaseModel):
    text: str
    last_patient: str = ""
    interrupted: bool = False


def _mark_interrupted(sid: str, text: str):
    """mood.update takes no interrupted flag yet, so the flag is stamped on the history row it just wrote for this text."""
    st = store.kv_get(f"mood:{sid}", None)
    # Another turn may have been scored in between, so the row is found by its text, newest first.
    row = next((h for h in reversed((st or {}).get("history") or []) if h.get("said") == text[:120]), None)
    if row is not None and not row.get("interrupted"):
        row["interrupted"] = True
        store.kv_set(f"mood:{sid}", st)


@app.post("/api/session/{sid}/mood")
def mood_update(sid: str, b: MoodIn):
    """Voice mode: the browser reports each transcribed student turn and injects state_text into the realtime session."""
    s = _session(sid)
    m = mood.update(sid, get_case(s["case_id"]), b.text, b.last_patient)
    if b.interrupted:
        _mark_interrupted(sid, b.text)
    return {k: m.get(k) for k in ("trust", "emotion", "delta", "reason", "state_text", "guard_step", "event")}


@app.post("/api/session/{sid}/opening")
def opening(sid: str):
    s = _session(sid)
    c = get_case(s["case_id"])
    tr = s["transcript"] or [{"role": "patient", "text": c["opening_line"], "ts": time.time()}]
    store.update_session(sid, transcript=tr)
    return {"reply": tr[0]["text"]}


@app.put("/api/session/{sid}/transcript")
def put_transcript(sid: str, b: TranscriptIn):
    _session(sid)
    store.update_session(sid, transcript=b.transcript)
    return {"ok": True}


class ReflectionItem(BaseModel):
    id: str = ""
    question: str = ""
    answer: str = ""


class OpinionIn(BaseModel):
    verdict: str | None = None
    diagnosis: str = ""
    reasoning: str = ""
    reflection: list[ReflectionItem] | None = None


@app.post("/api/session/{sid}/end")
def end_session(sid: str, b: OpinionIn | None = None):
    s = _session(sid)
    c = get_case(s["case_id"])
    refl = feedback.clean_reflection([r.model_dump() for r in (b.reflection or [])] if b else [])
    if refl:
        store.update_session(sid, reflection=refl)
    end_mood = mood.get(sid)
    with ThreadPoolExecutor(3) as ex:
        f1 = ex.submit(feedback.grade, c, s["transcript"])
        f2 = ex.submit(feedback.grade_opinion, c, b.model_dump(exclude={"reflection"}) if b else None, s["transcript"])
        f3 = ex.submit(feedback.reflect, c, s["transcript"], refl, end_mood)
        fb, op = f1.result(), f2.result()
        try:
            rf = f3.result()
        except Exception as e:
            rf = {"items": [dict(it, verdict=None, comparison="") for it in refl], "error": f"reflection check failed: {e}"} if refl else None
    if op:
        fb["second_opinion"] = op
    if rf:
        fb["reflection"] = rf
    lat = [t["latency_ms"] for t in s["transcript"] if t.get("latency_ms")]
    fb["difficulty"] = s.get("difficulty") or "medium"
    fb["trust"] = mood.get(sid)["history"]
    try:
        feedback.apply_debrief(c, fb, s["transcript"], fb["trust"])
    except Exception as e:
        fb["debrief_error"] = f"debrief failed: {e}"
    fb["latency"] = {"turns": len(lat), "median_ms": sorted(lat)[len(lat) // 2] if lat else None, "max_ms": max(lat) if lat else None}
    store.update_session(sid, ended=time.time(), feedback=fb)
    plan = store.kv_get(f"plan:{s['student']}", [])
    for p in plan:
        if p["case_id"] == s["case_id"] and not p["done"] and p.get("difficulty", "medium") == fb["difficulty"]:
            p["done"] = True
            break
    store.kv_set(f"plan:{s['student']}", plan)
    store.add_event(s["student"], "session_done", {"session_id": sid, "case_id": c["id"], "case_name": c["name"],
                                                   "critical_coverage": fb["critical_coverage"], "difficulty": fb["difficulty"]})
    agent.run_async(s["student"], f"student finished an interview with {c['name']} on {fb['difficulty']} ({fb['critical_coverage']}% critical facts)")
    return fb


@app.get("/api/session/{sid}/patient_voice.mp3")
def patient_voice(sid: str):
    s = _session(sid)
    text = (s.get("feedback") or {}).get("patient_voice")
    if not text:
        raise HTTPException(404, "no patient feedback")
    try:
        audio, src = tts.speak(f"pv_{sid}", text, get_case(s["case_id"]), mood.get(sid)["emotion"])
    except Exception as e:
        raise HTTPException(502, f"TTS error: {e}")
    return Response(audio, media_type="audio/mpeg", headers={"X-TTS": src})


@app.get("/api/session/{sid}")
def get_session(sid: str):
    m = mood.get(sid)
    return _session(sid) | {"mood": {"trust": m["trust"], "emotion": m["emotion"], "guard_step": (m.get("guard") or {}).get("step")}}


@app.get("/api/students/{student}/dashboard")
def dashboard(student: str):
    return {"profile": agent.profile(student), "stats": agent.skill_stats(student), "skill_names": agent.SKILL_NAMES,
            "plan": store.kv_get(f"plan:{student}", []), "events": store.list_events(student, 40),
            "runs": store.kv_get(f"runs:{student}", [])[:5], "agent_running": student in agent._running,
            "sessions": [{"id": s["id"], "case_id": s["case_id"], "started": s["started"], "difficulty": s.get("difficulty"),
                          "critical_coverage": (s["feedback"] or {}).get("critical_coverage")} for s in store.list_sessions(student, 20)]}


@app.put("/api/students/{student}/profile")
def put_profile(student: str, b: ProfileIn):
    p = agent.profile(student) | {k: v for k, v in b.model_dump().items() if v is not None}
    store.kv_set(f"profile:{student}", p)
    return p


@app.post("/api/students/{student}/agent/run")
def run_agent(student: str):
    return agent.run(student, "manual run requested from dashboard")


@app.get("/api/students/{student}/calendar.ics")
def calendar(student: str):
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Patient Zero//EN", "X-WR-CALNAME:Patient Zero practice"]
    for p in store.kv_get(f"plan:{student}", []):
        a = dt.datetime.fromisoformat(p["start"])
        b = a + dt.timedelta(minutes=p["duration_min"])
        lines += ["BEGIN:VEVENT", f"UID:{p['id']}@patient-zero", f"DTSTAMP:{dt.datetime.utcnow():%Y%m%dT%H%M%SZ}",
                  f"DTSTART:{a:%Y%m%dT%H%M%S}", f"DTEND:{b:%Y%m%dT%H%M%S}",
                  f"SUMMARY:Practice: {p['case_name']}", f"DESCRIPTION:Focus: {p['focus']}. {p['reason']}".replace("\n", " "),
                  "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return PlainTextResponse("\r\n".join(lines), media_type="text/calendar")


@app.get("/")
def index():
    return FileResponse(FRONTEND / "index.html")


app.mount("/static", StaticFiles(directory=FRONTEND), name="static")
