"""Ergon IDE editor package."""

from ergon.editor.code_editor import CodeEditor
from ergon.editor.highlighting import PALETTES, detect_lang, pick_mono_font

__all__ = ["CodeEditor", "PALETTES", "detect_lang", "pick_mono_font"]
