/**
 * Reactive Visual DSL Builder synced bidirectionally with Python AST codec.
 */

import { InlineCodeEditor } from "./editor.js";

const BARE_BLOCKS = new Set(["finalize", "tee", "branch"]);

const CATEGORY_SLUGS = {
  "DOM & Selection": "dom",
  "Text & Manipulation": "text",
  "Regex & Filtering": "regex",
  "URLs": "url",
  "JS, JSON, CSV & Dict": "data",
  "QuickJS": "quickjs",
  "Dates, Prices & Parsing": "parse",
  "Slicing & Ordering": "slice",
  "Structured Metadata": "meta",
  "Control Flow & Guards": "flow",
  "Debugging": "debug",
  "Eidos": "eidos",
  "Other": "other",
};

const CODE_ARG_LANGS = {
  eval_js: { code: "js" },
  js_mock: { value: "js" },
  js_mock_fn: { code: "js" },
  js_mock_fetch: { body: "auto-json", headers: "js" },
};

function categorySlug(category) {
  return CATEGORY_SLUGS[category] || "other";
}

function resolveCodeLang(specLang, val) {
  if (!specLang) return null;
  if (specLang === "auto-json") {
    const t = String(val ?? "").trim();
    return t.startsWith("{") || t.startsWith("[") || !t ? "json" : "js";
  }
  return specLang;
}

function isMultiline(val) {
  return typeof val === "string" && val.includes("\n");
}

function autoSizeTextarea(ta) {
  ta.style.height = "auto";
  const next = Math.min(Math.max(ta.scrollHeight + 2, 44), 260);
  ta.style.height = `${next}px`;
}

function uid() {
  return Math.random().toString(36).slice(2, 10);
}

function makeDefaultStep(catalog, stepName) {
  const canonical = catalog.aliases?.[stepName] || stepName;
  const spec = catalog.steps?.[canonical];
  if (!spec) {
    return { kind: "step", id: uid(), step: "custom", args: {}, raw_args: `${stepName}()` };
  }
  const args = {};
  for (const a of spec.args || []) {
    args[a.name] = a.default;
  }
  return { kind: "step", id: uid(), step: canonical, args, raw_args: "" };
}

export class VisualDslBuilder {
  constructor(host, { api, theme = "dark", palettes = null, onDslChange, onStatus }) {
    this.host = host;
    this.api = api;
    this.theme = theme;
    this.palettes = palettes;
    this.onDslChange = onDslChange;
    this.onStatus = onStatus;
    this.catalog = null;
    this.doc = null;
    this._pickerCb = null;
    this._codeEditors = [];
    this._focusArgKey = null;

    this._initPicker();
  }

  setTheme(theme) {
    this.theme = theme;
    for (const ed of this._codeEditors) {
      ed.setTheme(theme);
    }
  }

  _destroyCodeEditors() {
    for (const ed of this._codeEditors) {
      ed.destroy();
    }
    this._codeEditors = [];
  }

  async ensureCatalog() {
    if (!this.catalog) {
      this.catalog = await this.api.get_visual_step_catalog();
      this._populatePickerCategories();
    }
  }

  async loadFromDsl(dslText) {
    await this.ensureCatalog();
    const res = await this.api.parse_dsl_to_ast(dslText || "");
    if (!res.ok) {
      this.onStatus?.(`Visual parse error: ${res.error}`, "err");
      return 0;
    }
    this.doc = res.ast;
    this.render();
    return this.doc.raw_node_count || 0;
  }

  rawNodeCount() {
    return this.doc?.raw_node_count || 0;
  }

  async emitChange() {
    if (!this.doc) return;
    const res = await this.api.serialize_ast_to_dsl(this.doc);
    if (res.ok) {
      this.onDslChange?.(res.dsl);
    } else {
      this.onStatus?.(`Serialize error: ${res.error}`, "err");
    }
  }

  render() {
    this._destroyCodeEditors();
    this.host.innerHTML = "";
    if (!this.doc) {
      this.host.innerHTML = `<div class="muted xs" style="padding:12px">Loading visual builder…</div>`;
      return;
    }

    const top = document.createElement("div");
    top.className = "vdsl-top";
    top.innerHTML = `
      <div class="sub-left">
        <button class="btn xs primary" data-act="add-pl">+ Pipeline</button>
        <button class="btn xs" data-act="load-ex">Load Example</button>
        <button class="btn xs" data-act="copy-py">Copy Python</button>
      </div>
      <span class="muted xs">${this.doc.raw_node_count ? `${this.doc.raw_node_count} raw block(s) preserved` : ""}</span>
    `;
    top.querySelector('[data-act="add-pl"]').onclick = () => {
      this.doc.pipelines.push({
        id: uid(),
        pipeline_name: `pipeline_${this.doc.pipelines.length + 1}`,
        assign_op: "=",
        trailing_semicolon: true,
        root_children: [],
      });
      this.render();
      this.emitChange();
    };
    top.querySelector('[data-act="load-ex"]').onclick = async () => {
      this.doc = await this.api.get_example_visual_ast();
      this.render();
      this.emitChange();
    };
    top.querySelector('[data-act="copy-py"]').onclick = async () => {
      const res = await this.api.visual_ast_to_python(this.doc);
      if (res.ok && navigator.clipboard) {
        await navigator.clipboard.writeText(res.code);
        this.onStatus?.("Copied visual Python snippet", "ok");
      }
    };
    this.host.appendChild(top);

    // Pipelines
    this.doc.pipelines.forEach((pl, pIdx) => {
      const plEl = document.createElement("div");
      plEl.className = "vdsl-pipeline";

      const head = document.createElement("div");
      head.className = "vdsl-pl-head";
      head.innerHTML = `
        <span class="muted xs bold">Scraper</span>
        <input class="input xs mono" style="width:140px" value="${this._esc(pl.pipeline_name)}" />
        <div class="tb-spacer"></div>
        ${this.doc.pipelines.length > 1 ? `<button class="icon-btn-flat" data-act="del-pl" title="Remove pipeline">✕</button>` : ""}
      `;
      head.querySelector("input").onchange = (e) => {
        pl.pipeline_name = e.target.value.trim() || "pipeline";
        this.emitChange();
      };
      const delBtn = head.querySelector('[data-act="del-pl"]');
      if (delBtn) {
        delBtn.onclick = () => {
          this.doc.pipelines.splice(pIdx, 1);
          this.render();
          this.emitChange();
        };
      }
      plEl.appendChild(head);

      const childrenWrap = document.createElement("div");
      pl.root_children.forEach((child, cIdx) => {
        childrenWrap.appendChild(this._renderChild(child, pl.root_children, cIdx));
      });
      plEl.appendChild(childrenWrap);

      const foot = document.createElement("div");
      foot.className = "vdsl-foot";
      foot.innerHTML = `
        <button class="btn xs" data-act="add-chain">+ Chain</button>
        <button class="btn xs" data-act="add-scope">+ Scope</button>
      `;
      foot.querySelector('[data-act="add-chain"]').onclick = () => {
        pl.root_children.push({
          kind: "chain",
          id: uid(),
          output_key: "",
          steps: [makeDefaultStep(this.catalog, "find")],
        });
        this.render();
        this.emitChange();
      };
      foot.querySelector('[data-act="add-scope"]').onclick = () => {
        pl.root_children.push({
          kind: "scope",
          id: uid(),
          selector_step: "$",
          selector_arg: "",
          children: [],
        });
        this.render();
        this.emitChange();
      };
      plEl.appendChild(foot);
      this.host.appendChild(plEl);
    });
  }

  _renderChild(node, parentArr, idx) {
    if (node.kind === "raw") {
      const el = document.createElement("div");
      el.className = "vdsl-raw";
      el.innerHTML = `
        <div class="vdsl-step-head">
          <span class="xs bold">Raw DSL (preserved)</span>
          <div class="tb-spacer"></div>
          <button class="icon-btn-flat" data-act="del" title="Delete">✕</button>
        </div>
        <textarea>${this._esc(node.text)}</textarea>
      `;
      el.querySelector("textarea").onchange = (e) => {
        node.text = e.target.value;
        this.emitChange();
      };
      el.querySelector('[data-act="del"]').onclick = () => {
        parentArr.splice(idx, 1);
        this.render();
        this.emitChange();
      };
      return el;
    }

    if (node.kind === "scope") {
      const el = document.createElement("div");
      el.className = "vdsl-scope";
      const scopeSteps = this.catalog.scope_selector_steps || ["$"];
      const head = document.createElement("div");
      head.className = "vdsl-scope-head";
      head.innerHTML = `
        <select class="select xs mono">${scopeSteps.map((s) => `<option value="${s}" ${s === node.selector_step ? "selected" : ""}>${s}</option>`).join("")}</select>
        <input class="input xs mono" style="flex:1;min-width:120px" placeholder="Selector / arg" value="${this._esc(node.selector_arg)}" ${BARE_BLOCKS.has(node.selector_step) ? "disabled" : ""} />
        <button class="icon-btn-flat" data-act="up" ${idx === 0 ? "disabled" : ""}>↑</button>
        <button class="icon-btn-flat" data-act="dn" ${idx >= parentArr.length - 1 ? "disabled" : ""}>↓</button>
        <button class="icon-btn-flat" data-act="del">✕</button>
      `;
      const sel = head.querySelector("select");
      const inp = head.querySelector("input");
      sel.onchange = () => {
        node.selector_step = sel.value;
        inp.disabled = BARE_BLOCKS.has(sel.value);
        this.emitChange();
      };
      inp.onchange = () => {
        node.selector_arg = inp.value;
        this.emitChange();
      };
      head.querySelector('[data-act="up"]').onclick = () => {
        if (idx > 0) {
          [parentArr[idx - 1], parentArr[idx]] = [parentArr[idx], parentArr[idx - 1]];
          this.render();
          this.emitChange();
        }
      };
      head.querySelector('[data-act="dn"]').onclick = () => {
        if (idx < parentArr.length - 1) {
          [parentArr[idx], parentArr[idx + 1]] = [parentArr[idx + 1], parentArr[idx]];
          this.render();
          this.emitChange();
        }
      };
      head.querySelector('[data-act="del"]').onclick = () => {
        parentArr.splice(idx, 1);
        this.render();
        this.emitChange();
      };
      el.appendChild(head);
      node.children.forEach((c, cIdx) => {
        el.appendChild(this._renderChild(c, node.children, cIdx));
      });
      const foot = document.createElement("div");
      foot.className = "vdsl-foot";
      foot.innerHTML = `
        <button class="btn xs" data-act="add-chain">+ Chain</button>
        <button class="btn xs" data-act="add-scope">+ Scope</button>
      `;
      foot.querySelector('[data-act="add-chain"]').onclick = () => {
        node.children.push({
          kind: "chain",
          id: uid(),
          output_key: "",
          steps: [makeDefaultStep(this.catalog, "find")],
        });
        this.render();
        this.emitChange();
      };
      foot.querySelector('[data-act="add-scope"]').onclick = () => {
        node.children.push({
          kind: "scope",
          id: uid(),
          selector_step: "$",
          selector_arg: "",
          children: [],
        });
        this.render();
        this.emitChange();
      };
      el.appendChild(foot);
      return el;
    }

    // chain
    const el = document.createElement("div");
    el.className = "vdsl-chain";
    const head = document.createElement("div");
    head.className = "vdsl-chain-head";
    head.innerHTML = `
      <span class="muted xs bold">Chain</span>
      <span class="muted xs">→</span>
      <input class="input xs mono" style="width:120px" placeholder="output key" value="${this._esc(node.output_key)}" />
      <div class="tb-spacer"></div>
      <button class="icon-btn-flat" data-act="up" ${idx === 0 ? "disabled" : ""}>↑</button>
      <button class="icon-btn-flat" data-act="dn" ${idx >= parentArr.length - 1 ? "disabled" : ""}>↓</button>
      <button class="icon-btn-flat" data-act="del">✕</button>
    `;
    head.querySelector("input").onchange = (e) => {
      node.output_key = e.target.value;
      this.emitChange();
    };
    head.querySelector('[data-act="up"]').onclick = () => {
      if (idx > 0) {
        [parentArr[idx - 1], parentArr[idx]] = [parentArr[idx], parentArr[idx - 1]];
        this.render();
        this.emitChange();
      }
    };
    head.querySelector('[data-act="dn"]').onclick = () => {
      if (idx < parentArr.length - 1) {
        [parentArr[idx], parentArr[idx + 1]] = [parentArr[idx + 1], parentArr[idx]];
        this.render();
        this.emitChange();
      }
    };
    head.querySelector('[data-act="del"]').onclick = () => {
      parentArr.splice(idx, 1);
      this.render();
      this.emitChange();
    };
    el.appendChild(head);

    node.steps.forEach((step, sIdx) => {
      el.appendChild(this._renderStep(step, node.steps, sIdx));
    });
    const foot = document.createElement("div");
    foot.className = "vdsl-foot";
    foot.innerHTML = `<button class="btn xs" data-act="add-step">+ Step</button>`;
    foot.querySelector('[data-act="add-step"]').onclick = () => {
      this._openPicker((stepName) => {
        node.steps.push(makeDefaultStep(this.catalog, stepName));
        this.render();
        this.emitChange();
      });
    };
    el.appendChild(foot);
    return el;
  }

  _renderStep(step, stepsArr, sIdx) {
    const spec = this.catalog.steps?.[step.step];
    const el = document.createElement("div");
    el.className = "vdsl-step";
    el.dataset.cat = categorySlug(spec?.category);

    const head = document.createElement("div");
    head.className = "vdsl-step-head";
    head.innerHTML = `
      <button class="btn xs mono bold vdsl-step-pick" data-act="pick" title="${this._esc(spec?.category || "Other")}">${this._esc(step.step)}</button>
      <span class="muted xs truncate" style="flex:1">${this._esc(spec?.doc || "")}</span>
      <button class="icon-btn-flat" data-act="up" ${sIdx === 0 ? "disabled" : ""}>↑</button>
      <button class="icon-btn-flat" data-act="dn" ${sIdx >= stepsArr.length - 1 ? "disabled" : ""}>↓</button>
      <button class="icon-btn-flat" data-act="dup" title="Duplicate">⧉</button>
      <button class="icon-btn-flat" data-act="del">✕</button>
    `;
    head.querySelector('[data-act="pick"]').onclick = () => {
      this._openPicker((name) => {
        stepsArr[sIdx] = makeDefaultStep(this.catalog, name);
        this.render();
        this.emitChange();
      });
    };
    head.querySelector('[data-act="up"]').onclick = () => {
      if (sIdx > 0) {
        [stepsArr[sIdx - 1], stepsArr[sIdx]] = [stepsArr[sIdx], stepsArr[sIdx - 1]];
        this.render();
        this.emitChange();
      }
    };
    head.querySelector('[data-act="dn"]').onclick = () => {
      if (sIdx < stepsArr.length - 1) {
        [stepsArr[sIdx], stepsArr[sIdx + 1]] = [stepsArr[sIdx + 1], stepsArr[sIdx]];
        this.render();
        this.emitChange();
      }
    };
    head.querySelector('[data-act="dup"]').onclick = () => {
      const clone = JSON.parse(JSON.stringify(step));
      clone.id = uid();
      stepsArr.splice(sIdx + 1, 0, clone);
      this.render();
      this.emitChange();
    };
    head.querySelector('[data-act="del"]').onclick = () => {
      stepsArr.splice(sIdx, 1);
      this.render();
      this.emitChange();
    };
    el.appendChild(head);

    if (spec && spec.args && spec.args.length) {
      const argsEl = document.createElement("div");
      argsEl.className = "vdsl-args";
      for (const a of spec.args) {
        const val = step.args[a.name] ?? a.default;
        const wrap = document.createElement("label");
        wrap.className = "inline-lbl";
        if (a.type === "bool") {
          const cb = document.createElement("input");
          cb.type = "checkbox";
          cb.checked = Boolean(val);
          cb.onchange = () => {
            step.args[a.name] = cb.checked;
            this.emitChange();
          };
          wrap.appendChild(cb);
          wrap.appendChild(document.createTextNode(a.name));
        } else if (a.type === "enum" && a.options?.length) {
          wrap.appendChild(document.createTextNode(a.name));
          const sel = document.createElement("select");
          sel.className = "select xs mono";
          sel.innerHTML = a.options
            .map((o) => `<option value="${this._esc(o)}" ${o === val ? "selected" : ""}>${this._esc(o)}</option>`)
            .join("");
          sel.onchange = () => {
            step.args[a.name] = sel.value;
            this.emitChange();
          };
          wrap.appendChild(sel);
        } else {
          const strVal = val ?? "";
          const specLang = CODE_ARG_LANGS[step.step]?.[a.name];
          const codeLang = resolveCodeLang(specLang, strVal);
          const argKey = `${step.id}:${a.name}`;

          if (codeLang && this.palettes) {
            wrap.className = "vdsl-arg-wide";
            const lbl = document.createElement("div");
            lbl.className = "vdsl-arg-label";
            lbl.innerHTML = `<span>${this._esc(a.name)}</span><span class="vdsl-arg-lang">${codeLang}</span>`;
            wrap.appendChild(lbl);

            const codeHost = document.createElement("div");
            codeHost.className = "vdsl-code-field";
            wrap.appendChild(codeHost);

            const ed = new InlineCodeEditor(codeHost, {
              value: String(strVal),
              lang: codeLang,
              theme: this.theme,
              palettes: this.palettes,
              placeholder: a.placeholder || "",
              onCommit: (next) => {
                step.args[a.name] = next;
                this.emitChange();
              },
            });
            this._codeEditors.push(ed);
          } else if (a.type !== "int" && a.type !== "float" && isMultiline(String(strVal))) {
            wrap.className = "vdsl-arg-wide";
            const lbl = document.createElement("div");
            lbl.className = "vdsl-arg-label";
            lbl.innerHTML = `<span>${this._esc(a.name)}</span><span class="vdsl-arg-lang">multiline</span>`;
            wrap.appendChild(lbl);

            const ta = document.createElement("textarea");
            ta.className = "input xs mono vdsl-textarea";
            ta.placeholder = a.placeholder || "";
            ta.value = String(strVal);
            ta.oninput = () => autoSizeTextarea(ta);
            ta.onchange = () => {
              const next = ta.value;
              step.args[a.name] = next;
              this.emitChange();
              if (!next.includes("\n")) {
                this.render();
              }
            };
            wrap.appendChild(ta);
            requestAnimationFrame(() => {
              autoSizeTextarea(ta);
              if (this._focusArgKey && this._focusArgKey.key === argKey) {
                ta.focus();
                ta.setSelectionRange(this._focusArgKey.pos, this._focusArgKey.pos);
                this._focusArgKey = null;
              }
            });
          } else {
            wrap.appendChild(document.createTextNode(a.name));
            const inp = document.createElement("input");
            inp.className = "input xs mono";
            inp.type = a.type === "int" || a.type === "float" ? "number" : "text";
            inp.placeholder = a.placeholder || "";
            inp.value = strVal;
            inp.style.width = a.type === "int" || a.type === "float" ? "72px" : "130px";
            if (a.type !== "int" && a.type !== "float") {
              inp.addEventListener("keydown", (e) => {
                if (e.key === "Enter" && e.shiftKey) {
                  e.preventDefault();
                  const start = inp.selectionStart ?? inp.value.length;
                  const end = inp.selectionEnd ?? start;
                  step.args[a.name] = inp.value.slice(0, start) + "\n" + inp.value.slice(end);
                  this._focusArgKey = { key: argKey, pos: start + 1 };
                  this.render();
                  this.emitChange();
                }
              });
              inp.addEventListener("paste", (e) => {
                const pasted = e.clipboardData?.getData("text") || "";
                if (pasted.includes("\n")) {
                  e.preventDefault();
                  const start = inp.selectionStart ?? inp.value.length;
                  const end = inp.selectionEnd ?? start;
                  step.args[a.name] = inp.value.slice(0, start) + pasted + inp.value.slice(end);
                  this._focusArgKey = { key: argKey, pos: start + pasted.length };
                  this.render();
                  this.emitChange();
                }
              });
            }
            inp.onchange = () => {
              if (a.type === "int") step.args[a.name] = parseInt(inp.value || "0", 10);
              else if (a.type === "float") step.args[a.name] = parseFloat(inp.value || "0");
              else step.args[a.name] = inp.value;
              this.emitChange();
            };
            wrap.appendChild(inp);
          }
        }
        argsEl.appendChild(wrap);
      }
      el.appendChild(argsEl);
    } else if (step.step === "custom" || step.raw_args) {
      const rawVal = step.raw_args || "";
      if (isMultiline(rawVal)) {
        const ta = document.createElement("textarea");
        ta.className = "input xs mono vdsl-textarea";
        ta.value = rawVal;
        ta.oninput = () => autoSizeTextarea(ta);
        ta.onchange = () => {
          step.raw_args = ta.value;
          this.emitChange();
          if (!ta.value.includes("\n")) this.render();
        };
        el.appendChild(ta);
        requestAnimationFrame(() => autoSizeTextarea(ta));
      } else {
        const inp = document.createElement("input");
        inp.className = "input xs mono full";
        inp.value = rawVal;
        inp.onchange = () => {
          step.raw_args = inp.value;
          this.emitChange();
        };
        el.appendChild(inp);
      }
    }

    return el;
  }

  _initPicker() {
    this._modal = document.getElementById("step-picker-modal");
    this._search = document.getElementById("picker-search");
    this._cat = document.getElementById("picker-cat");
    this._results = document.getElementById("picker-results");
    this._modal.onclick = (e) => {
      if (e.target === this._modal) this._modal.classList.add("hidden");
    };
    this._search.oninput = () => this._renderPicker();
    this._cat.onchange = () => this._renderPicker();
  }

  _populatePickerCategories() {
    const cats = ["All", ...(this.catalog?.categories || [])];
    this._cat.innerHTML = cats.map((c) => `<option value="${this._esc(c)}">${this._esc(c)}</option>`).join("");
  }

  _openPicker(cb) {
    this._pickerCb = cb;
    this._search.value = "";
    this._cat.value = "All";
    this._renderPicker();
    this._modal.classList.remove("hidden");
    this._search.focus();
  }

  _renderPicker() {
    const q = this._search.value.trim().toLowerCase();
    const cat = this._cat.value;
    const steps = Object.values(this.catalog?.steps || {});
    const filtered = steps.filter((s) => {
      if (cat !== "All" && s.category !== cat) return false;
      if (!q) return true;
      const hay = `${s.name} ${s.category} ${s.doc} ${(s.aliases || []).join(" ")}`.toLowerCase();
      return q.split(/\s+/).every((t) => hay.includes(t));
    });
    this._results.innerHTML = "";
    for (const s of filtered) {
      const btn = document.createElement("button");
      btn.className = "picker-row";
      btn.dataset.cat = categorySlug(s.category);
      btn.innerHTML = `
        <div class="mono bold xs">${this._esc(s.name)} <span class="picker-cat">· ${this._esc(s.category)}</span></div>
        <div class="muted xs">${this._esc(s.doc || "")}</div>
      `;
      btn.onclick = () => {
        this._modal.classList.add("hidden");
        this._pickerCb?.(s.name);
      };
      this._results.appendChild(btn);
    }
  }

  _esc(s) {
    return String(s ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  }
}
