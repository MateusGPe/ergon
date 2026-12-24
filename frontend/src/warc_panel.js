/** WARC / WACZ archive browser, packer, and scraper panel. */

import { CodeEditor } from "./editor.js";

const $ = (id) => document.getElementById(id);

export function createWarcPanel(ctx) {
  let warcArchivePath = "";
  let warcPackFiles = [];
  let warcOutEd = null;

  async function warcListRecords() {
    if (!warcArchivePath) return;
    const res = await ctx.getApi().list_warc(
      warcArchivePath,
      $("warc-type").value,
      $("warc-status").value,
      $("warc-host").value,
      parseInt($("warc-max").value || "100", 10)
    );
    const list = $("warc-list");
    if (!res.ok) {
      warcOutEd.setText(res.error, { forcePlain: true });
      return;
    }
    list.innerHTML = "";
    for (const r of res.records) {
      const row = document.createElement("div");
      row.className = "tree-row";
      row.textContent = `[${r.index}] ${r.status || "---"} ${r.warc_type} ${r.url}`;
      row.ondblclick = async () => {
        const rec = await ctx.getApi().read_warc_record(
          warcArchivePath,
          r.index,
          $("warc-type").value,
          $("warc-status").value,
          $("warc-host").value
        );
        if (rec.ok) {
          ctx.hideWelcome();
          ctx.newTab("source", {
            title: (rec.url.split("/").pop() || "warc.html").slice(0, 28),
            content: rec.text,
            lang: "html",
          });
        }
      };
      list.appendChild(row);
    }
  }

  function warcOpenArchive(p) {
    warcArchivePath = p;
    const lbl = $("warc-path-lbl");
    if (lbl) lbl.textContent = p.split(/[\\/]/).pop();
    warcListRecords();
  }

  function initWarcPanel() {
    const host = $("panel-warc");
    if (!ctx.getFeatures().has_warc) {
      host.innerHTML = `<div class="scroll-body muted xs">WARC/WACZ support is not available in this xsel2 build.</div>`;
      return;
    }
    host.innerHTML = `
      <div class="sub-bar">
        <div class="sub-left">
          <button id="btn-warc-open" class="btn xs">Open Archive…</button>
          <span id="warc-path-lbl" class="muted xs mono">No archive loaded</span>
          <input id="warc-type" class="input xs" style="width:110px" value="response,resource" placeholder="Types" />
          <input id="warc-status" class="input xs" style="width:58px" value="2xx" placeholder="Status" />
          <input id="warc-host" class="input xs" style="width:110px" placeholder="Host filter" />
          <input id="warc-max" class="input xs" style="width:54px" value="100" type="number" />
          <button id="btn-warc-filter" class="btn xs">Filter</button>
        </div>
        <div class="sub-right">
          <button id="btn-warc-pack" class="btn xs">Pack Files…</button>
          <button id="btn-warc-scrape" class="btn xs primary bold">Scrape Archive</button>
        </div>
      </div>
      <div class="split-2">
        <div id="warc-list" class="scroll-body mono xs" style="border:1px solid var(--border);border-radius:4px"></div>
        <div id="warc-out-host" class="editor-host"></div>
      </div>
    `;
    warcOutEd = new CodeEditor($("warc-out-host"), {
      lang: "json",
      theme: ctx.getTheme(),
      palettes: ctx.getPalettes(),
      readOnly: true,
    });
    ctx.onEditorCreated("warcOutEd", warcOutEd);
    $("btn-warc-open").onclick = async () => {
      const p = await ctx.getApi().dialog_open_file([
        "WARC and WACZ (*.warc;*.warc.gz;*.warc.zst;*.wacz)",
        "All files (*.*)",
      ]);
      if (p) warcOpenArchive(p);
    };
    $("btn-warc-filter").onclick = () => warcListRecords();
    $("btn-warc-scrape").onclick = () => {
      if (!warcArchivePath) return;
      ctx.getApi().scrape_warc_async(
        warcArchivePath,
        ctx.getDslText(),
        ctx.snapshotConfig(),
        $("warc-type").value,
        $("warc-status").value,
        $("warc-host").value,
        parseInt($("warc-max").value || "100", 10)
      );
    };
    $("btn-warc-pack").onclick = async () => {
      warcPackFiles = await ctx.getApi().dialog_open_files();
      if (!warcPackFiles.length) return;
      const dest = await ctx.getApi().dialog_save_file(".warc.gz", "archive.warc.gz");
      if (!dest) return;
      const res = await ctx.getApi().pack_warc(dest, warcPackFiles, "https://local.archive/", true);
      ctx.showToast(res.ok ? `Packed ${res.count} records` : res.error);
    };
  }

  return { initWarcPanel, warcOpenArchive, warcListRecords, getEditor: () => warcOutEd };
}
