# AI-Hints Companion documentation

This Android project is maintained under the AI-Hints repository in
`companion/`; its source history was imported without rewriting commits.

The former standalone Companion repository is archived. Use this in-repository
`companion/` project and the [AI-Hints releases page](https://github.com/athulkrishna2015/AI-Hints/releases)
for current source and APK downloads.

AI-Hints Companion brings the [AI-Hints](https://github.com/athulkrishna2015/AI-Hints)
Anki add-on to Android. It runs next to **unmodified AnkiDroid** and reuses the
add-on's own AI client, card parser and reviewer renderer.

The current signed Companion app is **v1.0.0**. Download it from the
[versioned AI-Hints GitHub release](https://github.com/athulkrishna2015/AI-Hints/releases/tag/companion-v1.0.0).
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
