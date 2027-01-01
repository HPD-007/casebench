"""Derive practice statistics from explicitly marked learner attempts."""
from collections import Counter
from datetime import datetime, timedelta, timezone
from engine import SUITES


def summarize(reports, today=None):
    today = today or datetime.now(timezone.utc).date()
    topics = {s["topic"]: {"total": 0, "attempted": 0, "solved": 0} for s in SUITES}
    for s in SUITES:
        topics[s["topic"]]["total"] += 1
    attempts = [r for r in reports if r.get("practice") is not None
                and r.get("mode") in ("docker","browser")]
    attempted, solved, days, counts = set(), set(), Counter(), Counter()
    recent = []
    for r in attempts:
        i = r["practice"]
        passed, total = r["scores"][i], r["total"]
        key = r.get("problem_key")
        if key and key.startswith("builtin:"):
            idx = int(key.split(":")[1])
            attempted.add(idx)
            if passed == total:
                solved.add(idx)
        date = r["created"][:10]
        days[date] += 1
        if passed == total:
            counts[date] += 1
        recent.append(dict(name=r["suite"], passed=passed, total=total, created=r["created"],
                           problem_key=key, run_id=r["run_id"]))
    for i in attempted:
        topics[SUITES[i]["topic"]]["attempted"] += 1
    for i in solved:
        topics[SUITES[i]["topic"]]["solved"] += 1
    start = today if today.isoformat() in days else today-timedelta(days=1)
    streak = 0
    while (start-timedelta(days=streak)).isoformat() in days:
        streak += 1
    week = []
    for offset in range(6,-1,-1):
        date = (today-timedelta(days=offset)).isoformat()
        week.append(dict(date=date, attempts=days[date], full_passes=counts[date]))
    return dict(total=len(SUITES), attempted=len(attempted), solved=len(solved),
                attempt_count=len(attempts), full_passes=sum(counts.values()), streak=streak,
                topics=topics, week=week, recent=recent[:12], solved_ids=sorted(solved),
                attempted_ids=sorted(attempted))
