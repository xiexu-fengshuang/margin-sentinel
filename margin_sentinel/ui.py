"""Inline shared assets in trusted templates before inserting any report data."""
from base64 import b64encode
from pathlib import Path


_MARK = (
    '<svg class="resistor" width="34" height="32" viewBox="0 0 34 32" aria-hidden="true" fill="none">'
    '<path d="M2 24V10l6-4 9 11 9-11 6 4v14l-6 3V15M8 15v12l-6-3" stroke="currentColor" stroke-width="2.5" stroke-linejoin="round"/>'
    '<path d="m13 21 4 5 4-5" stroke="currentColor" stroke-width="2.5" stroke-linecap="square"/>'
    '</svg>裕量哨兵'
)


def page_template(path: Path) -> str:
    template = path.read_text(encoding="utf-8")
    theme = Path(__file__).with_name("ui.css").read_text(encoding="utf-8")
    template = template.replace("/*UI_THEME*/", theme).replace("<!--BRAND-->", _MARK)
    if "/*EMBED_KEYS*/" in template:
        keys = Path(__file__).with_name("embedded.js").read_text(encoding="utf-8")
        template = template.replace("/*EMBED_KEYS*/", keys.rstrip())
    if "<!--COMPONENT-->" in template:
        cover = Path(__file__).with_name("resistor.webp").read_bytes()
        template = template.replace("<!--COMPONENT-->", "data:image/webp;base64," + b64encode(cover).decode("ascii"))
    return template
