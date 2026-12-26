"""Run the terminal on this computer with fresh prices:  python -m qtrade.terminal [--port 8000] [--refresh]"""
from __future__ import annotations

import argparse
import functools
import http.server
import json
from pathlib import Path

from .data import build

WEB = Path(__file__).parent / "web"


class Handler(http.server.SimpleHTTPRequestHandler):
    prices: Path

    def translate_path(self, path: str) -> str:
        return str(self.prices.resolve()) if path.split("?")[0] == "/prices.json" else super().translate_path(path)

    def log_message(self, *args) -> None:
        pass


def stale(path: Path) -> bool:
    from ..data.loader import last_completed_session

    return not path.exists() or path.stat().st_mtime < (last_completed_session().timestamp() + 86400)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--data", default="data/terminal/prices.json", help="where the price file is kept")
    ap.add_argument("--refresh", action="store_true", help="download again even if the file is recent")
    a = ap.parse_args(argv)
    path = Path(a.data)
    if a.refresh or stale(path):
        print("Downloading prices and filings, about five minutes ...")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(build(), separators=(",", ":")))
    Handler.prices = path
    print(f"Signal stack terminal: http://localhost:{a.port}  (Ctrl+C stops it)")
    http.server.ThreadingHTTPServer(("127.0.0.1", a.port), functools.partial(Handler, directory=str(WEB))).serve_forever()


if __name__ == "__main__":
    main()
