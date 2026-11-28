import time

import pytest

from backend import llm, mood, store
from backend.patient import load_cases


@pytest.fixture(autouse=True)
def kv(monkeypatch):
    data = {}
    monkeypatch.setattr(store, "kv_set", lambda k, v: data.__setitem__(k, v))
    monkeypatch.setattr(store, "kv_get", lambda k, d=None: data.get(k, d))
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    monkeypatch.delenv("LLM_PROVIDER_MOOD", raising=False)
    return data


def fake_llm(monkeypatch, reply=None, boom=None, sleep=0.0):
    seen = []

    def chat_json(system, messages, **kw):
        seen.append({"system": system, "user": messages[0]["content"], **kw})
        if sleep:
            time.sleep(sleep)
        if boom:
            raise boom
        return reply

    monkeypatch.setattr(llm, "chat_json", chat_json)
    return seen


def g(step, rupture=None, credit=0.0):
    return {"step": step, "rupture": rupture, "credit": credit}


def test_violation_closes_one_step_and_opens_rupture():
    out = mood.step_guard(g("neutral"), "need_violated", [], ["wait_named"], 3)
    assert out["step"] == "wary" and out["rupture"]["turn"] == 3
    out = mood.step_guard(out, "rupture", [], [], 4)
    assert out["step"] == "closed" and out["rupture"]["turn"] == 3
    assert mood.step_guard(g("closed"), "rupture", [], [], 1)["step"] == "closed"


def test_open_rupture_caps_at_wary_and_halves_positive_moves():
    r = {"turn": 2, "event": "rupture"}
    assert mood.step_guard(g("open"), "rupture", [], [], 2)["step"] == "wary"
    one = mood.step_guard(g("closed", r), "need_met", ["time"], [], 3)
    assert one["step"] == "closed" and one["credit"] == 0.5 and one["rupture"]
    two = mood.step_guard(one, "need_met", ["time"], [], 4)
    assert two["step"] == "wary"
    assert mood.step_guard(g("open", r), "none", [], [], 3)["step"] == "wary"


def test_second_sincere_turn_ends_the_rupture_like_the_prompt_says():
    r = {"turn": 2, "event": "rupture"}
    st = mood.step_guard(g("wary", r), "need_met", ["time"], [], 3)
    assert st["step"] == "wary" and st["rupture"]
    st = mood.step_guard(st, "need_met", ["time"], [], 4)
    assert st["rupture"] is None and st["step"] == "neutral"
    assert mood.step_guard(st, "need_met", ["time"], [], 5)["step"] == "open"
    st = mood.step_guard(st, "rupture", [], [], 6)
    assert st["step"] == "wary" and st["rupture"]["turn"] == 6


def test_repair_lifts_the_cap_without_moving():
    r = {"turn": 2, "event": "rupture"}
    rep = mood.step_guard(g("wary", r), "repair", [], [], 3)
    assert rep["step"] == "wary" and rep["rupture"] is None
    up = mood.step_guard(rep, "need_met", ["time"], [], 4)
    assert up["step"] == "neutral"
    assert mood.step_guard(up, "cue_picked_up", [], [], 5)["step"] == "open"


def test_no_rupture_positive_moves_full_step():
    assert mood.step_guard(g("wary"), "need_met", ["x"], [], 1)["step"] == "neutral"
    assert mood.step_guard(g("open"), "need_met", ["x"], [], 1)["step"] == "open"
    assert mood.step_guard(g("neutral"), "none", [], [], 1)["step"] == "neutral"


def test_scorer_gets_needs_and_returns_ids(monkeypatch):
    c = load_cases()["markus_vogel"]
    seen = fake_llm(monkeypatch, {"delta": 6, "emotion": "annoyed", "reason": "named the wait",
                                  "needs_met": ["wait_named", "not_a_need"], "needs_violated": [], "event": "need_met"})
    mood.init("s", "hard", "angry")
    m = mood.update("s", c, "Four hours is far too long, and being sent home must have been frustrating.")
    assert all(n["id"] in seen[0]["user"] and n["met_by"] in seen[0]["user"] for n in c["needs"])
    assert c["cue"] in seen[0]["user"]
    assert m["needs_met"] == ["wait_named"] and m["event"] == "need_met" and m["scored"] is True
    assert m["guard_step"] == "neutral" and m["guard"]["step"] == "neutral"
    assert {"trust", "emotion", "delta", "reason", "state_text"} <= set(m) and m["delta"] == 6
    row = m["history"][-1]
    assert row["guard"] == "neutral" and row["needs_met"] == ["wait_named"] and row["event"] == "need_met" and row["scored"] is True


def test_failed_scorer_call_is_marked_unscored(monkeypatch):
    c = load_cases()["helga_wimmer"]
    fake_llm(monkeypatch, boom=RuntimeError("provider down"))
    mood.init("s", "medium")
    m = mood.update("s", c, "hello")
    assert m["scored"] is False and m["delta"] == 0 and m["history"][-1]["scored"] is False
    assert m["guard_step"] == "neutral"


def test_slow_scorer_call_times_out_unscored(monkeypatch):
    monkeypatch.setenv("MOOD_TIMEOUT_S", "0.5")
    fake_llm(monkeypatch, {"delta": 9, "emotion": "calm", "reason": "x", "event": "need_met", "needs_met": ["time"]}, sleep=1.5)
    mood.init("s", "medium")
    t0 = time.time()
    m = mood.update("s", load_cases()["helga_wimmer"], "hello")
    assert time.time() - t0 < 1.4
    assert m["scored"] is False and m["delta"] == 0 and m["guard_step"] == "neutral"


def test_bad_event_and_unknown_case_shape(monkeypatch):
    fake_llm(monkeypatch, {"delta": 2, "emotion": "calm", "reason": "ok", "event": "hugged"})
    m = mood.update("s", {"name": "A", "personality": {"summary": "x", "emotion": "calm"}}, "hi")
    assert m["event"] == "none" and m["scored"] is True and m["needs_met"] == []


def test_state_text_never_dictates_short_answers():
    for diff in ("easy", "medium", "hard", "extreme"):
        for emo in ("angry", "calm"):
            t = mood.state_text({"trust": 10, "emotion": emo, "difficulty": diff})
            assert "short, tense answers" not in t and "trust" not in t.lower()
