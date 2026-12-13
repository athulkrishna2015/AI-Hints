# -*- coding: utf-8 -*-

import os
import re
from aqt import mw
from .logger import logger
from .config_ui import ADDON_PACKAGE

def sync_mobile_script():
    """Copies web/template.js to the Anki media folder. Only writes if content changed.

    Returns None on success, or a human-readable error string describing why the
    sync failed so callers can surface the actual cause instead of a generic message.
    """
    try:
        addon_dir = os.path.dirname(__file__)
        src_path = os.path.join(addon_dir, "web", "template.js")

        if not os.path.exists(src_path):
            reason = f"Source script not found: {src_path}"
            logger.error(f"AI-Hints Mobile Sync: {reason}")
            return reason

        col = mw.col
        if not col:
            # Previously this exited silently, leaving only a generic
            # "Failed to sync script file" dialog with no diagnosable cause.
            reason = "No collection is open (profile not loaded). Open Anki fully, then retry."
            logger.error(f"AI-Hints Mobile Sync: {reason}")
            return reason

        dest_name = "_ai_hints_template.js"
        dest_path = os.path.join(col.media.dir(), dest_name)

        with open(src_path, "r", encoding="utf-8") as f:
            new_content = f.read()

        should_copy = True
        if os.path.exists(dest_path):
            try:
                with open(dest_path, "r", encoding="utf-8") as f:
                    old_content = f.read()
                should_copy = old_content != new_content
            except Exception as e:
                logger.warning(f"AI-Hints Mobile Sync: could not read existing script ({e}); rewriting.")

        if should_copy:
            # Prefer Anki's media tracker so the file registers with the
            # media DB and syncs to AnkiWeb reliably; fall back to a direct
            # write when the media-tracker API is unavailable or rejects
            # the payload type.
            try:
                col.media.write_data(dest_name, new_content.encode("utf-8"))
            except (AttributeError, TypeError):
                try:
                    with open(dest_path, "w", encoding="utf-8") as f:
                        f.write(new_content)
                except Exception as e:
                    raise RuntimeError(f"media.write_data unavailable and direct write failed: {e}")
            logger.info(f"AI-Hints: Mobile template script synced to media folder as '{dest_name}'.")

        return None

    except Exception as e:
        logger.error(f"AI-Hints: Failed to sync mobile script: {e}")
        return str(e) or e.__class__.__name__

def _get_full_template_block(field_name: str, template_html: str, config_js: str, is_cloze: bool = False, is_front: bool = False) -> str:
    should_inject = False
    if field_name:
        if is_cloze and is_front:
            # Always inject hidden cloze:field_name on the Front side of Cloze cards
            # to bypass AnkiDroid's raw field cloze leakage protection.
            should_inject = True
        elif template_html:
            has_field_tag = (
                f"{{{{{field_name}}}}}" in template_html or
                f":{field_name}}}" in template_html or
                f"cloze:{field_name}" in template_html
            )
            if not has_field_tag:
                should_inject = True
        else:
            should_inject = True
                
    field_expr = f"cloze:{field_name}" if (is_cloze and is_front) else field_name
    field_tag = f'<div style="display:none;">{{{{{field_expr}}}}}</div>' if should_inject else ""
    return (
        "<!-- AI-HINTS-BEGIN -->\n"
        f"{field_tag}\n"
        "<ai-hints></ai-hints>\n"
        "<script>\n"
        f"{config_js}\n"
        "</script>\n"
        "<script src='_ai_hints_template.js'></script>\n"
        "<!-- AI-HINTS-END -->"
    )

def _insert_template_block(template_html: str, block: str, is_cloze: bool = False, is_front: bool = False) -> str:
    """Place the template block where the frontend should render from on mobile."""
    clean_html = (template_html or "").strip()
    if not clean_html:
        return block

    if not is_front:
        # Cloze back sides anchor next to the drawing widget / first cloze so
        # the reveal controls sit with the exercise content.
        if is_cloze:
            tldraw_match = re.search(
                r'(?is)(<ae-tldraw\b[^>]*>\s*</ae-tldraw>\s*<script\b[^>]*\btldraw\.js\b[^>]*>\s*</script>)',
                clean_html,
            )
            if tldraw_match:
                return clean_html[:tldraw_match.end()].rstrip() + "\n\n" + block + "\n\n" + clean_html[tldraw_match.end():].lstrip()

            cloze_match = re.search(
                r'(?is)(\{\{\s*(?:edit:)?cloze:[^}]+\}\}(?:\s*<br\s*/?>)?)',
                clean_html,
            )
            if cloze_match:
                return clean_html[:cloze_match.end()].rstrip() + "\n\n" + block + "\n\n" + clean_html[cloze_match.end():].lstrip()

        # Regular back sides render below the FrontSide copy. Anchor the block
        # right after the answer divider (or {{FrontSide}}) so hints/options
        # appear BETWEEN the front and back sections instead of after all of
        # the back-side content at the bottom of the card.
        hr_match = re.search(r'(?is)<hr\b[^>]*\bid\s*=\s*["\']?answer["\']?[^>]*>', clean_html)
        if hr_match:
            return clean_html[:hr_match.end()].rstrip() + "\n\n" + block + "\n\n" + clean_html[hr_match.end():].lstrip()

        frontside_match = re.search(r'(?is)\{\{\s*(?:edit:)?\s*FrontSide\s*\}\}', clean_html)
        if frontside_match:
            return (
                clean_html[:frontside_match.end()].rstrip()
                + "\n\n" + block + "\n\n"
                + clean_html[frontside_match.end():].lstrip()
            )

    return clean_html + "\n\n" + block

def auto_update_mobile_setup():
    """Silently updates script file and all templates IF the user previously opted-in 
    via the 'One-Click Install' button."""
    config = mw.addonManager.getConfig(ADDON_PACKAGE) or {}
    if not config.get("mobile_setup_completed", False):
        return

    # 1. Update script file
    sync_mobile_script()

    # 2. Update templates
    use_emojis = config.get("mobile_use_emojis", False)
    show_extra = config.get("mobile_show_extra_buttons", False)
    shortcuts = config.get("shortcuts", {})
    import json
    shortcuts_json = json.dumps(shortcuts)

    auto_show_hints = config.get("auto_show_hints", True)
    auto_show_options = config.get("auto_show_options", True)
    auto_show_hints_answer = config.get("auto_show_hints_answer", True)
    auto_show_options_answer = config.get("auto_show_options_answer", True)
    options_before_hints = config.get("options_before_hints", True)

    config_js = (
        "window.aiHintsMobileConfig = { "
        f"useEmojis: {'true' if use_emojis else 'false'}, "
        f"showExtraButtons: {'true' if show_extra else 'false'}, "
        f"autoShowHints: {'true' if auto_show_hints else 'false'}, "
        f"autoShowOptions: {'true' if auto_show_options else 'false'}, "
        f"autoShowHintsAnswer: {'true' if auto_show_hints_answer else 'false'}, "
        f"autoShowOptionsAnswer: {'true' if auto_show_options_answer else 'false'}, "
        f"optionsBeforeHints: {'true' if options_before_hints else 'false'}, "
        f"shortcuts: {shortcuts_json} "
        "};"
    )
    
    pattern = r"<!-- AI-HINTS-BEGIN -->.*?<!-- AI-HINTS-END -->"

    try:
        # Checkpoint lazily, just before the first actual template change,
        # so routine config saves (which call this on every save) don't
        # pollute Anki's undo stack when nothing needs updating.
        checkpoint_done = False

        def _checkpoint_once():
            nonlocal checkpoint_done
            if checkpoint_done:
                return
            checkpoint_done = True
            try:
                mw.checkpoint("AI-Hints: Update Mobile Templates")
            except Exception:
                pass

        updated_count = 0

        for model in mw.col.models.all():
            if not model.get("flds"):
                continue
            
            field_name = model["flds"][0]["name"]
            model_changed = False

            is_cloze = (model.get('type') == 1)
            for tmpl in model['tmpls']:
                for side in ['qfmt', 'afmt']:
                    old_html = tmpl[side]
                    # ONLY update if markers already exist
                    if "<!-- AI-HINTS-BEGIN -->" in old_html:
                        clean_html = re.sub(pattern, "", old_html, flags=re.DOTALL)
                        new_block = _get_full_template_block(
                            field_name, clean_html, config_js, is_cloze=is_cloze, is_front=(side == 'qfmt')
                        )
                        new_html = _insert_template_block(clean_html, new_block, is_cloze=is_cloze, is_front=(side == 'qfmt'))
                        if new_html != old_html:
                            _checkpoint_once()
                            tmpl[side] = new_html
                            model_changed = True
            
            if model_changed:
                mw.col.models.save(model)
                updated_count += 1
        
        if updated_count > 0:
            logger.info(f"AI-Hints: Automatically updated {updated_count} note types to match latest configuration.")

    except Exception as e:
        logger.error(f"AI-Hints: Error during automatic template update: {e}")
