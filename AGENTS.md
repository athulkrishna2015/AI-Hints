# AI-Hints Companion — agent instructions

Android companion for the AI-Hints Anki add-on. See `README.md` and `docs/`
for architecture, bridge protocol, configuration, and troubleshooting.

## Builds: CI ONLY — never build locally

**Do not run `./gradlew` (or `just build` / `just install`) on the dev
machine. Ever.** Local Gradle builds are forbidden for this repo.

Every build goes through GitHub Actions:

1. Commit and push to `origin` (`athulkrishna2015/AI-Hints-Companion`).
2. Wait for the **Build APK** workflow:
   `gh run watch` (or `gh run list --limit 1`).
3. Download the APK artifact from the successful run:
   `gh run download <run-id> -n app-debug -D /tmp/opencode/ci-apk`
   (the artifact contains `app-debug.apk`).
4. Install that downloaded APK on the tablet:
   `adb install -r /tmp/opencode/ci-apk/app-debug.apk`
5. Test on the tablet (see below), fix, and **repeat**: commit → push →
   CI → download → install → test.

The workflow lives at `.github/workflows/build-apk.yml`. If it is missing
or broken, fix and push the workflow first — do not fall back to a local
build. Offline Python/JS syntax checks (`python3 -m py_compile`,
`new Function(...)` on `bridge.js`) are allowed because they are not app
builds; anything that produces an APK must happen in CI.

## Testing on the tablet

- Test device: Samsung SM-T220 (`adb devices` shows it; accept the first
  matching `device` if the serial differs).
- Install only CI-downloaded APKs (above). Grant the AnkiDroid API
  permission through the app's UI when prompted.
- Useful checks:
  - `adb shell curl -s http://127.0.0.1:8766/health` (bridge liveness)
  - `adb logcat -d | grep -i AiHints`
  - `adb shell screencap -p /sdcard/shot.png` + OCR/pull to verify UI.
- **Never** run `pm clear` (or clear storage) on AnkiDroid
  (`com.ichi2.anki`) or any user app. Clearing AnkiDroid wipes the
  collection. If a cache must be cleared, stop the app
  (`am force-stop`) instead and ask the user first.

## Source layout and reuse

- `vendor/AI-Hints` is a git submodule of the desktop add-on. The
  companion must **reuse the add-on's own files** (materialised into
  `build/generated/aihints/` by `tools/materialize_core.py` at build
  time) instead of mirroring their logic in the Android layer.
  Pure helpers that both sides need belong in the vendor submodule
  (e.g. `mobile_sync.build_mobile_config_js`,
  `config_io.merge_config_preserving_keys`, `card_parser` cleanup
  helpers) with the desktop call sites refactored to use them too.
- To change vendor code: edit inside `vendor/AI-Hints`, run its tests
  (`just verify` in the parent runs the vendor suites against the
  materialised copy), commit in the submodule, push
  `athulkrishna2015/AI-Hints`, then bump the gitlink in this repo and
  push. Keep the submodule on the latest release tag unless a commit
  says otherwise.
- Everything is open source: read the add-on source and AnkiDroid docs
  instead of decompiling binaries. Do not use reverse-engineering/DEA
  tooling on AnkiDroid or the add-on unless the user explicitly asks.

## Parity goal

The companion should have full feature parity with the desktop add-on
and work **independently** (no desktop required) and **together with**
the add-on whenever possible: same note-block format, same tags, same
config keys, desktop-generated hints visible in the companion and
companion-generated hints visible on desktop. Known platform limits
(e.g. AnkiDroid 2.26 "New study screen" has no JS API) must degrade
gracefully and be documented in `docs/troubleshooting.md`, never
silently guess a card identity.

## Git

- Push to `origin` (`athulkrishna2015/AI-Hints-Companion`) only.
  The `fork` remote (`jifofe6294`) is not authoritative — do not push
  releases there.
- Releases: build in CI (above); attach the CI artifact APK to a
  GitHub Release on `athulkrishna2015/AI-Hints-Companion` when asked.
- No AI co-author trailers in commits. Use the repo's git identity.
