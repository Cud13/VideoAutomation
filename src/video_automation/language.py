"""Set VIDEOAUTOMATION_LANG=vi for source runs or Vietnamese PyInstaller builds."""
import json
import os
import sys

from video_automation.paths import PROJECT_ROOT

_catalog = PROJECT_ROOT / "config" / "vi.json"
VI = _catalog.is_file() if getattr(sys, "frozen", False) else os.getenv("VIDEOAUTOMATION_LANG") == "vi"
_messages = json.loads(_catalog.read_text(encoding="utf-8")) if VI else {}


def tr(text):
    if text.startswith("Rendering image "):
        return tr("Rendering image") + text[len("Rendering image"):]
    return _messages.get(text, text)


def error_text(message):
    # Keep paths and FFmpeg diagnostics intact.
    for sep in (": ", ". "):
        head, _, tail = message.partition(sep)
        key = head + ("." if sep == ". " else "")
        if tail and key in _messages:
            return tr(key) + sep.lstrip(".") + tail
    return tr(message)
