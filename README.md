# AI-Hints for Anki

[![Latest release](https://img.shields.io/github/v/release/athulkrishna2015/AI-Hints?label=Latest%20release)](https://github.com/athulkrishna2015/AI-Hints/releases/latest)
[![Anki compatibility](https://img.shields.io/badge/Anki-25.x%2B-blue)](https://ankiweb.net/shared/info/2119980872)
[![License: GPL-3.0](https://img.shields.io/badge/License-GPL--3.0-blue.svg)](https://github.com/athulkrishna2015/AI-Hints/blob/master/companion/LICENSE)
[![Build Companion APK](https://github.com/athulkrishna2015/AI-Hints/actions/workflows/build-companion-apk.yml/badge.svg)](https://github.com/athulkrishna2015/AI-Hints/actions/workflows/build-companion-apk.yml)

> Generate progressive AI study hints, mnemonics, and shuffled multiple-choice options right inside your Anki cards.

**Install from AnkiWeb:** code **`2119980872`** · [Open the AnkiWeb listing](https://ankiweb.net/shared/info/2119980872)

[User Wiki](https://github.com/athulkrishna2015/AI-Hints/wiki) · [Companion app](companion/) · [Developer setup](docs/setup.md) · [Architecture](docs/architecture.md)

## Preview

<p><strong>Reviewer: hints and MCQs</strong></p>
<p><img width="420" alt="AI-Hints reviewer showing progressive hints and multiple-choice options" src="https://github.com/user-attachments/assets/b3b54ab4-fefb-44cf-85c4-3cf02b7cbe88" /></p>

<p><strong>Configuration</strong></p>
<p><img width="420" alt="AI-Hints configuration window" src="https://github.com/user-attachments/assets/90a4fea1-bd1d-4dc8-8052-218b017b6131" /></p>

<p align="center"><img width="220" alt="AI-Hints mobile card view" src="https://github.com/user-attachments/assets/1965d9f5-c353-423d-8721-c7581aecae82" /></p>

## Highlights

- Three progressive hints, an optional fourth mnemonic, and shuffled MCQs for Basic, Cloze, Image Occlusion, and custom note types.
- Multi-provider AI: free/freemium cloud services, paid APIs, and local Ollama-compatible endpoints, with automatic model/provider fallback.
- Race-safe background pre-generation plus per-card undo/redo for AI writes and manual inline edits (`Ctrl+Alt+Z` / `Ctrl+Alt+Shift+Z`).
- MathJax-friendly output using `\(...\)` and `\[...\]`, with LaTeX repair.
- CSV export can remove embedded AI-Hints data without changing your notes.
- Zero-addon mobile rendering for AnkiDroid, AnkiMobile, and AnkiWeb using synced card templates.
- Review-time controls for reveal, rating, editing, adding, and deleting hints or options.
- Batch generation, resumable queues, incremental scans, and stale-cloze cleanup.

## Quick Start

1. In Anki Desktop, open **Tools → Add-ons → Get Add-ons**, enter **`2119980872`**, and restart Anki.
2. Open **Tools → Add-ons → AI-Hints → Config**, add an API key, and save. See the Wiki's [Providers & API Keys](https://github.com/athulkrishna2015/AI-Hints/wiki/Providers-and-API-Keys) for Gemini, Groq, OpenRouter, Ollama, and other options.
3. Review a card and generate hints/MCQs, or enable background pre-generation in the settings.

## Mobile

On desktop, open **Config → Mobile Support → One-Click Install: Setup All Note Types**, then sync your PC and mobile device. The synced renderer displays generated content without a mobile add-on.

See the Wiki's [Mobile Support](https://github.com/athulkrishna2015/AI-Hints/wiki/Mobile-Support) for AnkiMobile tap-zone setup, AnkiWeb behavior, and clean removal. For on-device generation and native AnkiDroid integration, see [AI-Hints Companion](companion/) — tap [Add AI-Hints Companion to Obtainium](https://apps.obtainium.imranr.dev/redirect?r=obtainium://app/%7B%22id%22%3A%22dev.aihints.companion%22%2C%22url%22%3A%22https%3A%2F%2Fgithub.com%2Fathulkrishna2015%2FAI-Hints%22%2C%22author%22%3A%22athulkrishna2015%22%2C%22name%22%3A%22AI-Hints%20Companion%22%2C%22additionalSettings%22%3A%22%7B%5C%22includePrereleases%5C%22%3Afalse%2C%5C%22fallbackToOlderReleases%5C%22%3Atrue%2C%5C%22filterReleaseTitlesByRegEx%5C%22%3A%5C%22Companion%5C%22%2C%5C%22sortMethodChoice%5C%22%3A%5C%22date%5C%22%2C%5C%22versionExtractionRegEx%5C%22%3A%5C%22%5C%5C%5C%5Cd%2B%5C%5C%5C%5C.%5C%5C%5C%5Cd%2B%5C%5C%5C%5C.%5C%5C%5C%5Cd%2B%5C%22%2C%5C%22matchGroupToUse%5C%22%3A%5C%22%5C%22%2C%5C%22autoApkFilterByArch%5C%22%3Atrue%7D%22%7D) on your phone to track its APK releases and get updates automatically, or get it on [F-Droid](https://f-droid.org/packages/dev.aihints.companion/).

## Related Tools

- [AI-Hints Companion](companion/) — Android app for AnkiDroid with shared AI-Hints functionality.
- [Remove-Clozes](https://github.com/athulkrishna2015/Remove-Clozes-Cursor-aware-cloze-remover) — cursor-aware cloze removal that can clean up stale AI hints.

## Documentation

- **Users:** [GitHub Wiki](https://github.com/athulkrishna2015/AI-Hints/wiki) for provider setup, fallback behavior, mobile support, shortcuts, storage, MathJax, and troubleshooting.
- **Contributors:** [`docs/setup.md`](docs/setup.md) for development, testing, CI, and AnkiWeb releases; [`docs/architecture.md`](docs/architecture.md) for modules and Anki integration constraints.
- **Release history:** [`changelog.md`](changelog.md).

## License

The desktop add-on is MIT licensed. The [AI-Hints Companion](companion/) Android app is licensed under the [GNU General Public License v3.0 or later](companion/LICENSE) (GPL-3.0-or-later) from v1.1.6 onward; earlier Companion releases remain MIT.
