"""Install/remove the AI-Hints card-template block through the Anki backend.

The block itself is produced by the add-on's own ``mobile_sync`` builders, so
placement on the front/back, cloze handling and the field-injection rules stay
byte-for-byte identical to desktop. The only addition is one script tag that
loads the bridge from this app before the upstream renderer runs.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from ai_hints_core import mobile_sync

MARKER_RE = re.compile(r"<!-- AI-HINTS-BEGIN -->.*?<!-- AI-HINTS-END -->", re.DOTALL)
MEDIA_SCRIPT = "<script src='_ai_hints_template.js'></script>"


def _config_js(config: Dict[str, Any]) -> str:
    """Delegate inline mobile config generation to vendor mobile_sync."""
    return mobile_sync.build_mobile_config_js(config)


def bridge_tag(port: int, secret: str = "") -> str:
    # The per-install secret rides in the script URL; bridge.js reads it
    # back out and presents it on every bridge API call. A web page can
    # reach 127.0.0.1 but cannot read the user's card templates.
    suffix = f"?t={secret}" if secret else ""
    return f'<script src="http://127.0.0.1:{port}/bridge.js{suffix}"></script>'


def renderer_tag(port: int) -> str:
    return f'<script src="http://127.0.0.1:{port}/template.js"></script>'


def fallback_renderer_tag() -> str:
    return (
        "<script>"
        "if(typeof window.aiHintsSetup!=='function'){"
        "var s=document.createElement('script');"
        "s.src='_ai_hints_template.js';"
        "(document.head||document.documentElement).appendChild(s);"
        "}"
        "</script>"
    )


def build_block(
    field_name: str,
    template_html: str,
    config: Dict[str, Any],
    *,
    is_cloze: bool,
    is_front: bool,
    port: int,
    secret: str = "",
) -> str:
    block = mobile_sync._get_full_template_block(
        field_name,
        template_html,
        _config_js(config),
        is_cloze=is_cloze,
        is_front=is_front,
    )
    # Inject valid Anki built-in special fields ({{Deck}}, {{Type}}, {{Card}})
    # so the bridge can resolve the exact note via the ContentProvider when
    # AnkiDroidJS is unavailable (e.g. AnkiDroid 2.26's new study screen).
    block = block.replace(
        "<!-- AI-HINTS-BEGIN -->",
        "<!-- AI-HINTS-BEGIN -->\n"
        '<div style="display:none;" id="ai-hints-meta" '
        'data-deck="{{Deck}}" data-type="{{Type}}" data-card="{{Card}}"></div>',
        1,
    )
    # Both scripts come from the companion's local bridge when it is running,
    # so the renderer matches the bundled add-on core. Order matters: bridge.js
    # installs window.aiHintsUiConfig (which flips template.js into add-on
    # mode) before the renderer parses. When the companion app is stopped, both
    # loopback script tags fail to load, so fall back to AnkiDroid's synced
    # _ai_hints_template.js in collection.media for standalone controls.
    replacement = f"{bridge_tag(port, secret)}\n{renderer_tag(port)}\n{fallback_renderer_tag()}"
    if MEDIA_SCRIPT in block:
        block = block.replace(MEDIA_SCRIPT, replacement)
    else:
        block, count = re.subn(
            r"""<script\b[^>]*\bsrc=["']_ai_hints_template\.js["'][^>]*>\s*</script>""",
            replacement,
            block,
            count=1,
            flags=re.IGNORECASE,
        )
        if count == 0:
            block = block.replace(
                "<!-- AI-HINTS-END -->",
                f"{replacement}\n<!-- AI-HINTS-END -->",
                1,
            )
    return block


def strip_block(html: str, trim: bool = True) -> str:
    result = MARKER_RE.sub("", html or "")
    return result.strip() if trim else result


def has_block(html: str) -> bool:
    return "<!-- AI-HINTS-BEGIN -->" in (html or "")


def install_model(model: Dict[str, Any], config: Dict[str, Any], port: int, secret: str = "") -> bool:
    """Rewrite every template of one note type. Returns True if anything changed."""
    fields = model.get("flds") or []
    if not fields:
        return False
    field_name = str(fields[0].get("name", ""))
    is_cloze = int(model.get("type") or 0) == 1
    changed = False
    for tmpl in model.get("tmpls") or []:
        for side in ("qfmt", "afmt"):
            old_html = tmpl.get(side) or ""
            clean = strip_block(old_html)
            block = build_block(
                field_name,
                clean,
                config,
                is_cloze=is_cloze,
                is_front=(side == "qfmt"),
                port=port,
                secret=secret,
            )
            new_html = mobile_sync._insert_template_block(
                clean, block, is_cloze=is_cloze, is_front=(side == "qfmt")
            )
            if new_html != old_html:
                tmpl[side] = new_html
                changed = True
    return changed


def remove_model(model: Dict[str, Any]) -> bool:
    changed = False
    for tmpl in model.get("tmpls") or []:
        for side in ("qfmt", "afmt"):
            old_html = tmpl.get(side) or ""
            new_html = strip_block(old_html, trim=False)
            if new_html != old_html:
                tmpl[side] = new_html
                changed = True
    return changed


def block_state(model: Dict[str, Any], port: int, secret: str = "") -> List[Dict[str, Any]]:
    out = []
    for tmpl in model.get("tmpls") or []:
        for side in ("qfmt", "afmt"):
            html = tmpl.get(side) or ""
            present = has_block(html)
            out.append(
                {
                    "ord": tmpl.get("ord"),
                    "name": tmpl.get("name"),
                    "side": "front" if side == "qfmt" else "back",
                    "installed": present,
                    "bridge": bridge_tag(port, secret) in html
                    and renderer_tag(port) in html,
                    "offline_fallback": fallback_renderer_tag() in html,
                }
            )
    return out
