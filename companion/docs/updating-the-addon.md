# Updating shared add-on code

The Android Companion lives in `companion/` in this repository and reads shared
core/renderer source directly from the parent `addon/` and `docs/`. Every build
materialises the required files into `build/generated/aihints/`.

## Update loop

```bash
git pull --ff-only origin master

just sync        # optional: refresh the generated tree for IDE indexing
just verify      # run the add-on's 20 core suites against the generated copy
just build       # APK now contains the new add-on
```

Commit shared source and Companion adapter changes together when required:

```bash
git commit -m "fix(companion): adapt to shared core change"
```

Reviewers can see the exact add-on version in the app's Status screen and in the
startup log (`addon 8.6.9 commit 338d612`).

## What is materialised

`tools/materialize_core.py` has an explicit whitelist. If a new add-on change
introduces a module the Android app needs, add it there:

```python
FILES = ["ai_client.py", "card_parser.py", "logger.py", "config_io.py",
         "mobile_sync.py", "model_updater.py", "config.json", "VERSION"]

DIRS = ["json_repair", "latex_fixer", "web"]

ASSET_FILES = {"web/template.js": "_ai_hints_template.js"}
```

Generated output:

| Path | Consumer |
| --- | --- |
| `python/ai_hints_core/` | Chaquopy source dir; imported by `aihints_android` |
| `assets/_ai_hints_template.js` | Served at `/template.js` |
| `assets/config_schema.json` | Settings screen |
| `MANIFEST.json` | Version/commit/hashes for diagnostics |

`__init__.py` and `config_ui/__init__.py` are generated shims: the real add-on
`__init__` imports `aqt`, and `config_ui` imports Qt widgets. The shims keep the
core importable under Chaquopy.

## Keeping the app layer in sync

The app layer (`app/src/main/python/aihints_android/`) calls into the core:

- `ai_hints_core.ai_client.AIClient`
- `ai_hints_core.card_parser.CardParser`
- `ai_hints_core.logger.logger` / `log_context`
- `ai_hints_core.mobile_sync`
- `ai_hints_core.config_io`

If shared source renames or changes the signature of one of these, `just verify`
usually fails first (it runs the add-on's own tests). Then fix the thin adapter
in `aihints_android/engine.py` or `templates.py` — keep shared source changes
compatible with the desktop add-on.

Renderer changes need no app change: the APK serves `web/template.js` verbatim.
Template install markers live in `aihints_android/templates.py`; if upstream
changes the `AI-HINTS-BEGIN`/`END` markers, update the installer there.

## Drift checks

```bash
just sync
just verify
```

These checks are cheap enough for CI. A typical job:

```yaml
- run: just verify
- run: just build
```

Generated files remain under ignored `build/` output; the build regenerates
them from the parent `addon/` source. The Companion's pre-migration history
remains present and unrewritten.
