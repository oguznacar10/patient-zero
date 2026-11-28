"""Weekly leaderboard: difficulty-weighted best score per patient, plus a 'most improved' ranking."""
import time

from . import store

MULT = {"easy": 0.5, "medium": 1.0, "hard": 1.5, "overkill": 2.0}
DEFAULT_PRIZES = ["Free 1:1 OSCE coaching session", "Patient Zero hoodie", "Coffee voucher for the Mensa"]
# Demo cohort so a fresh install has a populated board (flagged as demo in the API).
DEMO = [("Lea K.", 412, 18), ("Max R.", 365, 31), ("Aylin D.", 298, 9), ("Jan P.", 240, 26), ("Sofia M.", 151, 12)]


def session_points(fb: dict, difficulty: str) -> int:
    skills = [v for v in (fb.get("skills") or {}).values() if isinstance(v, (int, float))]
    skill_pct = 100 * sum(skills) / (5 * len(skills)) if skills else 0
    return round((0.6 * fb.get("critical_coverage", 0) + 0.4 * skill_pct) * MULT.get(difficulty or "medium", 1.0))


def board(days: int = 7) -> dict:
    since = time.time() - days * 86400
    with store._lock:
        rows = store._db.execute("SELECT id FROM sessions WHERE feedback IS NOT NULL AND started >= ?", (since,)).fetchall()
    per = {}
    for r in rows:
        s = store.get_session(r["id"])
        fb = s.get("feedback") or {}
        if not fb.get("skills") or fb.get("error"):
            continue
        p = session_points(fb, s.get("difficulty"))
        st = per.setdefault(s["student"], {"best": {}, "seq": []})
        st["best"][s["case_id"]] = max(st["best"].get(s["case_id"], 0), p)
        st["seq"].append((s["started"], p))
    rows = []
    for student, st in per.items():
        seq = [p for _, p in sorted(st["seq"])]
        rows.append({"name": student, "points": sum(st["best"].values()), "patients": len(st["best"]), "sessions": len(seq),
                     "improvement": (seq[-1] - seq[0]) if len(seq) > 1 else 0, "demo": False})
    rows += [{"name": n, "points": p, "patients": max(1, p // 80), "sessions": max(1, p // 60), "improvement": i, "demo": True} for n, p, i in DEMO]
    ranked = sorted(rows, key=lambda x: -x["points"])
    for i, r in enumerate(ranked):
        r["rank"] = i + 1
    improved = sorted([r for r in rows if r["sessions"] > 1], key=lambda x: -x["improvement"])[:3]
    return {"days": days, "ranking": ranked, "most_improved": improved,
            "prizes": store.kv_get("leaderboard:prizes", DEFAULT_PRIZES), "multipliers": MULT}
