/**
 * CodeMirror 6 wrapper with custom xsel2 DSL highlighting, dark/light palettes,
 * autocomplete, read-only toggle, search/replace, and large-file guard.
 */

import { EditorState, Compartment } from "@codemirror/state";
import {
  EditorView,
  keymap,
  lineNumbers,
  highlightActiveLine,
  highlightActiveLineGutter,
  drawSelection,
  placeholder as cmPlaceholder,
} from "@codemirror/view";
import {
  defaultKeymap,
  history,
  historyKeymap,
  indentWithTab,
  toggleComment,
  moveLineUp,
  moveLineDown,
  copyLineDown,
} from "@codemirror/commands";
import {
  syntaxHighlighting,
  HighlightStyle,
  StreamLanguage,
  bracketMatching,
  indentOnInput,
} from "@codemirror/language";
import { searchKeymap, openSearchPanel, highlightSelectionMatches } from "@codemirror/search";
import { autocompletion, closeBrackets, closeBracketsKeymap, startCompletion } from "@codemirror/autocomplete";
import { tags } from "@lezer/highlight";
import { html } from "@codemirror/lang-html";
import { xml } from "@codemirror/lang-xml";
import { json } from "@codemirror/lang-json";
import { javascript } from "@codemirror/lang-javascript";

const LARGE_FILE_HL_LIMIT = 450_000;

const DSL_KEYWORDS = new Set([
  "let", "pipe", "use", "include", "finalize", "tee", "branch", "each",
  "when_exists", "unless_exists", "when_match", "skip_if_exists",
  "skip_if_empty", "abort_if_exists", "as",
]);
const DSL_ATOMS = new Set(["true", "false", "null"]);
const DSL_TYPES = new Set([
  "Scraper", "ScraperPy", "Value", "InsertMode", "Text", "OwnText",
  "Attribute", "ElementExists", "AttributeExists", "Adjacent", "Default",
  "Overwrite", "AppendToList", "UniqueSuffix", "Merge",
]);

const xselDslLanguage = StreamLanguage.define({
  startState() {
    return { inBlockComment: false, inString: null, inInterpolation: false };
  },
  token(stream, state) {
    if (state.inBlockComment) {
      if (stream.match("*/")) {
        state.inBlockComment = false;
      } else {
        stream.next();
      }
      return "comment";
    }
    if (state.inInterpolation) {
      if (stream.eat("}")) {
        state.inInterpolation = false;
        return "punctuation";
      }
      if (stream.match(/[a-zA-Z_][a-zA-Z0-9_]*/)) {
        return "variableName";
      }
      stream.next();
      return "variableName";
    }
    if (state.inString) {
      const q = state.inString;
      if (stream.match(/\\./)) {
        return "escape";
      }
      if (stream.match("${")) {
        state.inInterpolation = true;
        return "punctuation";
      }
      if (stream.eat(q)) {
        state.inString = null;
        return "string";
      }
      while (!stream.eol()) {
        const ch = stream.peek();
        if (ch === "\\" || ch === q || (ch === "$" && stream.match("${", false))) {
          break;
        }
        stream.next();
      }
      return "string";
    }
    if (stream.eatSpace()) return null;
    if (stream.match("/*")) {
      state.inBlockComment = true;
      return "comment";
    }
    if (stream.match("//") || stream.eat("#")) {
      stream.skipToEnd();
      return "comment";
    }
    if (stream.eat('"')) {
      state.inString = '"';
      return "string";
    }
    if (stream.eat("'")) {
      state.inString = "'";
      return "string";
    }
    if (stream.match(/->|>>|\?\?|:=|\||\$|@/)) {
      return "operator";
    }
    if (stream.match(/-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?\b/)) {
      return "number";
    }
    if (stream.match(/[A-Za-z_][A-Za-z0-9_]*/)) {
      const word = stream.current();
      if (DSL_KEYWORDS.has(word)) return "keyword";
      if (DSL_ATOMS.has(word)) return "atom";
      if (DSL_TYPES.has(word)) return "typeName";
      if (stream.match(/^\s*\(/, false)) return "variableName.function";
      return "variableName";
    }
    stream.next();
    return null;
  },
  languageData: {
    commentTokens: { line: "//", block: { open: "/*", close: "*/" } },
  },
});

function buildThemeAndHighlight(themeName, pal) {
  const isDark = themeName === "dark";
  const editorTheme = EditorView.theme(
    {
      "&": {
        backgroundColor: pal.bg,
        color: pal.fg,
        height: "100%",
      },
      ".cm-content": {
        caretColor: pal.cursor,
        fontFamily: 'var(--font-mono)',
        fontSize: "12px",
        padding: "4px 0",
      },
      ".cm-gutters": {
        backgroundColor: pal.gutter_bg,
        color: pal.gutter_fg,
        borderRight: `1px solid ${pal.border}`,
      },
      ".cm-activeLineGutter": {
        backgroundColor: pal.line_highlight,
        color: pal.gutter_active_fg,
      },
      ".cm-activeLine": {
        backgroundColor: pal.line_highlight,
      },
      ".cm-selectionBackground, ::selection": {
        backgroundColor: `${pal.select_bg} !important`,
      },
      ".cm-matchingBracket": {
        backgroundColor: pal.bracket_bg,
        outline: "none",
      },
      ".cm-searchMatch": {
        backgroundColor: pal.search_bg,
      },
      ".cm-searchMatch.cm-searchMatch-selected": {
        backgroundColor: pal.search_active_bg,
      },
      ".cm-panels": {
        backgroundColor: pal.gutter_bg,
        color: pal.fg,
        borderTop: `1px solid ${pal.border}`,
      },
      ".cm-tooltip": {
        backgroundColor: pal.gutter_bg,
        color: pal.fg,
        border: `1px solid ${pal.border}`,
      },
    },
    { dark: isDark }
  );

  const hl = HighlightStyle.define([
    { tag: tags.comment, color: pal.comment, fontStyle: "italic" },
    { tag: tags.string, color: pal.string },
    { tag: tags.escape, color: pal.operator },
    { tag: tags.punctuation, color: pal.operator },
    { tag: tags.keyword, color: pal.keyword, fontWeight: "600" },
    { tag: [tags.typeName, tags.className], color: pal.type },
    { tag: [tags.function(tags.variableName), tags.function(tags.propertyName)], color: pal.function },
    { tag: tags.variableName, color: pal.fg },
    { tag: tags.number, color: pal.number },
    { tag: tags.operator, color: pal.operator },
    { tag: [tags.atom, tags.bool, tags.null], color: pal.atom },
    { tag: tags.tagName, color: pal.tag },
    { tag: tags.attributeName, color: pal.attr },
    { tag: tags.propertyName, color: pal.key },
  ]);

  return [editorTheme, syntaxHighlighting(hl)];
}

function getLangExtension(lang, disabled) {
  if (disabled) return [];
  switch (lang) {
    case "dsl":
      return xselDslLanguage;
    case "html":
      return html();
    case "xml":
      return xml();
    case "json":
      return json();
    case "js":
    case "javascript":
      return javascript();
    default:
      return [];
  }
}

let sharedDslCatalog = [];
export function setDslCatalog(items) {
  sharedDslCatalog = Array.isArray(items) ? items : [];
}

function dslCompletionSource(context) {
  const word = context.matchBefore(/[A-Za-z_][A-Za-z0-9_]*/);
  if (!word && !context.explicit) return null;
  return {
    from: word ? word.from : context.pos,
    options: sharedDslCatalog.map((item) => ({
      label: item.name,
      type: item.kind === "keyword" ? "keyword" : item.kind === "type" ? "type" : "function",
      detail: item.signature || item.kind,
      info: item.doc || "",
      apply: item.insert_text || item.name,
    })),
    validFor: /^[A-Za-z0-9_]*$/,
  };
}

export class CodeEditor {
  constructor(host, opts = {}) {
    this.host = host;
    this.lang = opts.lang || "text";
    this.themeName = opts.theme || "dark";
    this.palettes = opts.palettes;
    this.readOnly = Boolean(opts.readOnly);
    this.onChange = opts.onChange || null;
    this.onCursor = opts.onCursor || null;
    this.onRun = opts.onRun || null;
    this.onFocus = opts.onFocus || null;
    this.onHighlightState = opts.onHighlightState || null;
    this.highlightForced = false;
    this._suppressChange = false;

    this._langComp = new Compartment();
    this._themeComp = new Compartment();
    this._roComp = new Compartment();
    this._acComp = new Compartment();
    this._fontComp = new Compartment();
    this._tabComp = new Compartment();
    this._wrapComp = new Compartment();

    const fontSize = Math.max(9, Math.min(28, Number(opts.fontSize) || 13));
    const tabSize = Math.max(1, Math.min(8, Number(opts.tabSize) || 2));
    const wordWrap = Boolean(opts.wordWrap);

    const customKeys = [
      {
        key: "Mod-Enter",
        run: () => {
          if (this.onRun) {
            this.onRun();
            return true;
          }
          return false;
        },
      },
      { key: "Mod-/", run: toggleComment },
      { key: "Mod-Shift-d", run: copyLineDown },
      { key: "Alt-ArrowUp", run: moveLineUp },
      { key: "Alt-ArrowDown", run: moveLineDown },
      {
        key: "Ctrl-Space",
        run: (view) => startCompletion(view),
      },
    ];

    const state = EditorState.create({
      doc: opts.value || "",
      extensions: [
        lineNumbers(),
        highlightActiveLine(),
        highlightActiveLineGutter(),
        drawSelection(),
        history(),
        bracketMatching(),
        closeBrackets(),
        indentOnInput(),
        highlightSelectionMatches(),
        this._roComp.of(EditorState.readOnly.of(this.readOnly)),
        this._langComp.of(getLangExtension(this.lang, false)),
        this._themeComp.of(buildThemeAndHighlight(this.themeName, this.palettes[this.themeName])),
        this._acComp.of(
          this.lang === "dsl" ? autocompletion({ override: [dslCompletionSource] }) : []
        ),
        this._fontComp.of(EditorView.theme({ "&": { fontSize: `${fontSize}px` } })),
        this._tabComp.of(EditorState.tabSize.of(tabSize)),
        this._wrapComp.of(wordWrap ? EditorView.lineWrapping : []),
        keymap.of([
          ...customKeys,
          ...closeBracketsKeymap,
          ...searchKeymap,
          ...historyKeymap,
          ...defaultKeymap,
          indentWithTab,
        ]),
        EditorView.updateListener.of((update) => {
          if (update.focusChanged && update.view.hasFocus && this.onFocus) {
            this.onFocus();
          }
          if (update.selectionSet && this.onCursor) {
            const pos = update.state.selection.main.head;
            const line = update.state.doc.lineAt(pos);
            this.onCursor(line.number, pos - line.from + 1);
          }
          if (update.docChanged && !this._suppressChange && this.onChange) {
            this.onChange(update.state.doc.toString());
          }
        }),
      ],
    });

    this.view = new EditorView({ state, parent: host });
  }

  getText() {
    return this.view.state.doc.toString();
  }

  setText(text, { notify = false, forcePlain = false } = {}) {
    const val = text ?? "";
    const tooLarge = !this.highlightForced && !forcePlain && val.length > LARGE_FILE_HL_LIMIT;
    if (this.onHighlightState) {
      if (tooLarge) {
        this.onHighlightState(true, `${Math.round(val.length / 1024)} KB`);
      } else {
        this.onHighlightState(false, "");
      }
    }
    this._suppressChange = !notify;
    this.view.dispatch({
      changes: { from: 0, to: this.view.state.doc.length, insert: val },
      effects: this._langComp.reconfigure(getLangExtension(this.lang, tooLarge || forcePlain)),
    });
    this._suppressChange = false;
  }

  setLang(lang) {
    this.lang = lang;
    const len = this.view.state.doc.length;
    const tooLarge = !this.highlightForced && len > LARGE_FILE_HL_LIMIT;
    this.view.dispatch({
      effects: [
        this._langComp.reconfigure(getLangExtension(lang, tooLarge)),
        this._acComp.reconfigure(
          lang === "dsl" ? autocompletion({ override: [dslCompletionSource] }) : []
        ),
      ],
    });
  }

  setTheme(themeName) {
    this.themeName = themeName;
    this.view.dispatch({
      effects: this._themeComp.reconfigure(
        buildThemeAndHighlight(themeName, this.palettes[themeName])
      ),
    });
  }

  applyPreferences({ fontSize, tabSize, wordWrap } = {}) {
    const effects = [];
    if (fontSize !== undefined) {
      const fs = Math.max(9, Math.min(28, Number(fontSize) || 13));
      effects.push(this._fontComp.reconfigure(EditorView.theme({ "&": { fontSize: `${fs}px` } })));
    }
    if (tabSize !== undefined) {
      const ts = Math.max(1, Math.min(8, Number(tabSize) || 2));
      effects.push(this._tabComp.reconfigure(EditorState.tabSize.of(ts)));
    }
    if (wordWrap !== undefined) {
      effects.push(this._wrapComp.reconfigure(wordWrap ? EditorView.lineWrapping : []));
    }
    if (effects.length) {
      this.view.dispatch({ effects });
    }
  }

  setForceHighlight(forced) {
    this.highlightForced = forced;
    this.setLang(this.lang);
    if (this.onHighlightState) {
      const len = this.view.state.doc.length;
      if (!forced && len > LARGE_FILE_HL_LIMIT) {
        this.onHighlightState(true, `${Math.round(len / 1024)} KB`);
      } else {
        this.onHighlightState(false, "");
      }
    }
  }

  openFind() {
    openSearchPanel(this.view);
  }

  gotoLine(lineNum, colNum = 1) {
    const doc = this.view.state.doc;
    const clampedLine = Math.max(1, Math.min(Number(lineNum) || 1, doc.lines));
    const line = doc.line(clampedLine);
    const colOffset = Math.max(0, Math.min((Number(colNum) || 1) - 1, line.length));
    const pos = line.from + colOffset;
    this.view.dispatch({
      selection: { anchor: pos },
      scrollIntoView: true,
    });
    this.view.focus();
  }

  focus() {
    this.view.focus();
  }
}

export class InlineCodeEditor {
  constructor(host, opts = {}) {
    this.host = host;
    this.lang = opts.lang || "js";
    this.themeName = opts.theme || "dark";
    this.palettes = opts.palettes;
    this.onCommit = opts.onCommit || null;
    this._lastCommitted = opts.value ?? "";
    this._dirty = false;

    this._themeComp = new Compartment();
    this._langComp = new Compartment();

    const baseTheme = EditorView.theme({
      "&": {
        fontSize: "11px",
        backgroundColor: "var(--input-bg)",
        color: "var(--fg)",
        border: "1px solid var(--border)",
        borderRadius: "4px",
        width: "100%",
      },
      "&.cm-focused": {
        outline: "none",
        borderColor: "var(--accent)",
      },
      ".cm-scroller": {
        maxHeight: "260px",
        overflow: "auto",
        fontFamily: "var(--font-mono)",
      },
      ".cm-content": {
        padding: "3px 6px",
        minHeight: "22px",
        lineHeight: "1.45",
      },
      ".cm-line": {
        padding: "0",
      },
      ".cm-gutters": {
        display: "none",
      },
      ".cm-placeholder": {
        color: "var(--muted)",
        fontStyle: "normal",
      },
    });

    const state = EditorState.create({
      doc: this._lastCommitted,
      extensions: [
        drawSelection(),
        history(),
        bracketMatching(),
        closeBrackets(),
        indentOnInput(),
        opts.placeholder ? cmPlaceholder(opts.placeholder) : [],
        baseTheme,
        this._langComp.of(getLangExtension(this.lang, false)),
        this._themeComp.of(buildThemeAndHighlight(this.themeName, this.palettes[this.themeName])),
        keymap.of([
          ...closeBracketsKeymap,
          ...historyKeymap,
          ...defaultKeymap,
          indentWithTab,
        ]),
        EditorView.updateListener.of((update) => {
          if (update.docChanged) {
            this._dirty = true;
          }
          if (update.focusChanged && !update.view.hasFocus && this._dirty) {
            this.commit();
          }
        }),
      ],
    });

    this.view = new EditorView({ state, parent: host });
  }

  getText() {
    return this.view.state.doc.toString();
  }

  commit() {
    const val = this.getText();
    this._dirty = false;
    if (val !== this._lastCommitted) {
      this._lastCommitted = val;
      this.onCommit?.(val);
    }
  }

  setTheme(themeName) {
    this.themeName = themeName;
    this.view.dispatch({
      effects: this._themeComp.reconfigure(
        buildThemeAndHighlight(themeName, this.palettes[themeName])
      ),
    });
  }

  focus() {
    this.view.focus();
  }

  destroy() {
    this.view.destroy();
  }
}
