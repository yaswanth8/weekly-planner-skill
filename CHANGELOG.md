# Changelog

## 1.4.0 (2026-12-31)
- **Auto-place**: `place` puts tasks on days by itself: deadlines first, repeats with a rest day between, Friday light, nothing over the day's limit.
- **Deadlines**: a task can carry `due`; it is never placed after it, and "what now?" brings it up in time.
- **Calendar-aware export**: `ics --events` steps around what is already on your calendar.
- **Fixed**: "Finish homework on fractions" was flagged as vague; a calendar event with no end time stopped the calendar check.
- Shorter instructions; 4 back-test cases in `tests/test_backtest.py`, 1 new eval.

## 1.3.0 (2026-12-24)
- **What now?** `week.py now --mins 25 --energy low` picks the one task that fits the time and energy you have, late and often-carried tasks first.
- **Plans around your calendar**: `week.py busy` shrinks each day to the free time left between events and names days that are now too full.
- Shorter instructions; new tests, 1 new eval; README version line corrected.

## 1.2.0 (2026-12-15)
- **Habit coach**: habits (`habits/<id>`: per day or week, target, cue, tiny version, a log of dates). `week.py habits` gives this week vs target, streak, last-4-weeks rate, "don't miss twice" and can't-reach-target flags, and one coaching move: start smaller after two weak weeks, level up after three strong ones. The dashboard has a Habits panel with this week's dots and a Done today button.
- **Daily journal**: `week.py journal` gives 3 prompts for the day (weekday theme, today's first open task or a slipped habit, and a rotating set; `--when morning` for intentions). Entries save to `journal/<date>` with optional mood and energy. `week.py journal-stats` shows the writing streak and mood by week and weekday for the review.
- **Longer goals**: a weekly goal can point to a bigger one (`meta/settings.longGoals`); the review says what the week moved toward it.
- New `references/coach.md`; the review mentions habits in one line. 2 new tests, 2 new evals.

## 1.1.0 (2026-12-10)
- `week.py reflow`: moves overdue tasks onto today and later days within 70% capacity, and lists the ones with no room to shrink or drop.
- `week.py trends`: completion % across weeks, the 70%+ streak, goals under half done two weeks running, and the size for next week.
- `week.py ics`: exports the week's unchecked tasks as calendar events back to back from your usual start time.
- Tests and CI added; SKILL.md tightened.

## 1.0.0 (2026-11-26)
- `/weekly-planner <goals>`: turns up to 3 goals into a day-by-day checklist sized to 70% of the time you have, with verb-first 15–90 minute tasks, a light buffer day and at most 4 tasks a day.
- At most two questions (time per day, and what "done" means for a vague goal), with sensible defaults.
- Weekly Planner dashboard artifact: goals with progress, seven day cards, tick, add and remove tasks; Claude reads the ticks.
- Day-to-day check-ins ("what's on today", "I did X") and re-flowing a week that slipped.
- End-of-week review: numbers first, three short questions, rollover of unfinished tasks (a task carried twice gets shrink / first / drop), and next week sized from how this one went.
- `scripts/week.py` (`new`, `check`, `review`), optional Monday and Friday nudges, and a once-per-chat update check.
