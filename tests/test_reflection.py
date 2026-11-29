import sqlite3

import pytest
from fastapi.testclient import TestClient

from backend import agent, app as appmod, feedback, llm, store
from backend.patient import load_cases

CASE_ID = "gerd_brandl"
REFLECTION = [
    {"id": "diagnosis", "question": "What is your working diagnosis, and the one finding that decides it?", "answer": "Reflux, because the pain comes after meals"},
    {"id": "missed_question", "question": "Which question do you wish you had asked?", "answer": "I wish I had asked about weight loss"},
    {"id": "patient_feeling", "question": "How did the patient feel about you at the end, and why?", "answer": "Calm, because I listened to him"},
]


def mem_db():
    db = sqlite3.connect(":memory:", check_same_thread=False)
    db.row_factory = sqlite3.Row
    return db


@pytest.fixture
def db(monkeypatch):
    d = mem_db()
    store.migrate(d)
    monkeypatch.setattr(store, "_db", d)
    return d


def fake_llm(monkeypatch, reflect_reply=None, fail=False):
    calls = []

    def chat_json(system, messages, **kw):
        calls.append((system, messages[0]["content"]))
        if fail:
            raise RuntimeError("model down")
        if system.startswith(feedback.REFLECT[:40]):
            return reflect_reply or {"items": [{"id": "missed_question", "verdict": "correct", "comparison": "You wished you had asked about weight loss. Correct: that was the missed warning sign."}]}
        return {"facts": [], "skills": {}, "summary": "ok", "history": {}}

    def chat(*a, **kw):
        raise AssertionError("no real model call in tests")

    monkeypatch.setattr(llm, "chat_json", chat_json)
    monkeypatch.setattr(llm, "chat", chat)
    return calls


# Criterion 2: answers are stored with the session, and old sessions stay readable.
def test_old_session_without_reflection_column_reads_back(monkeypatch):
    d = mem_db()
    d.executescript("""CREATE TABLE sessions (id TEXT PRIMARY KEY, student TEXT, case_id TEXT, mode TEXT,
      started REAL, ended REAL, transcript TEXT, feedback TEXT, difficulty TEXT DEFAULT 'medium');""")
    d.execute("INSERT INTO sessions VALUES ('old1','demo','gerd_brandl','text',1.0,2.0,'[]','{\"summary\": \"x\"}','easy')")
    d.commit()
    store.migrate(d)
    monkeypatch.setattr(store, "_db", d)
    s = store.get_session("old1")
    assert s["reflection"] is None
    assert s["feedback"] == {"summary": "x"} and s["difficulty"] == "easy"


def test_reflection_round_trips_in_store(db):
    sid = store.new_session("demo", CASE_ID, "text")
    assert store.get_session(sid)["reflection"] is None
    store.update_session(sid, reflection=REFLECTION)
    assert store.get_session(sid)["reflection"] == REFLECTION
    store.migrate(db)
    assert store.get_session(sid)["reflection"] == REFLECTION


def test_clean_reflection_bounds_and_drops_empty():
    items = feedback.clean_reflection([{"id": "a", "question": "q", "answer": "  "}, "junk", {"id": "b", "question": "q", "answer": "x" * 5000}])
    assert [i["id"] for i in items] == ["b"]
    assert len(items[0]["answer"]) == feedback.REFLECT_MAX_CHARS
    assert feedback.clean_reflection(None) == []


# Criterion 3: the model judges the reflection; the student's own words come from the input, never from the model.
def test_reflect_compares_and_never_rewrites(monkeypatch):
    rewrite = {"items": [{"id": "missed_question", "verdict": "correct", "answer": "REWRITTEN BY MODEL", "comparison": "C" * 2000},
                         {"id": "diagnosis", "verdict": "bogus", "comparison": "Partly correct: the record shows something else."}]}
    calls = fake_llm(monkeypatch, reflect_reply=rewrite)
    c = load_cases()[CASE_ID]
    tr = [{"role": "patient", "text": "It burns after I eat."}, {"role": "user", "text": "When does it hurt?"}]
    out = feedback.reflect(c, tr, REFLECTION, {"trust": 72, "emotion": "relieved"})
    assert [i["answer"] for i in out["items"]] == [r["answer"] for r in REFLECTION]
    by = {i["id"]: i for i in out["items"]}
    assert by["missed_question"]["verdict"] == "correct"
    assert len(by["missed_question"]["comparison"]) == feedback.COMPARISON_MAX_CHARS
    assert by["diagnosis"]["verdict"] is None and by["diagnosis"]["comparison"].startswith("Partly")
    assert by["patient_feeling"]["comparison"] == ""
    assert "error" not in out
    system, user = calls[0]
    assert "Never rewrite" in system
    assert "I wish I had asked about weight loss" in user and "When does it hurt?" in user and "trust 72/100" in user


def test_reflect_returns_none_without_answers(monkeypatch):
    fake_llm(monkeypatch)
    assert feedback.reflect(load_cases()[CASE_ID], [], []) is None


# Criterion 4: a failing model keeps the student's text and adds a plain error.
def test_reflect_model_failure_keeps_answers(monkeypatch):
    fake_llm(monkeypatch, fail=True)
    out = feedback.reflect(load_cases()[CASE_ID], [{"role": "user", "text": "hi"}], REFLECTION)
    assert [i["answer"] for i in out["items"]] == [r["answer"] for r in REFLECTION]
    assert all(i["comparison"] == "" for i in out["items"])
    assert "model down" in out["error"]


def test_reflect_empty_model_reply_is_an_error(monkeypatch):
    fake_llm(monkeypatch, reflect_reply={"items": []})
    out = feedback.reflect(load_cases()[CASE_ID], [], REFLECTION)
    assert out["error"] and len(out["items"]) == 3


@pytest.fixture
def client(db, monkeypatch):
    monkeypatch.setattr(agent, "run_async", lambda *a, **kw: None)
    return TestClient(appmod.app)


def start(client):
    sid = client.post("/api/session", json={"case_id": CASE_ID, "student": "reflect-test", "mode": "text"}).json()["session_id"]
    client.put(f"/api/session/{sid}/transcript", json={"transcript": [{"role": "patient", "text": "It burns."}, {"role": "user", "text": "Since when?"}]})
    return sid


def test_end_stores_reflection_and_returns_comparison(client, monkeypatch):
    calls = fake_llm(monkeypatch)
    sid = start(client)
    fb = client.post(f"/api/session/{sid}/end", json={"reflection": REFLECTION}).json()
    assert [i["answer"] for i in fb["reflection"]["items"]] == [r["answer"] for r in REFLECTION]
    assert "missed warning sign" in {i["id"]: i for i in fb["reflection"]["items"]}["missed_question"]["comparison"]
    for k in ("facts", "skills", "coverage", "critical_coverage", "diagnosis", "trust", "latency", "difficulty"):
        assert k in fb
    s = client.get(f"/api/session/{sid}").json()
    assert s["reflection"] == REFLECTION
    assert s["feedback"]["reflection"] == fb["reflection"]
    assert any(c[0].startswith(feedback.REFLECT[:40]) for c in calls)


def test_end_without_reflection_keeps_old_behaviour(client, monkeypatch):
    fake_llm(monkeypatch)
    sid = start(client)
    fb = client.post(f"/api/session/{sid}/end", json={}).json()
    assert "reflection" not in fb
    assert client.get(f"/api/session/{sid}").json()["reflection"] is None


def test_end_second_opinion_with_reflection(client, monkeypatch):
    fake_llm(monkeypatch)
    so = next(c for c in load_cases().values() if c.get("referral"))
    sid = client.post("/api/session", json={"case_id": so["id"], "student": "reflect-test", "mode": "text"}).json()["session_id"]
    fb = client.post(f"/api/session/{sid}/end", json={"verdict": "agree", "diagnosis": "something", "reflection": REFLECTION}).json()
    assert fb["second_opinion"]["verdict"] == "agree"
    assert len(fb["reflection"]["items"]) == 3


def test_end_model_failure_keeps_reflection(client, monkeypatch):
    fake_llm(monkeypatch, fail=True)
    sid = start(client)
    r = client.post(f"/api/session/{sid}/end", json={"reflection": REFLECTION})
    assert r.status_code == 200
    fb = r.json()
    assert [i["answer"] for i in fb["reflection"]["items"]] == [r["answer"] for r in REFLECTION]
    assert fb["reflection"]["error"]
    assert client.get(f"/api/session/{sid}").json()["reflection"] == REFLECTION


def test_reflection_saved_even_if_grading_crashes(client, monkeypatch):
    fake_llm(monkeypatch)

    def boom(*a, **kw):
        raise RuntimeError("grader crashed")

    monkeypatch.setattr(feedback, "grade", boom)
    sid = start(client)
    with pytest.raises(RuntimeError):
        client.post(f"/api/session/{sid}/end", json={"reflection": REFLECTION})
    assert store.get_session(sid)["reflection"] == REFLECTION


# One optional question: no reflection, an empty one, one answer, and the old three-answer payload all work.
ONE = [REFLECTION[0]]


def prompts_text(calls):
    return "\n".join(system + "\n" + user for system, user in calls).lower()


def test_end_without_reflection_prompts_never_mention_reflection(client, monkeypatch):
    calls = fake_llm(monkeypatch)
    sid = start(client)
    for body in ({}, {"reflection": None}, {"reflection": []}, {"reflection": [{"id": "diagnosis", "question": "q", "answer": "   "}]}):
        calls.clear()
        fb = client.post(f"/api/session/{sid}/end", json=body).json()
        assert "reflection" not in fb
        assert "reflect" not in prompts_text(calls)
    assert client.get(f"/api/session/{sid}").json()["reflection"] is None


def test_end_with_one_answer(client, monkeypatch):
    fake_llm(monkeypatch)
    sid = start(client)
    fb = client.post(f"/api/session/{sid}/end", json={"reflection": ONE}).json()
    assert [i["id"] for i in fb["reflection"]["items"]] == ["diagnosis"]
    assert client.get(f"/api/session/{sid}").json()["reflection"] == ONE


def test_old_three_answer_payload_with_blank_and_extra_items_is_tolerated(client, monkeypatch):
    fake_llm(monkeypatch)
    sid = start(client)
    old = REFLECTION[:2] + [{"id": "patient_feeling", "question": "q", "answer": ""}, {"id": "x", "question": "q", "answer": "extra"}]
    r = client.post(f"/api/session/{sid}/end", json={"reflection": old})
    assert r.status_code == 200
    assert [i["id"] for i in r.json()["reflection"]["items"]] == ["diagnosis", "missed_question"]
