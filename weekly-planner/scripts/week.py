#!/usr/bin/env python3
"""Weekly planner helper: make an empty week, check a plan is realistic, review a finished week.

Usage:
  python3 week.py new --start 2026-11-30 [--settings settings.json] [--from last_week.json]
      Prints an empty week doc for the Monday-to-Sunday week containing --start (or the days
      left in it, if --start is mid-week). Capacity comes from settings.json's
      {"capacity": {"mon": 90, ...}} or the defaults. With --from, unfinished tasks of last week
      are carried over (rolled + 1), except recurring ones and those whose goal is gone.
  python3 week.py check plan.json [--ratio 0.7]
      Checks each day's planned minutes against ratio x capacity, and flags vague, oversized,
      too-many-a-day and goal-without-task problems. Exit 0 always; read "ok".
  python3 week.py review week.json
      Done/total, per goal, per day, the unfinished list and rollover advice.
  python3 week.py reflow week.json [--today 2026-12-02] [--ratio 0.7]
      Moves unchecked tasks from past days onto today and later days within ratio x capacity
      (oldest and smallest first). Prints the new tasks array, "moved" and "no_room" (shrink or drop).
  python3 week.py trends w1.json w2.json ... 
      Completion % per week, average, streak of weeks at 70%+, goals that keep slipping, and the
      size to plan next week (planned minutes x 0.75 under 50%, x 1.1 after two weeks over 90%).
  python3 week.py place week.json [--today 2026-12-02] [--ratio 0.7] [--no-buffer]
      Puts every open task without a "day" on one, within the limits: tasks with a "due" date first and never
      after it, carried-over ones next, recurring ones with a rest day between, the biggest of the rest next, Friday light.
      Prints the new tasks array, "placed" and "no_room".
  python3 week.py ics week.json [--start 07:00] [--events events.json] [--out week.ics]
      Calendar file: each placed, unchecked task as an event that day, back to back from --start,
      stepping around the calendar events in --events.
  python3 week.py habits habits.json [--today 2026-12-02]
      Habit coach: per habit this week's count vs target, streak, last-4-weeks rate, "don't miss twice"
      and at-risk flags, and a coaching move (start smaller, keep going, level up).
      habits.json: a list (or {"<id>": {...}}) of {"id", "name", "per": "day"|"week", "times": 3,
      "tiny": "2-minute version", "cue": "after coffee", "log": ["2026-12-01", ...], "started": "..."}
  python3 week.py journal [--today 2026-12-02] [--when morning|evening] [--week week.json] [--habits habits.json]
      Three prompts for today's journal entry, picked by weekday and context (today's tasks, a missed habit).
  python3 week.py journal-stats entries.json [--today 2026-12-06]
      Entries ({"date", "mood" 1-5, "energy" 1-5, "answers": [...]}) over the last 4 weeks: writing streak,
      mood and energy by week and by weekday, and the lowest-mood days.
  python3 week.py now week.json --mins 25 [--energy low|high] [--today 2026-12-02]
      What to do with the time on hand: the best open task that fits, a runner-up, and, when nothing
      fits, the shortest one to start. Overdue and often-carried tasks come first; low energy prefers short ones.
  python3 week.py busy week.json events.json [--window 18:00-22:00] [--today 2026-12-02]
      Shrinks each day's capacity to the free time left around calendar events
      ([{"start": "2026-12-02T18:30", "end": "2026-12-02T20:00", "title": "..."}] in the user's local time)
      inside --window. Prints the new capacity, what was lost, and days that are now over the 70% limit.

All output is JSON on stdout. Standard library only.
"""
import argparse
import datetime as dt
import json
import re
import sys

DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
DEFAULT_CAPACITY = {"mon": 90, "tue": 90, "wed": 90, "thu": 90, "fri": 90, "sat": 120, "sun": 0}
MAX_TASK, MIN_TASK, MAX_PER_DAY = 90, 15, 4
VAGUE = re.compile(r"\b(work on|continue|keep going|deal with|look into|stuff|misc|things)\b", re.I)


def load(path):
    if not path:
        return {}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def week_bounds(day):
    monday = day - dt.timedelta(days=day.weekday())
    return monday, monday + dt.timedelta(days=6)


def iso_week(day):
    y, w, _ = day.isocalendar()
    return f"{y}-W{w:02d}"


def cmd_new(a):
    start = dt.date.fromisoformat(a.start)
    monday, sunday = week_bounds(start)
    cap = {**DEFAULT_CAPACITY, **(load(a.settings).get("capacity") or {})}
    capacity = {}
    d = monday
    while d <= sunday:
        capacity[d.isoformat()] = 0 if d < start else int(cap[DAYS[d.weekday()]])
        d += dt.timedelta(days=1)
    doc = {"week": iso_week(monday), "start": monday.isoformat(), "end": sunday.isoformat(),
           "status": "active", "capacity": capacity, "goals": [], "tasks": [], "later": [],
           "review": None}
    if a.prev:
        prev = load(a.prev)
        goals = prev.get("goals", [])
        doc["goals"] = goals
        doc["later"] = prev.get("later", [])
        keep = {g.get("id") for g in goals if not g.get("dropped") and not g.get("done")}
        carried = []
        for t in prev.get("tasks", []):
            if t.get("done") or t.get("recurring") or t.get("goal") not in keep:
                continue
            carried.append({**t, "id": f"r{len(carried) + 1}", "day": None, "done": False,
                            "doneAt": None, "rolled": int(t.get("rolled", 0)) + 1})
        doc["tasks"] = carried
        doc["needs_decision"] = [t["id"] for t in carried if t["rolled"] >= 3]
    print(json.dumps(doc, indent=2))


def cmd_check(a):
    plan = load(a.plan)
    capacity = plan.get("capacity") or {}
    tasks = plan.get("tasks") or []
    goals = plan.get("goals") or []
    warnings, days = [], {}
    for date, mins in sorted(capacity.items()):
        days[date] = {"capacity": int(mins or 0), "limit": int((mins or 0) * a.ratio), "planned": 0, "count": 0}
    ids = set()
    for t in tasks:
        tid, text, mins = t.get("id"), (t.get("text") or "").strip(), t.get("mins")
        if tid in ids:
            warnings.append(f"duplicate task id {tid}")
        ids.add(tid)
        if not text:
            warnings.append(f"{tid}: no text")
        elif VAGUE.search(text) or len(text.split()) < 2:
            warnings.append(f"{tid}: vague, make it a concrete verb-first step: \"{text}\"")
        if not isinstance(mins, (int, float)) or mins <= 0:
            warnings.append(f"{tid}: no minute estimate")
            mins = 0
        elif mins > MAX_TASK:
            warnings.append(f"{tid}: {mins} min, split into pieces of {MAX_TASK} or less")
        day = t.get("day")
        if day is None:
            warnings.append(f"{tid}: not placed on a day")
            continue
        if day not in days:
            warnings.append(f"{tid}: day {day} is outside this week")
            continue
        if t.get("due") and not t.get("done") and day > str(t["due"])[:10]:
            warnings.append(f"{tid}: on {day}, after its {t['due']} deadline")
        if not t.get("done"):
            days[day]["planned"] += mins
        days[day]["count"] += 1
    for date, d in days.items():
        d["over"] = d["planned"] > d["limit"]
        if d["capacity"] == 0 and d["count"]:
            warnings.append(f"{date}: day off but has {d['count']} task(s)")
        elif d["over"]:
            warnings.append(f"{date}: {d['planned']} min planned, limit {d['limit']} ({int(a.ratio * 100)}% of {d['capacity']})")
        if d["count"] > MAX_PER_DAY:
            warnings.append(f"{date}: {d['count']} tasks, keep it to {MAX_PER_DAY}")
    for g in goals:
        if not any(t.get("goal") == g.get("id") for t in tasks):
            warnings.append(f"goal {g.get('id')} \"{g.get('title')}\" has no tasks")
    if len(goals) > 3:
        warnings.append(f"{len(goals)} goals: keep 3 and park the rest in later")
    workdays = [d for d in days.values() if d["capacity"] > 0]
    if len(workdays) >= 4 and all(d["planned"] > d["limit"] * 0.5 for d in workdays):
        warnings.append("no light day: leave one day at half load or less as a buffer")
    total_planned = sum(d["planned"] for d in days.values())
    total_cap = sum(d["capacity"] for d in days.values())
    print(json.dumps({"ok": not warnings, "planned": total_planned, "capacity": total_cap,
                      "days": days, "warnings": warnings}, indent=2))


def cmd_review(a):
    week = load(a.week)
    tasks = week.get("tasks") or []
    goals = week.get("goals") or []
    done = [t for t in tasks if t.get("done")]
    total = len(tasks)
    pct = round(100 * len(done) / total) if total else 0
    per_goal = []
    for g in goals:
        gt = [t for t in tasks if t.get("goal") == g.get("id")]
        per_goal.append({"id": g.get("id"), "title": g.get("title"), "done": sum(1 for t in gt if t.get("done")), "total": len(gt)})
    per_day = {}
    for t in tasks:
        d = per_day.setdefault(t.get("day") or "unplaced", {"done": 0, "total": 0})
        d["total"] += 1
        d["done"] += 1 if t.get("done") else 0
    unfinished = [{"id": t.get("id"), "text": t.get("text"), "goal": t.get("goal"), "rolled": int(t.get("rolled", 0)),
                   "action": "decide: shrink, first on Monday, or drop" if int(t.get("rolled", 0)) >= 2 else "carry"}
                  for t in tasks if not t.get("done")]
    if not total:
        advice = "Nothing was planned this week."
    elif pct < 50:
        advice = "Under half done: plan about a quarter fewer minutes next week, or keep 2 goals."
    elif pct > 90:
        advice = "Over 90% done: keep the same size; if this repeats next week, add a goal or 10% more time."
    else:
        advice = "A realistic week: keep the same size."
    if len(unfinished) > 4:
        advice += f" {len(unfinished)} unfinished: carry at most 4, let the user pick."
    worked = [(d, v) for d, v in per_day.items() if d != "unplaced" and v["total"]]
    best = max(worked, key=lambda kv: (kv[1]["done"] / kv[1]["total"], kv[1]["done"]), default=(None, None))[0]
    worst = min(worked, key=lambda kv: (kv[1]["done"] / kv[1]["total"], -kv[1]["total"]), default=(None, None))[0]
    print(json.dumps({"week": week.get("week"), "done": len(done), "total": total, "pct": pct,
                      "goals": per_goal, "days": dict(sorted(per_day.items())), "best_day": best,
                      "hardest_day": worst if worst != best else None, "unfinished": unfinished,
                      "advice": advice}, indent=2))


def cmd_place(a):
    """Put every open task without a day onto one: deadlines, carried-over ones, repeats, then the biggest first."""
    week = load(a.week)
    capacity = week.get("capacity") or {}
    today = a.today or (min(capacity) if capacity else "")
    tasks = [dict(t) for t in week.get("tasks") or []]
    days = [d for d in sorted(capacity) if d >= today and capacity[d] > 0]
    limit = {d: int(capacity[d] * a.ratio) for d in days}
    if len(days) >= 4 and not a.no_buffer:  # keep one lighter day: Friday, or the last one
        light = next((d for d in days if dt.date.fromisoformat(d).weekday() == 4), days[-1])
        limit[light] //= 2
    used = {d: sum(t.get("mins") or 0 for t in tasks if t.get("day") == d and not t.get("done")) for d in days}
    count = {d: sum(1 for t in tasks if t.get("day") == d) for d in days}
    todo = [t for t in tasks if not t.get("done") and not t.get("day")]
    todo.sort(key=lambda t: (str(t.get("due") or "9999")[:10], -int(t.get("rolled") or 0), not t.get("recurring"), -(t.get("mins") or 0)))
    habit_days, placed, no_room = {}, [], []
    for t in tasks:
        if t.get("recurring") and t.get("day"):
            habit_days.setdefault(t.get("text"), []).append(t["day"])
    for t in todo:
        mins, due = t.get("mins") or 0, str(t.get("due") or "9999")[:10]
        room = lambda cap: [d for d in days if d <= due and used[d] + mins <= cap(d) and count[d] < MAX_PER_DAY]
        fits = room(limit.get) or room(lambda d: int(capacity[d] * a.ratio))  # use the light day only when nothing else fits
        if t.get("recurring"):
            taken = habit_days.setdefault(t.get("text"), [])
            gap = lambda d: min((abs((dt.date.fromisoformat(d) - dt.date.fromisoformat(x)).days) for x in taken), default=9)
            fits = [d for d in fits if gap(d) >= 2] or [d for d in fits if gap(d) == 1]
        if not fits:
            no_room.append({"id": t.get("id"), "text": t.get("text"), "mins": mins, "due": t.get("due"),
                            "action": "shrink it, free up time" + (", or move the deadline" if t.get("due") else ", or park it in later")})
            continue
        # urgent and carried tasks go as early as they fit; the rest to the emptiest day
        spot = fits[0] if t.get("due") or t.get("rolled") or t.get("recurring") else min(fits, key=lambda d: (used[d] / limit[d], d))
        t["day"] = spot
        used[spot] += mins
        count[spot] += 1
        if t.get("recurring"):
            habit_days[t.get("text")].append(spot)
        placed.append({"id": t.get("id"), "day": spot})
    print(json.dumps({"placed": placed, "no_room": no_room, "days": {d: {"planned": used[d], "limit": limit[d]} for d in days},
                      "tasks": tasks}, indent=2))


def cmd_reflow(a):
    week = load(a.week)
    today = a.today or dt.date.today().isoformat()
    tasks = [dict(t) for t in week.get("tasks") or []]
    capacity = week.get("capacity") or {}
    future = [d for d in sorted(capacity) if d >= today and capacity[d] > 0]
    load_ = {d: sum(t.get("mins") or 0 for t in tasks if t.get("day") == d and not t.get("done")) for d in future}
    count = {d: sum(1 for t in tasks if t.get("day") == d) for d in future}
    late = [t for t in tasks if not t.get("done") and t.get("day") and t["day"] < today]
    late.sort(key=lambda t: (str(t.get("due") or "9999")[:10], t["day"], t.get("mins") or 0))
    moved, no_room = [], []
    for t in late:
        mins = t.get("mins") or 0
        due = str(t.get("due") or "9999")[:10]
        spot = next((d for d in future if (d <= due or due < today) and load_[d] + mins <= int(capacity[d] * a.ratio) and count[d] < MAX_PER_DAY), None)
        if spot is None:
            no_room.append({"id": t.get("id"), "text": t.get("text"), "mins": mins,
                            "action": "shrink to 15-30 min or drop"})
            continue
        moved.append({"id": t.get("id"), "from": t["day"], "to": spot})
        t["day"] = spot
        load_[spot] += mins
        count[spot] += 1
    print(json.dumps({"today": today, "moved": moved, "no_room": no_room,
                      "days": {d: {"planned": load_[d], "limit": int(capacity[d] * a.ratio)} for d in future},
                      "tasks": tasks}, indent=2))


def cmd_now(a):
    week = load(a.week)
    today = a.today or dt.date.today().isoformat()
    titles = {g.get("id"): g.get("title") for g in week.get("goals") or []}
    behind = {}
    for t in week.get("tasks") or []:
        b = behind.setdefault(t.get("goal"), [0, 0])
        b[0] += bool(t.get("done"))
        b[1] += 1
    open_ = [{**t, "day": t.get("day") or "unplaced"} for t in week.get("tasks") or [] if not t.get("done")]
    urgent = lambda t: bool(t.get("due")) and str(t["due"])[:10] <= (dt.date.fromisoformat(today) + dt.timedelta(days=1)).isoformat()

    def score(t):
        late = -1 if urgent(t) else 0 if t["day"] < today else 1 if t["day"] == today else 2
        mins = t.get("mins") or 30
        size = mins if a.energy == "low" else -mins
        done, total = behind[t.get("goal")]
        return (late, -int(t.get("rolled") or 0), size if a.energy else 0, done / total, -mins)

    def row(t):
        why = "from " + t["day"] if t["day"] < today else "planned for today" if t["day"] == today else "not on a day yet" if t["day"] == "unplaced" else "gets ahead of " + t["day"]
        if urgent(t):
            why = f"due {t['due']}, " + why
        if int(t.get("rolled") or 0):
            why += f", carried over {t['rolled']} time" + ("s" if t["rolled"] != 1 else "")
        return {"id": t.get("id"), "text": t.get("text"), "mins": t.get("mins"), "goal": titles.get(t.get("goal")), "why": why}

    fits = sorted((t for t in open_ if (t.get("mins") or 30) <= a.mins), key=score)
    out = {"today": today, "mins": a.mins, "do": row(fits[0]) if fits else None, "or": row(fits[1]) if len(fits) > 1 else None}
    if not fits and open_:
        t = min(open_, key=lambda t: (t.get("mins") or 30, t["day"]))
        out["start"] = {**row(t), "note": f"needs {t.get('mins') or 30} min: do the first {a.mins} and leave a note on where you stopped"}
    if not open_:
        out["note"] = "Everything placed this week is done."
    print(json.dumps(out, indent=2))


def event_span(e):
    """[(start, end, title)] in the wall-clock time given; all-day events (birthdays, holidays) don't block time."""
    s, f = str(e.get("start") or ""), str(e.get("end") or "")
    if len(s) <= 10:
        return []
    begin = dt.datetime.fromisoformat(s[:16])
    end = dt.datetime.fromisoformat(f[:16]) if len(f) > 10 else begin + dt.timedelta(hours=1)
    return [(begin, end, e.get("title") or "busy")]


def cmd_busy(a):
    week = load(a.week)
    today = a.today or min(week.get("capacity") or {"": 0})
    lo, hi = (dt.time.fromisoformat(x.strip()) for x in a.window.split("-"))
    capacity, days = dict(week.get("capacity") or {}), {}
    spans = []
    for e in as_list(load(a.events)):
        spans += event_span(e)
    planned = {}
    for t in week.get("tasks") or []:
        if not t.get("done"):
            planned[t.get("day")] = planned.get(t.get("day"), 0) + (t.get("mins") or 0)
    for day in sorted(capacity):
        if day < today or not capacity[day]:
            continue
        base = dt.date.fromisoformat(day)
        a0, b0 = dt.datetime.combine(base, lo), dt.datetime.combine(base, hi)
        hits = sorted((max(s, a0), min(f, b0), n) for s, f, n in spans if s < b0 and f > a0)
        free, at = 0, a0
        for s, f, _ in hits:
            free += max(0, (s - at).total_seconds() / 60)
            at = max(at, f)
        free = int(free + max(0, (b0 - at).total_seconds() / 60))
        new = min(int(capacity[day]), free)
        limit = int(new * a.ratio)
        if hits or new != capacity[day]:
            days[day] = {"was": capacity[day], "now": new, "events": [n for _, _, n in hits], "planned": planned.get(day, 0), "over": planned.get(day, 0) > limit}
        capacity[day] = new
    print(json.dumps({"capacity": capacity, "days": days, "lost": sum(d["was"] - d["now"] for d in days.values()),
                      "over_days": [d for d, v in days.items() if v["over"]]}, indent=2))


def cmd_trends(a):
    weeks = sorted((load(p) for p in a.weeks), key=lambda w: w.get("start") or "")
    rows, slipping = [], {}
    for w in weeks:
        tasks = w.get("tasks") or []
        done = sum(1 for t in tasks if t.get("done"))
        mins = sum(t.get("mins") or 0 for t in tasks)
        rows.append({"week": w.get("week"), "done": done, "total": len(tasks),
                     "pct": round(100 * done / len(tasks)) if tasks else 0, "planned_mins": mins})
        titles = {g.get("id"): g.get("title") for g in w.get("goals") or []}
        for gid, title in titles.items():
            gt = [t for t in tasks if t.get("goal") == gid]
            if gt and sum(1 for t in gt if t.get("done")) / len(gt) < 0.5:
                slipping[title] = slipping.get(title, 0) + 1
    pcts = [r["pct"] for r in rows if r["total"]]
    streak = 0
    for r in reversed(rows):
        if r["total"] and r["pct"] >= 70:
            streak += 1
        else:
            break
    last = rows[-1] if rows else None
    advice, size = "Not enough weeks yet.", None
    if last and last["total"]:
        size = last["planned_mins"]
        if last["pct"] < 50:
            size, advice = round(size * 0.75), "Last week was under half done: plan about a quarter less."
        elif len(pcts) >= 2 and pcts[-1] > 90 and pcts[-2] > 90:
            size, advice = round(size * 1.1), "Two weeks over 90%: room for 10% more or one more goal."
        else:
            advice = "Keep the same size."
    print(json.dumps({"weeks": rows, "avg_pct": round(sum(pcts) / len(pcts)) if pcts else None,
                      "streak": streak, "slipping_goals": sorted(k for k, v in slipping.items() if v >= 2),
                      "next_week_mins": size, "advice": advice}, indent=2))


# ---------- habits ----------

def as_list(data):
    if isinstance(data, dict):
        if "docs" in data:
            return [dict(d.get("data", {}), id=d.get("id")) for d in data["docs"]]
        return [dict(v, id=v.get("id", k)) for k, v in data.items() if isinstance(v, dict)]
    return list(data or [])


def habit_status(h, today):
    days = sorted({str(x)[:10] for x in h.get("log") or []})
    logged = {dt.date.fromisoformat(x) for x in days if len(x) == 10}
    per = "day" if str(h.get("per", "week")).startswith("d") else "week"
    times = int(h.get("times") or (7 if per == "day" else 3))
    monday, sunday = week_bounds(today)
    this_week = sum(1 for d in logged if monday <= d <= today)
    left_days = (sunday - today).days + (0 if today in logged else 1)
    target = times if per == "week" else 7
    # last 4 full weeks: share of the target met
    rates = []
    for k in range(1, 5):
        m = monday - dt.timedelta(days=7 * k)
        got = sum(1 for d in logged if m <= d <= m + dt.timedelta(days=6))
        rates.append(min(1.0, got / target))
    started = dt.date.fromisoformat(str(h["started"])[:10]) if h.get("started") else (min(logged) if logged else today)
    weeks_known = max(0, min(4, (monday - week_bounds(started)[0]).days // 7))
    rate = round(100 * sum(rates[:weeks_known]) / weeks_known) if weeks_known else None
    if per == "day":
        streak, d = 0, today if today in logged else today - dt.timedelta(days=1)
        while d in logged:
            streak += 1
            d -= dt.timedelta(days=1)
    else:
        streak, m = 0, monday - dt.timedelta(days=7)
        while sum(1 for d in logged if m <= d <= m + dt.timedelta(days=6)) >= times:
            streak += 1
            m -= dt.timedelta(days=7)
        if this_week >= times:
            streak += 1
    row = {"id": h.get("id"), "name": h.get("name"), "per": per, "target": target, "thisWeek": this_week,
           "doneToday": today in logged, "streak": streak, "rate4w": rate, "unit": "days" if per == "day" else "weeks"}
    yday = today - dt.timedelta(days=1)
    if per == "day" and yday >= started and yday not in logged and today not in logged:
        row["flag"] = "don't miss twice: do the tiny version today"
    elif per == "week" and this_week < times and times - this_week > left_days:
        row["flag"] = f"can't reach {times} this week; do what fits and don't make it up with a double session"
    elif per == "week" and this_week < times and times - this_week == left_days:
        row["flag"] = f"needs every day left this week ({left_days})"
    if rate is None:
        row["coach"] = "new habit: aim for showing up, not for size"
    elif rate < 50 and weeks_known >= 2:
        row["coach"] = "start smaller: " + (f"the tiny version ({h['tiny']})" if h.get("tiny") else "cut it to a 2-minute version") + \
            ((f" {h['cue']}" if re.match(r"(after|before|when|right|as soon)\b", str(h['cue']), re.I) else f" right after {h['cue']}")
             if h.get("cue") else ", tied to something you already do every day")
    elif rate >= 90 and weeks_known >= 3:
        row["coach"] = "solid for 3+ weeks: keep it, or level up a little (one more time a week or a few more minutes)"
    else:
        row["coach"] = "keep going"
    return row


def cmd_habits(a):
    today = dt.date.fromisoformat(a.today) if a.today else dt.date.today()
    rows = [habit_status(h, today) for h in as_list(load(a.habits)) if h.get("name") and not h.get("archived")]
    best = max(rows, key=lambda r: r["streak"], default=None)
    print(json.dumps({"today": today.isoformat(), "habits": rows,
                      "todo_today": [r["name"] for r in rows if not r["doneToday"] and (r["per"] == "day" or r["thisWeek"] < r["target"])],
                      "best_streak": {"name": best["name"], "streak": best["streak"], "unit": best["unit"]} if best and best["streak"] else None},
                     indent=2))


# ---------- journal ----------

PROMPTS = {
    "morning": ["What would make today a good day, in one sentence?", "What's the one task that matters most today, and when will you do it?",
                "What might get in the way today, and what will you do if it does?"],
    "reflect": ["What went well today, and why?", "What drained your energy today?", "What did you learn or notice today?",
                "What are you grateful for today?", "What would you do differently if you could replay today?",
                "Who helped you today, or whom did you help?", "What are you avoiding, and what's the smallest step on it?"],
    "monday": ["What would make this week a win, looking back on Sunday?"],
    "friday": ["What are you proud of this week?", "What do you want to stop carrying into next week?"],
    "weekend": ["How did you rest this week, and was it enough?", "What do you want more of next week?"],
}


def cmd_journal(a):
    today = dt.date.fromisoformat(a.today) if a.today else dt.date.today()
    seed = today.toordinal()
    wd = today.weekday()
    prompts = []
    if wd == 0:
        prompts.append(PROMPTS["monday"][0])
    elif wd == 4:
        prompts.append(PROMPTS["friday"][seed % 2])
    elif wd >= 5:
        prompts.append(PROMPTS["weekend"][seed % 2])
    context = None
    week = load(a.week) if a.week else {}
    todays = [t for t in week.get("tasks") or [] if t.get("day") == today.isoformat()]
    if todays:
        open_ = [t for t in todays if not t.get("done")]
        if open_:
            context = f"Today's plan still has \"{open_[0].get('text')}\". What's the first 10 minutes of it?" if wd < 5 else None
        else:
            context = "You finished everything planned today. What made that work?"
    if a.habits:
        missed = [r for r in (habit_status(h, today) for h in as_list(load(a.habits)) if h.get("name")) if r.get("flag", "").startswith("don't miss")]
        if missed:
            context = f"{missed[0]['name']} slipped yesterday. What got in the way, and what's the tiny version for today?"
    if context:
        prompts.append(context)
    pool = PROMPTS["morning" if a.when == "morning" else "reflect"]
    for k in range(len(pool)):
        if len(prompts) >= 3:
            break
        q = pool[(seed + k * 3) % len(pool)] if len(pool) % 3 else pool[(seed + k) % len(pool)]
        if q not in prompts:
            prompts.append(q)
    print(json.dumps({"date": today.isoformat(), "prompts": prompts[:3],
                      "also_ask": "Mood and energy, 1 to 5 (optional)"}, indent=2))


def cmd_journal_stats(a):
    today = dt.date.fromisoformat(a.today) if a.today else dt.date.today()
    since = today - dt.timedelta(days=27)
    entries = sorted((e for e in as_list(load(a.entries)) if e.get("date") and since.isoformat() <= str(e["date"])[:10] <= today.isoformat()),
                     key=lambda e: e["date"])
    dates = {dt.date.fromisoformat(str(e["date"])[:10]) for e in entries}
    streak, d = 0, today if today in dates else today - dt.timedelta(days=1)
    while d in dates:
        streak += 1
        d -= dt.timedelta(days=1)

    def avg(xs):
        xs = [float(x) for x in xs if isinstance(x, (int, float))]
        return round(sum(xs) / len(xs), 1) if xs else None
    by_week, by_day = {}, {}
    for e in entries:
        day = dt.date.fromisoformat(str(e["date"])[:10])
        by_week.setdefault(iso_week(day), []).append(e)
        by_day.setdefault(DAYS[day.weekday()], []).append(e)
    weeks = [{"week": w, "entries": len(es), "mood": avg(e.get("mood") for e in es), "energy": avg(e.get("energy") for e in es)}
             for w, es in sorted(by_week.items())]
    days = {k: avg(e.get("mood") for e in v) for k, v in by_day.items() if avg(e.get("mood") for e in v) is not None}
    low = sorted((e for e in entries if isinstance(e.get("mood"), (int, float)) and e["mood"] <= 2), key=lambda e: e["date"])[-3:]
    print(json.dumps({"entries": len(entries), "of_days": 28, "streak": streak, "weeks": weeks,
                      "mood_by_weekday": days,
                      "lowest_weekday": min(days, key=days.get) if len(days) >= 3 else None,
                      "low_days": [{"date": e["date"], "mood": e["mood"], "note": (e.get("answers") or [""])[0][:120]} for e in low]},
                     indent=2))


def ics_text(s):
    return str(s).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def cmd_ics(a):
    week = load(a.week)
    h, m = (int(x) for x in a.start.split(":"))
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    goals = {g.get("id"): g.get("title") for g in week.get("goals") or []}
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//weekly-planner-skill//EN", "CALSCALE:GREGORIAN"]
    clock, busy = {}, sorted(x for e in as_list(load(a.events)) for x in event_span(e))
    for t in week.get("tasks") or []:
        if t.get("done") or not t.get("day"):
            continue
        day = dt.date.fromisoformat(t["day"])
        begin = clock.get(t["day"], dt.datetime.combine(day, dt.time(h, m)))
        need = dt.timedelta(minutes=int(t.get("mins") or 30))
        for s, f, _ in busy:  # step past anything already in the calendar
            if s < begin + need and f > begin:
                begin = f
        end = begin + need
        clock[t["day"]] = end
        lines += ["BEGIN:VEVENT", f"UID:{week.get('week')}-{t.get('id')}@weekly-planner", f"DTSTAMP:{stamp}",
                  f"DTSTART:{begin:%Y%m%dT%H%M%S}", f"DTEND:{end:%Y%m%dT%H%M%S}",
                  f"SUMMARY:{ics_text(t.get('text') or '')}"]
        if goals.get(t.get("goal")):
            lines.append(f"DESCRIPTION:{ics_text('Goal: ' + goals[t['goal']])}")
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    out = "\r\n".join(lines) + "\r\n"
    if a.out:
        with open(a.out, "w", encoding="utf-8", newline="") as f:
            f.write(out)
        print(json.dumps({"written": a.out, "events": lines.count("BEGIN:VEVENT")}))
    else:
        sys.stdout.write(out)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("new")
    n.add_argument("--start", default=dt.date.today().isoformat())
    n.add_argument("--settings")
    n.add_argument("--from", dest="prev")
    c = sub.add_parser("check")
    c.add_argument("plan")
    c.add_argument("--ratio", type=float, default=0.7)
    r = sub.add_parser("review")
    r.add_argument("week")
    f = sub.add_parser("reflow")
    f.add_argument("week")
    f.add_argument("--today")
    f.add_argument("--ratio", type=float, default=0.7)
    t = sub.add_parser("trends")
    t.add_argument("weeks", nargs="+")
    i = sub.add_parser("ics")
    i.add_argument("week")
    i.add_argument("--start", default="07:00")
    i.add_argument("--out")
    i.add_argument("--events")
    pl = sub.add_parser("place")
    pl.add_argument("week")
    pl.add_argument("--today")
    pl.add_argument("--ratio", type=float, default=0.7)
    pl.add_argument("--no-buffer", action="store_true")
    h = sub.add_parser("habits")
    h.add_argument("habits")
    h.add_argument("--today")
    j = sub.add_parser("journal")
    j.add_argument("--today")
    j.add_argument("--week")
    j.add_argument("--habits")
    j.add_argument("--when", choices=["morning", "evening"], default="evening")
    js = sub.add_parser("journal-stats")
    js.add_argument("entries")
    js.add_argument("--today")
    nw = sub.add_parser("now")
    nw.add_argument("week")
    nw.add_argument("--mins", type=int, default=30)
    nw.add_argument("--energy", choices=["low", "high"])
    nw.add_argument("--today")
    b = sub.add_parser("busy")
    b.add_argument("week")
    b.add_argument("events")
    b.add_argument("--window", default="18:00-22:00")
    b.add_argument("--today")
    b.add_argument("--ratio", type=float, default=0.7)
    a = p.parse_args()
    try:
        {"place": cmd_place, "now": cmd_now, "busy": cmd_busy, "new": cmd_new, "check": cmd_check, "review": cmd_review, "reflow": cmd_reflow,
         "trends": cmd_trends, "ics": cmd_ics, "habits": cmd_habits, "journal": cmd_journal,
         "journal-stats": cmd_journal_stats}[a.cmd](a)
    except (OSError, ValueError) as e:
        print(json.dumps({"error": str(e)}))
        sys.exit(1)


if __name__ == "__main__":
    main()
