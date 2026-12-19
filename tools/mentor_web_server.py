"""Launch the local loopback-only Music Mentor V1.3 web server (default 127.0.0.1:8085)."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
repo_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(repo_root))

from app.web.server import DEFAULT_HOST, DEFAULT_PORT, run_mentor_web_server


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Music Mentor V1.3 local web server (loopback only).")
    parser.add_argument("--host", default=DEFAULT_HOST, help="Loopback host to bind (default: 127.0.0.1).")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="Local port to bind (default: 8085).")
    args = parser.parse_args()
    run_mentor_web_server(host=args.host, port=args.port)


if __name__ == "__main__":
    main()
