"""CLI entry point: `python -m web.server [--host 127.0.0.1] [--port 8000] [--data-dir ...]`."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

DEFAULT_DATA_DIR = Path(__file__).resolve().parents[1] / ".data"


def main(argv: list[str] | None = None) -> None:
    sim_src = Path(__file__).resolve().parents[2] / "sim" / "src"
    if sim_src.is_dir() and str(sim_src) not in sys.path:
        sys.path.insert(0, str(sim_src))

    from web.server.http_app import ArenaHTTPServer
    from web.server.match import RoomManager

    parser = argparse.ArgumentParser(
        prog="python -m web.server",
        description="Run the TTriangulaRPG multiplayer web arena server.",
    )
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (0.0.0.0 for LAN)")
    parser.add_argument("--port", type=int, default=8000, help="HTTP port (default 8000)")
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=DEFAULT_DATA_DIR,
        help="Directory to persist custom characters, scenarios, and rooms (default: web/.data/)",
    )
    parser.add_argument(
        "--ephemeral",
        action="store_true",
        help="Run purely in-memory without reading or writing disk persistence",
    )
    parser.add_argument("--quiet", action="store_true", help="Suppress HTTP request logs")
    args = parser.parse_args(argv)

    data_dir: Path | None = None if args.ephemeral else args.data_dir
    manager = RoomManager(data_dir)
    server = ArenaHTTPServer((args.host, args.port), manager, quiet=args.quiet)
    url = f"http://{args.host}:{args.port}"
    print(f"TTriangulaRPG Web Arena listening on {url}")
    if data_dir is not None:
        print(f"Persisting data to {data_dir.resolve()}")
    else:
        print("Running in ephemeral in-memory mode (--ephemeral)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
