from pathlib import Path
import json

import pytest

CASE_FILES = sorted((Path(__file__).resolve().parent.parent / "cases").glob("*.json"))
LINE_KEYS = ("close", "own", "why_hidden")


@pytest.mark.parametrize("path", CASE_FILES, ids=lambda p: p.stem)
def test_case_has_guard_data(path):
    c = json.loads(path.read_text())
    needs = c["needs"]
    assert 2 <= len(needs) <= 4
    assert len({n["id"] for n in needs}) == len(needs)
    for n in needs:
        assert all(n.get(k) for k in ("id", "need", "met_by", "violated_by")), n
    assert c["cue"] and c["closed_style"]
    assert all(c["guard_lines"].get(k) for k in LINE_KEYS)
    assert sum(1 for f in c["facts"] if f.get("door_handle")) == 1
    for f in c["facts"]:
        if f["disclosure"] == "ask_specific":
            assert all(f.get(k) for k in ("first_answer", "half_truth", "barrier", "lifted_by")), f["id"]
        if f.get("door_handle"):
            assert f["disclosure"] == "ask_specific"
    assert "—" not in path.read_text()


def test_needs_differ_between_patients():
    texts = [tuple(sorted(n["need"] for n in json.loads(p.read_text())["needs"])) for p in CASE_FILES]
    assert len(set(texts)) == len(texts)
