"""Alternative (non-price) public data: sources, point-in-time signals and a slow-signal scorecard.

    python -m qtrade.altdata list
    python -m qtrade.altdata fetch --sources sec_filings,sec_insider,filing_text --budget-min 300
    python -m qtrade.altdata score --out reports/altdata

See docs/ALTDATA.md for how to add a dataset.
"""
from . import sec, signals  # noqa: F401  (registers sources and signals)
from .base import (ALT_SIGNALS, SOURCES, AltSignal, Source, alt_signal, catalog, compute_alt, covered,
                   event_panel, register_source, usable_day, window_sum)

__all__ = ["ALT_SIGNALS", "SOURCES", "AltSignal", "Source", "alt_signal", "catalog", "compute_alt", "covered",
           "event_panel", "register_source", "usable_day", "window_sum"]
