"""Stat arb terminal: pair scanner, pair workbench, residual s-scores and walk-forward books.

``data.py`` packs daily prices for the browser, ``web/engine.js`` does all the maths (it runs in
Node, in a web worker and in the page) and ``python -m qtrade.terminal`` serves it locally.
"""
