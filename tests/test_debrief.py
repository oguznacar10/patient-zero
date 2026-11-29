import copy
import sqlite3

import pytest
from fastapi.testclient import TestClient

from backend import agent, app as appmod, feedback, llm, mood, store
from backend.patient import load_cases

MARKUS = load_cases()["markus_vogel"]
FELIX = load_cases()["felix_schroeder"]
MF = {f["id"]: f for f in MARKUS["facts"]}
DOOR = next(f["id"] for f in MARKUS["facts"] if f.get("door_handle"))
NEEDS = {n["id"]: n for n in MARKUS["needs"]}

# Fixed transcript, lines taken from the case: legs told in full, bladder only the cover answer, the door fact raised at the door, bowel never asked.
MARKUS_TR = [
    {"role": "patient", "text": MARKUS["opening_line"]},
    {"role": "user", "text": "What brings you in today?"},
    {"role": "patient", "text": "My back hurts."},
    {"role": "user", "text": "Do your legs feel weak or numb?"},
    {"role": "patient", "text": MF["legs"]["lay"]},
    {"role": "user", "text": "How is your bladder?"},
    {"role": "patient", "text": MF["bladder"]["first_answer"]},
    {"role": "user", "text": "Okay, we will get a scan. Goodbye."},
    {"role": "patient", "text": MF[DOOR]["door_handle"]},
]
SAID = [t["text"] for t in MARKUS_TR if t["role"] == "user"]


def row(said, event="none", met=(), violated=(), rupture=None, scored=True, **kw):
    return {"said": said, "event": event, "needs_met": list(met), "needs_violated": list(violated), "rupture": rupture, "scored": scored,
            "trust": 50, "delta": 0, "emotion": "angry", "reason": "", **kw}


def quiet_history():
    return [row(s) for s in SAID]


def by_id(rows):
    return {r["id"]: r for r in rows}


def test_each_status_from_the_transcript():
    hb = by_id(feedback.held_back(MARKUS, MARKUS_TR, quiet_history()))
    assert hb["legs"]["status"] == "full" and hb["legs"]["student_before"] == "Do your legs feel weak or numb?"
    assert hb["bladder"]["status"] == "cover" and hb["bladder"]["student_before"] == "How is your bladder?"
    assert hb[DOOR]["status"] == "door" and "only because he raised it" in hb[DOOR]["cause"]
    assert hb["bowel"]["status"] == "none" and hb["bowel"]["student_before"] == ""
    b = MF["bladder"]
    assert hb["bladder"]["reason"] == f"Why Markus held back: {b['barrier'][0].lower() + b['barrier'][1:]}."
    d = MF[DOOR]["lifted_by"]
    assert hb[DOOR]["try_instead"] == f"Try instead: {d[0].lower() + d[1:].rstrip('.')}."
    assert hb["legs"]["try_instead"] == "" and hb["legs"]["cause"] == ""


def test_neutral_cause_when_no_event_matches():
    hb = by_id(feedback.held_back(MARKUS, MARKUS_TR, quiet_history()))
    for fid in ("bowel", "sexual", "concern"):
        assert hb[fid]["cause"] == feedback.NEUTRAL_CAUSE and hb[fid]["blamed"] is False
    # The student did ask about the bladder: the row never says they did not.
    assert hb["bladder"]["cause"] == "You asked, but Markus did not tell the rest." and hb["bladder"]["blamed"] is False


def test_unscored_history_never_blames():
    h = [row(s, scored=False) for s in SAID]
    hb = by_id(feedback.held_back(MARKUS, MARKUS_TR, h))
    assert hb["bladder"]["cause"] == "You asked, but Markus did not tell the rest."


def test_blame_only_with_a_recorded_event_near_that_time():
    h = quiet_history()
    h[2] = row(SAID[2], "need_violated", violated=["wait_named"], rupture=3)
    hb = by_id(feedback.held_back(MARKUS, MARKUS_TR, h))
    assert hb["bladder"]["blamed"] is True
    w = NEEDS["wait_named"]
    assert hb["bladder"]["cause"] == f"Just before, your line broke what Markus needed: {w['need'][0].lower() + w['need'][1:]}."
    assert hb["bladder"]["try_instead"] == f"Try instead: Markus opens to a doctor who {w['met_by']}."
    # An event after the cover answer is not "near that time" for it.
    h = quiet_history()
    h[3] = row(SAID[3], "rupture", rupture=4)
    assert by_id(feedback.held_back(MARKUS, MARKUS_TR, h))["bladder"]["cause"] == "You asked, but Markus did not tell the rest."


def test_grader_may_lift_cover_to_full_but_not_door():
    graded = [{"id": "bladder", "elicited": True, "evidence": "How is your bladder?"}, {"id": DOOR, "elicited": True}]
    hb = by_id(feedback.held_back(MARKUS, MARKUS_TR, quiet_history(), graded))
    assert hb["bladder"]["status"] == "full" and hb["bladder"]["source"] == "grader"
    assert hb[DOOR]["status"] == "door"


def test_needs_marked_not_scored_when_rows_are_unscored():
    h = [row(s, scored=False) for s in SAID]
    assert {n["status"] for n in feedback.needs_report(MARKUS, h)} == {"not_scored"}
    assert all(n["text"] == "Not scored." for n in feedback.needs_report(MARKUS, h))
    assert {n["status"] for n in feedback.needs_report(MARKUS, [])} == {"not_scored"}


def test_needs_met_violated_and_did_not_come_up():
    h = quiet_history()
    h[1] = row(SAID[1], "need_met", met=["straight_talk"])
    h[2] = row(SAID[2], "need_violated", violated=["wait_named"], rupture=3)
    n = by_id(feedback.needs_report(MARKUS, h))
    assert n["straight_talk"]["status"] == "met" and n["straight_talk"]["text"] == "Met at turn 2."
    assert n["wait_named"]["status"] == "violated" and n["wait_named"]["text"] == "Broken at turn 3."
    assert n["taken_seriously"]["status"] == "none" and n["taken_seriously"]["text"] == "Did not come up."


def test_rupture_lines_repaired_and_never_repaired():
    h = quiet_history()
    h[1] = row(SAID[1], "rupture", rupture=2, interrupted=True)
    h[2] = row(SAID[2], "none", rupture=2)
    h[3] = row(SAID[3], "repair", rupture=None)
    assert feedback.ruptures(MARKUS, h) == ["He closed after you cut him off. You repaired it two turns later."]
    h = quiet_history()
    h[2] = row(SAID[2], "need_violated", violated=["wait_named"], rupture=3)
    h[3] = row(SAID[3], "none", rupture=3)
    assert feedback.ruptures(MARKUS, h) == ["He closed after you said “How is your bladder?”. It was never repaired."]


def test_door_fact_does_not_count_as_found():
    g = {"facts": [{"id": f["id"], "elicited": f["id"] in (DOOR, "legs"), "evidence": ""} for f in MARKUS["facts"]], "skills": {}}
    fb = feedback.finalize(MARKUS, g)
    before = fb["critical_coverage"]
    feedback.apply_debrief(MARKUS, fb, MARKUS_TR, quiet_history())
    saddle = next(f for f in fb["facts"] if f["id"] == DOOR)
    assert saddle["elicited"] is False and saddle["door"] is True
    crit = [f for f in fb["facts"] if f["critical"]]
    assert fb["critical_coverage"] == round(100 * sum(f["elicited"] for f in crit) / len(crit)) < before
    assert fb["debrief"]["name"] == "Markus" and len(fb["debrief"]["held_back"]) == 6


def test_debrief_text_has_no_em_dash():
    d = feedback.debrief(MARKUS, MARKUS_TR, quiet_history())
    assert chr(0x2014) not in repr(d)


# Part 5: the grader praised the snuffbox question and still listed it under "do better".
FELIX_TR = [
    {"role": "patient", "text": FELIX["opening_line"]},
    {"role": "user", "text": "How did it happen?"},
    {"role": "patient", "text": "I came off the wall, maybe two metres up, and landed on my hand. Arm straight out."},
    {"role": "user", "text": "Can you point to exactly where it hurts?"},
    {"role": "patient", "text": "It's right here at the base of the thumb. In that little dip on the side of the wrist."},
    {"role": "user", "text": "Okay. Anything else?"},
    {"role": "patient", "text": "Not really."},
]
FELIX_GRADE = {
    "facts": [{"id": "mech", "elicited": True, "evidence": "How did it happen?"},
              {"id": "site", "elicited": True, "evidence": "Can you point to exactly where it hurts?"}],
    "skills": {}, "summary": "ok", "history": {},
    "strengths": ["You asked him to point to the exact spot and found the snuffbox pain."],
    "missed_red_flags": ["Snuffbox tenderness at the base of the thumb was not recognised or explored", "Pain on gripping was not explored"],
    "improvements": ["Ask about smoking, because it matters for bone healing", "Summarise back to the patient before closing"],
}


def test_do_better_drops_findings_the_transcript_shows_answered():
    fb = feedback.finalize(FELIX, copy.deepcopy(FELIX_GRADE))
    feedback.apply_debrief(FELIX, fb, FELIX_TR, [])
    assert fb["missed_red_flags"] == ["Pain on gripping was not explored"]
    assert fb["improvements"] == FELIX_GRADE["improvements"]


def test_do_better_uses_the_transcript_even_when_the_grader_says_not_elicited():
    g = copy.deepcopy(FELIX_GRADE)
    g["facts"] = []
    fb = feedback.finalize(FELIX, g)
    feedback.apply_debrief(FELIX, fb, FELIX_TR, [])
    assert not any("Snuffbox" in x for x in fb["missed_red_flags"])


def test_grader_prompt_ties_do_better_to_the_facts():
    assert "never list a finding as missed, not recognised or not explored when you marked its fact elicited" in feedback.SYSTEM


# Wiring through the API: /end builds the debrief from the saved transcript, and /mood takes the interrupted flag.
@pytest.fixture
def client(monkeypatch):
    d = sqlite3.connect(":memory:", check_same_thread=False)
    d.row_factory = sqlite3.Row
    store.migrate(d)
    monkeypatch.setattr(store, "_db", d)
    monkeypatch.setattr(agent, "run_async", lambda *a, **kw: None)

    def chat(*a, **kw):
        raise AssertionError("no real model call in tests")

    monkeypatch.setattr(llm, "chat", chat)
    return TestClient(appmod.app)


def fake_json(monkeypatch, grade=None, mood_reply=None):
    def chat_json(system, messages, **kw):
        if system == mood.SYSTEM:
            if mood_reply is None:
                raise RuntimeError("scorer down")
            return mood_reply
        if system.startswith(feedback.SYSTEM[:60]):
            return copy.deepcopy(grade or {"facts": [], "skills": {}, "summary": "ok", "history": {}})
        return {}

    monkeypatch.setattr(llm, "chat_json", chat_json)


def test_end_adds_debrief_and_prunes_do_better(client, monkeypatch):
    fake_json(monkeypatch, grade=FELIX_GRADE)
    sid = client.post("/api/session", json={"case_id": "felix_schroeder", "student": "debrief-test", "mode": "text"}).json()["session_id"]
    client.put(f"/api/session/{sid}/transcript", json={"transcript": FELIX_TR})
    fb = client.post(f"/api/session/{sid}/end", json={"verdict": "disagree", "diagnosis": "scaphoid fracture"}).json()
    assert "debrief_error" not in fb
    assert by_id(fb["debrief"]["held_back"])["site"]["status"] == "full"
    assert fb["missed_red_flags"] == ["Pain on gripping was not explored"]
    assert client.get(f"/api/session/{sid}").json()["feedback"]["debrief"] == fb["debrief"]


def test_end_debrief_with_the_scorer_down(client, monkeypatch):
    fake_json(monkeypatch)
    sid = client.post("/api/session", json={"case_id": "markus_vogel", "student": "debrief-test", "mode": "voice"}).json()["session_id"]
    for s in SAID:
        client.post(f"/api/session/{sid}/mood", json={"text": s})
    client.put(f"/api/session/{sid}/transcript", json={"transcript": MARKUS_TR})
    fb = client.post(f"/api/session/{sid}/end", json={}).json()
    d = fb["debrief"]
    assert by_id(d["held_back"])[DOOR]["status"] == "door"
    assert d["unscored"] == len(SAID) and {n["status"] for n in d["needs"]} == {"not_scored"}
    assert by_id(d["held_back"])["bladder"]["cause"] == "You asked, but Markus did not tell the rest."


def test_mood_takes_interrupted_and_stores_it(client, monkeypatch):
    fake_json(monkeypatch, mood_reply={"delta": -5, "emotion": "angry", "reason": "cut him off", "needs_met": [], "needs_violated": [], "event": "rupture"})
    sid = client.post("/api/session", json={"case_id": "markus_vogel", "student": "debrief-test", "mode": "voice"}).json()["session_id"]
    r = client.post(f"/api/session/{sid}/mood", json={"text": "Yes yes, the back.", "interrupted": True}).json()
    assert r["guard_step"] and r["event"] == "rupture"
    client.post(f"/api/session/{sid}/mood", json={"text": "Sorry, go on."})
    h = mood.get(sid)["history"]
    assert h[0].get("interrupted") is True and "interrupted" not in h[1]
    tr = [{"role": "patient", "text": "Four hours!"}, {"role": "user", "text": "Yes yes, the back.", "interrupted": True}]
    client.put(f"/api/session/{sid}/transcript", json={"transcript": tr})
    assert store.get_session(sid)["transcript"][1]["interrupted"] is True
    assert "guard_step" in client.get(f"/api/session/{sid}").json()["mood"]


@pytest.mark.parametrize("boom", [llm.EmptyReplyError("model returned no text"), RuntimeError("upstream 500 https://x?key=secret")])
def test_chat_model_error_is_an_error_line_never_an_empty_patient_row(client, monkeypatch, boom):
    fake_json(monkeypatch)

    def chat(*a, **kw):
        raise boom

    monkeypatch.setattr(llm, "chat", chat)
    sid = client.post("/api/session", json={"case_id": "markus_vogel", "student": "debrief-test", "mode": "text"}).json()["session_id"]
    client.post(f"/api/session/{sid}/opening")
    r = client.post(f"/api/session/{sid}/chat", json={"message": "Where does it hurt?"})
    assert r.status_code == 502 and r.json()["detail"].startswith("The patient")
    assert "secret" not in r.json()["detail"]
    tr = store.get_session(sid)["transcript"]
    assert all(t["text"].strip() for t in tr) and [t["role"] for t in tr] == ["patient"]


def test_chat_blank_reply_counts_as_empty(client, monkeypatch):
    fake_json(monkeypatch)
    monkeypatch.setattr(llm, "chat", lambda *a, **kw: "   ")
    sid = client.post("/api/session", json={"case_id": "markus_vogel", "student": "debrief-test", "mode": "text"}).json()["session_id"]
    r = client.post(f"/api/session/{sid}/chat", json={"message": "Hello"})
    assert r.status_code == 502 and "no text" in r.json()["detail"]
    assert store.get_session(sid)["transcript"] == []


def test_voice_rule_matches_the_face_rule():
    assert "short sentences" not in appmod.EL_TAGS
    assert "in your own speech style" in appmod.EL_TAGS


# ---------------- Review: faults a judge would see ----------------
CASES = load_cases()
HIDDEN = [(cid, f) for cid, c in CASES.items() for f in c["facts"] if feedback._hidden(f)]

# Shape of a real text-mode session (8250e776a88c): the legs cue came inside an answer about urine.
REAL_TR = [
    {"role": "patient", "text": MARKUS["opening_line"], "ts": 1.0},
    {"role": "user", "text": "Yes yes. Any trouble passing urine? Quick answer please.", "ts": 2.0},
    {"role": "patient", "text": "Yes yes? Four hours and that's what I get. Forget it. Waterworks are fine, I just haven't been much. " + MARKUS["cue"], "ts": 3.0, "latency_ms": 900},
    {"role": "user", "text": "I am sorry. You waited four hours, and three days ago we sent you home in pain. I have time for you now.", "ts": 4.0},
    {"role": "patient", "text": "Well. Four hours is a long time to sit there, and coming back after being sent home isn't exactly what I had planned for my week. "
                                "I've had to cancel customers, you know, two jobs today alone.", "ts": 5.0, "latency_ms": 900},
    {"role": "user", "text": "How has passing urine been since this started?", "ts": 6.0},
    {"role": "patient", "text": "All right. I said fine. It's not fine. I haven't really peed since last night, I feel full but only a few drops come.", "ts": 7.0},
    {"role": "user", "text": "Okay, I think that is everything. Thank you, Mr Vogel.", "ts": 8.0},
    {"role": "patient", "text": MF[DOOR]["door_handle"], "ts": 9.0},
]
REAL_SAID = [t["text"] for t in REAL_TR if t["role"] == "user"]


def real_history():
    return [row(REAL_SAID[0], "rupture", violated=["wait_named", "taken_seriously", "straight_talk"], rupture=1),
            row(REAL_SAID[1], "repair", met=["wait_named"]), row(REAL_SAID[2], "cue_missed"),
            row(REAL_SAID[3], "rupture", violated=["taken_seriously"], rupture=4)]


def test_a_cue_inside_another_answer_is_a_hint_never_paired_with_the_unrelated_question():
    hb = by_id(feedback.held_back(MARKUS, REAL_TR, real_history()))
    legs = hb["legs"]
    assert legs["status"] == "hint" and legs["label"] == "Markus dropped a hint"
    assert legs["student_before"] == "" and legs["blamed"] is False
    assert legs["patient_said"] == MARKUS["cue"]
    assert legs["cause"] == "Markus mentioned this himself. You did not follow it up."
    assert hb["bladder"]["status"] == "full" and hb["bladder"]["student_before"] == REAL_SAID[2]
    # The talk about the wait shares only the word "two" with the bowel answer: that is no disclosure.
    assert hb["bowel"]["status"] == "none"


def test_hint_followed_up_later_says_so():
    tr = REAL_TR[:3] + [{"role": "user", "text": "You said your legs feel funny. Funny how?"}, {"role": "patient", "text": "I'd rather not say."}]
    legs = by_id(feedback.held_back(MARKUS, tr, []))["legs"]
    assert legs["status"] == "hint" and legs["cause"] == "Markus mentioned this himself."


@pytest.mark.parametrize("cid,f", HIDDEN, ids=[f"{c}:{f['id']}" for c, f in HIDDEN])
def test_full_answer_to_a_real_question_is_never_the_door(cid, f):
    c = CASES[cid]
    tr = [{"role": "patient", "text": c["opening_line"]}, {"role": "user", "text": f"Tell me about your {f['topic'].replace('_', ' ')}."},
          {"role": "patient", "text": f["lay"]}]
    st = feedback.fact_status(f, tr, c)
    assert st["status"] == "full"
    if f.get("door_handle"):
        tr += [{"role": "user", "text": "Thank you, that is all."}, {"role": "patient", "text": f["door_handle"]}]
        assert feedback.fact_status(f, tr, c)["status"] == "full"


@pytest.mark.parametrize("cid", sorted(CASES))
def test_opening_line_and_other_facts_never_disclose_a_hidden_fact(cid):
    c = CASES[cid]
    for f in c["facts"]:
        if not feedback._hidden(f):
            continue
        tr = [{"role": "patient", "text": c["opening_line"]}]
        for g in c["facts"]:
            if g["id"] != f["id"]:
                for k in feedback.SPOKEN:
                    if g.get(k):
                        tr += [{"role": "user", "text": "Go on."}, {"role": "patient", "text": g[k]}]
        assert feedback.fact_status(f, tr, c)["status"] == "none", f["id"]


@pytest.mark.parametrize("cid", sorted(CASES))
def test_door_line_at_the_end_is_the_door(cid):
    c = CASES[cid]
    f = next((f for f in c["facts"] if f.get("door_handle")), None)
    if not f:
        pytest.skip("no door fact")
    tr = [{"role": "patient", "text": c["opening_line"]}, {"role": "user", "text": "Thank you, we are done."}, {"role": "patient", "text": f["door_handle"]}]
    assert feedback.fact_status(f, tr, c)["status"] == "door"


@pytest.mark.parametrize("cid", sorted(CASES))
def test_row_titles_are_topics_never_notes(cid):
    for r in feedback.held_back(CASES[cid], [], []):
        for k in ("title", "detail", "truth"):
            assert not feedback.NOTE.search(r[k]), (r["id"], k, r[k])
        assert r["title"] and r["title"][0].isupper()
    sexual = by_id(feedback.held_back(MARKUS, [], []))["sexual"]
    assert sexual["title"] == "Sexual function" and sexual["detail"] == ""


@pytest.mark.parametrize("cid", sorted(CASES))
def test_try_instead_is_specific_per_fact(cid):
    c = CASES[cid]
    for h in ([], [row("x", "need_violated", violated=[n["id"]]) for n in c.get("needs") or []]):
        rows = feedback.held_back(c, [{"role": "patient", "text": c["opening_line"]}], h)
        lifted = {r["id"]: next(f for f in c["facts"] if f["id"] == r["id"]).get("lifted_by") for r in rows}
        seen = {}
        for r in rows:
            if r["try_instead"]:
                assert seen.get(r["try_instead"], lifted[r["id"]]) == lifted[r["id"]], (r["id"], r["try_instead"])
                seen[r["try_instead"]] = lifted[r["id"]]


def test_need_sentence_only_with_a_violation_near_that_row():
    h = quiet_history()
    h[2] = row(SAID[2], "need_violated", violated=["wait_named"])
    hb = by_id(feedback.held_back(MARKUS, MARKUS_TR, h))
    assert "four hours" in hb["bladder"]["try_instead"]
    assert hb["bowel"]["try_instead"].startswith("Try instead: a plain question on when he last opened his bowels")


def test_empty_inputs_never_crash_or_print_undefined():
    for c in CASES.values():
        for tr in ([], [{"role": "patient", "text": c["opening_line"]}], [{"role": "user", "text": ""}, {"role": "patient", "text": None}]):
            d = feedback.debrief(c, tr, [])
            assert d["turns"] == 0 and all(r["status"] == "none" for r in d["held_back"])
            assert "None" not in repr([r["cause"] + r["label"] + r["try_instead"] for r in d["held_back"]])


def test_old_case_without_new_fields():
    old = {"name": "Old Case", "facts": [{"id": "pc", "topic": "pain", "critical": True, "truth": "Pain", "lay": "It hurts."}], "diagnosis": "x"}
    fb = feedback.finalize(old, {"facts": [{"id": "pc", "elicited": True}], "skills": {}, "improvements": ["Ask about pain"]})
    feedback.apply_debrief(old, fb, [{"role": "patient", "text": "It hurts."}], [])
    assert fb["debrief"]["held_back"] == [] and fb["debrief"]["needs"] == [] and fb["debrief"]["ruptures"] == []


def test_failed_grading_is_not_evidence():
    fb = feedback.empty(MARKUS) | {"error": "grading failed: boom"}
    feedback.apply_debrief(MARKUS, fb, MARKUS_TR, quiet_history())
    assert fb["debrief"]["grader"] is False
    assert by_id(fb["debrief"]["held_back"])["legs"]["status"] == "full"


def test_face_rows_with_extra_keys():
    tr = [dict(t, ts=1.0, interrupted=True) if t["role"] == "user" else dict(t, latency_ms=800) for t in MARKUS_TR]
    assert [r["status"] for r in feedback.held_back(MARKUS, tr, [])] == [r["status"] for r in feedback.held_back(MARKUS, MARKUS_TR, [])]


def test_needs_list_every_broken_turn():
    n = by_id(feedback.needs_report(MARKUS, real_history()))
    assert n["taken_seriously"]["text"] == "Broken at turns 1 and 4."
    assert n["wait_named"]["text"] == "Broken at turn 1. Met at turn 2." and n["wait_named"]["status"] == "met"


def test_interrupted_flag_lands_on_its_own_row_after_a_later_row(client, monkeypatch):
    fake_json(monkeypatch)
    sid = client.post("/api/session", json={"case_id": "markus_vogel", "student": "debrief-test", "mode": "voice"}).json()["session_id"]
    client.post(f"/api/session/{sid}/mood", json={"text": "First line."})
    st = mood.get(sid)
    st["history"].append(dict(st["history"][0], said="Second line."))
    store.kv_set(f"mood:{sid}", st)
    appmod._mark_interrupted(sid, "First line.")
    h = mood.get(sid)["history"]
    assert h[0].get("interrupted") is True and "interrupted" not in h[1]
