"""Entry point for Ergon — xsel2 IDE."""

from __future__ import annotations

import argparse
from pathlib import Path

import ctk_boost

from ergon.app import ErgonApp


def main() -> None:
    parser = argparse.ArgumentParser(description="Ergon — IDE desktop editor for xsel2 (scraperpy)")
    parser.add_argument(
        "path",
        nargs="?",
        default=None,
        help="Optional file or workspace folder to open",
    )
    args = parser.parse_args()

    # Apply ctk_boost Blend2D/SDF rendering backend before creating any CTk widgets.
    report = ctk_boost.patch()

    initial_path = Path(args.path).expanduser().resolve() if args.path else None
    app = ErgonApp(initial_path=initial_path, boost_report=report)
    app.mainloop()


if __name__ == "__main__":
    main()
