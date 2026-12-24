"""The clock: starts the daily jobs at the right minute instead of trusting GitHub's scheduler.

GitHub starts scheduled workflows late or not at all on busy days (on 2026-10-26 none of the
sleeves' schedules fired). Like the auction keeper, a clock run stays up for ~5.5 hours, polls the
time every 30 seconds and dispatches each job once per slot (``JOBS``); before it ends, the
workflow starts the next clock, so one is always running. Every job is itself idempotent (a sleeve
skips a day it already booked), so a duplicate dispatch does nothing.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import time
from dataclasses import dataclass

import pandas as pd

from .utils import LOG, setup_logging

NY = "America/New_York"
MAX_TRIES = 10                   # attempts per slot, one per 30-second poll


@dataclass(frozen=True)
class Job:
    workflow: str
    tz: str                      # the clock the times are in
    times: tuple                 # "HH:MM" - dispatch once at (or soon after) each
    weekdays: bool = True        # Monday-Friday only
    days: tuple = ()             # if set, only these weekdays (0 = Monday ... 5 = Saturday)
    inputs: tuple = ()           # (key, value) pairs for workflow_dispatch
    window_min: int = 25         # still dispatch if the clock was down at the exact minute
    dedupe: bool = True          # skip the slot if a dispatched run of it already started since the slot time


JOBS = [
    Job("data-hoard.yml", "UTC", tuple(f"{h:02d}:{m:02d}" for h in range(24) for m in (7, 37)), weekdays=False,
        window_min=20),
    # its own chain runs the session; the hourly re-dispatch restarts it if a link fails (2026-11-09: a run that
    # never started stopped it at 13:10) and otherwise only queues behind the running one
    Job("hft-shadow.yml", NY, tuple(f"{h:02d}:26" for h in range(9, 16)), window_min=50, dedupe=False),
    Job("flip-sleeve.yml", NY, ("15:45",), window_min=400),
    Job("auction-sheet.yml", NY, ("16:55",), window_min=400),     # after Yahoo's ~16:30-16:45 refresh of Asian bars
    Job("hoard-archive.yml", NY, ("16:45",), inputs=(("job", "eod"),), window_min=400),
    Job("foreign-sheet.yml", "UTC", ("17:15", "23:30"), window_min=200),   # 23:30: Asian bars Yahoo posted late
    Job("crm-sheet.yml", NY, ("17:20",), window_min=300),       # $0 CRM satellite tracker (marks at the close)
    Job("sentiment-sheet.yml", NY, ("17:35",), window_min=300),  # $0 news sentiment tracker (open -> close)
    Job("month-end-sheet.yml", NY, ("17:40",), window_min=300),  # $0 stock / bond month-end tracker
    Job("hoard-archive.yml", "UTC", ("07:15",), weekdays=False, inputs=(("job", "archive"),), window_min=300),
    # Saturday review of the book; GitHub skipped its own cron on 2026-12-05 and 2026-12-12
    Job("weekly-review.yml", "UTC", ("14:17",), weekdays=False, days=(5,), window_min=300),
]


def due(job: Job, now_utc: pd.Timestamp) -> list[str]:
    """Slot keys (date + time in the job's clock) that are due at ``now_utc``."""
    now = now_utc.tz_convert(job.tz)
    if (job.weekdays and now.weekday() >= 5) or (job.days and now.weekday() not in job.days):
        return []
    out = []
    for hhmm in job.times:
        h, m = map(int, hhmm.split(":"))
        at = now.normalize() + pd.Timedelta(hours=h, minutes=m)
        if at <= now < at + pd.Timedelta(minutes=job.window_min):
            out.append(f"{job.workflow}|{dict(job.inputs)}|{at:%Y-%m-%d %H:%M}")
    return out


def slot_time(key: str, tz: str) -> pd.Timestamp:
    return pd.Timestamp(key.rsplit("|", 1)[1]).tz_localize(tz).tz_convert("UTC")


def already_dispatched(job: Job, repo: str, since_utc: pd.Timestamp) -> bool:
    """A dispatched run of this workflow started at or after the slot time - by another clock (two chains ran
    side by side on 2026-12-07 and every job ran twice) or by hand. Errors count as "no"."""
    r = subprocess.run(["gh", "api", f"repos/{repo}/actions/workflows/{job.workflow}/runs?event=workflow_dispatch"
                        f"&created=>={since_utc:%Y-%m-%dT%H:%M:%SZ}&per_page=1", "--jq", ".total_count"],
                       capture_output=True, text=True)
    return r.returncode == 0 and r.stdout.strip().isdigit() and int(r.stdout.strip()) > 0


def dispatch(job: Job, repo: str, ref: str) -> bool:
    cmd = ["gh", "workflow", "run", job.workflow, "-R", repo, "--ref", ref]
    for k, v in job.inputs:
        cmd += ["-f", f"{k}={v}"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        LOG.warning("dispatch %s failed: %s", job.workflow, r.stderr.strip()[:200])
    return r.returncode == 0


def run(hours: float, repo: str, ref: str, dry_run: bool = False) -> list[str]:
    end = time.time() + hours * 3600
    done: set[str] = set()
    tries: dict[str, int] = {}
    fired = []
    while time.time() < end:
        now = pd.Timestamp.now(tz="UTC")
        for job in JOBS:
            for key in due(job, now):
                if key in done:
                    continue
                # a dispatch that failed (2026-12-11: GitHub answered HTTP 500 and the ADR book never ran) is tried
                # again at the next polls; the dedupe check catches a "failed" dispatch that started a run after all
                if not dry_run and job.dedupe and already_dispatched(job, repo, slot_time(key, job.tz)):
                    done.add(key)
                    LOG.info("clock: %s already dispatched - skipped", key)
                    continue
                ok = True if dry_run else dispatch(job, repo, ref)
                tries[key] = tries.get(key, 0) + 1
                if ok or tries[key] >= MAX_TRIES:
                    done.add(key)
                fired.append(f"{now:%H:%M}Z {key} {'ok' if ok else f'FAILED (try {tries[key]} of {MAX_TRIES})'}")
                LOG.info("clock: %s", fired[-1])
        time.sleep(30)
    return fired


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--hours", type=float, default=5.5)
    ap.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", "ASCoding11/Quant-Trading"))
    ap.add_argument("--ref", default="main")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    setup_logging()
    fired = run(args.hours, args.repo, args.ref, args.dry_run)
    print("\n".join(fired) or "nothing due in this window")


if __name__ == "__main__":
    main()
