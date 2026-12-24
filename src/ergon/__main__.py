"""Entry point for Ergon — xsel2 IDE (PyWebView)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import webview

from ergon.api import ApiBridge


def _resolve_web_index() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / "ergon" / "web" / "index.html"
    return Path(__file__).resolve().parent / "web" / "index.html"


def main() -> None:
    parser = argparse.ArgumentParser(description="Ergon — IDE desktop editor for xsel2 (scraperpy)")
    parser.add_argument(
        "path",
        nargs="?",
        default=None,
        help="Optional file or workspace folder to open",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Enable WebView developer tools",
    )
    args = parser.parse_args()

    initial_path = Path(args.path).expanduser().resolve() if args.path else None
    api = ApiBridge(initial_path=initial_path)
    width, height = api.get_window_size()
    bg_color = "#15171c" if api.get_theme() == "dark" else "#ffffff"

    web_index = _resolve_web_index()
    if not web_index.is_file():
        raise FileNotFoundError(
            f"Frontend bundle not found at {web_index}. Run `npm run build` in `frontend/`."
        )

    window = webview.create_window(
        "Ergon — xsel2 Workbench",
        url=web_index.as_uri(),
        js_api=api,
        width=width,
        height=height,
        min_size=(1060, 640),
        background_color=bg_color,
        text_select=True,
    )
    api.attach_window(window)

    def _on_closing() -> bool:
        try:
            api.save_state({"window_geometry": f"{window.width}x{window.height}"})
        except Exception:
            pass
        return api.handle_close_request()

    window.events.closing += _on_closing
    webview.start(gui="qt", debug=args.debug)


if __name__ == "__main__":
    main()
