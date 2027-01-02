# AI-Hints Companion

**Current release: v1.1.12**

<a href="https://f-droid.org/packages/dev.aihints.companion/"><img src="https://f-droid.org/badge/get-it-on.png" alt="Get it on F-Droid" height="48"></a>
<a href="https://apps.obtainium.imranr.dev/redirect?r=obtainium://app/%7B%22id%22%3A%22dev.aihints.companion%22%2C%22url%22%3A%22https%3A%2F%2Fgithub.com%2Fathulkrishna2015%2FAI-Hints%22%2C%22author%22%3A%22athulkrishna2015%22%2C%22name%22%3A%22AI-Hints%20Companion%22%2C%22additionalSettings%22%3A%22%7B%5C%22includePrereleases%5C%22%3Afalse%2C%5C%22fallbackToOlderReleases%5C%22%3Atrue%2C%5C%22filterReleaseTitlesByRegEx%5C%22%3A%5C%22Companion%5C%22%2C%5C%22sortMethodChoice%5C%22%3A%5C%22date%5C%22%2C%5C%22versionExtractionRegEx%5C%22%3A%5C%22%5C%5C%5C%5Cd%2B%5C%5C%5C%5C.%5C%5C%5C%5Cd%2B%5C%5C%5C%5C.%5C%5C%5C%5Cd%2B%5C%22%2C%5C%22matchGroupToUse%5C%22%3A%5C%22%5C%22%2C%5C%22autoApkFilterByArch%5C%22%3Atrue%7D%22%7D"><img src="assets/badge_obtainium.png" alt="Get AI-Hints Companion on Obtainium" height="48"></a>

Tap the badge on your phone to add AI-Hints Companion to [Obtainium](https://github.com/ImranR98/Obtainium): it tracks
this repository's Companion releases (the link is preconfigured to ignore
desktop add-on releases), notifies you of new versions, and installs
updates, picking the APK for your phone's CPU. Or download the signed APK
manually from the
[companion-v1.1.12 release](https://github.com/athulkrishna2015/AI-Hints/releases/tag/companion-v1.1.12)
(`arm64-v8a` for most phones, `x86_64` for emulators/Chromebooks, or
`universal`).

The Companion complements rather than replaces the [AI-Hints desktop add-on](../README.md).
Both use the shared `addon/` core and reviewer renderer. For template-based
mobile support that does not require the Companion app, see the add-on's
[Mobile Support guide](../docs/mobile-setup.md).

Android companion project, kept under the AI-Hints repository so the add-on
core/renderer and Android adapter can evolve together. The app's existing Git
history remains intact in this repository.

The Companion source now lives in this repository's [`companion/`](./) directory;
current APKs are published from the [AI-Hints releases page](https://github.com/athulkrishna2015/AI-Hints/releases).

An Android companion app that runs the [AI-Hints](https://github.com/athulkrishna2015/AI-Hints)
reviewer experience alongside AnkiDroid — without forking either app.

AnkiDroid renders the card; the companion app serves the add-on's own renderer
and AI engine over a loopback HTTP bridge and talks to AnkiDroid through its
external ContentProvider API.

## Screenshots

Captured programmatically in GitHub Actions CI with Roborazzi (Android 14,
Material 3 Expressive UI). The Support dialog images together show the complete
optional support popup, including its UPI, Bitcoin, and Ethereum QR codes.

### Status

![AI-Hints Companion status screen](screenshots/companion-status.png)

### Cards

![AI-Hints Companion cards browser screen](screenshots/companion-cards.png)

### Batch

![AI-Hints Companion batch generation screen](screenshots/companion-batch.png)

### Settings

![AI-Hints Companion settings screen](screenshots/companion-settings.png)

### Logs

![AI-Hints Companion logs screen](screenshots/companion-logs.png)

### Support and QR codes

![Support dialog with Ko-fi, UPI QR code, and Bitcoin QR code](screenshots/companion-support-top.png)

![Support dialog with Bitcoin and Ethereum QR codes and payment addresses](screenshots/companion-support-bottom.png)

## How it fits together

```
AnkiDroid card WebView
  ├─ <script src="http://127.0.0.1:8766/bridge.js">    (hand-written glue)
  ├─ <script src="http://127.0.0.1:8766/template.js">  (add-on renderer, verbatim)
  └─ fetch/POST /state, /cmd, /events                   (loopback only)

AI-Hints Companion (foreground service)
  ├─ NanoHTTPD on 127.0.0.1:8766
  ├─ Chaquopy → aihints_android (app layer) → ai_hints_core (add-on core)
  └─ ContentProvider → AnkiDroid notes / models / templates / scheduler
```

- The renderer and core are **never forked**. They are materialised from the
  parent repository's `addon/` source at build time into `build/generated/aihints/`.
- The renderer is delivered by the bridge rather than installed into collection
  media, so a renderer change only needs a new APK — no AnkiWeb media sync.
- Card templates get two script tags. Installing them changes the note type,
  which triggers a full AnkiWeb sync, exactly like the desktop add-on.

## Documentation

The Companion's existing Git history is preserved in this repository.

- [Setup](docs/setup.md) — AnkiDroid API, install, permissions, first card
- [Architecture](docs/architecture.md) — Components, data flow, security, undo
- [Bridge protocol](docs/bridge-protocol.md) — HTTP/SSE endpoints, commands, JS API
- [Configuration](docs/configuration.md) — `meta.json` import, API keys, batch
- [Updating shared code](docs/updating-the-addon.md) — Shared source, verify, CI
- [Troubleshooting](docs/troubleshooting.md) — Symptoms and fixes
- [Development](docs/development.md) — Toolchain, layout, adding commands
- [Changelog](CHANGELOG.md) — Companion release history and upgrade notes

For broader add-on configuration, feature, data, and storage documentation,
start at the [AI-Hints add-on documentation index](../docs/index.md). Companion
specific setup and operational docs are linked above.

## Requirements

- JDK 17–21 (`mise` supplies 21 here)
- Android SDK platform 34 + build-tools 34.0.0
- CPython 3.8–3.13 for Chaquopy (`uv python find 3.11`)
- `just` (optional but used below)

## Release and versioning

The current app release is **v1.1.12** (Android `versionCode` 19). Install or
update from the [signed companion-v1.1.12 release](https://github.com/athulkrishna2015/AI-Hints/releases/tag/companion-v1.1.12),
or track Companion releases automatically with the Obtainium badge at the
top of this README.
Future versioned releases use tags named `companion-v<version>`; CI builds the
APK with the tag's version, signs with the persistent project key, and attaches
the APK and `SHA256SUMS` to the existing GitHub release. The rolling
`companion-latest` release carries the latest signed CI APK and checksum; use
the versioned release for stable downloads. Never replace or
delete a published versioned release. See [development and release details](docs/development.md).

To prepare a new release, dispatch **Build Companion APK** from `master` with
**Prepare a new Companion draft release** enabled and the `release_version` and
`release_version_code` values. CI validates the values against the committed
app, runs the shared-core checks, builds and signs the APK, then opens a draft
versioned release. Review its assets and notes and publish the draft to approve
the release. Published releases are immutable; the signing key must remain
stable for in-place updates.

## First checkout

```bash
git clone <AI-Hints repo>
cd AI-Hints/companion
just build              # ./gradlew :app:assembleDebug
just install            # adb install of the debug build
```

Shared core code is in the parent repository's `addon/` directory.

## Updating shared add-on code

```bash
git pull --ff-only origin master
just sync                                  # optional: refresh IDE view
just verify                                # run the add-on's core test suites
just build
```

That is the whole update loop. `app/build.gradle.kts` runs
`tools/materialize_core.py` on every build, so the APK always contains the
parent add-on's exact `ai_client.py`, `card_parser.py`, renderer, providers and
defaults.

## Using the app

Open **Support** in the top app bar to view the Ko-fi support widget and the
UPI, Bitcoin, and Ethereum QR codes. The dialog is optional; normal app
features do not depend on opening it.

1. Install and open AnkiDroid. In **Settings → Advanced**, enable
   **Allow external API access** (the AnkiDroid API alpha).
2. Open AI-Hints Companion → **Status → Grant API access**, then allow the
   AnkiDroid database permission.
3. **Install / repair** templates for the note types you want.
4. Import your desktop configuration: **Import meta.json** and pick
   `addons/AI-Hints/addon/meta.json` (or share the file to the app). API keys
   and all 72 add-on settings are imported; values never leave the device.
5. Start the bridge (it runs as a foreground service) and review in AnkiDroid.

If the AnkiDroid API is unavailable, the app falls back to AnkiConnectAndroid
for generation and note-field writes. Templates, tags and in-app answering need
the AnkiDroid API.

### Touch gestures

The desktop add-on uses Ctrl+click to edit/add items and Alt+click to open the
model picker. On touch, **long-press** synthesizes those gestures.

Reviewer actions stay inline; long-press the inline **JSON** control to open
the Companion app. The duplicate action panel is removed.

| Action | Equivalent on desktop |
| --- | --- |
| Generate / Regenerate / Stop | Inline controls, Ctrl+Alt+G |
| Model… | Alt+click Generate or use the inline model control |
| Hints / Options | Inline Show Hint / Show Options controls |
| Refresh | Inline Refresh control |
| Skip / Unskip | Inline Skip AI control (and browser Unskip) |
| Clear | Inline Clear control |
| Undo / Redo | Ctrl+Alt+Z / Ctrl+Alt+Y |
| Open Companion | Long-press the inline JSON control |

### Collection actions

The **Cards** tab covers what the desktop browser and deck context menus do:
search with Anki query syntax, then generate (batch), skip, unskip or clear
every matching card. **Batch** adds pause/resume/cancel and provider/model
overrides. The **Status** tab installs or removes templates per note type and
can stop all AI work at once.

## Project layout

```
app/src/main/java/dev/aihints/companion/   Kotlin: bridge, backends, service, Compose UI
app/src/main/python/aihints_android/       Python app layer (engine, templates, store)
app/src/main/assets/ai_hints_bridge.js     Reviewer glue (hand-written)
build/generated/aihints/                   core, renderer, schema (never committed)
tools/materialize_core.py                  parent addon/ → generated tree
tools/gen_schema.py                        config.json + docs → settings schema
tools/verify_core.py                       add-on test suites against the generated copy
```

## Security notes

- The bridge binds to `127.0.0.1` only and rejects requests from non-loopback
  `Origin`s. The bind is the real boundary; the Origin check is defence in depth.
- API keys live in the app's private data directory and are never written to
  logs. They are not bundled in the APK.
- The bridge is a foreground service so AnkiDroid can reach it while reviewing.

## License

GNU General Public License v3.0 or later (GPL-3.0-or-later), from v1.1.7
onward; earlier releases remain MIT. The AI-Hints core and reviewer
renderer are shared from the parent add-on (MIT); see [LICENSE](LICENSE)
and [THIRD-PARTY.md](THIRD-PARTY.md).
