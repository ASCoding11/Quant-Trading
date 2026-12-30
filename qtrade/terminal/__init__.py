"""Signal stacking terminal: combine many weak signals into one score, walk forward, charge costs.

``data.py`` packs prices and point-in-time SEC fundamentals for the browser, ``web/engine.js`` does
the maths (page, web worker and Node share it) and ``python -m qtrade.terminal`` serves it locally.
"""
