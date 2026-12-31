"""Back-test: everyday cases the 1.3.0 release got wrong, plus the commands added in 1.4.0."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(os.environ.get("SKILL_ROOT") or Path(__file__).resolve().parent.parent)
SCRIPTS = ROOT / "weekly-planner" / "scripts"


def run(script, *args, stdin=None, **files):
    """Run a script in a fresh folder holding `files` (name__ext=content); return its text."""
    with tempfile.TemporaryDirectory() as d:
        for name, content in files.items():
            text = content if isinstance(content, str) else json.dumps(content)
            (Path(d) / name.replace("__", ".")).write_text(text)
        r = subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)], cwd=d, input=stdin,
                           capture_output=True, text=True)
        out = r.stdout + "".join(p.read_text() for p in Path(d).glob("*.ics"))
        return out if r.returncode in (0, 1) and out else out + r.stderr


def data(*args, **kw):
    return json.loads(run(*args, **kw))


DAYS = [f"2027-01-{d:02d}" for d in range(4, 11)]
WEEK = {"week": "2027-W01", "start": DAYS[0], "end": DAYS[-1], "capacity": {**dict.fromkeys(DAYS[:5], 90), DAYS[5]: 120, DAYS[6]: 0},
        "goals": [{"id": "g1", "title": "Ship site"}, {"id": "g2", "title": "Run 3x"}],
        "tasks": [{"id": "t1", "goal": "g1", "text": "Finish homework on fractions", "mins": 40},
                  {"id": "t2", "goal": "g1", "text": "Send W-9 to Dana", "mins": 15, "due": DAYS[1]}]
        + [{"id": f"r{i}", "goal": "g2", "text": "Run 30 min easy", "mins": 30, "recurring": True} for i in range(3)]}


class Fixes(unittest.TestCase):
    def test_homework_on_is_not_vague(self):
        self.assertNotIn("vague", run("week.py", "check", "w.json", w__json=WEEK))

    def test_an_event_with_no_end_time(self):
        out = run("week.py", "busy", "w.json", "ev.json", w__json=WEEK, ev__json=[{"start": "2027-01-04T18:30", "title": "Dentist"}])
        self.assertNotIn("Traceback", out)


class Features(unittest.TestCase):
    def test_place_meets_deadlines_and_spreads_repeats(self):
        tasks = {t["id"]: t for t in data("week.py", "place", "w.json", w__json=WEEK)["tasks"]}
        self.assertTrue(all(t["day"] for t in tasks.values()))
        self.assertLessEqual(tasks["t2"]["day"], DAYS[1])
        runs = sorted(int(tasks[f"r{i}"]["day"][-2:]) for i in range(3))
        self.assertTrue(all(b - a >= 2 for a, b in zip(runs, runs[1:])), runs)

    def test_calendar_file_steps_around_an_event(self):
        w = dict(WEEK, tasks=[dict(WEEK["tasks"][0], day=DAYS[0])])
        out = run("week.py", "ics", "w.json", "--start", "18:15", "--events", "ev.json", w__json=w,
                  ev__json=[{"start": "2027-01-04T18:30", "end": "2027-01-04T19:30", "title": "Dentist"}])
        self.assertIn("DTSTART:20270104T193000", out)


if __name__ == "__main__":
    unittest.main()
