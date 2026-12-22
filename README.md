# Ergon

IDE-style desktop editor for `xsel2`, powered in-process by the published `xsel2` (`scraperpy`) Python package with CustomTkinter + `ctk_boost`.

## Features

- **In-process `xsel2` (`scraperpy`) engine** — no external `xsel2` binary required.
- **Clean Welcome View** — opens directly to Open Folder, Recent Workspaces, Recent Files, and New Blank Tabs when no session is open.
- **3-Column IDE Layout** — `Explorer | Source | DSL | Output` by default (switchable to `2-Column + Bottom Output`), collapsible sidebars, Command Palette (`Ctrl+Shift+P`), dark/light themes, and persistent session state (`~/.config/ergon/state.json`).
- **Workspace-Driven Batch Runner** — auto-targets your opened workspace (or right-click any subfolder → **Batch Run Here**), glob/recursive/exclude filters with live file count, interactive results table (`All` / `OK` / `Empty` / `Failed`), field-coverage summary, click-to-inspect into Source & Output, and explicit export (`NDJSON`, `JSON Array`, `JSON Object`, or per-file `out_dir`).
- **Real-World HTML & Iteration Tools** — sample-file cycling (`◀ / ▶` or `Alt+Left/Right`), Auto-run modes (`Manual` / `On Save` / `Live`), large-file highlighting guard with one-click force enable, HTML Pretty-Print/Minify, Open in Browser, and DOM stats.
- **Code editor** — syntax highlighting (`.dsl`, `.html`, `.xml`, `.json`, `.js`), Find & Replace (`Ctrl+F` / `Ctrl+H` with regex/case toggles), live DSL autocomplete (`Ctrl+Space`) and call-tip bar, auto-indent, bracket/quote pairing & matching highlight, comment toggle (`Ctrl+/`), duplicate/move lines (`Ctrl+Shift+D`, `Alt+Up/Down`).
- **Workbench panels** — `Batch`, `Problems`, and `Metrics` in the bottom drawer; `QuickJS`, `Step Trace` (gated on `HAS_DEBUG_TRACE`), `Query`, `WARC`, and `Eidos` accessible from **More Tools ▾**.
- **Copy as Python** — generate a runnable `scraperpy` script matching your active pipeline and QuickJS/error settings.

## Usage

```bash
uv sync
uv run ergon
uv run ergon /path/to/workspace
```

## Tests

```bash
uv run python -m unittest discover -s tests -v
```
