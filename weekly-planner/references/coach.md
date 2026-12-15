# Habit coach and daily journal

Read this when the user wants to build or track a habit, asks how their habits or goals are going, or wants a journal prompt or to write a journal entry.

## Habits

A habit is a repeated action with a target, kept across weeks (the week plan holds tasks; habits live beside it):

```json
{"id": "run", "name": "Run 20 min", "per": "week", "times": 3, "cue": "after work, shoes by the door",
 "tiny": "put on shoes and walk 5 minutes", "why": "energy for the kids", "started": "2026-12-01",
 "log": ["2026-12-01", "2026-12-03"]}
```

- Dashboard: `habits/<id>`; the user can tick "Done today" there. Without a dashboard, keep a `HABITS` paste-back block (name | per | times | last 7 days as `x.x..x.`).
- Setting one up, ask at most: how often, and when (the cue: an existing routine it follows). Offer a **tiny version** (2 minutes) for bad days. Suggest at most 2 new habits at a time; more usually means none stick.
- "I ran today": add today's date to `log` (once per day).
- `python3 scripts/week.py habits habits.json` gives per habit: this week vs target, streak (days or weeks), last-4-weeks rate, a flag, and a coaching move. Use it for "how are my habits?", the weekly review, and scheduled check-ins.

Coaching moves (one line each, never a lecture):
- **Missed yesterday (daily)**: "Don't miss twice: the tiny version counts today."
- **Can't reach the weekly target**: do what fits; no double sessions to catch up.
- **Under 50% for 2+ weeks**: shrink it to the tiny version and tie it to the cue. The habit is too big, not the person too weak.
- **90%+ for 3+ weeks**: keep it, or level up a little (one more time, a few more minutes). Offer, don't push.
- Name a streak of 2+ once, as a win. A broken streak is never framed as failure; the 4-week rate is the real measure.

Habits can also appear as recurring tasks in the week plan ("Run 30 min", `"recurring": true`); ticking either one counts: when a recurring task tied to a habit is marked done, add the date to that habit's log too.

## Goals beyond the week

When a weekly goal is part of something bigger ("run a 10K in March"), keep the big goal in the week's `goals[].done_means` and in `meta/settings.longGoals` ({title, by, why}). At each review, one line: what this week moved toward it, and whether the pace still fits the date. The trends command's `slipping_goals` is the signal to shrink or re-date.

## Daily journal

- `python3 scripts/week.py journal [--when morning|evening] [--week week.json] [--habits habits.json]` gives 3 prompts: one for the weekday (Monday intention, Friday wins, weekend rest), one from context (today's first open task, a habit that slipped, or a fully done day), and the rest from a rotating set. Without code, pick 3 in the same spirit.
- Ask the prompts in one message, plus "mood and energy 1-5, if you like". Don't answer for them, don't analyse their feelings, don't give therapy. If an entry mentions self-harm or crisis, respond with care and point to support first.
- Save `journal/<YYYY-MM-DD>` = `{"date", "mood", "energy", "prompts": [...], "answers": [...], "tags": []}` on the dashboard, or give the entry back as a block to keep. Journal entries are private: never quote them elsewhere or put them in the week plan.
- `python3 scripts/week.py journal-stats entries.json` (last 4 weeks): writing streak, mood and energy by week and by weekday, and low days. Mention it in the weekly review in one line only if they journal ("Mood averaged 3.8, lowest on Wednesdays, the day with the most tasks"), and only patterns the numbers show.
