import importlib
import re
from ..logger import logger

# NOTE: BeautifulSoup is imported lazily inside setup_tts_addon_patch() so a
# missing bs4 install doesn't disable the whole patch module at import time.

# Regex to find an ai-hints div (JSON or container variant)
_AI_HINTS_DIV_RE = re.compile(
    r'<div\b[^>]*class=["\'][^"\']*(?:ai-hints-json|ai-hints-container)[^"\']*["\'][^>]*>.*?</div>',
    flags=re.DOTALL | re.IGNORECASE,
)


def _iter_ai_hints_div_spans(html: str):
    """Yield (start, end) spans for depth-balanced ai-hints-json/ai-hints-container divs."""
    if not html or ("ai-hints-json" not in html and "ai-hints-container" not in html):
        return
    open_re = re.compile(
        r'<div\b[^>]*class=["\'][^"\']*(?:ai-hints-json|ai-hints-container)[^"\']*["\'][^>]*>',
        flags=re.IGNORECASE,
    )
    tag_re = re.compile(r'<(/?)div\b[^>]*>', flags=re.IGNORECASE)
    pos = 0
    while True:
        m = open_re.search(html, pos)
        if not m:
            break
        depth = 1
        scan = m.end()
        end = -1
        for tm in tag_re.finditer(html, scan):
            if tm.group(1) == '/':
                depth -= 1
                if depth == 0:
                    end = tm.end()
                    break
            else:
                depth += 1
        if end == -1:
            break
        yield m.start(), end
        pos = end


def _extract_ai_hints_div(html: str) -> str:
    """Return the first ai-hints div found in html, or empty string."""
    for start, end in _iter_ai_hints_div_spans(html or ""):
        return html[start:end]
    return ""


def _strip_ai_hints_divs(html: str) -> str:
    """Remove all ai-hints divs from html using depth-balanced matching."""
    if not html:
        return html or ""
    spans = list(_iter_ai_hints_div_spans(html))
    if not spans:
        return html
    out = []
    last = 0
    for start, end in spans:
        out.append(html[last:start])
        last = end
    out.append(html[last:])
    return "".join(out)


def setup_tts_addon_patch():
    # 1. Patch remove_codes_from_text to strip AI hints before audio generation
    try:
        from bs4 import BeautifulSoup
    except ImportError:
        logger.debug("AI-Hints: BeautifulSoup not installed; skipping TTS hint-stripping patch.")
        BeautifulSoup = None

    if BeautifulSoup is not None:
        try:
            remove_codes_mod = importlib.import_module("428593773.bulk_add_voices.remove_codes")
            original_remove_codes_from_text = remove_codes_mod.remove_codes_from_text
            if getattr(original_remove_codes_from_text, "_ai_hints_patched", False):
                raise StopIteration

            def patched_remove_codes_from_text(text):
                if text and '<' in text:
                    try:
                        soup_clean = BeautifulSoup(text, "html.parser")
                        for div in soup_clean.find_all("div", class_=lambda c: c and ("ai-hints-json" in c or "ai-hints-container" in c)):
                            div.decompose()
                        text = str(soup_clean)
                    except Exception as ex:
                        logger.debug(f"AI-Hints: bs4 decompose failed in TTS patch: {ex}")
                        # Regex fallback
                        text = _strip_ai_hints_divs(text)
                return original_remove_codes_from_text(text)

            patched_remove_codes_from_text._ai_hints_patched = True
            remove_codes_mod.remove_codes_from_text = patched_remove_codes_from_text
            logger.info("AI-Hints: Successfully patched PiperTTS remove_codes_from_text to strip AI data.")

            # Also patch subprocess_piper module namespace since it binds remove_codes_from_text at import time
            try:
                subprocess_piper_mod = importlib.import_module("428593773.subprocess_piper")
                subprocess_piper_mod.remove_codes_from_text = patched_remove_codes_from_text
                logger.info("AI-Hints: Successfully patched PiperTTS subprocess_piper.remove_codes_from_text.")
            except ModuleNotFoundError:
                pass
        except StopIteration:
            pass
        except ModuleNotFoundError:
            logger.debug("AI-Hints: PiperTTS (428593773) remove_codes module not found. Skipping patch.")
        except Exception as e:
            logger.error(f"AI-Hints: Failed to patch PiperTTS remove_codes: {e}")

    # 2. Patch on_success to reload editor fields and prevent note content overwrites
    try:
        add_audio_mod = importlib.import_module("428593773.add_cards.add_audio_to_card")
        original_on_success = add_audio_mod.on_success
        if getattr(original_on_success, "_ai_hints_patched", False):
            raise StopIteration

        def patched_on_success(webview, start_time):
            original_on_success(webview, start_time)
            try:
                if hasattr(webview, "kind") and hasattr(webview, "editor") and webview.editor:
                    from aqt.editor import EditorMode
                    if webview.editor.editorMode != EditorMode.ADD_CARDS:
                        webview.editor.loadNoteKeepingFocus()
            except Exception as ex:
                logger.error(f"AI-Hints: Failed to reload editor in patched on_success: {ex}")

        patched_on_success._ai_hints_patched = True
        add_audio_mod.on_success = patched_on_success
        logger.info("AI-Hints: Successfully patched PiperTTS on_success to reload editor note.")
    except StopIteration:
        pass
    except ModuleNotFoundError:
        logger.debug("AI-Hints: PiperTTS (428593773) add_audio_to_card module not found. Skipping patch.")
    except Exception as e:
        logger.error(f"AI-Hints: Failed to patch PiperTTS on_success: {e}")

    # 3. Patch bulk_to_notes.add_audio_to_card to preserve the ai-hints div on bulk TTS
    #
    # Root cause: the bulk TTS path fetches a note object at the START of the bulk job,
    # generates audio (which may take a while), then does:
    #   note[target_field] += "[sound:...]"
    #   col.update_note(note)
    # If something modified the note between the initial fetch and the save (e.g. our own
    # batch writer), or if the note object was stale/corrupted, the ai-hints div can be lost.
    #
    # Fix: before saving, re-read the CURRENT field value from the DB, extract any existing
    # hints div from it, strip it from the stale note value, append the sound tag, then
    # re-append the hints div — ensuring it is never lost.
    try:
        bulk_to_notes_mod = importlib.import_module("428593773.bulk_add_voices.bulk_to_notes")
        original_bulk_add_audio = bulk_to_notes_mod.add_audio_to_card
        if getattr(original_bulk_add_audio, "_ai_hints_patched", False):
            raise StopIteration

        def patched_bulk_add_audio_to_card(col, undo_entry_id, note, target_field, audio_path):
            """Wrapper that preserves the ai-hints div during bulk TTS note saves."""
            hints_div = ""
            try:
                # Re-read the freshest version of this note from the DB so we have the
                # most up-to-date field value (in case our batch writer saved it after
                # the bulk job fetched the stale note object).
                fresh_note = col.get_note(note.id)
                fresh_field_val = fresh_note[target_field] if target_field in fresh_note.keys() else ""

                # Extract the hints div from the freshest copy.
                hints_div = _extract_ai_hints_div(fresh_field_val)
                logger.debug(
                    f"AI-Hints bulk TTS patch: note {note.id}, field '{target_field}', "
                    f"hints_div found: {bool(hints_div)}"
                )

                if hints_div:
                    # Strip any (possibly stale) hints div from the note object's field value
                    # so we don't duplicate it after re-appending below.
                    current_val = note[target_field] if target_field in note.keys() else ""
                    note[target_field] = _strip_ai_hints_divs(current_val)
            except Exception as ex:
                # Prep failed before the original ran: proceed without
                # preservation rather than retrying anything. Never fall
                # back to calling the original a second time below — it
                # appends [sound:...] to the note in place, so a retry
                # after a mid-save failure would duplicate the sound tag.
                logger.error(f"AI-Hints: bulk TTS prep failed ({ex}); saving without hints preservation.")
                hints_div = ""

            # Run the original save logic exactly once (appends [sound:...]
            # and calls col.update_note). Its exceptions propagate to the
            # bulk caller instead of being retried here.
            result = original_bulk_add_audio(col, undo_entry_id, note, target_field, audio_path)

            if hints_div:
                # Re-read the note (original save may have committed it), re-attach hints div.
                try:
                    saved_note = col.get_note(note.id)
                    saved_val = saved_note[target_field] if target_field in saved_note.keys() else ""
                    # Only re-append if the div is still missing (defensive).
                    if hints_div not in saved_val:
                        saved_note[target_field] = _strip_ai_hints_divs(saved_val) + hints_div
                        col.update_note(saved_note)
                        col.merge_undo_entries(undo_entry_id)
                        logger.debug(
                            f"AI-Hints bulk TTS patch: Re-attached hints div to note {note.id}."
                        )
                except Exception as ex:
                    logger.error(f"AI-Hints: Failed to re-attach hints div after bulk TTS save: {ex}")

            return result

        patched_bulk_add_audio_to_card._ai_hints_patched = True
        bulk_to_notes_mod.add_audio_to_card = patched_bulk_add_audio_to_card
        logger.info("AI-Hints: Successfully patched PiperTTS bulk_to_notes.add_audio_to_card to preserve hints div.")
    except StopIteration:
        pass
    except ModuleNotFoundError:
        logger.debug("AI-Hints: PiperTTS (428593773) bulk_to_notes module not found. Skipping patch.")
    except Exception as e:
        logger.error(f"AI-Hints: Failed to patch PiperTTS bulk_to_notes.add_audio_to_card: {e}")
