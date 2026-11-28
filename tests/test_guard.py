from pathlib import Path
import importlib.util
import json
import re
import sys
import types

import pytest

if importlib.util.find_spec("httpx") is None:
    sys.modules.setdefault("httpx", types.ModuleType("httpx"))

from backend import face  # noqa: E402
from backend.patient import guard_block, instructions, load_cases  # noqa: E402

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
    assert chr(0x2014) not in path.read_text()


def test_spoken_guard_lines_avoid_banned_words():
    for c in load_cases().values():
        spoken = [c["cue"], *c["guard_lines"].values()] + [f.get(k, "") for f in c["facts"] for k in ("half_truth", "first_answer", "door_handle")]
        assert not any(BANNED.search(s) for s in spoken), c["id"]


def test_needs_differ_between_patients():
    texts = [tuple(sorted(n["need"] for n in json.loads(p.read_text())["needs"])) for p in CASE_FILES]
    assert len(set(texts)) == len(texts)


BANNED = re.compile(r"\b(trust|respect|empathy|rapport)\b", re.I)
NEVER_SAY = "Never say the words trust, respect, empathy or rapport."

# Standing prompt (voice instructions at hard plus the face tag rule) before this change; face prompts included TRUST_RULES,
# tobias_huber (no face) is counted the same way. The margin of 2000 characters (about 500 tokens, under a third of any
# prompt) pays for the per-patient needs, three answer tiers per hidden fact, cue and door handle.
BASE_LEN = {"felix_schroeder": 8066, "gerd_brandl": 8531, "helga_wimmer": 8819, "ingrid_lechner": 11809, "jonas_becker": 9486,
            "markus_vogel": 7605, "monika_seidl": 8640, "thomas_reiter": 7808, "tobias_huber": 10555}
MARGIN = 2000


def face_prompt(c, level):
    return face.build_overrides(c, level)["agent"]["prompt"]["prompt"]


@pytest.mark.parametrize("level", ["medium", "hard", "extreme"])
def test_markus_prompt_carries_his_rules(level):
    c = load_cases()["markus_vogel"]
    for p in (face_prompt(c, level), instructions(c, "text", level)):
        assert all(n["need"] in p and n["met_by"] in p and n["violated_by"] in p for n in c["needs"])
        assert "Waterworks are fine, I just haven't been much." in p
        assert "All right. I said fine. It's not fine." in p
        assert "You didn't look like you had time for me." in p and '"Forget it."' in p
        assert "And my legs feel a bit funny on top of it." in p
        assert p.count("Is it normal to feel numb down there?") == 1
        assert p.count(NEVER_SAY) == 1
        assert not BANNED.search(p.replace(NEVER_SAY, ""))
        assert "Never stonewall a correct question." in p
        assert c["diagnosis"] not in p


def test_ingrid_prompt_has_no_generic_short_answer_rule():
    c = load_cases()["ingrid_lechner"]
    for level in ("medium", "hard", "extreme"):
        for p in (face_prompt(c, level), instructions(c, "text", level)):
            assert "short, tense answers" not in p and "give shorter answers" not in p
            assert "MORE words, LESS that matters" in p


@pytest.mark.parametrize("cid", sorted(BASE_LEN))
def test_text_and_face_get_the_same_guard_and_length_cap(cid):
    c = load_cases()[cid]
    block = guard_block(c, "hard")
    assert block and block in instructions(c, "text", "hard") and block in instructions(c, "voice", "hard")
    if cid in face.AVATARS:
        assert block in face_prompt(c, "hard")
    door = next(f for f in c["facts"] if f.get("door_handle"))
    assert instructions(c, "voice", "hard").count(door["door_handle"]) == 1
    standing = len(instructions(c, "voice", "hard")) + len(face.TAG_RULE)
    assert standing <= BASE_LEN[cid] + MARGIN, (cid, standing)


def test_easy_keeps_reveal_everything():
    for c in load_cases().values():
        p = instructions(c, "voice", "easy")
        assert "HOW OPEN YOU ARE" not in p and "COVER:" not in p and "DIFFICULTY: EASY" in p
        assert guard_block(c, "easy") == ""


def test_case_without_guard_data_gets_generic_block():
    c = dict(load_cases()["markus_vogel"])
    for k in ("needs", "cue", "closed_style", "guard_lines"):
        c.pop(k)
    c["facts"] = [{k: v for k, v in f.items() if k not in ("half_truth", "door_handle", "barrier", "lifted_by")} for f in c["facts"]]
    p = instructions(c, "text", "hard")
    assert "HOW OPEN YOU ARE" in p and "To be listened to" in p and "short, tense answers" not in p
    assert "Is it normal to feel numb" not in p and "RULE: Hidden fact." in p
