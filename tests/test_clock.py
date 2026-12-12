"""The clock dispatches each job once per slot, in the job's own time zone, weekdays only where set."""
import pandas as pd

from qtrade import clock as C


def _job(name):
    return next(j for j in C.JOBS if j.workflow == name)


def test_flip_due_after_1545_new_york_on_weekdays_only():
    j = _job("flip-sleeve.yml")
    mon = pd.Timestamp("2026-10-26 19:50", tz="UTC")             # 15:50 New York (summer time)
    assert C.due(j, mon) == ["flip-sleeve.yml|{}|2026-10-26 15:45"]
    assert C.due(j, pd.Timestamp("2026-10-26 19:40", tz="UTC")) == []          # 15:40: not yet
    assert C.due(j, pd.Timestamp("2026-10-31 19:50", tz="UTC")) == []          # Saturday


def test_hoard_every_30_minutes_and_archive_jobs_are_distinct():
    h = _job("data-hoard.yml")
    assert C.due(h, pd.Timestamp("2026-10-25 10:10", tz="UTC")) == ["data-hoard.yml|{}|2026-10-25 10:07"]
    keys = [k for j in C.JOBS if j.workflow == "hoard-archive.yml"
            for k in C.due(j, pd.Timestamp("2026-10-26 20:50", tz="UTC"))]   # 16:50 New York
    assert keys == ["hoard-archive.yml|{'job': 'eod'}|2026-10-26 16:45"]


def test_run_fires_each_slot_once(monkeypatch):
    times = iter([pd.Timestamp("2026-10-26 17:16", tz="UTC"), pd.Timestamp("2026-10-26 17:17", tz="UTC")])
    clock = {"t": 0.0}
    monkeypatch.setattr(C.pd.Timestamp, "now", staticmethod(lambda tz=None: next(times)))
    monkeypatch.setattr(C.time, "time", lambda: clock["t"])
    monkeypatch.setattr(C.time, "sleep", lambda s: clock.__setitem__("t", clock["t"] + 1800))
    fired = C.run(1.0, "o/r", "main", dry_run=True)       # polls at 0 s and 1800 s, both within the 17:15 slot
    assert sum("foreign-sheet.yml" in f for f in fired) == 1


def test_hft_shadow_is_re_dispatched_every_hour_of_the_session():
    j = _job("hft-shadow.yml")
    keys = [k for h in range(14, 22) for k in C.due(j, pd.Timestamp(f"2026-11-09 {h}:30", tz="UTC"))]
    assert len(keys) == 7 and keys[0].endswith("09:26") and keys[-1].endswith("15:26")


def test_slot_already_dispatched_by_another_clock_is_skipped(monkeypatch):
    """2026-12-07: two clock chains ran side by side and every job ran twice."""
    times = iter([pd.Timestamp("2026-10-26 17:16", tz="UTC")])
    clock = {"t": 0.0}
    monkeypatch.setattr(C.pd.Timestamp, "now", staticmethod(lambda tz=None: next(times)))
    monkeypatch.setattr(C.time, "time", lambda: clock["t"])
    monkeypatch.setattr(C.time, "sleep", lambda s: clock.__setitem__("t", clock["t"] + 7200))
    seen, sent = [], []
    monkeypatch.setattr(C, "already_dispatched", lambda job, repo, since: seen.append((job.workflow, since)) or True)
    monkeypatch.setattr(C, "dispatch", lambda job, repo, ref: sent.append(job.workflow) or True)
    C.run(1.0, "o/r", "main")
    assert ("foreign-sheet.yml", pd.Timestamp("2026-10-26 17:15", tz="UTC")) in seen
    assert "foreign-sheet.yml" not in sent


def test_hft_shadow_is_never_deduped():
    assert _job("hft-shadow.yml").dedupe is False
    assert C.slot_time("flip-sleeve.yml|{}|2026-10-26 15:45", C.NY) == pd.Timestamp("2026-10-26 19:45", tz="UTC")


def test_failed_dispatch_is_retried(monkeypatch):
    """2026-12-11: GitHub answered HTTP 500 to the auction-sheet dispatch and the clock never tried again."""
    times = iter([pd.Timestamp("2026-12-11 21:55", tz="UTC") + pd.Timedelta(seconds=30 * i) for i in range(20)])
    clock = {"t": 0.0}
    monkeypatch.setattr(C.pd.Timestamp, "now", staticmethod(lambda tz=None: next(times)))
    monkeypatch.setattr(C.time, "time", lambda: clock["t"])
    monkeypatch.setattr(C.time, "sleep", lambda s: clock.__setitem__("t", clock["t"] + 30))
    monkeypatch.setattr(C, "already_dispatched", lambda job, repo, since: False)
    calls = []
    monkeypatch.setattr(C, "dispatch", lambda job, repo, ref: calls.append(job.workflow) or calls.count(job.workflow) >= 3)
    C.run(5 * 30 / 3600, "o/r", "main")
    assert calls.count("auction-sheet.yml") == 3          # failed twice, then succeeded - and not again


def test_dispatch_gives_up_after_max_tries(monkeypatch):
    times = iter([pd.Timestamp("2026-12-11 21:55", tz="UTC") + pd.Timedelta(seconds=30 * i) for i in range(40)])
    clock = {"t": 0.0}
    monkeypatch.setattr(C.pd.Timestamp, "now", staticmethod(lambda tz=None: next(times)))
    monkeypatch.setattr(C.time, "time", lambda: clock["t"])
    monkeypatch.setattr(C.time, "sleep", lambda s: clock.__setitem__("t", clock["t"] + 30))
    monkeypatch.setattr(C, "already_dispatched", lambda job, repo, since: False)
    calls = []
    monkeypatch.setattr(C, "dispatch", lambda job, repo, ref: calls.append(job.workflow) or False)
    C.run(30 * 30 / 3600, "o/r", "main")
    assert calls.count("auction-sheet.yml") == C.MAX_TRIES


def test_weekly_review_is_due_on_saturdays_only():
    j = _job("weekly-review.yml")
    assert C.due(j, pd.Timestamp("2026-12-12 14:30", tz="UTC")) == ["weekly-review.yml|{}|2026-12-12 14:17"]
    assert C.due(j, pd.Timestamp("2026-12-11 14:30", tz="UTC")) == []          # Friday
    assert C.due(j, pd.Timestamp("2026-12-13 14:30", tz="UTC")) == []          # Sunday
