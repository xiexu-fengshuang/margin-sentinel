"""Inline shared assets in trusted templates before inserting any report data."""
from base64 import b64encode
from pathlib import Path


_MARK = ('<svg class="resistor" width="34" height="20" viewBox="0 0 34 20" '
         'aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2.2">'
         '<path d="M0 10h7m20 0h7M7 5h20v10H7z"/></svg>裕量哨兵')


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
