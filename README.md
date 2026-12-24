# Ergon

IDE-style desktop editor for `xsel2`, powered in-process by the published `xsel2` (`scraperpy`) Python package with **PyWebView** and an offline **CodeMirror 6** web frontend.

## Features

- **In-process `xsel2` (`scraperpy`) engine** — no external `xsel2` binary required.
- **Offline PyWebView + CodeMirror 6 UI** — local Vite bundle in `src/ergon/web/` with zero external CDN dependencies.
- **Clean Welcome View** — opens directly to Open Folder, Recent Workspaces, Recent Files, and New Blank Tabs when no session is open.
- **3-Column IDE Layout** — `Explorer | Source | DSL | Output` by default (switchable to `2-Column + Bottom Output`), resizable splitters, collapsible sidebars, Command Palette (`Ctrl+Shift+P`), dark/light themes, and persistent session state (`~/.config/ergon/state.json`).
- **Workspace-Driven Batch Runner** — auto-targets your opened workspace (or right-click any subfolder → **Batch Run Here**), glob/recursive/exclude filters with live file count, streaming progress bar, interactive results table (`All` / `OK` / `Empty` / `Failed`), field-coverage summary, click-to-inspect into Source & Output, and export (`NDJSON`, `JSON Array`, `JSON Object`, or per-file `out_dir`).
- **Real-World HTML & Iteration Tools** — sample-file cycling (`◀ / ▶` or `Alt+Left/Right`), Auto-run modes (`Manual` / `On Save` / `Live`), large-file highlighting guard with one-click force enable, HTML Pretty-Print/Minify, Open in Browser, and DOM stats.
- **CodeMirror 6 Code Editor** — syntax highlighting (`.dsl`, `.html`, `.xml`, `.json`, `.js`), Find & Replace (`Ctrl+F`), live DSL autocomplete (`Ctrl+Space`), bracket pairing, comment toggle (`Ctrl+/`), duplicate/move lines (`Ctrl+Shift+D`, `Alt+Up/Down`).
- **Visual DSL Builder** — toggle `Code / Visual` on the DSL pane to inspect and edit pipelines, scopes, chains, and typed step cards synced bidirectionally with Python's AST parser/serializer.
- **Workbench Panels** — `Batch`, `Problems`, and `Metrics` in the bottom drawer; `QuickJS`, `Step Trace` (gated on `HAS_DEBUG_TRACE`), `Query`, `WARC`, and `Eidos` accessible from **More Tools ▾**.
- **Copy as Python** — generate a runnable `scraperpy` script matching your active pipeline and QuickJS/error settings.

## Setup & Usage

```bash
uv sync
# Linux GUI backend: ensure PyGObject + WebKit2GTK or PyQt6 (pywebview[qt]) is available
uv run ergon
uv run ergon /path/to/workspace
```

To rebuild the offline web frontend:

```bash
cd frontend
npm install
npm run build
```

## Tests

```bash
uv run python -m unittest discover -s tests -v
```

## Standalone Build (PyInstaller)

Builds a self-contained `onedir` bundle in `dist/ergon/` (using the `PyQt6` WebEngine backend):

```bash
uv run pyinstaller --noconfirm ergon.spec
./dist/ergon/ergon
```
