"""Generate runnable Python (scraperpy) snippets from the active IDE state."""

from __future__ import annotations

import json

from ergon.engine import RunConfig


def dsl_to_python_snippet(
    dsl_text: str,
    config: RunConfig,
    *,
    html_path: str | None = None,
) -> str:
    """Return a clean, runnable Python script using scraperpy."""
    lines: list[str] = [
        "import json",
        "import scraperpy as sp",
        "",
    ]

    if config.mode == "css":
        lines.append(f"scraper = sp.ScraperPy().select({config.selector!r}).text().squish().set('matches')")
    elif config.mode == "xpath":
        lines.append(f"scraper = sp.ScraperPy().xpath({config.selector!r}).squish().set('matches')")
    else:
        safe_dsl = dsl_text.replace('"""', '\\"\\"\\"')
        lines.append(f'DSL = """\n{safe_dsl}\n"""')
        lines.append("")
        lines.append("scrapers = sp.parse_dsl_string(DSL)")
        if config.scraper_name:
            lines.append(f"scraper = scrapers[{config.scraper_name!r}]")
        else:
            lines.append("scraper = next(iter(scrapers.values()))")

    lines.append("")

    policy_map = {
        "collect": "sp.ErrorPolicy.CollectErrors",
        "log": "sp.ErrorPolicy.LogAndContinue",
        "throw": "sp.ErrorPolicy.ThrowOnError",
    }
    lines.append(f"scraper.set_error_policy({policy_map.get(config.error_policy, 'sp.ErrorPolicy.CollectErrors')})")
    if config.strict_js:
        lines.append("scraper.set_strict_js(True)")
    if config.strict_eidos:
        lines.append("scraper.set_strict_eidos(True)")
    if config.max_scan_bytes > 0:
        lines.append(f"scraper.set_max_scan_bytes({config.max_scan_bytes})")
    if config.max_digger_tokens > 0:
        lines.append(f"scraper.set_max_digger_tokens({config.max_digger_tokens})")
    if config.js_url.strip():
        lines.append(f"scraper.set_js_url({config.js_url.strip()!r})")
    if config.js_debug_enabled or config.missing_access_mode != "log":
        lines.append(
            f"scraper.set_js_debug(enabled=True, trace_calls={config.js_debug_enabled!r}, "
            f"missing_access_mode={config.missing_access_mode!r})"
        )
    for mock in config.js_mocks:
        if not mock.enabled or not mock.path.strip():
            continue
        if mock.kind == "value":
            try:
                val = repr(json.loads(mock.value))
            except Exception:
                val = repr(mock.value)
            lines.append(f"scraper.js_mock_value({mock.path!r}, {val})")
        elif mock.kind == "fn":
            lines.append(f"scraper.js_mock_fn({mock.path!r}, {mock.value!r})")
        elif mock.kind == "fetch":
            lines.append(f"scraper.js_mock_fetch({mock.path!r}, status={mock.status}, body={mock.value!r})")
        elif mock.kind == "spy":
            lines.append(f"scraper.add_js_spy({mock.path!r})")

    lines.append("")
    if html_path:
        lines.append(f"result = scraper.from_file({html_path!r})")
    else:
        lines.append('html = "<html><body>...</body></html>"')
        lines.append("result = scraper.from_string(html)")

    lines.append("print(json.dumps(result, indent=2, ensure_ascii=False))")
    return "\n".join(lines) + "\n"
