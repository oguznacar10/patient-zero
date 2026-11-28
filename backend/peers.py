"""Peer practice matchmaking: pair students whose strengths cover each other's weak skills."""
from . import store

# Demo cohort so the matchmaker has someone to pair with on a fresh install (real students are added automatically).
DEMO_PEERS = {
    "lea_k": {"name": "Lea K. (7th semester)", "skill_avg": {"open_questions": 4.5, "empathy": 4.6, "structure": 2.4, "lay_language": 4.2, "summarising": 4.0, "ice": 4.4}},
    "max_r": {"name": "Max R. (8th semester)", "skill_avg": {"open_questions": 2.6, "empathy": 2.8, "structure": 4.7, "lay_language": 3.1, "summarising": 4.5, "ice": 2.5}},
    "aylin_d": {"name": "Aylin D. (7th semester)", "skill_avg": {"open_questions": 3.8, "empathy": 4.0, "structure": 4.1, "lay_language": 4.6, "summarising": 2.2, "ice": 4.3}},
}


def cohort(skill_stats, me: str) -> dict:
    rows = store._db.execute("SELECT DISTINCT student FROM sessions WHERE student != ?", (me,)).fetchall()
    real = {r["student"]: {"name": r["student"], "skill_avg": skill_stats(r["student"])["skill_avg"], "real": True} for r in rows}
    return DEMO_PEERS | {k: v for k, v in real.items() if v["skill_avg"]}


def matches(skill_stats, me: str, top: int = 3) -> list[dict]:
    from .feedback import SKILLS
    mine = {k: v for k, v in skill_stats(me)["skill_avg"].items() if k in SKILLS}
    out = []
    for pid, p in cohort(skill_stats, me).items():
        theirs = {k: v for k, v in p["skill_avg"].items() if k in SKILLS}
        they_teach = [k for k, v in mine.items() if v < 3.5 and theirs.get(k, 0) >= 4]
        you_teach = [k for k, v in theirs.items() if v < 3.5 and mine.get(k, 0) >= 4]
        score = sum(theirs.get(k, 0) - mine[k] for k in they_teach) + 0.5 * sum(mine.get(k, 0) - theirs[k] for k in you_teach)
        if they_teach:
            out.append({"peer_id": pid, "name": p["name"], "they_can_help_you_with": they_teach, "you_can_help_them_with": you_teach,
                        "match_score": round(score, 1), "real_student": bool(p.get("real"))})
    return sorted(out, key=lambda m: -m["match_score"])[:top]
