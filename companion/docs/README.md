# AI-Hints Companion documentation

This Android project is maintained under the AI-Hints repository in
`companion/`; its source history was imported without rewriting commits.

The former standalone Companion repository is archived. Use this in-repository
`companion/` project and the [AI-Hints releases page](https://github.com/athulkrishna2015/AI-Hints/releases)
for current source and APK downloads.

AI-Hints Companion brings the [AI-Hints](https://github.com/athulkrishna2015/AI-Hints)
Anki add-on to Android. It runs next to **unmodified AnkiDroid** and reuses the
add-on's own AI client, card parser and reviewer renderer.

The current signed Companion app is **v1.1.4**. Download it from the
[companion-v1.1.4 GitHub release](https://github.com/athulkrishna2015/AI-Hints/releases/tag/companion-v1.1.4),
or tap [Add AI-Hints Companion to Obtainium](https://apps.obtainium.imranr.dev/redirect?r=obtainium://app/%7B%22id%22%3A%22dev.aihints.companion%22%2C%22url%22%3A%22https%3A%2F%2Fgithub.com%2Fathulkrishna2015%2FAI-Hints%22%2C%22author%22%3A%22athulkrishna2015%22%2C%22name%22%3A%22AI-Hints%20Companion%22%2C%22additionalSettings%22%3A%22%7B%5C%22includePrereleases%5C%22%3Afalse%2C%5C%22fallbackToOlderReleases%5C%22%3Atrue%2C%5C%22filterReleaseTitlesByRegEx%5C%22%3A%5C%22Companion%5C%22%2C%5C%22sortMethodChoice%5C%22%3A%5C%22date%5C%22%2C%5C%22versionExtractionRegEx%5C%22%3A%5C%22%5C%5C%5C%5Cd%2B%5C%5C%5C%5C.%5C%5C%5C%5Cd%2B%5C%5C%5C%5C.%5C%5C%5C%5Cd%2B%5C%22%2C%5C%22matchGroupToUse%5C%22%3A%5C%22%5C%22%2C%5C%22autoApkFilterByArch%5C%22%3Atrue%7D%22%7D) on your phone to track
Companion releases and get updates automatically.
For the desktop add-on, template-based mobile support, and its complete
configuration/data guides, start at the [AI-Hints documentation index](../../docs/index.md).

| Document | Read it when |
| --- | --- |
| [Setup](setup.md) | Installing the app and getting the first card working |
| [Architecture](architecture.md) | Understanding how the pieces fit together |
| [Bridge protocol](bridge-protocol.md) | Working on the renderer, bridge or automation |
| [Configuration](configuration.md) | Importing `meta.json`, API keys, batch runs |
| [Updating the add-on](updating-the-addon.md) | Porting a new AI-Hints release into the app |
| [Troubleshooting](troubleshooting.md) | Something is unavailable, empty or not rendering |
| [Development](development.md) | Building, testing and changing the app |
| [Changelog](../CHANGELOG.md) | Companion version history and upgrade notes |

## The short version

```text
AnkiDroid card WebView
  ├─ bridge.js      (this app, hand-written glue)
  ├─ template.js    (AI-Hints renderer, verbatim)
  └─ HTTP/SSE → 127.0.0.1:8766

AI-Hints Companion foreground service
  ├─ NanoHTTPD bridge
  ├─ Chaquopy: aihints_android → ai_hints_core
  └─ AnkiDroid ContentProvider (or AnkiConnect fallback)
```

- Shared add-on source lives in the parent `addon/` directory; Gradle
  materialises Android-compatible files into `build/generated/aihints/`.
- AnkiDroid stays stock. The app only needs its external API permission.
- The optional **Support** popup shows the Ko-fi widget and bundled UPI,
  Bitcoin, and Ethereum QR codes; it is not required for app operation.
- The renderer is served over loopback, so renderer fixes ship with an APK and
  do not require an AnkiWeb media sync.
