# AI-Hints Anki Add-on

The Android [AI-Hints Companion](companion/README.md) is maintained alongside this add-on in [`companion/`](companion/). Its existing commit history was imported without rewriting commits; it now builds against the shared add-on source here.

[![ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/D1D01W6NQT)

AI-Hints is a powerful Anki add-on that uses Artificial Intelligence to generate helpful hints or multiple-choice options for your flashcards during review. It helps simulate real exam conditions by including the correct answer alongside plausible distractors even for open-ended cards.

Install from [AnkiWeb](https://ankiweb.net/shared/info/2119980872). The Android
[AI-Hints Companion](companion/README.md) is maintained in this repository and
shares the add-on's portable core and reviewer renderer. Its prior Git history
was merged without rewriting existing commits; download its latest debug APK
from the [AI-Hints repository's GitHub Releases](https://github.com/athulkrishna2015/AI-Hints/releases).

**AI-Hints Companion v1.0.0:** Download the signed
[Android APK](https://github.com/athulkrishna2015/AI-Hints/releases/tag/companion-v1.0.0).
The Companion requires AnkiDroid and is a separate app; it shares this add-on's
core and renderer. See the [Companion README](companion/README.md) and
[mobile support guide](docs/mobile-setup.md) to choose the right mobile setup.

github:[https://github.com/athulkrishna2015/AI-Hints](https://github.com/athulkrishna2015/AI-Hints)

## Features

### 🔌 Multi-Provider AI Engine
- **Broad Provider Support**: Generate hints using OpenAI, Anthropic, Gemini, DeepSeek, Grok (xAI), Groq, OpenRouter, and custom local endpoints via Custom Providers (Ollama, LM Studio, vLLM).
- **Automated Fallbacks**: Automatically retries alternative models or providers in case of API rate limits or failures, with editable provider and model priority lists. Transient 429 and 503 outages stop the provider for the current card after one key attempt instead of burning every key and model on a temporarily dead service — the failed key cools down, so the next card rotates to the next key (cyclic rotation across cards, configurable per provider and per code from the provider ✏️ edit window).
- **API Key Rotation**: Register and rotate multiple API keys per provider to prevent exhaustion.
- **Active Provider Auto-Derivation**: The primary provider is derived automatically from the first usable entry in your fallback priority list (first enabled provider with an API key, or the first custom provider) — no separate dropdown to maintain.
- **Per-Card Model Override**: **Alt+click** Generate/Regenerate to open a theme-aware dialog and force a specific provider + model for that card's regeneration (all active models are listed, including ones on cooldown; it remembers your last choice). The dialog also offers one-off **variant overrides** — Temperature, Thinking level, and Max tokens — that apply to that single generation only without changing your saved settings.
- **Unified Learning Prompt**: One refined system prompt drives every provider — SRS-friendly, cloze-aware, 3 progressive hints plus an optional 4th mnemonic/memory-trick hint (General tab toggle), factual errors prefixed with ⚠️, subject-specific guidance, MathJax/JSON escaping, and a single canonical output schema.

### 🎮 Interactive MCQ & Review UI
- **Multiple-Choice Options**: Select MCQ options on the front side (via click, touch, or hotkeys `1-9`) with color-coded results (green for correct, red for incorrect).
- **Auto-Rating**: Instantly rate cards (e.g. `Good` or `Again`) automatically upon selecting an option.
- **Inline Editor**: Edit generated hints or options directly on the card during review (via `Ctrl+Click` / `Cmd+Click`). Holding `Ctrl`/`Cmd` also reveals a **+ Add** chip on each section's header line — `Ctrl`+click it, type, and press `Enter` to append a new hint or option without regenerating (or spending an API call). The chip expands into a panel over the list while you type, so nothing on the card shifts. Clearing an item's text and confirming removes it.
- **Delete a Hint or Option With One Click**: Holding `Ctrl`/`Cmd` also reveals a red **✕** at the right end of every hint and option. Click it and the item is removed immediately — no confirmation dialog, because it is undoable. Deleting an option re-points the saved correct answer to the new first option, so the card stays consistent.
- **Model Name on the Options Header**: When the card's data records a `_model`, it is shown next to the `OPTIONS:` label so you can see which model produced the data.
- **Factual Error Alerts**: Automatically detects and flags factual errors in your notes with custom warning highlights during study.
- **Skip AI Generation**: Permanently skip AI generation for individual cards. Skipped cards render an **"AI generation skipped"** message (with all desktop buttons, or message-only on mobile) until you generate or clear them. **Clear** is always available on skipped cards — it removes the marker and the skipped tag so the card is eligible again. A cloze that is only *momentarily* invisible (being created/edited, or during an undo transition) is never auto-marked skipped.
- **LaTeX Math Support**: Seamlessly parses and formats LaTeX math formulas on your cards.

### ⚡ Batch & Maintenance Tools
- **Queued Batch Generation**: Queue multiple bulk generation runs to process entire decks in the background.
- **View-in-Browser Confirm**: The pre-run confirmation shows the exact queued cards in Anki's Browser via a non-modal Proceed / View in Browser / Cancel dialog — no rescan, no focus stealing, Anki stays usable.
- **⚡ Force Start**: One-run bypass of the API-key readiness check and offline detection for queues wrongly parked as 🌐 Offline (saved settings untouched).
- **Ignore Network/Offline Checks**: Advanced-toggle global bypass for false-positive offline detection, honored on every path (batch, reviewer, pregen, fallbacks).
- **Incremental Fast Scan**: Re-running a batch only scans notes created since the deck's last full scan (tracked **per-deck**, including sub-decks), making repeat runs near-instant — with a **Force FULL scan** option to re-check everything. Already-skipped cards are treated as done instead of being re-queued every run.
- **Smart Auto-Regeneration**: Keep hints updated by automatically regenerating them if a note is edited or generated by an older addon version.
- **Bulk Skip & Unskip**: Exclude or include groups of cards for AI generation directly from Anki's card browser.
- **CSV Export**: Right-click → **AI Hints → Export Cards as CSV...** in the card browser, on a browser sidebar deck/tag group, or on a deck in the home-screen deck browser. Choose the scope (selected cards, a deck including subdecks, a tag, or a custom search), tick which fields to include, and export — embedded AI-Hints payloads are stripped by default and your notes are never modified.
- **Hint Tagging**: Notes are automatically tagged (`ai-hints`) when hints are generated and un-tagged when cleared/skipped, enabling fast batch scanning. A **"Tag All Cards with Hints"** tool in Advanced settings covers cards created before tagging was enabled.
- **Orphan Cleanup (Tools menu)**: **Tools → Clean Orphaned Hints** removes hint data for cloze deletions that no longer exist. By default it only scans notes modified since the last clean scan; hold **Shift** while clicking the menu item to force a full-collection scan.
- **Cloze Deletion Support**: Fully compatible with cards containing multiple Cloze deletions on a single note.


## Data Integrity (Race Safety)

Generations can finish long after you cancel them, after you start a new one, or after the card changed. AI-Hints keeps those cases apart:

- **One owner per card**: every generation run claims a unique token for its card. Cancel, or start a newer generation, and the older request's result is discarded when it arrives — including late lingering results — so it can never overwrite fresher data.
- **Editing while generating is allowed**: a running generation still saves its result if you edit the card meanwhile. Regenerate if the text has changed substantially.
- **Cached pre-generation results are validated**: background results record the text they were generated from and are re-checked against the card before being applied; stale ones are dropped instead of pasted onto an edited card.
- **Transiently missing clozes are not marked skipped**: while a cloze is being created/edited, the add-on leaves the note untouched and simply moves on.
- **Every AI write is undoable** in the reviewer with `Ctrl+Alt+Z` (`Ctrl+Alt+Shift+Z` redoes), stepping back through replaced results before removing the data entirely — including results saved in the background (pre-generation direct saves, generations that finished after you moved to the next card), which stay undoable per card when you review them.
- **Every Inline Edit Is Undoable Too**: The same shortcuts now step back through your own edits — appending a hint or option with **+ Add**, deleting one with the **✕**, and editing one in place — on the same per-card history as AI writes. Nothing you do by hand can no longer be recovered only by re-reading the note.

## Intelligence-Ranked Fallback Hierarchy

The add-on features a multi-tiered, intelligence-driven fallback system. If your primary provider fails (due to rate limits, API key exhaustion, or network issues), the system automatically attempts fallback providers and models strictly ranked by absolute intelligence and reasoning capability.

### ⏳ Linger-on-Timeout Fallback

A read timeout no longer throws the request away. The slow-but-alive request is re-dispatched in a background thread with an extended deadline (default: 3× the request timeout, clamped to 180–900s) while fallback continues immediately with the next candidate:

- **First-timeout coverage**: even a timeout on the *first* model of a provider spawns the background retry (pure read timeouts are also never blacklisted — slow ≠ broken).
- **Priority wins races**: if a lower-priority candidate succeeds while a higher-priority lingering attempt is still running, generation waits out its extended deadline and prefers the smarter result (`linger_race_policy: "priority"`, default — the button shows an amber **"⏳ Waiting for higher-priority model…"** state). Set `"first"` to make the first usable result win instantly instead.
- **Rescue on total failure**: if every foreground candidate fails, generation waits out the lingering attempts instead of returning empty.
- **Reasoning-model responses recovered**: gateways like the Cline BYOK API wrap completions in a top-level `data` envelope, and reasoning models (e.g. some Minimax models) often return the JSON in `message.reasoning` / `reasoning_details` instead of `content`. Responses are now unwrapped and parsed from those fields too, so a good but unusually-shaped reply is no longer reported as "no parseable hints/options".
- Works everywhere: explicit review, pre-generation, and batch (`linger_on_timeout: false` disables it).

### Per-Flow Timeouts

Each generation flow has its own base request budget — `request_timeout` (explicit review), `pregen_request_timeout` (pre-generation), `batch_request_timeout` (batch, default **120s**) — and custom per-model/per-provider timeouts are honored by *every* flow with **extend-only** semantics: a value greater than the flow's base wins; a smaller one never shortens an unattended budget.

### Default Provider Priority
1. **Anthropic** (Claude 3.7/3.5 Sonnet)
2. **OpenAI** (GPT-4o)
3. **DeepSeek** (Reasoner/V3)
4. **Grok (xAI)** (Grok 2)
5. **Gemini** (Gemini 4 / 3.x via the Interactions API)
6. **OpenRouter** (Unified Router)
7. **Hugging Face** (Serverless DeepSeek-V3 / Llama 3.3)
8. **Groq**
9. **SambaNova**
10. **NVIDIA**
11. **Mistral**
12. **Cerebras**
13. **Custom Providers** (Ollama/LM Studio/Local Endpoints)

### Model Status Highlights in Fallback Lists
Fallback lists colour-code models after a fetch so you can spot stale entries at a glance:
- 🆕 **Newly Added** (green): models the fetch just added to your list.
- ⚠️ **Deprecated** (red) — models flagged as deprecated/retired by the provider's own API or legacy mappings.
- ⚠️ **No Longer Returned** (amber) — models that were in your list before the fetch but the provider no longer returns.

A single **Remove** dropdown removes the models you choose: *Selected*, *Deprecated*, *No Longer Returned*, or both flagged types. Tests are unified under one **Test** dropdown (*Checked* / *Row* / *All*) in both per-provider and global fallback dialogs.

---

## Batch Generation & Resumption

The batch generation queue is designed for heavy-duty background processing with maximum reliability:

- **Concurrent Multi-Provider Generation**: Leverages multiple AI providers concurrently to process batches significantly faster, with independent fallback queues per provider.
- **Unattended-Friendly Timeouts**: Batch requests use their own generous budget (`batch_request_timeout`, default **120s**) instead of the short review timeout. Batch linger retries are disabled by default so timed-out requests do not keep threads and memory alive after a job finishes; opt in with `batch_linger_on_timeout: true` when late results are worth the extra resource use.
- **Multiple Queued Jobs**: Add another deck, browser selection, or sidebar group while a batch is already running. Pending jobs can be reordered, canceled, or cleared from the Batch tab.
- **Granular Queue Management**: View the next 5 pending cards in the queue directly in the Batch tab status. Includes individual **[✖ Discard]** buttons to surgically remove cards from the current batch.
- **Deck Browser Cogwheel Option**: Start batch generation for any deck directly from the deck browser's options menu.
- **Continuous Checkpointing**: Progress is saved to disk (`batch_state.json`) at most every 30 seconds during steady progress — immediately on every lifecycle event — and the state file excludes volatile per-model tables (MBs → KBs).
- **Accidental Quit Protection**: If you close Anki or it crashes mid-batch, your progress is preserved.
- **Non-Blocking Background Execution**: The process runs in a dedicated background thread, allowing you to study or browse while it works.

---

## Exporting Cards as CSV

**AI Hints → Export Cards as CSV...** is available from three right-click menus: the card browser (exports the current selection), the browser sidebar (exports the clicked deck/tag group), and the home-screen deck browser (exports the clicked deck).

The export window lets you pick:

- **Scope**: selected cards, a deck **including subdecks**, a tag, or a custom Anki search — with a live card count.
- **Fields**: tick exactly which note fields become columns (Select all / Select none included). With mixed note types the columns are the union of fields, empty where a note type lacks one.
- **Options**: *Remove AI-Hints data* (on by default — embedded hint/option payloads are stripped from the exported text; stored notes are untouched), *Strip HTML* to plain text, *One row per note* instead of per card, header row, delimiter (comma/semicolon/tab/pipe — the set Anki's importer and CSV Import+ auto-detect), and optional metadata columns (Note Type / Deck / Card ID / Note ID / GUID, plus Tags last). Column order is importer-friendly: note fields first, metadata after, Tags trailing, so files re-import with minimal mapping — enable GUID mapping in Anki's importer for round-trip updates matched by GUID.

Exports run in the background with a progress dialog. The output path defaults to your **Downloads** folder (or the folder you last exported to) with an automatic timestamped filename based on the scope (e.g. `Japanese_2026-12-18_153045.csv`) — type or browse a different path and it is kept as-is. Your last choices (fields, options, scope, output folder) are remembered for next time. Files are written as UTF-8 without a BOM, so importers that read UTF-8 first (CSV Import+, Anki's own importer) map the first column header to its field cleanly. Tip: when importing back with CSV Import+, turn on its header-row option and map columns by the header names if you exported a subset of fields or the optional metadata columns.

---

## Mobile Setup & Troubleshooting

The **Mobile Support** tab allows you to run AI-Hints on mobile devices (AnkiDroid, AnkiMobile, or AnkiWeb) with a premium, responsive layout. 

### ⚡ Getting Started (One-Click Setup)
1. Go to **Tools -> Add-ons -> AI-Hints -> Config -> Mobile Support**.
2. Click **One-Click Install: Setup All Note Types**. (This inserts the safe injection tags into your templates and copies the modern `_ai_hints_template.js` script to your media folder automatically).
3. **Sync Anki on PC** to upload the fresh template script to AnkiWeb.
4. **Sync AnkiDroid/AnkiMobile** on your phone to download the new files.

### ⚠️ Troubleshooting AnkiDroid Cache (WebView)
If you have recently updated the add-on and still see the old card style, duplicate labels (e.g., `AI Hints:`), or missing buttons on **AnkiDroid**, it is because Android's internal WebView aggressively caches local JavaScript files.

To force AnkiDroid to load the new script:
1. **Sync AnkiDroid** to ensure all files are downloaded.
2. **Force-Close the App**: Swipe AnkiDroid away from your phone's **Recent Apps** list. This terminates the persistent WebView session and clears the cache.
3. **Reopen AnkiDroid**: Open the app and review a card. The clean desktop-style UI will render perfectly.

### ⚠️ Troubleshooting AnkiMobile "undefined" on Tap (MCQ Reveal)
On **AnkiMobile (iOS)**, tapping an answer option used to blank the card and show the literal text `undefined` at the top instead of flipping to the answer side.

**Cause:** AnkiMobile has **no JavaScript API for showing the answer**. Older builds of the add-on called `pycmd('ans')` / `showAnswer()` when an option was tapped (the same API used on Desktop). On iOS that call makes the WebView navigate to a blank page whose content is the string `undefined`.

**Fix (built into v5.8.2+):** On iOS, the add-on now detects the AnkiMobile WebView bridge and skips the JS reveal call entirely — tapping an option only saves your selection and lets AnkiMobile's own **tap-to-reveal** flip the card, exactly as it does for blank areas, so no `undefined` screen appears. Desktop and AnkiDroid are unchanged and continue to use their platform JS reveal APIs (`pycmd('ans')` / `showAnswer()`). On **AnkiWeb** (ankiuser.net/study) — which exposes no JS reveal API either — the option tap now simulates a click on the reviewer's own **Show Answer** button instead.

To update your phone:
1. **Sync Anki on PC** so the fresh `_ai_hints_template.js` reaches AnkiWeb.
2. **Sync AnkiMobile** to download it.
3. **Force-Close the app** in the app switcher and reopen it.

> [!IMPORTANT]
> Because the reveal uses the native tap zones, keep **Review → Tap Zones → When Question Shown → "tap anywhere" (or a zone covering the options) → Show Answer** enabled in AnkiMobile preferences. If you pick a more restrictive zone (e.g. only left/right), tap an option in the middle won't flip the card.

> [!TIP]
> **Quick Script Force-Refresh:** Sometimes after an update, in order to guarantee loading the absolute latest Javascript template, go to **Tools -> Add-ons -> AI-Hints -> Config -> Mobile Support**, first click **Remove from All Note Types** to clean the old assets, and then click **One-Click Install: Setup All Note Types** again to install the fresh script. Then sync your devices.

### 🧹 Clean Uninstallation
If you want to remove AI-Hints from mobile:
1. Go to the **Mobile Support** tab and click **Remove from All Note Types**.
2. This will instantly strip the injection code from all templates, **automatically delete the `_ai_hints_template.js` file** from your media folder, and trigger a sync to push the cleanup to AnkiWeb in a single click!

---

## Configuration

Go to **Tools -> Add-ons -> AI-Hints -> Config** to open the graphical configuration window.

- **General Tab**: Configure MCQ options, storage, and auto-generation rules including modified-card, version, and generation-time based regeneration. The primary provider is derived from fallback priority; there is no separate provider dropdown. Configure **auto-show defaults** for hints and MCQ options independently on the **question** and **answer** sides (each reset automatically per card, including during relearn/retries).
- **AI Providers Tab**: Unified settings where each provider is grouped into a clean card layout containing its API Key (with eye visibility 👁️ toggles), active model selection, Up/Down priority sorting, dynamic fetch and test features, and checkbox toggles to **completely disable fallbacks** to specific providers.
  - **Custom Providers**: Add any OpenAI-compatible API endpoint (e.g., Ollama, LM Studio, vLLM, AIHubMix) by clicking **Add** under Custom Providers. Endpoint URLs are automatically normalized (e.g., `http://localhost:11434/v1` or `https://aihubmix.com/v1/chat/completions`), and models can be dynamically fetched directly from the local server.
    - **No API Key Required**: Local endpoints without authentication can leave the API Key field blank.
    - **Body Params**: Send extra JSON fields in the request body (e.g., `{"think": "low"}` to control model reasoning traces on thinking-capable models like GPT-OSS or Qwen3).
    - **Editable Name**: Provider names can be changed after creation via the Edit button.
  - **Per-Model Parameters & Timeouts**: In the **Fallbacks** dialog for any provider — and in the **Advanced Fallback Priority** window — each model row has editable **Temp / Max tokens / Reasoning effort / Thinking budget / Response format / Cache** columns plus a Timeout spinbox. Leave a cell blank/`auto` to use the provider default; only overrides are saved. Column headers can be **dragged to reorder** the grid. (The old Model Variants tab was removed; these columns replace it.)
  - **Thinking-Mode Cascade**: thinking/reasoning levels resolve per-model → per-provider → Auto (each provider's own default), so newly fetched models inherit their provider's level sensibly. Set a **per-provider** level with each row's **Think:** dropdown (or all rows at once via "Thinking for all providers → Set All Providers" in the bottom row of this tab); pin individual models in the variant columns above. Example: provider Low + one model Medium → that provider's models Low, that model Medium.
  - **Bulk Thinking in Fallback Windows**: both fallback dialogs have a "Thinking for all" dropdown + **Apply to All Models** button that writes the chosen level into every row's variant cells (or clears them with Auto), while keeping cells individually editable afterwards.
  - **Multi-Select Test Row**: Ctrl+click or Shift+click to select multiple rows, then click **Test → Test Row** to test them.
  - **Model Status Highlights**: Fallback lists highlight 🆕 newly fetched models (green), ⚠️ deprecated (red), and ⚠️ no-longer-returned (amber) models after a fetch, with a unified **Remove** dropdown to strip Selected / Deprecated / No Longer Returned / both flagged types, and a unified **Test** dropdown (Checked / Row / Newly Fetched / All).
  - **Live cross-window sync**: enabling/disabling a model in a per-provider Fallbacks dialog immediately mirrors it into the open Advanced Fallback Priority window (and vice versa); fetching or removing a model updates both windows. **Match Per-Provider Enabled** catches up from the live per-provider lists and adds newly fetched models. Your manual priority order is preserved, and **Remove** deletes matching rows from *both* Enabled and Disabled lists at once.
  - **Token Usage Logging**: Every successful provider call logs its token usage (`prompt_tokens`/`completion_tokens`/`total_tokens`) to `ai_hints.log`, visible in the Logs tab.
  - **Debug Logging**: Enable "Debug logging" in the Logs tab to see full request/response payloads in the log file (`<Anki profile>/ai_hints_bin/ai_hints.log`).
- **Mobile Support Tab**: Smart one-click installer for AnkiDroid/AnkiMobile with Emoji mode settings.
- **Shortcuts Tab**: Customize AI-Hints action keys and the modifier used on the answer side. The front side also accepts the action keys without the modifier for faster review.
- **Advanced Tab**: Customize your system prompt, tune per-flow API request timeouts (active-review, pregeneration, batch — custom per-model/per-provider values extend any flow), toggle Linger-on-Timeout behavior (`linger_on_timeout`, `timeout_linger_seconds`, `linger_race_policy` via raw config), migrate hints inside your collection, use maintenance cleanups (now with **Searchable Deck Scoping**), hide visible hint boxes with the **HTML to JSON tool**, edit raw JSON configs, and manage the **Model Cooldowns & Blacklist** (including the **Ignore network/offline checks** bypass).
- **Logs Tab**: View, filter, search, and copy real-time addon logs with Level and Source filters (including **Lingering**, which isolates the background linger-on-timeout lines). Includes a **Debug logging** toggle to enable verbose `DEBUG`-level output instantly (no restart needed), and a **Clear on startup** option.
- **Scrollbar Support**: Smooth scrollbars automatically wrap the Advanced, Mobile, and Batch tabs, ensuring the GUI scales perfectly to fit compact laptops and high-DPI screens.

## Get Your API Keys

- **Google Gemini**: [aistudio.google.com](https://aistudio.google.com/app/apikey)
- **Groq**: [console.groq.com](https://console.groq.com/keys)
- **SambaNova**: [cloud.sambanova.ai/apis](https://cloud.sambanova.ai/apis)
- **Hugging Face**: [huggingface.co](https://huggingface.co/settings/tokens)
- **OpenRouter**: [openrouter.ai](https://openrouter.ai/keys)
- **OpenAI**: [platform.openai.com](https://platform.openai.com/api-keys)
- **Anthropic**: [console.anthropic.com](https://console.anthropic.com/)

---

> `ai-latex-fixer` is included as a Git submodule at `addon/latex_fixer/`. When cloning for development, run `git submodule update --init --recursive` to pull it.

## Development

Releases are automated: publishing a GitHub release runs the tests, builds the `.ankiaddon` from the tag, attaches it, and uploads it to AnkiWeb — so you never need to upload a build by hand.

See [docs/setup.md](docs/setup.md#install-from-github-development) for build, test, and release instructions, and [docs/architecture.md](docs/architecture.md) for the high-level architecture and per-module description.

## License

MIT

<img width="2083" height="1188" alt="Screenshot_20260507_215546" src="https://github.com/user-attachments/assets/b3b54ab4-fefb-44cf-85c4-3cf02b7cbe88" />
<img width="1920" height="1025" alt="Screenshot_20260601_002447" src="https://github.com/user-attachments/assets/90a4fea1-bd1d-4dc8-8052-218b017b6131" />
<img width="337" height="750" alt="image" src="https://github.com/user-attachments/assets/1965d9f5-c353-423d-8721-c7581aecae82" />

Mobile support (AnkiDroid and AnkiMobile) is achieved through a “Zero-Addon” architecture. This means that while the Desktop requires the Python addon to generate data, the mobile devices only need the data itself and a lightweight JavaScript renderer to display it.

## Changelog

See [changelog.md](changelog.md) for the full history of changes and releases.

## Documentation

Full user documentation is available in the [docs](docs/index.md) folder:

- [Installation & API Keys](docs/setup.md)
- [Features](docs/features.md)
- [Configuration (all settings)](docs/configuration.md)
- [Batch Generation](docs/batch-generation.md)
- [Mobile Support](docs/mobile-setup.md)
- [Troubleshooting](docs/troubleshooting.md)

Developer documentation: [docs/architecture.md](docs/architecture.md) (architecture and code) and [docs/setup.md#install-from-github-development](docs/setup.md#install-from-github-development) (build / test / release).
