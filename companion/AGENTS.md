# AI-Hints Companion — agent instructions

Android companion for the AI-Hints Anki add-on. See `README.md` and `docs/`
for architecture, bridge protocol, configuration, and troubleshooting.

## Builds: CI ONLY — never build locally

**Do not run `./gradlew` (or `just build` / `just install`) on the dev
machine. Ever.** Local Gradle builds are forbidden for this repo.

Every build goes through GitHub Actions:

1. Commit and push to the canonical AI-Hints `origin`.
2. Wait for the **Build APK** workflow:
   `gh run watch` (or `gh run list --limit 1`).
3. Download the APK artifact from the successful run:
   `gh run download <run-id> -n app-debug -D /tmp/opencode/ci-apk`
   (the artifact contains `app-debug.apk`).
4. Install that downloaded APK on the tablet:
   `adb install -r /tmp/opencode/ci-apk/app-debug.apk`
5. Test on the tablet (see below), fix, and **repeat**: commit → push →
   CI → download → install → test.

### Build/test is not a release

- A user request to build, install, or test authorizes only a CI APK build and
  the requested device test. It does **not** authorize publishing a release.
- Never dispatch the `Release` workflow, create or publish a GitHub release,
  upload to AnkiWeb, or attach release assets unless the user separately gives
  explicit release permission for that version.
- Explicit release permission also authorizes the release-version and
  changelog edits required by the repository release workflow, plus its
  required version-tag commit/push. Do not change application behavior in
  that release-preparation commit.
- Keep the APK as a CI artifact for testing until that explicit permission is
  given. Do not treat a successful Build Companion APK workflow as a release.
- Every distributable/debug APK, including default-version and versioned builds,
  must use the persistent CI signing key. Never allow a CI APK to silently fall
  back to Android's per-machine debug keystore; it will not update the installed
  app. Verify the artifact's signer before sharing it as an update.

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

- The Companion lives under `companion/` in the AI-Hints repository. It must
  **reuse the add-on's own files** (materialised from the parent `addon/`
  into `build/generated/aihints/` by `tools/materialize_core.py` at build
  time) instead of mirroring their logic in the Android layer.
  Pure helpers that both sides need belong in the shared add-on source
  (e.g. `mobile_sync.build_mobile_config_js`,
  `config_io.merge_config_preserving_keys`, `card_parser` cleanup
  helpers) with the desktop call sites refactored to use them too.
- To change shared code, edit the parent add-on source and keep desktop and
  Android behaviour in sync. `just verify` runs the add-on suites against the
  materialised copy. Keep Android changes under `companion/`.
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

- Push to the canonical AI-Hints `origin` only.
- Releases: build in CI (above); attach the CI artifact APK to a
  GitHub Release on `athulkrishna2015/AI-Hints` when asked.
- No AI co-author trailers in commits. Use the repo's git identity.

## Reproducible builds (F-Droid) — invariants

Companion is reproducibly built for F-Droid (see `docs/development.md`):
F-Droid rebuilds from source and publishes the developer-signed universal
APK from GitHub releases if it matches byte-for-byte. Do not break this:

- Keep `tools/sort_chaquopy_build_json.py` and its Gradle hooks (Chaquopy
  build.json key order is filesystem-dependent otherwise).
- Keep `dependenciesInfo { includeInApk = false; includeInBundle = false }`
  in the release build type (dependency-metadata signing block = check-apk
  failure).
- Universal asset name stays `AI-Hints-Companion-v<version>-universal.apk`
  under tag `companion-v<version>`; version defaults in
  `app/build.gradle.kts` in sync with the tag; build-tools pinned.
- Signing cert SHA-256 `35fea4ed4223ccd7c62e90262c5eb2cd957d980eb5adf6f48667c6e785154c65`
  (`AllowedAPKSigningKeys` in the fdroiddata recipe; draft in
  `../fdroid/dev.aihints.companion.yml` — keep it in sync with the MR).
- After pushing recipe changes, watch the fdroiddata pipeline to a terminal
  state before reporting done.
