from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core import catalog
from tui.app import TuiApp


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="chessburn-tui - terminal ADB sideload installer")
    parser.add_argument(
        "--api-url",
        default=os.environ.get("CHESSBURN_API_URL", catalog.DEFAULT_API_URL),
        help="Device catalog JSON URL",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        TuiApp(api_url=args.api_url).run()
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        print(f"chessburn-tui failed to start: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
