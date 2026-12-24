"""PyWebView JS-API bridge exposing Ergon backend services to the web frontend."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

from ergon.api.execution import ExecutionMixin
from ergon.api.session import SessionAndDialogsMixin
from ergon.api.tools import ToolsMixin
from ergon.api.workspace import WorkspaceAndToolsMixin
from ergon.engine import BatchItemResult, get_feature_flags
from ergon.state import AppState, load_state


class ApiBridge(
    SessionAndDialogsMixin,
    WorkspaceAndToolsMixin,
    ExecutionMixin,
    ToolsMixin,
):
    """Thread-safe JS API bridge passed to `webview.create_window(..., js_api=api)`."""

    def __init__(self, *, initial_path: Path | None = None) -> None:
        self._window: Any = None
        self._eval_lock = threading.Lock()
        self._initial_path = initial_path
        self._state: AppState = load_state()
        self._features = get_feature_flags()
        self._batch_cancel: threading.Event | None = None
        self._last_batch_results: list[BatchItemResult] = []
        self._run_seq = 0
        self._seq_lock = threading.Lock()
        self._allow_close = False

    def attach_window(self, window: Any) -> None:
        self._window = window

    def emit(self, event: str, payload: Any) -> None:
        """Push an asynchronous event to the web frontend without blocking."""
        win = self._window
        if win is None:
            return
        try:
            ev_json = json.dumps(event)
            data_json = json.dumps(payload, ensure_ascii=False, default=str)
            js = f"window.__ergonDispatch && window.__ergonDispatch({ev_json}, {data_json})"
            with self._eval_lock:
                win.evaluate_js(js)
        except Exception:
            pass


__all__ = ["ApiBridge"]
