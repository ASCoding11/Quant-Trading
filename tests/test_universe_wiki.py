"""Wikipedia's S&P tables carry footnote markers that are not symbols (2026-12-07: "TXCP[35]")."""
import pandas as pd

from qtrade.data import universe as U


def test_footnote_markers_are_stripped_and_junk_dropped(monkeypatch):
    html = pd.DataFrame({"Symbol": ["AAPL", "TXCP[35]", "BRK.B", "n/a"], "GICS Sector": ["IT"] * 4}).to_html(index=False)
    monkeypatch.setattr(U, "_fetch", lambda url: html)
    t = U.candidates_from_wikipedia()["ticker"].tolist()
    assert t == ["AAPL", "TXCP", "BRK.B"]
