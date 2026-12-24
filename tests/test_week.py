import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(__file__), "..", "weekly-planner", "scripts", "week.py")


def run(*args):
    r = subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr + r.stdout
    return r.stdout


def write(d, name, doc):
    p = os.path.join(d, name)
    with open(p, "w") as f:
        json.dump(doc, f)
    return p


CAP = {"2026-11-30": 90, "2026-12-01": 90, "2026-12-02": 90, "2026-12-03": 90, "2026-12-04": 90,
       "2026-12-05": 120, "2026-12-06": 0}


class WeekTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def test_new_and_check(self):
        doc = json.loads(run("new", "--start", "2026-12-02"))
        self.assertEqual(doc["week"], "2026-W49")
        self.assertEqual(doc["capacity"]["2026-11-30"], 0)
        doc["goals"] = [{"id": "g1", "title": "Ship site"}]
        doc["tasks"] = [{"id": "t1", "goal": "g1", "day": "2026-12-02", "text": "work on site", "mins": 120}]
        out = json.loads(run("check", write(self.d, "p.json", doc)))
        self.assertFalse(out["ok"])
        self.assertTrue(any("vague" in w for w in out["warnings"]))
        self.assertTrue(any("split" in w for w in out["warnings"]))

    def test_reflow_moves_overdue_and_flags_no_room(self):
        week = {"capacity": CAP, "tasks": [
            {"id": "t1", "day": "2026-11-30", "text": "Draft hero lines", "mins": 30, "done": False},
            {"id": "t2", "day": "2026-12-01", "text": "Write case study", "mins": 90, "done": False},
            {"id": "t3", "day": "2026-12-01", "text": "Run 30 min", "mins": 30, "done": True},
            {"id": "t4", "day": "2026-12-02", "text": "Read ch 3", "mins": 40, "done": False}]}
        out = json.loads(run("reflow", write(self.d, "w.json", week), "--today", "2026-12-02"))
        moved = {m["id"]: m["to"] for m in out["moved"]}
        self.assertEqual(moved["t1"], "2026-12-03")  # today is full at 70%
        self.assertEqual([n["id"] for n in out["no_room"]], ["t2"])
        self.assertLessEqual(out["days"]["2026-12-02"]["planned"], 63)
        self.assertEqual(len(out["tasks"]), 4)

    def test_trends(self):
        def wk(n, start, done, total, mins):
            return {"week": f"2026-W{n}", "start": start, "goals": [{"id": "g1", "title": "Run 3x"}],
                    "tasks": [{"id": f"t{i}", "goal": "g1", "mins": mins, "done": i < done} for i in range(total)]}
        paths = [write(self.d, "a.json", wk(47, "2026-11-16", 4, 4, 30)),
                 write(self.d, "b.json", wk(48, "2026-11-23", 1, 4, 30)),
                 write(self.d, "c.json", wk(49, "2026-11-30", 1, 4, 30))]
        out = json.loads(run("trends", *paths))
        self.assertEqual([w["pct"] for w in out["weeks"]], [100, 25, 25])
        self.assertEqual(out["streak"], 0)
        self.assertEqual(out["slipping_goals"], ["Run 3x"])
        self.assertEqual(out["next_week_mins"], 90)

    def test_ics(self):
        week = {"week": "2026-W49", "goals": [{"id": "g1", "title": "Site, v2"}], "tasks": [
            {"id": "t1", "goal": "g1", "day": "2026-12-01", "text": "Draft hero", "mins": 30},
            {"id": "t2", "goal": "g1", "day": "2026-12-01", "text": "Deploy", "mins": 45},
            {"id": "t3", "day": "2026-12-01", "text": "Done one", "mins": 20, "done": True}]}
        out = os.path.join(self.d, "w.ics")
        res = json.loads(run("ics", write(self.d, "w.json", week), "--start", "18:00", "--out", out))
        self.assertEqual(res["events"], 2)
        text = open(out, newline="").read()
        self.assertIn("DTSTART:20261201T183000", text)
        self.assertIn("Goal: Site\\, v2", text)
        self.assertIn("\r\n", text)


class HabitsJournalTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def test_habit_coach(self):
        habits = [{"id": "run", "name": "Run", "per": "week", "times": 3, "tiny": "walk 5 min", "started": "2026-11-01",
                   "log": ["2026-11-03", "2026-11-17", "2026-12-01"]},
                  {"id": "read", "name": "Read", "per": "day", "started": "2026-11-25",
                   "log": ["2026-11-28", "2026-11-29", "2026-11-30", "2026-12-01"]},
                  {"id": "med", "name": "Meditate", "per": "week", "times": 2, "started": "2026-11-01",
                   "log": [f"2026-11-{d:02d}" for d in (2, 4, 9, 11, 16, 18, 23, 25)] + ["2026-12-01", "2026-12-02"]}]
        r = json.loads(run("habits", write(self.d, "h.json", habits), "--today", "2026-12-03"))
        h = {x["id"]: x for x in r["habits"]}
        self.assertEqual((h["run"]["thisWeek"], h["run"]["rate4w"]), (1, 17))
        self.assertIn("start smaller", h["run"]["coach"])
        self.assertIn("walk 5 min", h["run"]["coach"])
        self.assertIn("don't miss twice", h["read"]["flag"])
        self.assertEqual(h["read"]["streak"], 0)
        self.assertEqual((h["med"]["streak"], h["med"]["rate4w"]), (5, 100))
        self.assertIn("level up", h["med"]["coach"])
        self.assertEqual(r["best_streak"]["name"], "Meditate")

    def test_journal_prompts_and_stats(self):
        week = {"tasks": [{"id": "t1", "day": "2026-12-02", "text": "Draft the intro", "done": False}]}
        j = json.loads(run("journal", "--today", "2026-12-02", "--week", write(self.d, "w.json", week)))
        self.assertEqual(len(set(j["prompts"])), 3)
        self.assertTrue(any("Draft the intro" in p for p in j["prompts"]))
        mon = json.loads(run("journal", "--today", "2026-11-30", "--when", "morning"))
        self.assertIn("this week", mon["prompts"][0])
        entries = [{"date": f"2026-12-0{d}", "mood": m} for d, m in ((1, 4), (2, 2), (3, 4), (4, 5))]
        st = json.loads(run("journal-stats", write(self.d, "j.json", entries), "--today", "2026-12-04"))
        self.assertEqual((st["entries"], st["streak"]), (4, 4))
        self.assertEqual(st["lowest_weekday"], "wed")
        self.assertEqual(st["low_days"][0]["date"], "2026-12-02")

    def test_now_picks_what_fits(self):
        week = {"capacity": CAP, "goals": [{"id": "g1", "title": "Site"}], "tasks": [
            {"id": "a", "goal": "g1", "day": "2026-12-02", "text": "Write copy", "mins": 45, "done": False},
            {"id": "b", "goal": "g1", "day": "2026-12-01", "text": "Pick photos", "mins": 20, "done": False, "rolled": 1},
            {"id": "c", "goal": "g1", "day": "2026-12-04", "text": "Send draft", "mins": 15, "done": False}]}
        p = write(self.d, "w.json", week)
        r = json.loads(run("now", p, "--mins", "25", "--today", "2026-12-02"))
        self.assertEqual((r["do"]["id"], r["or"]["id"]), ("b", "c"))
        self.assertIn("carried over 1 time", r["do"]["why"])
        r = json.loads(run("now", p, "--mins", "10", "--today", "2026-12-02"))
        self.assertIsNone(r["do"])
        self.assertEqual(r["start"]["id"], "c")

    def test_busy_shrinks_capacity(self):
        week = {"capacity": CAP, "goals": [], "tasks": [{"id": "a", "day": "2026-12-02", "text": "Write copy", "mins": 60, "done": False}]}
        events = [{"start": "2026-12-02T18:30:00-05:00", "end": "2026-12-02T21:00:00-05:00", "title": "Dinner"},
                  {"start": "2026-12-02T20:00", "end": "2026-12-02T21:30", "title": "Call"},
                  {"start": "2026-12-03", "end": "2026-12-04", "title": "Birthday"},
                  {"start": "2026-12-04T09:00", "end": "2026-12-04T10:00", "title": "Standup"}]
        r = json.loads(run("busy", write(self.d, "w.json", week), write(self.d, "e.json", events)))
        self.assertEqual((r["capacity"]["2026-12-02"], r["capacity"]["2026-12-03"], r["capacity"]["2026-12-04"]), (60, 90, 90))
        self.assertEqual((r["over_days"], r["lost"]), (["2026-12-02"], 30))


if __name__ == "__main__":
    unittest.main()
