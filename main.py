from __future__ import annotations

import argparse
import os
import sys

from core import catalog
from ui.window import ChessburnApp


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="chessburn - ADB sideload installer")
    parser.add_argument(
        "--api-url",
        default=os.environ.get("CHESSBURN_API_URL", catalog.DEFAULT_API_URL),
        help="Device catalog JSON URL",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        app = ChessburnApp(api_url=args.api_url)
    except Exception as exc:
        print(f"chessburn failed to start: {exc}", file=sys.stderr)
        return 1
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
