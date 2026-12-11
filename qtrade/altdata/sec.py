"""Two free SEC EDGAR sources.

``sec_filings``  every filing on each company's EDGAR page (the submissions API):
                 form type, acceptance time, and for 8-Ks the item codes
                 (5.02 officer departure, 4.02 restatement, ...). Includes
                 filings *about* the company by others, such as SC 13D
                 activist stakes. One to a few requests per company.

``filing_text``  how much each 10-K and 10-Q changed from the comparable
                 filing a year earlier ("Lazy Prices", Cohen, Malloy & Nguyen
                 2020): cosine and Jaccard similarity of the whole document and
                 of the Risk Factors section, and the change in length. Downloads
                 every 10-K/10-Q (about 4 per company-year), so it is fetched
                 in resumable, time-budgeted chunks; only the numbers are kept.

Timing: EDGAR's ``acceptanceDateTime`` carries a "Z" but is widely reported
to be Eastern time. We read the clock time as New York time. If it really is
UTC, that makes every filing look 4-5 hours *later* than it was, which can
only delay a signal, never leak it early.
"""
from __future__ import annotations

import html
import math
import re
import time
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

from ..utils import LOG
from .base import Source, register_source, source_dir

SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
SUBMISSIONS_PAGE_URL = "https://data.sec.gov/submissions/{name}"
DOC_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/{doc}"
FILING_COLS = ["accessionNumber", "filingDate", "reportDate", "acceptanceDateTime", "form", "items",
               "primaryDocument", "size"]
TEXT_FORMS = {"10-K": "10-K", "10-K405": "10-K", "10-KT": "10-K", "10-Q": "10-Q"}
REFRESH_DAYS = 20


def _client():
    from ..data.fundamentals import SecClient

    return SecClient()


def _ciks(client) -> dict[str, int]:
    from ..data.fundamentals import ticker_to_cik

    return ticker_to_cik(client)


# =============================================================================
# sec_filings: the filing index
# =============================================================================
def parse_submissions(block: dict, ticker: str, cik: int) -> pd.DataFrame:
    """One page of the submissions API (``filings.recent`` or an older page) -> filing rows."""
    n = len(block.get("accessionNumber", []))
    cols = {c: block.get(c, [None] * n) for c in FILING_COLS}
    df = pd.DataFrame(cols)
    if df.empty:
        return df
    acc_time = df["acceptanceDateTime"].astype(str).str.replace(r"(\.\d+)?Z$", "", regex=True)
    accepted = pd.to_datetime(acc_time, errors="coerce", format="ISO8601")
    filed = pd.to_datetime(df["filingDate"], errors="coerce")
    # a filing accepted after 17:30 gets the next business day as its filing date: use the later of the two
    available = accepted.where(accepted.notna() & (accepted.dt.normalize() >= filed), filed)
    return pd.DataFrame({
        "ticker": ticker, "cik": cik, "accession": df["accessionNumber"], "form": df["form"].astype(str),
        "filed": filed, "report_date": pd.to_datetime(df["reportDate"], errors="coerce"),
        "available": available, "items": df["items"].fillna("").astype(str),
        "primary_doc": df["primaryDocument"].fillna("").astype(str),
        "size": pd.to_numeric(df["size"], errors="coerce"),
    })


def fetch_filings(root: str | Path, tickers: list[str], budget_min: float = 120, refresh: bool = False,
                  client=None) -> dict:
    out = source_dir(root, "sec_filings")
    client = client or _client()
    ciks = _ciks(client)
    t0, done, skipped, missing = time.time(), 0, 0, []
    for t in tickers:
        f = out / f"{t}.parquet"
        if f.exists() and not refresh and (time.time() - f.stat().st_mtime) < REFRESH_DAYS * 86400:
            skipped += 1
            continue
        if (time.time() - t0) / 60 > budget_min:
            LOG.info("sec_filings: time budget used, %d companies left for the next run", len(tickers) - done - skipped)
            break
        cik = ciks.get(t)
        if cik is None:
            missing.append(t)
            continue
        sub = client.get_json(SUBMISSIONS_URL.format(cik=cik))
        if not sub:
            missing.append(t)
            continue
        parts = [parse_submissions(sub["filings"]["recent"], t, cik)]
        for page in sub["filings"].get("files", []):
            blk = client.get_json(SUBMISSIONS_PAGE_URL.format(name=page["name"]))
            if blk:
                parts.append(parse_submissions(blk, t, cik))
        df = pd.concat(parts, ignore_index=True).drop_duplicates("accession")
        df.to_parquet(f)
        done += 1
        if done % 100 == 0:
            LOG.info("sec_filings: %d companies", done)
    return {"downloaded": done, "up_to_date": skipped, "no_cik": len(missing), "api_calls": client.calls}


def load_filings(root: str | Path) -> pd.DataFrame:
    files = sorted((Path(root) / "altdata" / "sec_filings").glob("*.parquet"))
    if not files:
        return pd.DataFrame()
    return pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)


register_source(Source(
    name="sec_filings",
    description="EDGAR filing index per company: form types, acceptance times, 8-K item codes, "
                "filings by others about the company (SC 13D)",
    history="1994 on (8-K item codes from Aug 2004)", cost="free (SEC EDGAR submissions API)",
    fetch=fetch_filings, load=load_filings))


# =============================================================================
# filing_text: how much 10-Ks and 10-Qs change ("Lazy Prices")
# =============================================================================
_DROP = re.compile(r"<(script|style|ix:header)[^>]*>.*?</\1>", re.S | re.I)
_TAG = re.compile(r"<[^>]+>")
_WORD = re.compile(r"[a-z]{2,}")
_RISK_START = re.compile(r"item\s*1a\.?\s*[\-:—–]?\s*risk\s+factors", re.I)
_RISK_END = re.compile(r"item\s*(1b|2)\.?\s", re.I)


def plain_text(raw: str) -> str:
    """Filing HTML/plain text -> lower-case text without markup or hidden XBRL, whitespace collapsed."""
    x = _DROP.sub(" ", raw)
    x = html.unescape(_TAG.sub(" ", x)).replace("\xa0", " ")
    return re.sub(r"\s+", " ", x.lower())


def words(text: str) -> list[str]:
    """Words of two or more letters (numbers and single letters dropped)."""
    return _WORD.findall(text)


def risk_section(text: str) -> str:
    """The longest "Item 1A. Risk Factors" ... "Item 1B/Item 2" span (skips the table of contents)."""
    best = ""
    for m in _RISK_START.finditer(text):
        e = _RISK_END.search(text, m.end())
        span = text[m.end(): e.start() if e else min(len(text), m.end() + 400_000)]
        if len(span) > len(best):
            best = span
    return best if len(best) > 500 else ""


def similarity(a: Counter, b: Counter) -> tuple[float, float]:
    """(cosine similarity of word counts, Jaccard similarity of word sets)."""
    if not a or not b:
        return np.nan, np.nan
    dot = sum(v * b.get(k, 0) for k, v in a.items())
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    sa, sb = set(a), set(b)
    return dot / (na * nb), len(sa & sb) / len(sa | sb)


def doc_features(raw: str) -> dict:
    text = plain_text(raw)
    w = words(text)
    return {"words": Counter(w), "risk": Counter(words(risk_section(text))), "n_words": len(w)}


def comparator(filings: pd.DataFrame, row) -> pd.Series | None:
    """The same kind of filing about a year earlier: last year's 10-K, or the 10-Q for the same quarter."""
    prev = filings[(filings["kind"] == row["kind"]) & (filings["filed"] < row["filed"])]
    ref_new = row["report_date"] if pd.notna(row["report_date"]) else row["filed"]
    ref_old = prev["report_date"].fillna(prev["filed"])
    gap = (ref_new - ref_old).dt.days
    lo, hi = (300, 430) if row["kind"] == "10-K" else (335, 395)
    c = prev[gap.between(lo, hi)]
    return None if c.empty else c.iloc[-1]


def compare(new: dict, old: dict) -> dict:
    cos, jac = similarity(new["words"], old["words"])
    rcos, _ = similarity(new["risk"], old["risk"])
    n_new, n_old = new["n_words"], old["n_words"]
    return {"sim_cos": cos, "sim_jac": jac, "risk_sim": rcos,
            "risk_words": sum(new["risk"].values()),
            "log_len_change": math.log(n_new / n_old) if n_new and n_old else np.nan}


def _doc_feats(client, cache: dict, ticker: str, r) -> dict | None:
    """Download one filing document and reduce it to word counts (kept for a few filings,
    since each one is compared with the next year's)."""
    acc = r["accession"]
    if acc not in cache:
        url = DOC_URL.format(cik=int(r["cik"]), acc=acc.replace("-", ""), doc=r["primary_doc"])
        try:
            raw = client.get_text(url)
        except Exception as exc:  # noqa: BLE001  one bad document should not stop the run
            LOG.warning("filing_text: %s %s: %s", ticker, acc, exc)
            raw = None
        cache[acc] = doc_features(raw) if raw else None
        if len(cache) > 6:
            cache.pop(next(iter(cache)))
    return cache[acc]


def fetch_text(root: str | Path, tickers: list[str], budget_min: float = 300, refresh: bool = False,
               client=None, start: str = "2001-01-01") -> dict:
    filings = load_filings(root)
    if filings.empty:
        raise SystemExit("filing_text needs the sec_filings source first: "
                         "python -m qtrade.altdata fetch --sources sec_filings")
    out = source_dir(root, "filing_text")
    client = client or _client()
    filings = filings[filings["form"].isin(TEXT_FORMS) & (filings["primary_doc"] != "")].copy()
    filings["kind"] = filings["form"].map(TEXT_FORMS)
    t0, n_docs, n_new = time.time(), 0, 0
    for t in tickers:
        if (time.time() - t0) / 60 > budget_min:
            LOG.info("filing_text: time budget used after %d documents; the next run resumes", n_docs)
            break
        g = filings[filings["ticker"] == t].sort_values("filed")
        if g.empty:
            continue
        f = out / f"{t}.parquet"
        have = pd.read_parquet(f) if f.exists() and not refresh else pd.DataFrame(columns=["accession"])
        todo = g[(g["filed"] >= start) & ~g["accession"].isin(set(have["accession"]))]
        if todo.empty:
            continue
        cache: dict[str, dict | None] = {}
        rows = []
        for _, r in todo.iterrows():
            if (time.time() - t0) / 60 > budget_min:
                break
            old_row = comparator(g, r)
            base = {"ticker": t, "accession": r["accession"], "form": r["kind"], "available": r["available"],
                    "report_date": r["report_date"], "prev_accession": None}
            new = _doc_feats(client, cache, t, r)
            n_docs += 1
            if new is None:
                continue
            base["n_words"] = new["n_words"]
            if old_row is not None:
                old = _doc_feats(client, cache, t, old_row)
                n_docs += 1
                if old is not None:
                    base.update(compare(new, old), prev_accession=old_row["accession"])
            rows.append(base)
        if rows:
            new_df = pd.DataFrame(rows)
            all_df = pd.concat([have, new_df], ignore_index=True) if len(have) else new_df
            all_df.to_parquet(f)
            n_new += len(rows)
    return {"filings_scored": n_new, "documents_downloaded": n_docs, "api_calls": client.calls}


def load_text(root: str | Path) -> pd.DataFrame:
    files = sorted((Path(root) / "altdata" / "filing_text").glob("*.parquet"))
    if not files:
        return pd.DataFrame()
    return pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)


register_source(Source(
    name="filing_text",
    description="Year-over-year similarity of each 10-K/10-Q and its Risk Factors section, and length change",
    history="2001 on (HTML filings; earlier ones are plain text)", cost="free (SEC EDGAR archives), ~4 docs per company-year",
    fetch=fetch_text, load=load_text, needs=("sec_filings",)))
