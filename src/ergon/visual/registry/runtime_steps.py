"""QuickJS, Control Flow & Guards, Debugging, Eidos, and Other step specs."""

from __future__ import annotations

from ergon.visual.registry.types import ArgSpec, StepSpec

RUNTIME_STEPS: dict[str, StepSpec] = {
    # ---------------------------------------------------------------- QuickJS
    "exec_scripts": StepSpec(
        name="exec_scripts",
        category="QuickJS",
        args=(
            ArgSpec("selector", "str", "script", placeholder="script"),
            ArgSpec("ignore_errors", "bool", False, named=True),
        ),
        doc="Execute inline <script> tags in sandboxed QuickJS.",
    ),
    "eval_js": StepSpec(
        name="eval_js",
        category="QuickJS",
        args=(
            ArgSpec("code", "str", "", placeholder="JS code or var name", allow_ident=True, omit_default=False),
            ArgSpec("key", "str", "", placeholder="output_key"),
        ),
        doc="Evaluate JavaScript with node, document, values, and dict.",
    ),
    "js_mock": StepSpec(
        name="js_mock",
        category="QuickJS",
        args=(
            ArgSpec("path", "str", "", placeholder="window.config.tier", omit_default=False),
            ArgSpec("value", "raw", "{}", placeholder='[] or { key: "val" }', omit_default=False),
        ),
        doc="Set a JSON/literal value at a dotted JS path.",
    ),
    "js_mock_fn": StepSpec(
        name="js_mock_fn",
        category="QuickJS",
        args=(
            ArgSpec("path", "str", "", placeholder="document.getElementsByTagName", omit_default=False),
            ArgSpec("code", "str", "", placeholder="function (x) { return x; }", omit_default=False),
        ),
        doc="Install a JS mock function at a dotted path.",
    ),
    "js_mock_fetch": StepSpec(
        name="js_mock_fetch",
        category="QuickJS",
        args=(
            ArgSpec("pattern", "str", "", placeholder="/api/price", omit_default=False),
            ArgSpec("status", "int", 200, placeholder="200"),
            ArgSpec("body", "str", "", placeholder='{"price": 49.99}'),
            ArgSpec("headers", "raw", "", placeholder="{}"),
        ),
        doc="Register an offline fetch() mock matching URL pattern.",
    ),
    "js_spy": StepSpec(
        name="js_spy",
        category="QuickJS",
        args=(ArgSpec("path", "str", "", placeholder="window.fetch", omit_default=False),),
        doc="Install a call spy on a dotted JS path.",
    ),
    "js_debug": StepSpec(
        name="js_debug",
        category="QuickJS",
        args=(ArgSpec("key", "str", "", placeholder="js_debug"),),
        doc="Emit the QuickJS session debug report.",
    ),
    "js_shim_state": StepSpec(
        name="js_shim_state",
        category="QuickJS",
        args=(ArgSpec("key", "str", "", placeholder="shim_state"),),
        doc="Recover browser shim state as JSON.",
    ),
    # ---------------------------------------------------------------- Control Flow & Guards
    "save": StepSpec(
        name="save",
        category="Control Flow & Guards",
        args=(ArgSpec("name", "str", "", placeholder="slot_name", omit_default=False),),
        doc="Snapshot values into per-node slot.",
    ),
    "restore": StepSpec(
        name="restore",
        category="Control Flow & Guards",
        args=(ArgSpec("name", "str", "", placeholder="slot_name", omit_default=False),),
        doc="Restore values from per-node slot.",
    ),
    "skip_if_exists": StepSpec(
        name="skip_if_exists",
        category="Control Flow & Guards",
        args=(ArgSpec("selector", "str", "", placeholder=".ad-banner", omit_default=False),),
        doc="Drop current item if selector matches inside node.",
    ),
    "skip_if_empty": StepSpec(
        name="skip_if_empty",
        category="Control Flow & Guards",
        args=(),
        doc="Drop current item if values has no non-whitespace items.",
    ),
    "abort_if_exists": StepSpec(
        name="abort_if_exists",
        category="Control Flow & Guards",
        args=(
            ArgSpec("selector", "str", "", placeholder=".captcha", omit_default=False),
            ArgSpec("key", "str", "", named=True, placeholder="blocked_reason"),
            ArgSpec("reason", "str", "", named=True, placeholder="geo"),
        ),
        doc="Abort remaining extractors if selector matches.",
    ),
    "use": StepSpec(
        name="use",
        category="Control Flow & Guards",
        args=(ArgSpec("name", "str", "", placeholder="pipe_name", allow_ident=True, omit_default=False),),
        doc="Splice a reusable pipe block into the chain.",
    ),
    "include": StepSpec(
        name="include",
        category="Control Flow & Guards",
        args=(ArgSpec("scraper_name", "str", "", placeholder="base_scraper", allow_ident=True, omit_default=False),),
        doc="Append extractors and finalize steps from another scraper.",
    ),
    # ---------------------------------------------------------------- Debugging
    "debug": StepSpec(
        name="debug",
        category="Debugging",
        args=(
            ArgSpec("prefix", "str", "DEBUG: ", placeholder="raw_price"),
            ArgSpec("print_dict", "bool", False, named=True),
            ArgSpec("print_node", "bool", False, named=True),
            ArgSpec("print_slots", "bool", False, named=True),
            ArgSpec("print_loc", "bool", False, named=True),
        ),
        doc="Print live pipeline state to stderr/trace.",
    ),
    "trace": StepSpec(
        name="trace",
        category="Debugging",
        args=(
            ArgSpec("label", "str", "", placeholder="checkpoint"),
            ArgSpec("enabled", "bool", True, named=True),
        ),
        doc="Emit a trace marker or toggle tracing.",
    ),
    "trace_on": StepSpec(
        name="trace_on",
        category="Debugging",
        args=(),
        doc="Enable step trace recording.",
    ),
    "trace_off": StepSpec(
        name="trace_off",
        category="Debugging",
        args=(),
        doc="Disable step trace recording.",
    ),
    "inspect_node": StepSpec(
        name="inspect_node",
        category="Debugging",
        args=(
            ArgSpec("prefix", "str", "NODE", placeholder="NODE"),
            ArgSpec("depth", "int", 1, named=True, placeholder="1"),
            ArgSpec("attrs", "bool", True, named=True),
            ArgSpec("text", "bool", True, named=True),
        ),
        doc="Print DOM node tag, attributes, and text summary.",
    ),
    "dump_slots": StepSpec(
        name="dump_slots",
        category="Debugging",
        args=(
            ArgSpec("prefix", "str", "SLOTS", placeholder="SLOTS"),
            ArgSpec("keys", "list", "", named=True, placeholder="slot1, slot2"),
        ),
        doc="Print save/restore slots.",
    ),
    "snapshot": StepSpec(
        name="snapshot",
        category="Debugging",
        args=(ArgSpec("label", "str", "default", placeholder="before"),),
        doc="Capture values, dict, and slots under label.",
    ),
    "diff": StepSpec(
        name="diff",
        category="Debugging",
        args=(
            ArgSpec("label", "str", "default", placeholder="before"),
            ArgSpec("prefix", "str", "", named=True, placeholder=""),
        ),
        doc="Print diff against a prior snapshot.",
    ),
    "breakpoint": StepSpec(
        name="breakpoint",
        category="Debugging",
        args=(
            ArgSpec("label", "str", "", placeholder="stop"),
            ArgSpec("condition", "str", "", named=True, placeholder=""),
        ),
        doc="Trigger debugger breakpoint hook.",
    ),
    "assert_not_empty": StepSpec(
        name="assert_not_empty",
        category="Debugging",
        args=(ArgSpec("message", "str", "", placeholder="missing value"),),
        doc="Fail if values is empty.",
    ),
    "assert_match": StepSpec(
        name="assert_match",
        category="Debugging",
        args=(
            ArgSpec("pattern", "str", "", placeholder=r"\d+", omit_default=False),
            ArgSpec("message", "str", "", placeholder="pattern mismatch"),
        ),
        doc="Fail if no item in values matches RE2 pattern.",
    ),
    "assert_key": StepSpec(
        name="assert_key",
        category="Debugging",
        args=(
            ArgSpec("key", "str", "", placeholder="title", omit_default=False),
            ArgSpec("message", "str", "", placeholder="missing key"),
        ),
        doc="Fail if dict does not contain key.",
    ),
    # ---------------------------------------------------------------- Eidos
    "eidos_fit": StepSpec(
        name="eidos_fit",
        category="Eidos",
        args=(
            ArgSpec("key", "str", "", named=True, placeholder="data"),
            ArgSpec("mode", "str", "auto", named=True, placeholder="auto"),
            ArgSpec("save_model_key", "str", "", named=True, placeholder="model"),
        ),
        doc="Induce zero-selector Eidos template from HTML.",
    ),
    "eidos_extract": StepSpec(
        name="eidos_extract",
        category="Eidos",
        args=(
            ArgSpec("model", "str", "", placeholder="model_name", allow_ident=True, omit_default=False),
            ArgSpec("key", "str", "", named=True, placeholder="data"),
            ArgSpec("normalize", "bool", False, named=True),
        ),
        doc="Replay a compiled Eidos model with optional Exam Gates.",
    ),
    "eidos_distill": StepSpec(
        name="eidos_distill",
        category="Eidos",
        args=(
            ArgSpec("key", "str", "", named=True, placeholder="distilled"),
            ArgSpec("format", "enum", "html", options=("html", "json"), named=True),
            ArgSpec("top_k", "int", 3, named=True, placeholder="3"),
        ),
        doc="Distill DOM into compact HTML or JSON.",
    ),
    # ---------------------------------------------------------------- Other
    "custom": StepSpec(
        name="custom",
        category="Other",
        args=(),
        doc="Raw xsel2 step expression.",
    ),
}
