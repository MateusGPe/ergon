/** Eidos fit/extract/distill panel. */

import { CodeEditor } from "./editor.js";

const $ = (id) => document.getElementById(id);

export function createEidosPanel(ctx) {
  function initEidosPanel() {
    const host = $("panel-eidos");
    if (!ctx.getFeatures().has_eidos) {
      host.innerHTML = `<div class="scroll-body muted xs">Eidos support is not available in this xsel2 build.</div>`;
      return;
    }
    host.innerHTML = `
      <div class="sub-bar">
        <div class="sub-left">
          <select id="eidos-op" class="select xs"><option>fit</option><option>extract</option><option>distill</option></select>
          <select id="eidos-mode" class="select xs"><option>auto</option><option>list</option><option>kv</option></select>
          <select id="eidos-fmt" class="select xs"><option>html</option><option>json</option></select>
          <label class="check-inline xs"><input id="eidos-strict" type="checkbox" /> Strict</label>
          <span id="eidos-status" class="muted xs"></span>
        </div>
        <div class="sub-right">
          <button id="btn-eidos-run" class="btn xs primary bold">Run Eidos</button>
        </div>
      </div>
      <div class="split-2">
        <div style="display:flex;flex-direction:column;min-height:0">
          <div class="sub-tabs" id="eidos-subtabs">
            <button class="sub-tab active" data-etab="model">Model JSON</button>
            <button class="sub-tab" data-etab="ctx">RuntimeContext</button>
          </div>
          <div id="eidos-model-host" class="editor-host"></div>
          <div id="eidos-ctx-host" class="editor-host hidden"></div>
        </div>
        <div id="eidos-out-host" class="editor-host"></div>
      </div>
    `;
    const theme = ctx.getTheme();
    const palettes = ctx.getPalettes();
    const eidosModelEd = new CodeEditor($("eidos-model-host"), { lang: "json", theme, palettes });
    const eidosCtxEd = new CodeEditor($("eidos-ctx-host"), {
      lang: "json",
      theme,
      palettes,
      value: ctx.getAppState().eidos_context_json || "",
      onChange: (t) => (ctx.getAppState().eidos_context_json = t),
    });
    const eidosOutEd = new CodeEditor($("eidos-out-host"), {
      lang: "json",
      theme,
      palettes,
      readOnly: true,
    });
    ctx.onEditorsCreated({ eidosModelEd, eidosCtxEd, eidosOutEd });
    $("eidos-subtabs").querySelectorAll(".sub-tab").forEach((b) => {
      b.onclick = () => {
        $("eidos-subtabs").querySelectorAll(".sub-tab").forEach((x) => x.classList.remove("active"));
        b.classList.add("active");
        $("eidos-model-host").classList.toggle("hidden", b.dataset.etab !== "model");
        $("eidos-ctx-host").classList.toggle("hidden", b.dataset.etab !== "ctx");
      };
    });
    $("btn-eidos-run").onclick = () => {
      $("eidos-status").textContent = "Running…";
      ctx.getApi().run_eidos_async(
        $("eidos-op").value,
        ctx.getSourceText(),
        $("eidos-mode").value,
        $("eidos-strict").checked,
        eidosCtxEd.getText(),
        eidosModelEd.getText(),
        $("eidos-fmt").value
      );
    };
  }

  return { initEidosPanel };
}
