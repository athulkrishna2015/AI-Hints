# AI-Hints Companion changelog

## v1.1.12 (2027-01-02) — versionCode 19

### Fixed
- **Security: bridge authentication.** The local bridge (`127.0.0.1:8766`) previously trusted `Origin: null`, which any website can produce with a sandboxed iframe — a web page open in the phone browser could read and change stored hints and reinstall card templates while the bridge ran. Every bridge request except the two script files now requires a per-install random secret embedded in the card-template script URL, POSTs must send `Content-Type: application/json`, and template installation is no longer reachable over HTTP at all (app-only, behind the in-app confirmation). Existing templates are updated automatically when the bridge starts after upgrading; if hints stop appearing, use **Install / repair** in the app once. Reported privately by FearMikey — thank you.

### Install and update
- Download `AI-Hints-Companion-v1.1.12-arm64-v8a.apk` from the [AI-Hints Companion v1.1.12 release](https://github.com/athulkrishna2015/AI-Hints/releases/tag/companion-v1.1.12) for phones/tablets (`-x86_64.apk` is for emulators/Chromebooks, `-universal.apk` contains both and installs anywhere). It is signed with the existing project key and updates earlier Companion versions in place.

## v1.1.11 (2027-01-01) — versionCode 18

### Changed
- **Store metadata**: the fastlane metadata (description, screenshots) moved from `companion/fastlane/` to `companion/app/fastlane/`, where F-Droid looks for it given the recipe's `subdir: companion/app` — the F-Droid listing will now show the description and screenshots. No behavior changes.

### Install and update
- Download `AI-Hints-Companion-v1.1.11-arm64-v8a.apk` from the [AI-Hints Companion v1.1.11 release](https://github.com/athulkrishna2015/AI-Hints/releases/tag/companion-v1.1.11) for phones/tablets (`-x86_64.apk` is for emulators/Chromebooks, `-universal.apk` contains both and installs anywhere). It is signed with the existing project key and updates earlier Companion versions in place.

## v1.1.10 (2027-01-01) — versionCode 17

### Changed
- **Build**: the release APK no longer embeds AGP dependency metadata in its signing block, which F-Droid's reproducible-build check rejects — F-Droid can now verify and publish the signed release APK. No behavior changes.

### Install and update
- Download `AI-Hints-Companion-v1.1.10-arm64-v8a.apk` from the [AI-Hints Companion v1.1.10 release](https://github.com/athulkrishna2015/AI-Hints/releases/tag/companion-v1.1.10) for phones/tablets (`-x86_64.apk` is for emulators/Chromebooks, `-universal.apk` contains both and installs anywhere). It is signed with the existing project key and updates earlier Companion versions in place.

## v1.1.9 (2027-01-01) — versionCode 16

### Changed
- **Build**: Chaquopy's `assets/chaquopy/build.json` is now written with sorted keys, making the APK reproducible — F-Droid can verify the signed release APK byte-for-byte against its own rebuild from source. No behavior changes.

### Install and update
- Download `AI-Hints-Companion-v1.1.9-arm64-v8a.apk` from the [AI-Hints Companion v1.1.9 release](https://github.com/athulkrishna2015/AI-Hints/releases/tag/companion-v1.1.9) for phones/tablets (`-x86_64.apk` is for emulators/Chromebooks, `-universal.apk` contains both and installs anywhere). It is signed with the existing project key and updates earlier Companion versions in place.

## v1.1.8 (2027-01-01) — versionCode 15

### Fixed
- **Card detection in AnkiDroid:** the bridge now finds AnkiDroid's JavaScript API reliably and matches multi-line card fronts, so hints attach to the right card more often.
- **No background polling:** network availability now comes from Android's ConnectivityManager instead of periodic external probes.
- **Clearer provider errors:** authentication failures and cooldown pauses now show the HTTP status and how to retry instead of a generic "no usable hints" message.
- **Support dialog:** the Ko-fi button is native and opens in your browser; no third-party scripts or fonts are loaded in the app.
- **Install / repair** now asks for confirmation before modifying all note types.

### Install and update
- Download `AI-Hints-Companion-v1.1.8-arm64-v8a.apk` from the [AI-Hints Companion v1.1.8 release](https://github.com/athulkrishna2015/AI-Hints/releases/tag/companion-v1.1.8) for phones/tablets (`-x86_64.apk` is for emulators/Chromebooks, `-universal.apk` contains both and installs anywhere). It is signed with the existing project key and updates earlier Companion versions in place.

## v1.1.7 (2027-01-01) — versionCode 14

### Changed
- **Build**: Chaquopy is now resolved from Maven Central instead of the Chaquopy Maven repository, as required for the official F-Droid build. No behavior changes.

### Install and update
- Download `AI-Hints-Companion-v1.1.7-arm64-v8a.apk` from the [AI-Hints Companion v1.1.7 release](https://github.com/athulkrishna2015/AI-Hints/releases/tag/companion-v1.1.7) for phones/tablets (`-x86_64.apk` is for emulators/Chromebooks, `-universal.apk` contains both and installs anywhere). It is signed with the existing project key and updates earlier Companion versions in place.

## v1.1.6 (2027-01-01) — versionCode 13

### Changed
- **Licensing**: Companion is now licensed under GPL-3.0-or-later (earlier releases remain MIT; the desktop add-on stays MIT), with F-Droid listing metadata added in preparation for official F-Droid publication. No behavior changes.

### Install and update
- Download `AI-Hints-Companion-v1.1.6-arm64-v8a.apk` from the [AI-Hints Companion v1.1.6 release](https://github.com/athulkrishna2015/AI-Hints/releases/tag/companion-v1.1.6) for phones/tablets (`-x86_64.apk` is for emulators/Chromebooks, `-universal.apk` contains both and installs anywhere). It is signed with the existing project key and updates earlier Companion versions in place.

## v1.1.5 (2026-12-31) — versionCode 12

### Fixed
- **Bridge security:** the local bridge now rejects oversized or malformed requests, only answers loopback hosts, caps concurrent event streams, and cleartext traffic is allowed only for localhost.
- **Service reliability:** start/stop races and background-start crashes in the bridge service are fixed; the reviewer bridge reconnects with backoff and survives page restores.
- **Card data safety:** nested-HTML hint blocks parse fully, cancelled generation no longer writes, corrupt config is backed up before fallback, and tag/field updates are sanitized.
- **App UI:** confirmation before clearing logs or resetting settings, log sharing via file provider, Raw JSON edits survive background refreshes, and provider-test errors surface in the Models dialog.

### Install and update
- Download `AI-Hints-Companion-v1.1.5-arm64-v8a.apk` from the [AI-Hints Companion v1.1.5 release](https://github.com/athulkrishna2015/AI-Hints/releases/tag/companion-v1.1.5) for phones/tablets (`-x86_64.apk` is for emulators/Chromebooks, `-universal.apk` contains both and installs anywhere). It is signed with the existing project key and updates earlier Companion versions in place.

## v1.1.4 (2026-12-30) — versionCode 11

### Changed
- **Smaller per-CPU release APKs:** releases now ship separate R8-shrunk APKs per CPU architecture instead of one combined debug-style APK, dropping the download from ~51 MB to ~22 MB. No feature changes.

### Install and update
- Download `AI-Hints-Companion-v1.1.4-arm64-v8a.apk` from the [AI-Hints Companion v1.1.4 release](https://github.com/athulkrishna2015/AI-Hints/releases/tag/companion-v1.1.4) for phones/tablets (`-x86_64.apk` is for emulators/Chromebooks, `-universal.apk` contains both and installs anywhere). It is signed with the existing project key and updates earlier Companion versions in place.

## v1.1.3 (2026-12-30) — versionCode 10

### Fixed
- **Bridge payload validation:** malformed JSON field types are rejected immediately with HTTP 400 before reaching the Python core. Resolve text/deck/note type must be strings, ordinals must be non-negative whole numbers, and identifiers and state fields are type-checked.

### Install and update
- Download `AI-Hints-Companion-v1.1.3.apk` from the [AI-Hints Companion v1.1.3 release](https://github.com/athulkrishna2015/AI-Hints/releases/tag/companion-v1.1.3). It is signed with the existing project key and updates earlier Companion versions in place.

## v1.1.2 (2026-12-30) — versionCode 9

### Fixed
- **Card-ID resolution on the new study screen:** the card-identity bridge path (`/card_identity`) is reconnected to the AnkiDroid backend, skipped cards no longer show a card-ID warning, and short numeric cards resolve without multi-second stalls.
- **Bridge robustness:** malformed request bodies now return HTTP 400 instead of 500, malformed commands report a clear “bad command” error, and unscoped short-token searches are bounded instead of scanning the whole collection.
- **Tap handling in the reviewer:** control buttons and hint/option items are tap-shielded so taps activate them reliably while swipes still pass through as reviewer gestures.

### Install and update
- Download `AI-Hints-Companion-v1.1.2.apk` from the [AI-Hints Companion v1.1.2 release](https://github.com/athulkrishna2015/AI-Hints/releases/tag/companion-v1.1.2). It is signed with the existing project key and updates earlier Companion versions in place.

## v1.1.1 (2026-12-29) — versionCode 8

### Added
- **Logs tab tools:** search, All/Errors/Warnings filter, and Copy/Export/Share buttons for the currently filtered lines. Log text is selectable for copy-paste.

### Fixed
- **Raw JSON crash:** the Settings Raw JSON editor is now height-bounded and scrolls internally instead of crashing the app; config save errors surface as an error state instead of a crash.
- **Cards tab:** removed the obsolete "In-reviewer controls" card.
- **Tap vs swipe in AnkiDroid:** reviewer buttons and hint/option items are now `tappable`, so taps trigger the button/selection instead of an AnkiDroid tap gesture, while swipes starting on them still register as reviewer gestures.
- **Cross-card data bleed:** data or events belonging to a different card (e.g. a generation finishing after next-card/undo) are no longer rendered on the current card.

### Install and update
- Download `AI-Hints-Companion-v1.1.1.apk` from the [AI-Hints Companion v1.1.1 release](https://github.com/athulkrishna2015/AI-Hints/releases/tag/companion-v1.1.1). It is signed with the existing project key and updates earlier Companion versions in place.

## v1.1.0 (2026-12-28) — versionCode 7

### Added
- **Material 3 Expressive redesign:** dynamic Material You color with a cobalt/teal/amber fallback palette, expressive hero cards, metric tiles and chips, spring-animated controls, redesigned Status, Cards, Batch, Settings and Logs screens, and edge-to-edge layout.

### Fixed
- **AnkiDroid reviewer controls:** Companion controls now use compact emoji buttons on a single-line bar, with extra controls available on the answer side.
- **Swipe gestures:** hints, options and controls no longer block AnkiDroid swipe gestures.
- **Next-card loading:** fixed intermittent failures to load the next card's content, including cloze ordinal handling on the new study screen.

### Install and update
- Download `AI-Hints-Companion-v1.1.0.apk` from the [AI-Hints Companion v1.1.0 release](https://github.com/athulkrishna2015/AI-Hints/releases/tag/companion-v1.1.0). It is signed with the existing project key and updates earlier Companion versions in place.

## v1.0.4 (2026-12-28) — versionCode 6

### Fixed
- **Non-English cards resolve on the new study screen:** bridge request bodies are now decoded as UTF-8, so card text in any language (e.g. Malayalam) matches correctly instead of failing with “could not get this card's ID”. Cloze cards resolve even when the displayed ordinal is unavailable, and live controls (Regenerate, Clear, Refresh) appear.
- **Signing:** every CI build, not just versioned ones, is signed with the persistent project key, so updates always install in place.

### Install and update
- Download `AI-Hints-Companion-v1.0.4.apk` from the [AI-Hints Companion v1.0.4 release](https://github.com/athulkrishna2015/AI-Hints/releases/tag/companion-v1.0.4). It is signed with the existing project key and updates earlier Companion versions in place.

## v1.0.3 (2026-12-27) — versionCode 5

### Fixed
- Companion-installed mobile templates now fall back to the synced renderer when the Companion bridge is stopped, keeping the standalone hint, options, and JSON controls available.

### Install and update
- Download `AI-Hints-Companion-v1.0.3.apk` from the [AI-Hints v11.0.2 release](https://github.com/athulkrishna2015/AI-Hints/releases/tag/v11.0.2). It is signed with the existing project key and updates earlier Companion versions in place.

## v1.0.2 (2026-12-27) — versionCode 4

### Fixed
- AnkiDroid cards keep the default hint, options, and JSON controls visible if the Companion bridge is unavailable, using compact emoji labels suited to small screens.

### Install and update
- Download `AI-Hints-Companion-v1.0.2.apk` from the [AI-Hints v11.0.1 release](https://github.com/athulkrishna2015/AI-Hints/releases/tag/v11.0.1). It is signed with the existing project key and updates earlier Companion versions in place.

## v1.0.1 (2026-12-27) — versionCode 3

### Fixed
- Support popup UPI, Bitcoin, and Ethereum QR images now fill the available width to improve scanability on tablets and phones.
- AnkiDroid keeps its default hint, options, and JSON controls visible when the local Companion bridge is unavailable, using compact emoji labels for the small screen.

### Install and update
- Download `AI-Hints-Companion-v1.0.1.apk` from the [AI-Hints v11.0.0 release](https://github.com/athulkrishna2015/AI-Hints/releases/tag/v11.0.0). It is signed with the existing project key and updates v1.0.0 in place.

## v1.0.0 (2026-12-27) — versionCode 2

First versioned release of the AI-Hints Companion for AnkiDroid.

### Added
- Signed Android APK built from the canonical AI-Hints repository and shared add-on core.
- Support popup with Ko-fi widget and UPI, Bitcoin, and Ethereum QR codes.
- Copyable UPI, Bitcoin, and Ethereum payment addresses alongside the QR codes.

### Fixed
- JSON imports launched from external file managers use readable content URIs.
- Reviewer long-press actions are restricted to AI-Hints controls so ordinary card text selection remains available.

### Upgrade notes
- This is the first versioned Companion release. Install it once; subsequent APKs signed with the same project key can update in place.

### Install and update
- Download `AI-Hints-Companion-v1.0.0.apk` from the [v1.0.0 GitHub release](https://github.com/athulkrishna2015/AI-Hints/releases/tag/companion-v1.0.0).
- Later releases use the same signing key and package ID, so supported updates install in place. Keep the signing key unchanged.

### Documentation
- [Companion guide](README.md)
- [AI-Hints add-on docs index](../docs/index.md)
