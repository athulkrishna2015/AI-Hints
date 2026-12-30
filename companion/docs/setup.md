# Setup

**Current version:** AI-Hints Companion v1.1.4. Get the signed APK from the
[companion-v1.1.4 release](https://github.com/athulkrishna2015/AI-Hints/releases/tag/companion-v1.1.4),
or tap [Add AI-Hints Companion to Obtainium](https://apps.obtainium.imranr.dev/redirect?r=obtainium://app/%7B%22id%22%3A%22dev.aihints.companion%22%2C%22url%22%3A%22https%3A%2F%2Fgithub.com%2Fathulkrishna2015%2FAI-Hints%22%2C%22author%22%3A%22athulkrishna2015%22%2C%22name%22%3A%22AI-Hints%20Companion%22%2C%22additionalSettings%22%3A%22%7B%5C%22includePrereleases%5C%22%3Afalse%2C%5C%22fallbackToOlderReleases%5C%22%3Atrue%2C%5C%22filterReleaseTitlesByRegEx%5C%22%3A%5C%22Companion%5C%22%2C%5C%22sortMethodChoice%5C%22%3A%5C%22date%5C%22%2C%5C%22versionExtractionRegEx%5C%22%3A%5C%22%5C%5C%5C%5Cd%2B%5C%5C%5C%5C.%5C%5C%5C%5Cd%2B%5C%5C%5C%5C.%5C%5C%5C%5Cd%2B%5C%22%2C%5C%22matchGroupToUse%5C%22%3A%5C%22%5C%22%2C%5C%22autoApkFilterByArch%5C%22%3Atrue%7D%22%7D) on your phone and let
[Obtainium](https://github.com/ImranR98/Obtainium) track Companion releases and install updates for you (the link is
preconfigured to ignore desktop add-on releases and pick the APK for your
phone's CPU).
The Android app source and development instructions are in this repository's
[`companion/`](../) directory.
For the desktop add-on and its template-based mobile setup, see the [AI-Hints
add-on docs](../../docs/index.md).

For updates, install a later APK signed by the same project key over the
existing Companion. Do not uninstall or clear app data as part of routine
updates; the application ID and signing key are kept stable by CI.

## Requirements

- Android 7.0 (API 24) or newer, `arm64-v8a` or `x86_64`.
- AnkiDroid with the **external API** (the "AnkiDroid API alpha"). The app uses
  AnkiDroid's `ContentProvider`, not a fork.
- An AI provider key (Gemini, OpenAI, Anthropic, OpenRouter, Ollama, …) — either
  entered in **Settings** or imported from your desktop add-on.

## 1. Enable AnkiDroid's external API

In AnkiDroid:

1. **Settings → Advanced**.
2. Enable **Allow external API access** (wording varies by version; it may be
   called "AnkiDroid API").
3. Enable the **JavaScript API** as well. The renderer talks to AnkiDroid through
   `AnkiDroidJS` (contract `0.0.3`, AnkiDroid 2.18+).
4. Leave AnkiDroid installed; do not replace it with a fork.

Without the external API switch, AnkiDroid does not expose its provider and the
app reports `AnkiDroid API unavailable`. Without the JavaScript API, the card
shows "Enable AnkiDroid's JavaScript API".

References: [AnkiDroid API](https://github.com/ankidroid/Anki-Android/wiki/AnkiDroid-API)
and [AnkiDroid JavaScript API](https://github.com/ankidroid/Anki-Android/wiki/AnkiDroid-JavaScript-API).

## 2. Install the companion app

From a checkout:

```bash
just build
just install          # adb install -r of the debug APK
```

Or install `app/build/outputs/apk/debug/app-debug.apk` manually.

## 3. Grant the database permission

Open **AI-Hints Companion → Status → Grant API access** and accept the system
dialog for AnkiDroid database access. The permission is
`com.ichi2.anki.permission.READ_WRITE_DATABASE`, a dangerous permission granted
at runtime.

On Android 13+, also allow notifications so the foreground bridge service can
show its ongoing notification.

## 4. Import your desktop configuration (optional but recommended)

The app accepts the add-on's live `meta.json` (the file that contains your
providers, keys and all 72 settings):

1. **Settings → Import meta.json**, or share/open the JSON file with the app.
2. Pick `addons/AI-Hints/addon/meta.json` from your desktop checkout.
3. The app merges it over its defaults and reports how many values changed and
   which providers now have keys.

A bare `config.json` is accepted too. See [Configuration](configuration.md) for
formats and precedence.

## 5. Install the reviewer scripts into your note types

Open **Status → Install / repair templates**. The app adds two script tags to the
question and answer templates of the selected note types:

```html
<script src="http://127.0.0.1:8766/bridge.js"></script>
<script src="http://127.0.0.1:8766/template.js"></script>
```

Notes:

- This edits the note type, which AnkiWeb treats as a schema change and triggers
  a **full sync** — exactly like the desktop add-on.
- Use **Remove templates** to restore the original question/answer formats.
- If AnkiDroid's API does not expose `models/<id>/templates`, template install
  is unavailable; update AnkiDroid to a build that supports it.

## 6. Review

Open a card in AnkiDroid. The AI-Hints panel appears on the question side; tap
**Generate** to create hints/options. On the answer side the stored data is
shown.

Touch equivalents for desktop shortcuts:

| Desktop | Touch |
| --- | --- |
| Ctrl+click an item | Long-press the item (inline edit) |
| Ctrl+click “add” | Long-press the add control |
| Alt+click the model button | Long-press the AI-Hints button, or use the inline model control |
| Open Companion | Long-press the inline JSON control |

Reviewer actions are provided inline by the template. The duplicate action
panel has been removed.

## 7. Keep the bridge alive

The bridge runs as a foreground service while enabled. On aggressive OEM
battery managers, exempt the app from battery optimisation, otherwise Android
may stop the service and AnkiDroid will show the "Companion app not running"
banner.

## Optional: AnkiConnect fallback

If the AnkiDroid API is not available (or you run AnkiDroid desktop-side via
AnkiConnectAndroid), set **Settings → Backend → AnkiConnect** and the URL
(default `http://127.0.0.1:8765`). The fallback can read notes, write fields and
generate hints, but templates, tags and in-app answering still require the
AnkiDroid API.
