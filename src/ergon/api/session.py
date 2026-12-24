"""Session state, config, and native file dialog methods for ApiBridge."""

from __future__ import annotations

import threading
from dataclasses import asdict
from typing import Any

from ergon.api_helpers import parse_geometry
from ergon.dsl_catalog import get_catalog
from ergon.editor.highlighting import PALETTES
from ergon.state import AppState, save_state

_DEFAULT_FILE_TYPES = (
    "xsel2 and Web (*.dsl;*.html;*.htm;*.xhtml;*.xml;*.json;*.warc;*.gz;*.zst;*.wacz)",
    "All files (*.*)",
)


class SessionAndDialogsMixin:
    """Session state persistence, feature metadata, and PyWebView dialogs."""

    def get_initial_state(self) -> dict[str, Any]:
        initial = str(self._initial_path.resolve()) if self._initial_path else ""
        return {
            "state": self._state.to_dict(),
            "features": {
                "version": self._features.version,
                "dom_backend": self._features.dom_backend,
                "has_quickjs": self._features.has_quickjs,
                "has_eidos": self._features.has_eidos,
                "has_warc": self._features.has_warc,
                "has_debug_trace": self._features.has_debug_trace,
                "summary": self._features.summary,
            },
            "initial_path": initial,
            "initial_is_dir": bool(self._initial_path and self._initial_path.is_dir()),
            "initial_is_file": bool(self._initial_path and self._initial_path.is_file()),
            "palettes": PALETTES,
        }

    def save_state(self, patch: dict[str, Any] | None = None) -> dict[str, Any]:
        if isinstance(patch, dict):
            merged = self._state.to_dict()
            for key, val in patch.items():
                if key == "run_config" and isinstance(val, dict):
                    merged["run_config"] = val
                    if "js_mocks" in val:
                        merged["js_mocks"] = val["js_mocks"]
                else:
                    merged[key] = val
            self._state = AppState.from_dict(merged)
        save_state(self._state)
        return {"ok": True}

    def get_window_size(self) -> tuple[int, int]:
        return parse_geometry(self._state.window_geometry)

    def get_theme(self) -> str:
        return self._state.theme

    def get_dsl_catalog(self) -> list[dict[str, str]]:
        return [asdict(item) for item in get_catalog()]

    def set_window_title(self, title: str) -> dict[str, Any]:
        if self._window is not None and title:
            try:
                self._window.set_title(str(title))
            except Exception:
                return {"ok": False}
        return {"ok": True}

    def handle_close_request(self) -> bool:
        """Called by PyWebView's closing event. Returns True to close now."""
        if self._allow_close or self._window is None:
            return True
        threading.Thread(
            target=self.emit,
            args=("app:close_requested", {}),
            daemon=True,
        ).start()
        return False

    def force_close(self) -> dict[str, Any]:
        """Allow the window to close after JS has handled dirty-tab prompts."""
        self._allow_close = True
        win = self._window
        if win is not None:
            try:
                self.save_state({"window_geometry": f"{win.width}x{win.height}"})
            except Exception:
                pass

            def _destroy() -> None:
                try:
                    win.destroy()
                except Exception:
                    pass

            # Defer destroy slightly so PyWebView's non-daemon _call thread can
            # deliver force_close()'s return value to JS before Qt exits.
            timer = threading.Timer(0.05, _destroy)
            timer.daemon = True
            timer.start()
        return {"ok": True}

    # ------------------------------------------------------------------ Native Dialogs

    def dialog_open_folder(self) -> str | None:
        if self._window is None:
            return None
        import webview

        res = self._window.create_file_dialog(webview.FileDialog.FOLDER)
        return str(res[0]) if res else None

    def dialog_open_file(self, file_types: list[str] | None = None) -> str | None:
        if self._window is None:
            return None
        import webview

        ft = tuple(file_types) if file_types else _DEFAULT_FILE_TYPES
        res = self._window.create_file_dialog(
            webview.FileDialog.OPEN,
            allow_multiple=False,
            file_types=ft,
        )
        return str(res[0]) if res else None

    def dialog_open_files(self) -> list[str]:
        if self._window is None:
            return []
        import webview

        res = self._window.create_file_dialog(
            webview.FileDialog.OPEN,
            allow_multiple=True,
        )
        return [str(p) for p in res] if res else []

    def dialog_save_file(self, default_ext: str = ".json", filename: str = "") -> str | None:
        if self._window is None:
            return None
        import webview

        save_name = filename or f"output{default_ext}"
        res = self._window.create_file_dialog(
            webview.FileDialog.SAVE,
            save_filename=save_name,
        )
        if isinstance(res, (list, tuple)):
            return str(res[0]) if res else None
        return str(res) if res else None
