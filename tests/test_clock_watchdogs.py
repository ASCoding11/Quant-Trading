"""Every daily job's scheduled run restarts the clock if it is down (2026-12-09: the clock's runner was lost
and GitHub skipped the clock's own hourly watchdog for 8 hours)."""
from pathlib import Path

import yaml

WF = Path(__file__).resolve().parents[1] / ".github" / "workflows"
JOBS = ["data-hoard", "hoard-archive", "auction-sheet", "crm-sheet", "sentiment-sheet", "flip-sleeve", "foreign-sheet",
        "month-end-sheet"]


def test_scheduled_jobs_restart_the_clock():
    for name in JOBS:
        wf = yaml.safe_load((WF / f"{name}.yml").read_text())
        assert wf["permissions"].get("actions") == "write", name
        steps = [s for job in wf["jobs"].values() for s in job.get("steps", [])]
        assert any("ensure_clock.sh" in str(s.get("run", "")) for s in steps), name


def test_clock_runs_are_named_by_role():
    text = (WF / "clock.yml").read_text()
    assert "run-name:" in text and "watchdog" in text and "predecessor" in text
