"""python -m qtrade.altdata {list,fetch,score}"""
from __future__ import annotations

import argparse
import json
import warnings
from pathlib import Path

from ..config import Config
from ..utils import LOG, setup_logging
from . import SOURCES, catalog, compute_alt


def _order(names: list[str]) -> list[str]:
    """Sources after the ones they need."""
    out: list[str] = []

    def add(n):
        for d in SOURCES[n].needs:
            add(d)
        if n not in out:
            out.append(n)
    for n in names:
        add(n)
    return out


def main(argv=None):
    warnings.filterwarnings("ignore", category=RuntimeWarning)
    ap = argparse.ArgumentParser(prog="python -m qtrade.altdata")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="list sources and signals")
    f = sub.add_parser("fetch", help="download / update sources (resumable, time-budgeted)")
    f.add_argument("--sources", default=",".join(SOURCES))
    f.add_argument("--budget-min", type=float, default=120, help="minutes per source before stopping")
    f.add_argument("--refresh", action="store_true")
    f.add_argument("--config")
    s = sub.add_parser("score", help="compute every available signal and write the scorecard")
    s.add_argument("--out", default="reports/altdata")
    s.add_argument("--signals", help="comma-separated subset")
    s.add_argument("--config")
    args = ap.parse_args(argv)
    setup_logging()

    if args.cmd == "list":
        src, sig = catalog()
        print(src.to_markdown(index=False), "\n")
        print(sig.to_markdown(index=False))
        return

    cfg = Config.load(args.config)
    root = cfg.data.cache_dir
    if args.cmd == "fetch":
        from ..cli import _universe_tickers

        tickers = _universe_tickers(cfg)
        report = {}
        for name in _order([x.strip() for x in args.sources.split(",") if x.strip()]):
            LOG.info("altdata fetch: %s", name)
            report[name] = SOURCES[name].fetch(root, tickers, budget_min=args.budget_min, refresh=args.refresh)
            LOG.info("altdata fetch: %s -> %s", name, report[name])
        p = Path(root) / "altdata" / "manifest.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(report, indent=2, default=str))
        print(json.dumps(report, indent=2, default=str))
        return

    from ..cli import _market
    from ..features.context import FeatureContext
    from .score import run

    md = _market(cfg)
    ctx = FeatureContext(md, cfg)
    names = [x.strip() for x in args.signals.split(",")] if args.signals else None
    sigs, fam = compute_alt(md, ctx, root, names)
    tab = run(md, ctx, sigs, fam, Path(args.out))
    print((Path(args.out) / "altdata.md").read_text())
    if tab.empty:
        LOG.warning("no alternative-data signals could be computed")


if __name__ == "__main__":
    main()
