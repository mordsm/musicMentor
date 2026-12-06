"""Run the lightweight MusicMentor note loop HTTP API."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

repo_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(repo_root))

from app.api.http import run_note_loop_server


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the MusicMentor note loop HTTP API.")
    parser.add_argument("--host", default="127.0.0.1", help="Host interface to bind.")
    parser.add_argument("--port", type=int, default=8000, help="Port to bind.")
    args = parser.parse_args()

    run_note_loop_server(host=args.host, port=args.port)


if __name__ == "__main__":
    main()
