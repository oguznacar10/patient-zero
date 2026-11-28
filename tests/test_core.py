import json

from backend import casegen, feedback
from backend.patient import instructions, load_cases, public_case


def test_cases_valid():
    cases = load_cases()
    assert len(cases) >= 3
    for c in cases.values():
        assert casegen.validate(c) == [], c["id"]


def test_instructions_hide_examiner_info():
    for c in load_cases().values():
        ins = instructions(c)
        assert c["diagnosis"] not in ins
        assert all(f["lay"] in ins for f in c["facts"])


def test_feedback_finalize_scores():
    c = load_cases()["gerd_brandl"]
    g = feedback.finalize(c, {"facts": [{"id": "smoking", "elicited": True}], "skills": {"empathy": 9}})
    assert g["skills"]["empathy"] == 5
    assert 0 < g["critical_coverage"] < 100
    assert len(g["facts"]) == len(c["facts"])


def test_second_opinion_cases():
    cases = load_cases()
    areas = {c["area"] for c in cases.values() if not c.get("generated")}
    assert areas == {"orthopaedics", "dermatology", "internal_medicine"}
    so = [c for c in cases.values() if c.get("referral")]
    assert {c["referral"]["correct"] for c in so} == {True, False}
    for c in so:
        r = c["referral"]
        assert r["prior_diagnosis"] and r["letter"] and isinstance(r["correct"], bool)
        assert "correct" not in (public_case(c)["referral"] or {})
        assert r["patient_view"] in instructions(c)
