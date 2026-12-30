"""Self-contained HTML backtest report (charts embedded as PNG) plus CSV/JSON."""
from __future__ import annotations

import base64
import io
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from .metrics import annual_returns, drawdown_series, monthly_table, rolling_sharpe  # noqa: E402

INK, INK2, MUTED, GRID = "#0b0b0b", "#5b5b60", "#8e8e94", "#ececef"
SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]
BENCH = "#9a9893"

plt.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": ["Inter", "Helvetica Neue", "Arial", "Liberation Sans", "DejaVu Sans"],
    "font.size": 9.5, "axes.edgecolor": GRID, "axes.labelcolor": INK2,
    "xtick.color": INK2, "ytick.color": INK2, "axes.grid": True, "axes.grid.axis": "y", "axes.axisbelow": True,
    "xtick.major.size": 0, "ytick.major.size": 0, "grid.color": GRID, "grid.linewidth": 0.6,
    "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
    "axes.titleweight": "bold",
    "axes.titlesize": 11.5, "axes.titlepad": 12, "axes.titlecolor": INK, "axes.titlelocation": "left", "legend.frameon": False,
})


def _log_axis(ax) -> None:
    ax.set_yscale("log")
    lo, hi = ax.get_ylim()
    if hi / lo < 8:   # a narrow range has no powers of ten to label
        ax.yaxis.set_major_locator(matplotlib.ticker.MaxNLocator(5))
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"${v:,.2f}"))
    ax.yaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())


def _legend(ax, ncol: int) -> None:
    """Legend in its own row under the chart, where it can't cover a line."""
    ax.legend(loc="upper left", bbox_to_anchor=(0, -0.1), ncol=ncol, borderaxespad=0.4, handlelength=1.6)


def _png(fig) -> str:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=170, bbox_inches="tight")
    plt.close(fig)
    return base64.b64encode(buf.getvalue()).decode()


def _fmt(v, kind="pct"):
    if v is None or (isinstance(v, float) and not np.isfinite(v)):
        return "–"
    if kind == "pct":
        return f"{v * 100:.1f}%"
    if kind == "num":
        return f"{v:.2f}"
    return str(v)


def charts(res, benchmark: pd.Series, regimes: pd.DataFrame, comparison: dict[str, pd.Series],
           ic_table: pd.DataFrame, weights_hist: list, signal_names: list[str]) -> dict[str, str]:
    r = res.returns
    bench = benchmark.reindex(r.index).fillna(0)
    # scale the benchmark to the strategy's volatility so the curves are comparable
    bench_scaled = bench * (r.std() / bench.std() if bench.std() > 0 else 1)
    out = {}

    fig, ax = plt.subplots(figsize=(9, 3.4))
    ax.plot((1 + r).cumprod(), color=SERIES[0], lw=2, label="Strategy (net of costs)")
    ax.plot((1 + bench_scaled).cumprod(), color=BENCH, lw=1.4, zorder=1, label="Equal-weight universe, same vol")
    _log_axis(ax)
    ax.set_title("Growth of $1")
    _legend(ax, 2)
    out["equity"] = _png(fig)

    fig, ax = plt.subplots(figsize=(9, 2.2))
    dd = drawdown_series(r)
    ax.fill_between(dd.index, dd.values, 0, color=SERIES[0], alpha=0.14, lw=0)
    ax.plot(dd, color=SERIES[0], lw=1)
    ax.set_title("Drawdown")
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    out["drawdown"] = _png(fig)

    fig, ax = plt.subplots(figsize=(9, 2.4))
    ax.plot(rolling_sharpe(r), color=SERIES[0], lw=1.5)
    ax.axhline(0, color=MUTED, lw=1)
    ax.set_title("Rolling 1-year Sharpe ratio")
    out["rolling_sharpe"] = _png(fig)

    fig, ax = plt.subplots(figsize=(9, 2.6))
    ar = annual_returns(r)
    ax.bar(ar.index.astype(str), ar.values, color=SERIES[0], width=0.6)
    ax.axhline(0, color=MUTED, lw=1)
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    ax.set_title("Return by calendar year")
    ax.tick_params(axis="x", rotation=60)
    out["annual"] = _png(fig)

    fig, ax = plt.subplots(figsize=(9, 2.4))
    ax.plot(res.daily["gross"], color=SERIES[0], lw=1.2, label="Gross exposure")
    ax.plot(res.daily["net"], color=SERIES[1], lw=1.2, label="Net exposure")
    ax.set_title("Exposure (multiples of equity)")
    _legend(ax, 2)
    out["exposure"] = _png(fig)

    # regimes: stacked filtered probabilities over the backtest window
    reg = regimes.reindex(r.index).ffill()
    fig, ax = plt.subplots(figsize=(9, 2.4))
    labels = {0: "Calm", 1: "Normal", 2: "Stressed"} if reg.shape[1] == 3 else {k: f"Regime {k}" for k in range(reg.shape[1])}
    ax.stackplot(reg.index, reg.T.values, colors=SERIES[: reg.shape[1]],
                 labels=[labels[k] for k in range(reg.shape[1])], lw=0)
    ax.set_ylim(0, 1)
    ax.margins(x=0)
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    ax.set_title("Hidden Markov regime probabilities (filtered, no look-ahead)")
    _legend(ax, reg.shape[1])
    out["regimes"] = _png(fig)

    # model comparison
    fig, ax = plt.subplots(figsize=(9, 3.2))
    for i, (name, rr) in enumerate(comparison.items()):
        ax.plot((1 + rr).cumprod(), lw=2.4 if name == res.name else 1.1,
                zorder=3 if name == res.name else 2, color=SERIES[i % len(SERIES)], label=name)
    _log_axis(ax)
    ax.set_title("Every model, same portfolio rules (growth of $1)")
    _legend(ax, 4)
    out["models"] = _png(fig)

    # signal ICs
    t = ic_table.sort_values("ic_ir")
    fig, ax = plt.subplots(figsize=(9, max(4, 0.2 * len(t))))
    colors = [SERIES[0] if v > 0 else SERIES[1] for v in t["ic_ir"]]
    ax.barh(t["signal"], t["ic_ir"], color=colors, height=0.62)
    ax.grid(False, axis="y")
    ax.grid(True, axis="x")
    ax.axvline(0, color=MUTED, lw=1)
    ax.set_title("Signal information ratio (annualised mean IC / std IC)")
    ax.tick_params(axis="y", labelsize=8)
    out["signals"] = _png(fig)

    # ridge weights over time
    if weights_hist:
        dates = [d for d, _ in weights_hist]
        W = np.array([w for _, w in weights_hist])
        fig, ax = plt.subplots(figsize=(9, max(4, 0.2 * W.shape[1])))
        lim = np.nanmax(np.abs(W)) or 1
        im = ax.imshow(W.T, aspect="auto", cmap="RdBu_r", vmin=-lim, vmax=lim, interpolation="nearest")
        ax.set_yticks(range(W.shape[1]))
        ax.set_yticklabels(signal_names[: W.shape[1]], fontsize=7)
        step = max(1, len(dates) // 10)
        ax.set_xticks(range(0, len(dates), step))
        ax.set_xticklabels([str(d.year) for d in dates[::step]])
        ax.grid(False)
        ax.set_title("Ridge signal weights at each walk-forward refit")
        fig.colorbar(im, ax=ax, fraction=0.025)
        out["weights"] = _png(fig)
    return out


CSS = """
:root{--ink:#0b0b0c;--ink2:#5b5b60;--fill:#f5f5f7;--line:#ececef;--blue:#2a78d6}
*{box-sizing:border-box}html{scroll-behavior:smooth;scroll-padding-top:72px}
body{font:16px/1.55 Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif;color:var(--ink);background:#fff;margin:0;-webkit-font-smoothing:antialiased}
nav{position:sticky;top:0;z-index:2;background:rgba(255,255,255,.86);backdrop-filter:blur(14px)}
nav div{max-width:1120px;margin:0 auto;padding:0 24px;display:flex;gap:4px;overflow-x:auto;scrollbar-width:none}
nav a{flex:none;padding:18px 12px;color:var(--ink2);text-decoration:none;font-size:14px;font-weight:500}
nav a:first-child{padding-left:0}nav a:hover{color:var(--ink)}
a:focus-visible,summary:focus-visible,.scroll:focus-visible{outline:2px solid var(--blue);outline-offset:2px;border-radius:6px}
main{max-width:1120px;margin:0 auto;padding:clamp(28px,6vw,72px) 24px 96px}
h1{font-size:clamp(34px,5.6vw,64px);line-height:1.04;letter-spacing:-.035em;font-weight:650;margin:0 0 16px;text-wrap:balance}
h2{font-size:clamp(24px,3vw,34px);line-height:1.15;letter-spacing:-.025em;font-weight:650;margin:clamp(56px,8vw,96px) 0 20px}
.sub{color:var(--ink2);margin:0 0 28px;max-width:46em}
.tiles{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin:40px 0 12px}
.tile{background:var(--fill);border-radius:20px;padding:20px 22px;display:flex;flex-direction:column;gap:6px}
.tile b{font-size:clamp(26px,3.2vw,38px);line-height:1.05;letter-spacing:-.03em;font-weight:650}
.tile span{color:var(--ink2);font-size:14px;line-height:1.35}
.note{background:#fff6e3;padding:20px 24px;border-radius:20px;color:#3d3218;font-size:15px}
.note p{margin:0 0 10px;max-width:62em}.note p:last-child{margin:0}
img{display:block;width:100%;height:auto;margin:0 0 36px}
.scroll{overflow-x:auto;margin:0 0 12px}
table{border-collapse:collapse;width:100%;font-size:14px;font-variant-numeric:tabular-nums}
th,td{padding:11px 12px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}
th:first-child,td:first-child{text-align:left;padding-left:0}th{color:var(--ink2);font-weight:500}
tbody th,td:first-child{color:var(--ink);font-weight:600}tbody tr:hover{background:var(--fill)}
.months td{border:0;padding:9px 8px;text-align:center}.months th{border:0;padding:9px 8px;text-align:center}
.months table{border-collapse:separate;border-spacing:3px;font-size:13px;min-width:760px}.months td{border-radius:8px}
summary{cursor:pointer;font-weight:600;padding:14px 0}
pre{background:var(--fill);border-radius:20px;padding:22px;font:13px/1.6 ui-monospace,SFMono-Regular,Menlo,monospace;overflow-x:auto}
@media (max-width:760px){.tiles{grid-template-columns:repeat(2,minmax(0,1fr))}.tile{padding:16px;border-radius:16px}main{padding-left:18px;padding-right:18px}nav div{padding:0 18px}
.fig{overflow-x:auto;margin-right:-18px}.fig img{width:760px;max-width:none}}
@media print{nav{display:none}h2{break-after:avoid}img,.tile{break-inside:avoid}}
@media (prefers-reduced-motion:reduce){html{scroll-behavior:auto}}
"""


ALT = {
    "equity": "Growth of $1: strategy against the equal-weight universe", "drawdown": "Drawdown over time",
    "rolling_sharpe": "Rolling 1-year Sharpe ratio", "annual": "Return by calendar year",
    "exposure": "Gross and net exposure over time", "regimes": "Market regime probabilities over time",
    "models": "Growth of $1 for every model", "signals": "Information ratio of each signal",
    "weights": "Ridge weight of each signal at each refit",
}


HEADINGS = {"ann_return": "Return / yr", "ann_vol": "Volatility / yr", "max_drawdown": "Max drawdown",
            "ann_turnover": "Turnover / yr", "ann_cost_drag": "Cost drag / yr", "mean_ic": "Mean IC", "ic_ir": "IC IR",
            "t_stat": "t-stat"}


def _heading(name) -> str:
    """A table heading people can read, from a column name such as ``hit_rate``."""
    return HEADINGS.get(name) or str(name).replace("ic_regime_", "IC, regime ").replace("_", " ").capitalize()


def _month_cell(v) -> str:
    """One month of the returns table: tinted blue for a gain and orange for a loss, stronger for bigger moves."""
    if pd.isna(v):
        return "<td></td>"
    rgb = "42,120,214" if v > 0 else "235,104,52"
    return f'<td style="background:rgba({rgb},{min(abs(v) / 0.08, 1) * 0.42:.2f})">{round(v * 100, 1) + 0:.1f}</td>'


def _months_html(mt: pd.DataFrame) -> str:
    head = "".join(f"<th>{c}</th>" for c in mt.columns)
    rows = "".join(f"<tr><th>{i}</th>{''.join(_month_cell(v) for v in row)}</tr>"
                   for i, row in zip(mt.index, mt.to_numpy(dtype=float)))
    return f"<table><thead><tr><th></th>{head}</tr></thead><tbody>{rows}</tbody></table>"


def write_report(res, summary: dict, comparison_tbl: pd.DataFrame, ic_table: pd.DataFrame,
                 imgs: dict[str, str], cfg, out_dir: str | Path, notes: list[str]) -> Path:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    s = summary
    tiles = [
        ("Sharpe ratio", _fmt(s["sharpe"], "num")), ("Annual return", _fmt(s["ann_return"])),
        ("Annual volatility", _fmt(s["ann_vol"])), ("Max drawdown", _fmt(s["max_drawdown"])),
        ("Deflated Sharpe (prob.)", _fmt(s.get("deflated_sharpe_prob"))),
        ("Beta to market", _fmt(s.get("beta_to_market"), "num")),
        ("Avg gross exposure", f"{s.get('avg_gross', 0):.2f}x"),
        ("Cost drag / yr", _fmt(s.get("ann_cost_drag"))),
    ]
    tiles_html = "".join(f'<div class="tile"><b>{v}</b><span>{k}</span></div>' for k, v in tiles)
    mt_html = _months_html(monthly_table(res.returns))
    ic_html = ic_table.round(4).rename(columns=_heading).to_html(index=False, border=0)
    cmp_html = comparison_tbl.reset_index().rename(columns=_heading).to_html(index=False, border=0, float_format=lambda v: f"{v:.3f}")
    notes_html = "".join(f"<p>{n}</p>" for n in notes)
    img = lambda k: f'<div class="fig"><img alt="{ALT.get(k, k)}" src="data:image/png;base64,{imgs[k]}"></div>' if k in imgs else ""
    html = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Backtest Report</title><style>{CSS}</style></head><body>
<nav aria-label="Report sections"><div><a href="#performance">Performance</a><a href="#exposure">Exposure</a><a href="#models">Models</a>
<a href="#signals">Signals</a><a href="#months">Monthly returns</a><a href="#config">Configuration</a></div></nav><main>
<h1>Statistical-arbitrage backtest</h1>
<p class="sub">{s['start']} to {s['end']} ({s['years']:.1f} years). Traded model: <b>{res.name}</b>,
forecasting {cfg.model.horizon} days ahead. Costs and borrow fees are included.</p>
<div class="note">{notes_html}</div>
<div class="tiles">{tiles_html}</div>
<h2 id="performance">Performance</h2>{img('equity')}{img('drawdown')}{img('rolling_sharpe')}{img('annual')}
<h2 id="exposure">Exposure and regimes</h2>{img('exposure')}{img('regimes')}
<h2 id="models">Model comparison</h2><p class="sub">Each model's forecasts run through identical portfolio and cost rules.
The deflated Sharpe corrects the chosen model for having tried all of these.</p>{img('models')}
<div class="scroll" tabindex="0">{cmp_html}</div>
<h2 id="signals">Signals</h2>{img('signals')}{img('weights')}
<div class="scroll" tabindex="0">{ic_html}</div>
<h2 id="months">Monthly returns (%)</h2><div class="scroll months" tabindex="0">{mt_html}</div>
<h2 id="config">Configuration</h2><details><summary>Show every setting</summary><pre>{json.dumps(cfg.to_dict(), indent=1)}</pre></details>
</main></body></html>"""
    path = out_dir / "report.html"
    path.write_text(html)
    return path


def write_markdown(summary: dict, comparison_tbl: pd.DataFrame, ic_table: pd.DataFrame,
                   imgs: dict[str, str], out_dir: str | Path, notes: list[str], cfg,
                   diagnostics: pd.DataFrame | None = None) -> Path:
    """GitHub-renderable summary: README.md + charts/*.png (used by the results branch)."""
    out_dir = Path(out_dir)
    charts_dir = out_dir / "charts"
    charts_dir.mkdir(parents=True, exist_ok=True)
    for k, b64 in imgs.items():
        (charts_dir / f"{k}.png").write_bytes(base64.b64decode(b64))
    s = summary
    rows = [
        ("Period", f"{s['start']} to {s['end']} ({s['years']:.1f} years)"),
        ("Stocks / signals", f"{s.get('n_stocks')} / {s.get('n_signals')}"),
        ("Traded model", s.get("model")),
        ("Sharpe ratio", _fmt(s["sharpe"], "num")),
        ("Annual return", _fmt(s["ann_return"])),
        ("Annual volatility", _fmt(s["ann_vol"])),
        ("Max drawdown", _fmt(s["max_drawdown"])),
        ("Deflated Sharpe probability", _fmt(s.get("deflated_sharpe_prob"))),
        ("Beta / correlation to market", f"{_fmt(s.get('beta_to_market'), 'num')} / {_fmt(s.get('corr_to_market'), 'num')}"),
        ("Avg gross exposure", f"{s.get('avg_gross', 0):.2f}x"),
        ("Annual turnover", f"{s.get('ann_turnover', 0):.0f}x"),
        ("Cost + borrow drag / yr", _fmt((s.get("ann_cost_drag") or 0) + (s.get("ann_borrow_drag") or 0))),
    ]
    import re
    clean = lambda t: re.sub(r"<[^>]+>", "**", t).replace("****", "")
    md = ["# Backtest results", "", "| | |", "|---|---|"] + [f"| {k} | {v} |" for k, v in rows]
    md += ["", *[f"> {clean(n)}" + "\n>" for n in notes], ""]
    for k, title in [("equity", "Growth of $1"), ("drawdown", "Drawdown"), ("rolling_sharpe", "Rolling Sharpe"),
                     ("annual", "Annual returns"), ("exposure", "Exposure"), ("regimes", "HMM regimes"),
                     ("models", "Model comparison")]:
        if k in imgs:
            md += [f"![{title}](charts/{k}.png)", ""]
    md += ["## Models (same portfolio rules)", "", comparison_tbl.round(3).to_markdown(), ""]
    if diagnostics is not None:
        md += ["## Portfolio-construction diagnostics (same ensemble forecast)", "",
               diagnostics.round(3).to_markdown(), ""]
    md += ["## Signals (descriptive, full-sample rank IC)", "",
           ic_table.round(4).head(44).to_markdown(index=False), ""]
    for k in ("signals", "weights"):
        if k in imgs:
            md += [f"![{k}](charts/{k}.png)", ""]
    md += ["Full interactive-free report with monthly table and config: `report.html` (download and open)."]
    path = out_dir / "README.md"
    path.write_text("\n".join(md))
    return path
