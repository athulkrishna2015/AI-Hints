# AI-Hints Companion changelog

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
