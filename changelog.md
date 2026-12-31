# Changelog

All notable changes to the AI-Hints Anki Add-on will be documented in this file.

<!--
Release-note format (Keep a Changelog + SemVer, compact/Anki-style):
- Newest first. Accumulate under ## Unreleased; at release time rename the
  heading to ## X.Y.Z (YYYY-MM-DD) and append the Upgrade & Install block
  plus the Full Changelog compare link (tags use a v prefix:
  compare/vPREV...vX.Y.Z). The GitHub Release body is this section verbatim
  (extraction splits on level-2 ## headings, so ### groups stay inside).
- Optional 1-sentence user-outcome intro for minor/major releases only.
- Group bullets under ### Added / ### Changed / ### Fixed (omit empties).
  Pure patch releases may carry a single ### Fixed.
- Bullets: **Bold lead-in:** what the user can now do. State data safety
  (read-only/non-destructive) wherever notes are written. No internal
  implementation details — those belong in commit messages.
- Versioning: feature = minor bump (bump.py minor), fix/tweak = patch.
- Always end released sections with the Anki restart reminder.
-->

## 11.1.0 (2026-12-31)

AI-Hints 11.1.0 rolls up the full desktop code-review hardening pass: safer settings storage, more reliable reviewing and batch generation, and a settings dialog that behaves natively on every platform.

### Changed
- **Native settings dialogs:** Confirmation buttons now follow your operating system's conventions (KDE, GNOME, macOS, Windows), destructive actions default to Cancel, and Escape always cancels — including in the inline hint editor.
- **Accessible provider controls:** Icon-only buttons in the Providers tab now have tooltips and screen-reader names.

### Fixed
- **Settings safety:** A corrupted settings file now stops the save with an error instead of overwriting your API keys and settings with defaults.
- **Hint blocks with nested formatting:** Hints containing nested HTML are no longer cut short when cards are cleaned, formatted, or re-generated, and valid LaTeX backslashes are preserved.
- **Reviewer reliability:** Cancelling generation only affects the current card, undo/redo of AI writes waits until the note update succeeds, and currency amounts like $5 to $10 are no longer mistaken for math.
- **Batch generation:** Fixed a deadlock risk on large decks and several state-sync issues after batch runs.
- **Exports and logs:** CSV export handles quoted tags with spaces and writes atomically; log highlighting and model-list handling are hardened against malformed data.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki**.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v11.0.3...v11.1.0

## 11.0.3 (2026-12-31)

### Fixed
- **Settings safety:** If the add-on's saved settings file is ever corrupted, AI-Hints now stops and reports it instead of overwriting your API keys and settings with defaults.
- **Hint blocks with nested formatting:** Hints containing nested HTML (for example formatted lists or math) are no longer cut short when cards are cleaned, formatted, or re-generated.
- **Reviewer reliability:** Cancelling generation now only affects the current card, undo/redo of AI writes waits until the note update actually succeeds, and batch generation no longer risks freezing on large decks.
- **Settings dialog:** Confirmation buttons follow your operating system's button order, Escape cancels instead of saving the inline hint editor, and several settings-tab crashes are fixed.
- **Exports and logs:** CSV export handles quoted tags with spaces and writes atomically; log filtering and model-list handling are hardened against malformed data.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki**.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v11.0.2...v11.0.3

## 11.0.2 (2026-12-27)

### Fixed
- **Mobile controls without the Companion bridge:** AnkiDroid and AnkiWeb keep the default hint, options, and JSON controls visible even when the local bridge is unavailable. Compact emoji labels are used on mobile; the Anki desktop add-on controls are unchanged.
- **Fresh mobile template installation:** Companion-installed templates now load the synced renderer when the Companion is stopped, and desktop installation syncs renderer updates even when template HTML is unchanged.
- **Android Companion v1.0.3:** Includes the offline renderer fallback and installs as an in-place update.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki**.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.
- **AnkiDroid Companion:** Download `AI-Hints-Companion-v1.0.3.apk` from this same release. It is signed with the existing Companion key and updates earlier Companion versions in place.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v11.0.1...v11.0.2

## 11.0.1 (2026-12-27)

## 11.0.0 (2026-12-27)

AI-Hints adds an improved Android Companion experience, distributed alongside the desktop add-on.

### Added
- **AI-Hints Companion v1.0.1:** The Android Companion APK is included with this release for AnkiDroid users.
- **Full-width Companion support QR codes:** UPI, Bitcoin, and Ethereum QR images now use the available dialog width for easier scanning.

### Fixed
- **Mobile controls without the Companion bridge:** AnkiDroid and AnkiWeb keep the default hint, options, and JSON controls visible even when the local bridge is unavailable. Compact emoji labels are used on mobile; the Anki desktop add-on controls are unchanged.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki**.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.
- **AnkiDroid Companion:** Download `AI-Hints-Companion-v1.0.1.apk` from this same release. It is signed with the existing Companion key and updates v1.0.0 in place.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v10.2.4...v11.0.0

## 10.2.4 (2026-12-21)

### Fixed
- **Card Browser text and hover tooltips:** Fixed browser-row cleaning registration so AI-Hints JSON (including skipped-card markers) is removed from displayed cells and their tooltips. Stored note content is unchanged.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki**.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v10.2.3...v10.2.4

## 10.2.3 (2026-12-21)

### Fixed
- **Skipped-card text in browser previews and exports:** Hidden AI-Hints skip markers (`_skipped`) are now removed from browser row text, card previews, CSV exports, and Anki Terminator field previews without changing saved note content.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki**.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v10.2.2...v10.2.3

## 10.2.2 (2026-12-18)

### Changed
- **Date/month distractor guidance:** Updated the default generation prompt so month/date questions prefer plausible dates of other related real events, instead of near-miss dates shifted by a few days.

### Fixed
- **Model picker provider dropdown:** Improved provider dropdown readability/sizing in the “Generate with a specific model” popup, especially in dark mode.
- **Remember last model selection:** The model picker now remembers your last selected provider and model across Anki restarts.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v10.2.1...v10.2.2

## 10.2.1 (2026-12-18)

### Fixed
- **Export dialog deck selector overflow:** Fixed garbled deck names (raw internal IDs) overflowing the window and forcing a horizontal scrollbar; the preselected deck also appeared twice in the list.
- **Export dialog focus:** Opening CSV export from the card browser or sidebar now keeps the dialog owned by that browser window, instead of activating the main Anki window and taking focus away from the browser.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v10.2.0...v10.2.1

## 10.2.0 (2026-12-18)
You can now export your Anki cards and notes directly to clean CSV files without altering your stored notes.

### Added
- **Export Cards as CSV:** right-click **AI Hints → Export Cards as CSV...** in the card browser, on a browser sidebar deck/tag group, or on a deck in the home-screen deck browser. Files default to your Downloads folder with an automatic timestamped filename (or the folder you last used).
- **Flexible export scope:** export the selected cards, an entire deck including subdecks, a specific tag, or a custom Anki search — with a live card count before you export.
- **Custom columns and metadata:** pick exactly which note fields to include as CSV columns, plus optional Note Type, Deck, Card ID, Note ID, GUID, and Tags columns (fields first, Tags last, so files re-import cleanly). Your last choices are remembered for next time.
- **Clean text by default:** embedded AI-Hints payloads are stripped from exported text without modifying your stored notes; optionally strip HTML to plain text instead.
- **Formatting controls:** one row per card or per note, optional header row, and comma, semicolon, tab, or pipe delimiters (the set Anki's importer and CSV Import+ auto-detect; written as BOM-less UTF-8 so the first header maps exactly).

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v10.1.3...v10.2.0

## 10.1.3 (2026-12-15)

### Fixed

- **Reasoning-level rejection recovery:** if a provider rejects the configured reasoning effort/thinking settings (400/422, e.g. Cohere reasoning models accepting only `high`), the call is retried once without reasoning fields instead of blacklisting the model.
- **Bulk thinking selection scope fixed:** applying thinking levels to selected rows in one fallback list no longer leaks into the other list (selection in Enabled previously caused Disabled rows to all receive the level).
- **Global fallback cross-list drag crash fixed:** the shared move path called a label-refresh helper that only existed on the per-provider dialog; the global window now has a safe base implementation.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v10.1.2...v10.1.3

## 10.1.2 (2026-12-15)

### Added

- **Bulk thinking setters:** "Thinking for all providers → Set All Providers" in the AI Providers tab (bottom row, next to each row's Think: combo), and "Thinking for all → Apply to All Models" in both fallback dialogs. The earlier global-default layer was removed — resolution is per-model → per-provider → Auto (stale config key migrated away on save).

### Changed

- **Docs:** README updated for the thinking cascade, bulk setters, picker variants, and Shift+click full orphan scan.

### Fixed

- **Variant cells survive reordering (global fallback window):** Temp/Max tokens/Reasoning effort/Thinking budget/Response format/Cache cells are now recreated on row restore — previously a drag/group/sort left them item-less (uneditable, and dropped on next save).

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v10.1.1...v10.1.2

## 10.1.1 (2026-12-15)

### Fixed

- **Model picker robustness:** the Alt+Generate popup window now caps its height and scrolls internally so all controls (including the variant selectors) stay reachable on short webviews, and clicking dropdowns no longer bubbles to the backdrop click-to-close handler.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v10.1.0...v10.1.1

## 10.1.0 (2026-12-15)

Per-generation model variants in the picker, thinking modes at every level, and model-list protection against partial fetches.

### Added

- **Model picker variants:** the Alt+Generate popup now lets you pick Temperature / Thinking / Max tokens for that one generation (defaults to your saved per-model variant); choices are remembered and sanitized server-side, and propagate into linger retries.
- **Default thinking modes:** set a thinking level globally (General tab), per provider (Providers tab rows), or per model (existing variant columns) — resolution cascades per-model > per-provider > global > Auto, so newly fetched models inherit sensibly.

### Fixed

- **Model-list protection:** the daily auto-updater no longer prunes saved models when a provider returns a partial list (auth churn on local proxies could wipe entries); prunes are now logged by name per provider.
- **Drag-reorder scroll fix:** dropping/rearranging rows in fallback priority lists no longer jumps the viewport — the selected row stays put instead of being scrolled to the bottom edge.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v10.0.3...v10.1.0

## 10.0.3 (2026-12-14)

### Added

- **Tools → Clean Orphaned Hints:** hold Shift while clicking to force a full collection scan, bypassing the modified-since-last-check filter.

### Fixed

- **Malayalam/Indic hint rendering fixed:** prose containing `&` (e.g. "ബിസിനസ്സ് (B&C) ക്ലാസ്സിൽ…") was being wrapped as a LaTeX matrix and garbled by MathJax. The matrix auto-detection now vetoes segments containing real words in any script (letters + combining marks), while genuine bare matrix rows still typeset.

### Security

- **Security:** full API keys are no longer written to the debug log (key identifiers/previews only), with an AST regression guard.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v10.0.2...v10.0.3

## 10.0.2 (2026-12-14)

Audit-hardening release (code-only verified; full per-file gate green):

### Changed

- **No more modal blockers:** remaining static QMessageBox notices (orphan scan/cleanup, mobile tab) are non-modal; chunked maintenance scans report cancellation honestly instead of showing success popups with partial counts.
- **Test repairs:** the two long-failing suites (group-same-models, batch tag scan) fixed — incomplete Qt doubles and async-chunk draining; manual live scripts hardened.

### Fixed

- **Deleted-dialog safety:** every background fetch/test/batch completion callback in the config UI now bails out when its dialog was closed mid-flight, instead of touching dead widgets.
- **Config dialog lifecycle:** closing stops the periodic timers, and reopening disposes of the stale hidden instance instead of accumulating hidden dialogs.
- **Orphan cleanup data safety:** cleaned text is written back to the field the block actually lives in (previously written into the first field, corrupting it when the block sat elsewhere).
- **Reviewer menu fix:** bottom-bar Skip/Regenerate/Refresh actions now invoke their handlers correctly (the triggered signal's argument previously landed in the first parameter — Skip was a no-op, Regenerate lost its manual semantics).
- **Bridge robustness:** inline-edit bridge coerces malformed JSON values (string/float indexes, non-string values) instead of raising; pregen config coercion falls back safely on hand-edited values.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v10.0.1...v10.0.2

## 10.0.1 (2026-12-14)

Post-10.0.0 audit fixes:

### Fixed

- **Terminator/custom-browser cleaning:** cloze content that looks like JSON is no longer eaten, and container-wrapped hint blocks no longer leak a stray `</div>` (balanced div matching).
- **Variant numbers:** `nan`/`inf` temperatures can no longer be saved into `meta.json` as invalid JSON tokens; negative temperatures and booleans are rejected at harvest and at apply time.
- **Reviewer generation wedge fixed:** exceptions during generation setup (client creation, network/readiness checks, thread start) no longer leave a card permanently stuck as "already generating"; stale workers' failed scheduling can no longer retire a newer attempt's token.
- **Native batch:** malformed poll payloads (non-dict `dest`/`error`, junk response items) clean up their job instead of wedging it in every poll; a variant `thinking_budget` of 0 no longer leaves `includeThoughts` set.
- **Manage Keys dialog:** names/keys the plain text format can't express (colons, separators) now round-trip via JSON instead of silently corrupting the key.
- **Fetch callbacks:** model-fetch completions no longer touch deleted widgets when the dialog is closed mid-fetch.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v10.0.0...v10.0.1

## 10.0.0 (2026-12-14)

Major reliability + responsiveness release from a full area-by-area audit:

### Changed

- **Parallel batch jobs:** queued jobs now start immediately on their own driver threads, beginning on idle providers instead of waiting for the running job to drain (busy providers join on the next pass). Stop/discard/clear now reliably halt every job, with prompt driver exit.
- **Nothing blocks Anki anymore:** all scan/progress popups (orphan hunt, Unicode conversion, tagging, JSON purge, batch deck scan, regenerate-by-model, fallback-table restore) run in timer slices behind modeless dialogs; every editor dialog and confirmation is modeless; informational notices no longer freeze the UI; provider fetches run off the UI thread.
- **Performance:** card-show paths use a stat-validated cached config instead of re-parsing `meta.json` 10+ times per card; hint-block format checks run once per note content; custom-provider readiness fetches are cached.

### Fixed

- **Black/blank card fixes:** renders requested while editing are deferred instead of dropped (desktop + AnkiDroid); init errors restore card content; deck chooser stays a type-to-filter combo with Entire Collection on top.
- **Batch state persistence fixed:** a wrong relative import sent state to the addon folder (wiped on update, orphaned by startup migration); state now round-trips through the profile bin dir and restores paused after restart.
- **Parser/data robustness:** invalid-escape JSON blocks are repaired and migrated; global-priority generation no longer crashes on malformed entries; JSON key exports parse correctly; skip-code collections coerce safely; model-list fetches handle bare-list/`models`-keyed/string payloads.
- **Native batch:** empty-result and server-deleted (404) jobs are cleaned up instead of wedging forever; concurrent settings saves survive model-list pruning.
- **Assorted fixes:** TTS bulk-save double sound-tag on retry, linger-thread config isolation, shortcut re-wrap accumulation, mobile template checkpoint only on real changes, deck-name search escaping, pregen cache save races/cap, redo no-op stack pollution, generation delivery cleanup on scheduling failure.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v9.3.9...v10.0.0

## 9.3.9 (2026-12-13)

### Added

- Added guards ensuring no window-modal progress popup remains in the add-on.

### Changed

- **All scan/progress popups are now non-blocking.** The orphaned-hints, Unicode-escape conversion, tag-all-hinted, naked-JSON purge, batch deck scan, and fallback-table restore progress dialogs now run in short timer slices behind modeless dialogs, so Anki (reviewer, deck browser, config dialog) stays fully usable while they run. Scan completion notices are also non-modal.

### Fixed

- **Fix: "no provider configured" warning no longer blocks.** The reviewer warning box is now modeless; Open Config still launches from it on click.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v9.3.8...v9.3.9

## 9.3.8 (2026-12-12)

### Changed

- **Performance: hint-block format check runs once per note content** instead of parse + re-serialize on every card display.

### Fixed

- **Fix: black/blank card after editing fixed (desktop + AnkiDroid).** A setup requested while the inline editor (or AnkiDroid after returning from the card editor) still had focus was previously dropped after the visible container was removed, leaving a blank card until Answer was tapped. It is now deferred and rendered as soon as editing ends, and an unexpected init error restores the original card content instead of leaving a dark screen.
- **Performance: config is no longer re-parsed on every card show.** Reviewer, batch, and blacklist hot paths now use a stat-validated cached config instead of Anki's uncached `getConfig()` (which re-parses `meta.json` on every call). Any settings save changes the file stat and refreshes the cache automatically.
- Added regression coverage for deferred rendering after editing, cached-config freshness, and format-check deduplication.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v9.3.7...v9.3.8

## 9.3.7 (2026-12-04)

### Fixed

- **Fix: multithreaded batch recovers incomplete provider snapshots.** Batch startup uses the normalized saved configuration, and older incomplete queued snapshots can recover missing provider settings instead of failing with no ready providers.
- **Fix: correct-option highlighting ignores quote punctuation** when matching the answer against generated options.
- **Fix: canceling inline edits restores a working delete control** rather than a serialized button with no event handler.
- Added clearer batch startup diagnostics and regression coverage for quoted correct answers.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v9.3.6...v9.3.7

## 9.3.6 (2026-12-02)

### Changed

- **Batch hardening:** model-test operations cannot enqueue cards or mark real batch cards as failed.

### Fixed

- **Fix: Advanced Global Fallback Priority now restores Disabled models.** The Disabled tab loads saved `disabled_global_model_priority` entries alongside enabled models instead of opening empty.
- **Fix: Fetch All no longer cancels immediately.** Stale per-provider cancellation state is cleared before starting a batch model fetch.
- **Fix: Logs opens at the end.** The Logs tab scrolls to the latest entries on first render, follows new output while pinned to the bottom, and preserves deliberate upward scrolling.
- Added regression coverage for saved disabled models and model-test/batch isolation.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v9.3.5...v9.3.6

## 9.3.5 (2026-12-01)

### Fixed

- **Fix: inline option edits no longer change the correct answer.** Removing or editing a distractor (including the first option) now preserves `correct_answer`; previously removing any option promoted the new first option to correct, and editing the first option overwrote the answer. The correct option is now matched by text, so editing the correct option still updates the answer.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v9.3.4...v9.3.5

## 9.3.4 (2026-11-30)

### Changed

- **Network outage handling**: serialize and cache connectivity probes, require sustained probe failures before declaring offline, retry inconclusive probes promptly, notify listeners on the first confirmed offline transition, and avoid persistent model cooldowns for connection/timeout failures. Local endpoints remain available while internet connectivity is down.
- **Batch reliability**: keep recent peer-success evidence separate from transient worker status so status updates do not erase it.
- **Logs tab**: cache unchanged renders to prevent needless repeated file reads.

### Fixed

- Added headless network-resume and outage regression coverage.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v9.3.3...v9.3.4

## 9.3.3 (2026-11-28)

### Changed

- **Logs tab**: level filter now means "and above" (so WARNING shows ERROR/CRITICAL, with a CRITICAL option); Pre-generation and Batch filters match real log wording; search highlighting is case-insensitive; multi-line log entries are grouped and searchable; match counts and copy-selection safety preserved.

### Fixed

- **Fix: data bleed when adding a new cloze during review** — the hints-block cache previously keyed on Anki's 1-second `note.mod`, so an edit within the same second could reuse a stale block from a previously viewed card. It now keys on note field content, so edited cards show fresh data immediately.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v9.3.2...v9.3.3

## 9.3.2 (2026-11-27)

### Fixed

- **Pre-generation reliability**: no longer trusts a stale in-memory hint cache over the note on disk — cards whose hints were cleared/edited outside the add-on are correctly re-prepared. Contentless (missing/changing cloze) cards are put on a 30-minute cooldown instead of blocking the whole pre-gen buffer; the cooldown clears once the card generates successfully.
- **No false "shadows built-in" warnings** for legitimate custom providers (CLIProxyAPI, cline, kilo, etc.).
- **Config dialog remembers the last tab by name** (fixes always jumping to Shortcuts).

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v9.3.1...v9.3.2

## 9.3.1 (2026-11-26)

### Fixed

- **Fix: the config dialog now reopens the last tab you used**. A stale index-migration step was shifting the saved tab to Shortcuts on every open; the last tab is now remembered by name so it stays correct.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v9.3.0...v9.3.1

## 9.3.0 (2026-11-26)

Gemini moves to the Interactions API, built-in providers become editable in place, and model parameters live directly in the fallback lists.

### Added

- **Model parameters are now editable columns** in both fallback-priority lists (Temp, Max tokens, Reasoning effort, Thinking budget, Response format, Cache) — the separate Model Variants tab is gone. Columns can be drag-reordered.

### Changed

- **Gemini migrated to the Interactions API** — generation now works with Gemini 4 / 3.x models (the legacy generateContent endpoint returns 404 for them). Model-list fetching also handles paginated results and array-wrapped JSON.
- **One provider per name**: built-in providers can be edited in place (stored in `provider_overrides`); a custom provider can no longer shadow a built-in one and break its auth.
- **Fallback windows stay in sync**: enabling/disabling or fetching/removing a model in a per-provider window updates the Advanced Global window automatically; Match Per-Provider Enabled uses live state and adds new models. Manual priority order is preserved, and Remove acts on both Enabled/Disabled lists. The Advanced window only lists providers enabled in the Providers tab.
- **Clearer fetch errors**: real reasons (401/403/429/zero-quota) are shown for every provider instead of a generic message; zero-quota projects are parked so they aren't retried constantly.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v9.2.0...v9.3.0

## 9.2.0 (2026-11-25)

Model parameters move into the fallback lists with drag-reorderable columns and cross-window sync.

### Added

- **Drag-reorderable columns**: drag any column header to rearrange the lists; the order is mirrored between Enabled/Disabled and saved per dialog.

### Changed

- **Model parameters moved into the fallback lists**: the standalone Model Variants tab is gone; each model row in both the per-provider Fallback Priority dialog and the Advanced Global Fallback Priority dialog now has editable Temp, Max tokens, Reasoning effort, Thinking budget, Response format, and Cache columns (one setting per model).
- **Fetch/Remove sync across windows**: fetching in one window now updates the other automatically (the window you act in is authoritative); removing a model deletes it from both windows and all priority lists. The Match Global/Match Per-Provider buttons remain as manual overrides.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v9.1.2...v9.2.0

## 9.1.2 (2026-11-19)

### Changed

- **UI: Model Variants now sits directly after AI Providers, and Logs is the last tab.** Saved tab positions are migrated automatically.

### Removed

- **UI: Thinking Level has been removed from both Fallback Priority windows.** Per-model thinking is now configured only in the Model Variants tab; the Timeout column remains in both windows.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v9.1.1...v9.1.2

## 9.1.1 (2026-11-19)

### Fixed

- **Fix: opening the settings dialog and switching tabs is fast again.** The new Model Variants tab was being built several times per dialog open (as the saved tab, an adjacent tab, and again in the deferred load-all pass), each time creating thousands of table rows on the main thread. It is now built only when you actually open that tab.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v9.1.0...v9.1.1

## 9.1.0 (2026-11-19)

Model fetching gets honest errors and full pagination, Anthropic fetching and prompt caching arrive, and per-model variants get their own tab.

### Added

- **New: Anthropic model fetching.** "Fetch Models" now works for Anthropic via `GET /v1/models` with cursor pagination. Anthropic requests use the current `2026-10-21` API version.
- **New: prompt caching where providers support it.** Anthropic gets an explicit cache breakpoint on the shared system prompt; OpenAI and Mistral get a stable `prompt_cache_key`; xAI gets `x-grok-conv-id`; OpenRouter enables Anthropic caching. Usage logs now show cached-token counts. Groq, DeepSeek, Cerebras, SambaNova, Gemini and local endpoints cache automatically.
- **New: Model Variants tab.** Set per-model temperature, max tokens, reasoning effort, thinking budget, response format and cache policy for any provider/model pair. The table is pre-filled with every fetched model, supports search/filter and click-to-sort headers, and can be refreshed from the priority/fallback lists.

### Fixed

- **Fix: model fetches no longer stop after the first 429 and no longer misreport zero quota as a rate spike.** All keys are tried (a 429 is per project), `quota_limit_value=0` is identified per key, and when every key is zero-quota the add-on says so plainly instead of telling you to retry in a minute. The UI now shows the real reason instead of "Check connection".
- **Fix: Gemini's model list is fully paginated and uses the stable v1 API.** New models beyond the first 50 results are no longer silently dropped, and generateContent, batchGenerateContent, operation polling and model listing all use v1.
- **Fix: a full code review pass.** Local-endpoint HTTP errors no longer raise `UnboundLocalError`; a model test no longer parks Gemini for 30 minutes; blacklist updates are thread-safe; `thinking_budget: 0` works as an explicit override; local endpoints honour variants; usage is logged once; Anthropic system prompts are elided in debug logs; the raw JSON editor refreshes on open and no longer discards tab edits; Restore Defaults clears model variants; parallel batch jobs are no longer driven by two threads; the model updater no longer overwrites concurrent setting changes or consumes the daily slot after a failed run.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v9.0.3...v9.1.0

## 9.0.3 (2026-11-19)

### Fixed

- **Fix: "Prevent computer sleep during batch generation" (and "Trigger AnkiWeb sync after batch generation completes") now save and persist.** Both checkboxes were read when a batch started, but `save_config` never wrote `batch_prevent_sleep` / `batch_sync_after` and `load_config_into_ui` never restored them. Saving the dialog dropped the keys entirely, so the checkbox reverted to its default the next time the dialog opened. Both are now stored in `config.json` and restored on load; existing configs pick up the defaults (sleep prevention off, sync after batch on).

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v9.0.2...v9.0.3

## 9.0.2 (2026-11-19)

### Added

- **New: Test → Test Newly Fetched** in both the per-provider Fallback Priority and the Advanced Global Fallback Priority windows. Tests every 🆕 model from the last fetch in one run, searching both the Enabled and Disabled lists, so newly discovered models can be validated without checking or highlighting each row.

### Fixed

- **Fix: multithreaded batch generation is now genuinely on by default.** `config.json` already defaulted `multithread_providers` to true, but three code paths fell back to `false` when the key was absent, so one settings save could persist `false` permanently. Missing keys now mean true, and re-showing an already-open settings dialog refreshes the checkbox from disk unless the user changed it.
- **Fix: zero-quota 429s no longer exhaust every key and model.** A 429 whose body reports `quota_limit_value: 0` (project/region has no quota at all) now parks the provider process-wide for 30 minutes instead of walking 13 keys × 13 models and blacklisting each combination. The park is honored by provider selection, the standard fallback loop, the global-priority loop, and batch's single-provider path.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v9.0.1...v9.0.2

## 9.0.1 (2026-11-18)

### Fixed

- **Fix: browser right-click "Batch Generation..." now opens the Batch Generation tab** (previously landed on Mobile Support due to a lazy-tab index shift when replacing placeholder tabs).

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v9.0.0...v9.0.1

## 9.0.0 (2026-11-18)

An optional fourth mnemonic hint joins the three standard hints, with the factual warning moved to the end.

### Added

- **Optional 4th Mnemonic Hint** (new General-tab toggle, off by default): when enabled, generation produces 4 hints in a research-backed order — (1) brief context, (2) key concept, (3) a mnemonic/memory trick for the correct answer, (4) discriminating clue or common error.
- The factually-wrong ⚠️ warning moves to hint 4 while the mnemonic is enabled, so the correction is the last thing you read.

### Changed

- Applies everywhere: manual generation, auto-generate, pre-generation, and batch. Existing hints are untouched until regenerated.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.6.23...v9.0.0

## 8.6.23 (2026-11-18)

### Changed

- **Priority-window Fetch All skips disabled providers**: The "Fetch All" button in the Advanced Fallback Priority window no longer fetches model lists for providers you've disabled — matching the main dialog and background updater.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.6.22...v8.6.23

## 8.6.22 (2026-11-17)

### Added

- **New tests**: 10 unit tests covering rotation stop-on-429/404 and disabled-provider filtering.

### Changed

- **Smarter model-fetch key rotation**: Rate-limit (429) and not-found (404) responses now stop key rotation after the first attempt instead of burning through every stored key — one request instead of one per key.

### Fixed

- **Disabled providers are no longer fetched**: The daily background model-list update and the "Fetch All" button now skip providers you've disabled, eliminating pointless API traffic (and errors from offline/wrong-URL disabled providers).

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.6.21...v8.6.22

## 8.6.21 (2026-11-14)

### Fixed

- **Fix post-batch sync thread error**: Scheduled the sync on the main thread via `run_on_main` to avoid `run_in_background` being called from a background thread.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.6.20...v8.6.21

## 8.6.20 (2026-11-14)

### Changed

- **Improved batch sync**: Switched post-batch sync to headless `sync_collection` (like Auto-Sync addon) so it runs in the background without stealing focus.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.6.19...v8.6.20

## 8.6.19 (2026-11-14)

### Fixed

- **Batch sync & sleep prevention**: Added two options to the Batch Generation tab — "Trigger AnkiWeb sync after batch completes" (default on) and "Prevent computer sleep during batch generation" (default off).

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.6.18...v8.6.19

## 8.6.18 (2026-11-13)

### Fixed

- **Fix config dialog crash**: Deferred config loading so all tabs are built before accessing their widgets, fixing the `mod_ctrl` AttributeError when opening Settings with lazy-loaded tabs.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.6.17...v8.6.18

## 8.6.17 (2026-11-13)

### Changed

- **Faster config dialog**: Tabs are now built lazily (on first selection) instead of all 8 being constructed up front, reducing the dialog open time significantly.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.6.16...v8.6.17

## 8.6.16 (2026-11-13)

### Changed

- **Parallel batch jobs**: When a new batch job is queued while another is already running and uses a different provider, it now runs in parallel instead of waiting for the first job to finish. Jobs sharing the same provider still queue sequentially.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.6.15...v8.6.16

## 8.6.15 (2026-11-10)

### Changed

- **Emergency revert of v8.6.14**: The nested `<script>` wrapper introduced in v8.6.14 is stripped by Anki's contenteditable editor, leaving empty hint blocks and breaking auto-generation. This release reverts to the raw-JSON block format and runs a one-time recovery migration that converts any script-wrapped blocks back to raw JSON, preserving all hints/options data.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.6.14...v8.6.15

## 8.6.14 (2026-11-09)

### Fixed

- **Hidden Hints JSON No Longer Appears in the Browser**: The hidden `ai-hints-json` block was stored as plain text inside a `<div>`, so Anki's Sort Field column (and any HTML-stripping view) showed the raw JSON whenever the block was in the first field. The payload is now wrapped in a nested `<script type="application/json">` element, which Anki's `strip_html` ignores while the reviewer and mobile scripts can still read it. Existing notes are migrated automatically in the background on the first launch after updating.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.6.13...v8.6.14

## 8.6.13 (2026-11-04)

### Changed

- **Clearer Fetch Errors**: When model fetching fails, the dialog now surfaces the underlying error (e.g. invalid API key, rate limit) instead of a generic "Check connection" message, so misconfigured keys are easy to spot.

### Fixed

- **HuggingFace Model Fetch Fixed**: "Fetch Models" for HuggingFace always returned no models because the code returned a hardcoded (and empty) suggestion table instead of querying the API. It now queries `https://router.huggingface.co/v1/models` and populates the model list like other OpenAI-compatible providers.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.6.12...v8.6.13

## 8.6.12 (2026-11-03)

### Changed

- **Batch Force Provider/Model Dropdowns Now Reflect Your Config**: The Batch tab's "Force Provider" selector only listed the 12 built-in providers and missed any user-configured custom providers, and the "Force Model" selector was always empty because it read a hardcoded (and intentionally empty) suggestion table. Both now populate from your actual configuration — custom providers appear in the provider list, and the model list shows the configured primary + fallback models for the selected provider (including custom and local providers).

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.6.11...v8.6.12

## 8.6.11 (2026-11-02)

### Changed

- **No More Hints From a Removed or Replaced Cloze**: A newly added or re-added `cN` could display hints/options that belonged to an earlier cloze (or to another card) until the card was regenerated. External edits such as `Remove Clozes` leave the old keyed `cN` payload in the note's hidden JSON; Python correctly detected the `_src` mismatch and reported "no valid data", but the reviewer script then fell back to the raw note block and rendered the stale entry anyway. Python now passes an authoritative per-card payload (including an explicit "no data" state) and the frontend no longer reads raw `.ai-hints-json` blocks when that authoritative answer is present. The card shows the Generate state immediately and auto-generation fills in the correct hints for the current cloze.

### Fixed

- **Stale Cloze Detection Covers Every Field**: The `_src` check previously looked only at the first note field, so note types that keep the cloze deletion in a later field could still trust stale data. Detection and `_src` snapshots now scan all fields, and the regression suite covers a reused `c2` slot plus a cloze stored in a second field.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.6.10...v8.6.11

## 8.6.10 (2026-10-31)

### Fixed

- **Mobile Template Install No Longer Aborts on a Broken Note Type**: "Install templates" previously wrapped the whole loop in one try/except, so a single note type whose template referenced a missing field (e.g. `Field '* Make 2 cards?...' not found`) aborted the entire install and left every other note type untouched. Each note type is now processed and saved independently; failing ones are skipped and reported in the status label, while the rest still get the AI-Hints block. Same hardening applied to "Remove templates".

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.6.9...v8.6.10

## 8.6.9 (2026-10-31)

### Changed

- **Batch Verification Restored**: `_missing_hint_cids_on_main` had its body accidentally dedented to class level in the v8.6.2 rewrite, so the method returned `None` and never marshalled collection access to the main thread. Re-indented so verification runs on the main thread again; the marshalling regression test passes.
- **Patch Modules Reorganized**: moved `anki_terminator_patch`, `hotmouse_patch` and `tts_addon_patch` into the `addon/patches/` package.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.6.8...v8.6.9

## 8.6.8 (2026-10-28)

### Fixed

- **Global Fallback Priority Crash Fix**: Opening or resizing the Advanced → Global Fallback Priority dialog on Anki 26.08 / Qt 6.11 could raise `TypeError: 'NoneType' object is not subscriptable` in `_row_pair`. Qt now delivers a synchronous show/resize while `setRowCount()` has created rows but before their items are attached, so the lazy widget materializer unpacked `None`. Unpopulated rows are now skipped by the materializer, harvester, filter text, row capture, and list readers; they are materialized on the next show/resize once their items exist.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.6.7...v8.6.8

## 8.6.7 (2026-10-24)

### Changed

- **Release Pipeline Check**: Version bump with no behaviour changes, used to verify the automated GitHub release → AnkiWeb upload path end to end (build from tag, asset attach, byte-for-byte listing verification).

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.6.6...v8.6.7

## 8.6.6 (2026-10-24)

### Changed

- **Config Dialog Restored**: v8.6.4/v8.6.5 shipped a truncated `config_ui/main_dialog.py` that was missing 21 methods. Opening the dialog could fail with `'ConfigDialog' object has no attribute 'model_fallbacks_data'` on save, and provider/model management methods (`refresh_custom_list`, `on_fetch_models`, `on_add_custom`, …) were gone. The complete dialog is restored, and a new static regression test fails the build if the loader is ever truncated again.
- **Quieter Config Writes**: `meta.json` is no longer rewritten (or logged) when the merged result is identical to what is already on disk. Switching config tabs now persists only `last_active_tab` instead of silently saving the whole unsaved dialog state, which was the source of the repeated `meta.json written` lines.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.6.5...v8.6.6

## 8.6.5 (2026-10-24)

### Fixed

- **Config Dialog Crash Fix**: Fixed `'ConfigDialog' object has no attribute 'model_fallbacks_data'` when saving settings. The attribute was only being set inside the "Update Now" button handler; it is now initialized during normal config load.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.6.4...v8.6.5

## 8.6.4 (2026-10-24)

### Changed

- **Auto-Update Model Lists**: New "Auto-Update Model Lists" toggle (General tab, default on) that periodically fetches each configured provider's current model list and prunes deprecated / no-longer-returned entries from both the per-provider and global fallback priority lists. Runs in the background at most once per day; "Update Now" runs it immediately.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.6.3...v8.6.4

## 8.6.3 (2026-10-20)

### Fixed

- **Delete Button Reliability Fix**: Clicking the red ✕ now deletes the hint/option instead of sometimes falling through to inline-edit mode. Hardened the click handler with `stopImmediatePropagation` and a target check so a stray modifier-less click delivered right after a fast Ctrl+click can no longer start editing. Warning hints delete the same way.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.6.2...v8.6.3

## 8.6.2 (2026-10-19)

### Changed

- **Test Suite Fully Green**: Fixed the remaining `test_batch_manager` failure (the `_missing_hint_cids_on_main` helper was accidentally de-indented out of the class during the edit) and the `test_group_same_models` teardown fix. All 42 test files pass individually.

### Fixed

- **Batch Generation No Longer Reports Success on an Empty Write**: A single-card batch job could log "All 1 cards successfully have hints now" and "Successfully processed all 1 cards" while writing nothing to the note — the verifier trusted the in-memory pre-generation cache, which had just been populated by the generation attempt itself, instead of checking the note. The verifier now consults the on-disk note only (hints or options present), treats unresolvable cards as missing rather than "done", and no longer reports success when nothing was written.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.6.1...v8.6.2

## 8.6.1 (2026-10-15)

### Changed

- **Warning Hints Delete Like Any Other Hint**: Factual-error ⚠️ hints no longer carry their own `❌ Remove Warning` button with a confirmation popup. They render exactly like normal hints — hold `Ctrl`/`Cmd` and click the red **✕** to remove one, `Ctrl`+click to edit it in place — and the deletion is undoable with `Ctrl+Alt+Z` like every other inline edit.
- **Test Suite Fully Green**: Fixed the `test_group_same_models` failure (the module's `sys.modules` teardown removed the `aqt` fakes that `logger.tooltip()` needs at call time) and removed the dedicated warning-removal path from the reviewer template. All 42 test files pass individually.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.6.0...v8.6.1

## 8.6.0 (2026-10-13)

One-click hint/option deletion in the reviewer, with every inline edit now undoable.

### Changed

- **Delete a Hint or Option With One Click**: Holding `Ctrl`/`Cmd` in the reviewer now reveals a red **✕** at the right end of every hint and option, alongside the existing **+ Add** chip. Click it and the item is removed from the note immediately — no regeneration, no API call, and no confirmation dialog. Deleting an option re-points the saved correct answer to the new first option, so the card stays consistent; removing the last hint *and* option still clears the card as before.
- **Every Inline Edit Is Now Undoable**: `Ctrl+Alt+Z` / `Ctrl+Alt+Shift+Z` step back through your own edits, not just AI writes. Appending with **+ Add**, deleting with the new **✕**, and editing text in place all snapshot the previous state onto the same per-card history, so a mistyped or unwanted change is one shortcut away from reversed. Previously these edits were saved directly to the note and were unrecoverable without re-reading the field by hand.

### Fixed

- **Delete Buttons Never Leak Into Card Content**: The HTML-only scraping fallback reads each rendered list item's HTML. The new ✕ is excluded from that read, so the control can never be scraped back in as hint text and fed to the AI on the next generation.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.5.1...v8.6.0

## 8.5.1 (2026-10-13)

### Changed

- **Faster Card Browser**: The hidden-JSON cleaner attached to Anki's `browser_did_fetch_row` hook ran on every cell of every row on every repaint, rebuilding its match pattern each time — so cells containing no AI data at all still paid the full cost. The pattern is now compiled once at load, text that cannot contain a hint block or hint JSON returns immediately, and the JSON scan decodes in place instead of copying the remainder of the string for every `{` it encounters. Cleaning a typical cell is ~30–50× faster (CSS/JS-heavy fields ~100×), so browsing, searching and scrolling stay responsive while the add-on is installed. Cleaning results are unchanged.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.5.0...v8.5.1

## 8.5.0 (2026-10-11)

### Changed

- **Publishing a Release Now Updates AnkiWeb by Itself**: Cutting a GitHub release runs the unit tests, rebuilds the `.ankiaddon` from the tag, attaches it to the release and uploads it to AnkiWeb in one go, refreshing the listing's description from `README.md`. There is no manual upload step any more. An existing release can be rebuilt the same way from Actions → Release → Run workflow, and a `dry_run` option rehearses the whole pipeline without publishing anything.
- **Fresher Builds**: The packaged add-on is now built with the current LaTeX fixer, after a stale submodule pin had been shipping builds without it.

*This release changes the build and release tooling only — the add-on code is identical to 8.4.2.*

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.4.2...v8.5.0

## 8.4.2 (2026-10-10)

### Fixed

- **Inline Editing Allowed on Stale Cloze Data**: Editing a hint/option is no longer blocked with "Editing is disabled on this card" when the cloze content changed since generation. The stale payload loads for editing, and saving re-snapshots `_src` to the current cloze text — re-basing the edited data onto the new content so it becomes fresh again instead of requiring a full regeneration first.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.4.1...v8.4.2

## 8.4.1 (2026-10-10)

### Changed

- **Background Writes Are Undoable/Redoable Per Card**: Results saved in the background — off-screen pre-generation direct saves (`pregen_direct_save`) and foreground generations that finish after you moved to another card — now snapshot the previous per-card state like any other AI write. `Ctrl+Alt+Z` / `Ctrl+Alt+Shift+Z` on that card steps back through them (replaced result → … → original) and forward again, instead of reporting "no previous AI update" / "nothing to redo for this card". Native Anki undo is unaffected.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.4.0...v8.4.1

## 8.4.0 (2026-10-04)

### Changed

- **Don't Mark Temporarily Missing Clozes as Skipped**: During review, Anki can briefly expose a newly created cloze card before its cloze content is visible to the add-on. A contentless reviewer/pre-generation attempt now leaves the note unchanged instead of persisting `{"_skipped": true}`, and pre-generation continues to the next queued card.
- **Clear Is Available for Skipped/Empty Card Data**: The reviewer Clear control is no longer hidden when the active card data contains no hints/options (including a saved skipped marker). Clear removes the marker and skipped tag so generation can be tried again later.
- **Show the Generating Model Beside Options**: The Options header now displays the `_model` value saved in the card's AI-Hints JSON, when available.
- **Validate Cached Pre-Generation Data**: New pre-generated cache entries retain the prompt source and are checked against the current card before use. Stale cached data is discarded, and a cache hit cannot override a fresh generation already running for that card. Legacy entries without source metadata remain supported. Active generations are not discarded solely because you edit the card while they run.

### Fixed

- **Prevent Overlapping Generations from Overwriting Newer Results**: Canceling a request invalidates that attempt, and late completions (including lingering provider responses) are discarded if canceled or superseded by a newer generation for the same card.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.3.4...v8.4.0

## 8.3.4 (2026-10-04)

### Changed

- **Validate Cached Pre-Generation Data**: New pre-generated cache entries retain the prompt source and are checked against the current card before use. Stale cache data is discarded, and a cache hit cannot override a fresh generation already running for that card. Legacy cache entries without source metadata remain supported.
- **Don't Mark Temporarily Missing Clozes as Skipped**: During review, Anki can briefly expose a newly created cloze card before its cloze content is visible to the add-on. A contentless reviewer/pregen attempt now leaves the note unchanged instead of persisting `{"_skipped": true}`, and pre-generation continues to the next queued card.

### Fixed

- **Prevent Overlapping Generations from Overwriting Newer Results**: Canceling a request now invalidates that attempt, and any late completion (including a lingering provider response) is discarded if canceled or superseded by a newer generation for the same card.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.3.3...v8.3.4

## 8.3.3 (2026-10-03)

### Added

- **`+ Add` Moved Onto the Header Line**: Holding `Ctrl`/`Cmd` used to insert a full-width row at the end of each list, shoving the hints and everything below it (including the card's second field) down by ~57px. The add control is now a small chip sitting immediately to the right of the `Options:` / `Hints:` label, in the header row that already existed — so nothing moves when it appears. While you are typing into it, it expands into a panel over the list, so editing doesn't shift the card either. Sections rendered without a label keep the same zero-height behaviour as before.

### Changed

- **Faster Return From an Outage**: The connectivity monitor polled on a flat 30-second interval even while offline, so generation sat idle for up to half a minute after the network came back. It now checks every **3 seconds while offline** and backs off to 30 seconds once online.
- **Generation Resumes by Itself When the Network Returns**: The offline notice promised "Generation will resume when connectivity returns", but nothing implemented it — the card stayed bare until you clicked Generate again. A card paused by the offline check is now retried automatically on reconnect (and only then, so a reconnect can never fire a duplicate or billed request); if nothing was paused, the normal pre-generation refill runs as before.
- **No More Fake "Generating…" Button**: After an offline or failed attempt the button restored whatever text it happened to be showing — which was the optimistic `✨ Generating… (Stop)` label, while its animation class had already been removed. That left a button that looked busy but had no blue pulse. Each button now records its resting label at creation and restores that instead.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.3.2...v8.3.3

## 8.3.2 (2026-10-02)

### Fixed

- **`+ Add` Textbox No Longer Collapses**: Holding `Ctrl`/`Cmd` reveals the **+ Add** row, but as soon as you released `Ctrl` after `Ctrl`+clicking it, the textbox vanished before you could type — the row hides whenever `Ctrl`/`Cmd` is not held, and the editor lives inside that row. The row now stays visible for as long as its textbox is open, so you can let go of `Ctrl` and type straight away (still commits on `Enter`, `Escape`, or blur, and still hides again once closed). Editing existing hints and options was never affected.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.3.1...v8.3.2

## 8.3.1 (2026-10-01)

### Fixed

- **Batch No Longer Loops Forever on Cards With a Missing Cloze**: A card whose cloze deletion is absent from the note (e.g. a `c1` card on a note that only contains `{{c2::…}}`) has no content, so the batch marked it skipped — but the orphaned-cloze-key purge then deleted that skip marker in the same save. The card was re-queued on every verification pass until the 10-pass cap, ending each run as a permanent error (`✨ 18 / 20 cards · ⚠️ Errors: 2`). Skip markers are no longer purged, so the card is marked skipped once and the run finishes clean.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.3.0...v8.3.1

## 8.3.0 (2026-09-26)

### Added

- **Add Hints and Options Inline**: Holding `Ctrl`/`Cmd` in the reviewer now also reveals a **+ Add** row at the end of each Hints and Options list. `Ctrl`+click it, type the new text, and press `Enter` (or `Escape`/blur) to append it — no regeneration and no extra API call. The row stays hidden during normal review, and a blank entry adds nothing.
- **Add Rows Excluded From Scans and Hotkeys**: The new `+ Add` rows are skipped by the HTML scraping fallback and by the number-key option hotkeys, so they can never be read as hint text or selected as an answer.

### Changed

- **Correct Answer Unaffected by Appends**: An appended option is always a distractor; the existing correct answer (first option) is never moved or replaced.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.2.5...v8.3.0

## 8.2.5 (2026-09-20)

### Changed

- **Provider Rename Synchronization**: Renaming a provider from the edit window now updates its rows and settings in the open Advanced Fallback Priority window, including thinking levels, timeouts, and saved provider-keyed configuration.

### Fixed

- **Provider Edit Dialog Crash Fixed**: Restored the missing custom error-code checkbox helper so opening a provider's edit window no longer raises `AttributeError: CustomProviderDialog has no attribute _add_skip_checkbox`.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.2.4...v8.2.5

## 8.2.4 (2026-09-15)

### Changed

- **Direct Background Card Saves**: When a foreground generation finishes after you move to another card, the result is saved directly to its original card in the background instead of being discarded or placed in the pre-generation cache. The background write does not update the visible card and does not add an entry to the add-on's `Ctrl+Alt+Z` history.
- **Optional Direct Pre-Generation Saves**: New General → **Save pre-generated data directly to cards (skip cache)** setting (`pregen_direct_save`, off by default). When enabled, off-screen pre-generation writes directly to each card; when disabled, the existing `pregen_cache.json` behavior remains unchanged. Direct pre-generation writes also skip the add-on's custom undo history; native Anki undo is unaffected.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.2.3...v8.2.4

## 8.2.3 (2026-09-15)

### Changed

- **Transient Errors Rotate Keys Across Generations, Not Provider-Skip**: Transient 429/503 errors now mark the failed key and abandon the provider for that card only — the next generation rotates to the next key (cyclic rotation across cards). No whole-provider skip is applied; the key's normal cooldown governs when it rejoins the rotation. The provider ✏️ edit window's **Skip on** row (checkboxes + type-in + × remove) remains, but it now controls one-attempt-per-card behavior rather than a 60s provider-wide wall-clock pause.

### Fixed

- **Fix IndentationError in Config Dialog**: Restored `config_ui/widgets.py` indentation after edits so the add-on loads cleanly on Anki startup.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.2.2...v8.2.3

## 8.2.2 (2026-09-15)

### Changed

- **Per-Provider Transient Skip Codes**: The transient provider-skip (whole provider skipped for the current generation on HTTP errors, 60s cooldown) is now configurable per provider and per error code from the provider ✏️ edit window's **Skip on** row — checkboxes for common codes (429, 500, 502, 503, 504), a **+ code** box to type in any other status code, × to remove custom codes, and ↺ to reset to the global defaults. Uncheck all to never skip that provider. Stored in the new `transient_skip_providers` config key (`{provider: [codes]}`); missing providers follow the global `transient_skip_error_codes` default `[429, 503]`. Renaming a custom provider carries its skip setting along.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.2.1...v8.2.2

## 8.2.1 (2026-09-14)

### Changed

- **Skipped Cards Are Never Auto-Generated**: Pre-generation and auto-generation now respect the `_skipped` flag, so skipped cards are no longer picked for pre-gen buffers or regenerated by the current-card auto path. Only explicit **Regenerate** (the Generate button) works on a skipped card — even `auto_regenerate_all` leaves it untouched. Unskip to make it auto-eligible again.
- **Minimal Skipped Cards**: Skipped blocks are now stored as only `{"cN": {"_skipped": true}}` — the empty `hints`/`options` arrays, the stale `_src` answer snapshot, and the decorative wrapper attributes (`data-ai-hints-addon-id`, `contenteditable`, `data-show-hints`/`data-show-options`) are removed.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.2.0...v8.2.1

## 8.2.0 (2026-09-13)

### Changed

- **Transient Provider Failures Skip Cleanly**: Normal generation now skips a provider immediately after `429 Too Many Requests` or `503 Service Unavailable` instead of retrying every key and model in the same generation. The next configured provider is tried immediately, while the unavailable provider enters a short cooldown and is retried on a later generation. Model tests still rotate keys for diagnosis.
- **Single Improved Learning Prompt**: Replaced the duplicate prompt definitions with one shorter `system_prompt` that retains the important SRS, cloze, factual-warning, subject-specific, distractor, language, MathJax, and JSON-format rules. Factual corrections must use `⚠️` and generated output uses one canonical schema.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.1.2...v8.2.0

## 8.1.2 (2026-09-12)

### Changed

- **🛠️ Batch Linger Retries Disabled by Default**: Batch lingering retries are now `false` by default to prevent silent hangs and wasted quota on models that are genuinely slow or dead. Users can enable retries via the new "Allow batch linger retries" toggle in Advanced → Model Cooldowns & Blacklist. Enabled retries work as before with higher-priority late-result wins.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.1.1...v8.1.2

## 8.1.1 (2026-09-11)

### Changed

- **Offline-Parked Workers Self-Resume**: A worker parked on 🌐 Offline now proceeds when a peer thread is actively serving the queue (proof the offline verdict is a false negative, e.g. the DNS-port probe blocked while HTTPS works). Genuinely offline requests still fail fast and requeue normally.
- **⚡ Force Start Unsticks the Current Job**: With a live or dormant job, Force Start resumes/unsticks that job (clears pause, bypasses offline parking) instead of queueing a duplicate. Fresh forced runs only happen when idle. The bypass is transient and resets on stop/finish.

### Fixed

- **Queued Jobs List Renders Again**: Fixed a `NameError` that crashed the status refresh the moment a second job was queued — freezing the whole Batch status view with no log trace. The render path is fixed and status update failures now log instead of failing silently.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.1.0...v8.1.1

## 8.1.0 (2026-09-10)

### Changed

- **Ignore Network/Offline Checks**: New Advanced → Model Cooldowns & Blacklist toggle (`ignore_network_checks`) for false-positive offline detection. Honored on every path — batch workers, reviewer manual/pregen/autogen, fallback loops, linger waits, and blacklist decisions — so a wrong 🌐 Offline verdict no longer parks all generation.
- **⚡ Force Start (Batch)**: New one-run button next to Initiate Queue that skips the API-key readiness check and ignores offline detection for that run only (saved settings untouched; the dormant-queue resume prompt still applies).
- **Lighter Batch Footprint**: Progress state saves at most every 30s during steady progress (immediate on lifecycle events) and no longer persists volatile per-model timeout tables — the state file drops from ~1MB to KBs. Model candidate lists are cached 15s per provider, blacklist skips log one summary line instead of one per model, and idle workers poll every 5s instead of 2s.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.0.2...v8.1.0

## 8.0.2 (2026-09-08)

### Changed

- **Batch Status Log Keeps Scroll Position**: The Running & Pending Batches view no longer snaps to the top on every refresh — it preserves fractional scroll position (stays pinned at bottom when at bottom, stays put mid-list) and backs off if you scroll during the update.

### Fixed

- **Per-Provider Fallback Search Fixed**: The search box in per-provider Fallback Priority dialogs now filters both Enabled and Disabled lists (previously only the Enabled list was filtered, so searches looked broken). Matches the Advanced Global Fallback dialog behavior.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.0.1...v8.0.2

## 8.0.1 (2026-09-08)

### Changed

- **Batch Confirm With "View in Browser"**: The pre-run confirmation is now a 3-way **Proceed / View in Browser / Cancel** dialog showing the exact queued cards in Anki's Browser. Viewing never closes the dialog and never discards the scan, so Proceed needs no rescan. The dialog is fully non-modal (Anki stays usable while open) and never steals window focus.
- **Batch Scan Skips Already-Skipped Cards**: Cards already marked `_skipped` (manual or automatic) are treated as done instead of missing, so every bulk run no longer re-queues and re-generates them. Unskip a card to make it eligible again.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v8.0.0...v8.0.1

## 8.0.0 (2026-09-06)

### Changed

- **Fast Large Fallback Lists**: Enabled/Disabled fallback lists now share one lazy implementation for both per-provider and global fallback dialogs. Reordering, sorting, drag-and-drop, list switching, and row controls avoid rebuilding or materializing thousands of rows.
- **Independent List Controls**: The highlighted fallback list is the target for shared reorder, remove, and test controls. Each list has its own search field, and empty-list space can be selected as the active target.
- **Cross-List Drag and Drop**: Models can be dragged between Enabled and Disabled lists while preserving order and per-model settings.
- **Safer Provider Renames**: Renaming a custom provider carries its models, fallback rows, disabled states, keys, priorities, thinking levels, and timeouts instead of dropping rows as orphaned providers.
- **Reliable Batch and Cache Progress**: Batch scan progress counts actual cards, and concurrent pre-generation cache writes use unique temporary files.
- **UI Safeguards**: Scrolling settings no longer changes closed dropdown values, and the final enabled fallback model may be disabled when an empty Enabled list is intentional.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v7.2.7...v8.0.0

## 7.2.7 (2026-09-04)

### Changed

- **Autogen Now Does Full Card Refresh**: `auto_generate`/`pregen` completions now call `refresh_current_card()` so the compiled card HTML already contains the new hints. Only manual Regenerate keeps the `refresh + JS push` combo (`51b68ea`); auto paths no longer rely on `window.aiHintsUpdateData` alone, restoring the `495c166`/`e7b2043` clean-refresh behavior that prevents transition-race stale faces.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v7.2.6...v7.2.7

## 7.2.6 (2026-09-04)

### Changed

- **Match Per-Provider Respects Disabled Providers**: **Advanced Global Fallback → Match Per-Provider Enabled** no longer pulls models from disabled providers. Previously the active/first model of a disabled provider (e.g. grok/xAI, chatgpt/openai when disabled) was still treated as enabled and landed in the Global Enabled list. `provider_enabled_pairs` now skips any provider listed in `disabled_providers`, so the global Enabled set mirrors only truly enabled per-provider rows.
- **Faster Batch Initiate Scan (Grouped by Note)**: **Batch → Initiate Queue** scanning is now batched by note: sibling cloze cards sharing a note are checked once, notes without any `ai-hints-json` marker are skipped without parsing, and the `cards` table is queried in 900-row SQL chunks instead of one-by-one `get_card()` calls. A single `CardParser` instance and throttled progress updates (8% interval) replace per-card parser construction and 10-card `processEvents()` churn. Large decks (10k+ cards) now start 3–8× faster; cloze-heavy decks see the biggest gain. Falls back to the original per-card loop on any error.
- **Searchable Source Deck Stays Available**: `Batch → Source Deck` `QCompleter` model is now rebuilt in `_refresh_deck_list()` after every `clear()`/`all_names()` so the live substring filter does not go stale after deck add/delete or profile switch.
- **Batch Scan Progress Closes on Completion**: `Scanning notes 131 of 140...` now `close()`s at `100%` on both fast and fallback paths instead of lingering at `Scanning notes 140 of 140`.

### Fixed

- **Batch Skipped Cards No Longer Loop**: `Verification Pass` now treats empty/missing-cloze cards (`is_card_skipped`) and deleted cards as done instead of `still missing`, so a `22 → 4` run no longer loops through `Pass #4…#10` with `4 cards still missing hints` until the 10-pass cap.
- **Batch Scan Progress No Longer Spurious-Cancels**: `QProgressDialog("Cancel")` `wasCanceled()` on window-close/ESC is now disabled (`setCancelButton(None)`) during Initiate scan, preventing `Scanning canceled by user.` aborts when the dialog loses focus.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v7.2.5...v7.2.6

## 7.2.5 (2026-09-04)

### Changed

- **Searchable "Source Deck" Dropdown (Live Filter List)**: In the Batch tab, the **Source Deck** field is now clearly searchable — it shows a **"Search decks…"** placeholder and a "type to search" tooltip. As you type, a live filtered list of matching decks appears right below the field (substring, case-insensitive), including the special **"Entire Collection"** entry; pick from it or keep typing. The filtering popup is capped (16 rows / 320px) so it never spans the screen.
- **Clear Fallback-Mode Indicator**: The Providers tab now makes it unmistakable which fallback mode is active. When **Advanced Fallback Priority (Global List)** is on, a green **"Mode: Advanced Global Fallback active"** banner appears, the **Advanced Fallback Priority...** button turns solid green, and the per-provider rows are visually dimmed (grayed out) to show the global list governs cross-provider order — but every per-provider control stays fully interactive (keys, models, enable toggles, per-provider fallbacks, fetch/test/timeouts are all still read at runtime). When unchecked, the banner switches to a neutral **"Standard per-provider fallbacks"** note and the rows return to full opacity, so you always know which path the fallback engine will take.
- **Per-Provider Controls Accessible With Advanced Fallback**: Turning on the global fallback list no longer disables the provider-row buttons — it only dims them for clarity, keeping Edit / Fallbacks / Fetch / Test / Move / toggles usable.
- **Cooldown Providers Exit the Pass Instead of Spinning**: With multithreaded batching, a provider whose models are all blacklisted/on cooldown now leaves the pass when a peer is actively serving the queue, instead of endlessly re-checking the blacklist and keeping idle threads alive. A lone provider stuck entirely on cooldown waits up to a bounded stall (batch timeout + 60s) before ceding to the Verification Pass, so a dead key set can't pin the pass open.
- **Visible "Draining" Batch State**: When the queue hits "0 left" but worker threads are still finishing in-flight requests, the batch status now shows a 🧼 **Draining** notice (how many requests remain and how long the longest has run) so a batch that is winding down no longer looks stuck.

### Fixed

- **Source Deck Dropdown No Longer Spans the Screen**: The Batch tab's Source Deck chooser and its autocomplete popup are height-capped (16 rows / 320px), so a large deck list can't take over the whole display window; typing-based search still narrows the list normally.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v7.2.4...v7.2.5

## 7.2.4 (2026-09-03)

### Changed

- **Fallback Test Status Restoration**: Fallback model tests again show the active `Testing...` state, final status, and detailed result tooltip beside each model after the fallback-table redesign.
- **Blacklist Cooldown Indicators**: Fallback model rows and provider status labels now show the blacklist indicator and remaining cooldown time when a model is temporarily unavailable.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v7.2.3...v7.2.4

## 7.2.3 (2026-09-03)

### Changed

- **Reviewer Refresh After Regeneration**: Explicitly regenerating hints from the reviewer bottom bar now refreshes the card face so the new AI data is visible immediately.
- **Skipped Card Retry**: Cards that were skipped due to missing cloze content are now eligible for regeneration once the content is present, instead of being treated as already-generated.
- **Horizontal Log Scrolling**: The Logs tab now preserves long lines and allows horizontal scrolling instead of wrapping them.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v7.2.2...v7.2.3

## 7.2.2 (2026-09-03)

### Changed

- **Deterministic Fallback Ordering**: The provider/model picker and fallback dialogs now iterate providers in a stable order, so the same active and fallback rows stay in the same sequence across runs instead of depending on hash/set ordering.
- **Undo / Redo Cache Hygiene**: Reviewer undo and redo now invalidate cached hint-block lookups after restoring card content, so stepping backward and forward between AI writes always targets the current note state.
- **Logs and Cache Test Isolation**: Headless logs-tab and time-based regression tests now restore shared `aqt` state between cases, keeping the release test suite stable without changing runtime behavior.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v7.2.1...v7.2.2

## 7.2.1 (2026-09-03)

### Changed

- **Fallback Drag-and-Drop Reordering**: Models in both fallback windows can now be dragged to reorder them in the Enabled or Disabled list. Multi-row selections move together, model labels and row metadata remain intact, and transient Qt rows are safely ignored instead of causing crashes.
- **Smooth Drag Placement Preview**: Dragging near the top or bottom of a fallback list now scrolls gradually rather than jumping, while a glowing divider shows exactly where the selected models will be placed.
- **Fallback Windows Stay Non-Modal**: The Advanced Global Fallback window no longer blocks the main configuration UI or other Anki windows. Changes are saved on OK and discarded on Cancel or close.
- **Logs Tab File Controls**: The Logs tab now shows the canonical profile-scoped log path with Copy Path and Open Log Folder actions. Refresh, Copy, and Clear Log are grouped on the same row to reduce filter-label overflow.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v7.2.0...v7.2.1

## 7.2.0 (2026-09-03)

### Changed

- **Group Same Models Order Helper**: The Advanced Global Fallback Priority dialog has a new **Group Same Models** button that clusters rows for the same model together across providers (first-seen model order, provider order within each cluster preserved), so shared models served by several providers can be ordered once and the preferred provider entry ranked first. Matching ignores vendor prefixes (`openai/gpt-4o` matches `gpt-4o`), `:free` suffixes, case, and punctuation (`claude-haiku-4.5` matches `claude-haiku-4-5`, `qwen3-32b` matches `qwen-3-32b`); verified against 2134 real fetched model names with no false merges. Fallback still tries rows top to bottom and no config format changed.
- **Excel-Style Fallback Table**: The Advanced Global Fallback Priority dialog is now a **Provider | Model | Thinking Level | Timeout (s) | Status** table instead of a single-column list. Clicking any column header sorts by that column (click again to reverse, with an arrow indicator); check states, status highlights, and selection survive re-sorting. Manual ordering still uses Move Up / Move Down (drag & drop removed).
- **Separate Enabled / Disabled Lists**: The Advanced Global Fallback Priority dialog now shows two tables side by side behind a draggable splitter in one window — **Enabled priority order** (the rows actually tried, top to bottom) and **Disabled / available**, each with its own ▲ Up / ▼ Down buttons. Every column header is draggable to resize. Unchecking a row moves it to Disabled; checking one there moves it back to Enabled (appended at the end). Group Same Models, Move, and header sorting each operate within their own list so one list's order never disturbs the other's; fetched models land in Disabled. The redundant Sort menu and Rank buttons are removed (header clicks cover sorting), and Group Same Models no longer freezes on thousand-row lists: reordering rebuilds rows in bulk instead of moving cells one by one (6000 rows in ~2s), and lists over 800 rows show a progress bar with Cancel (cancelling keeps every row, finishing the rest in original order).
- **Same Split for Per-Provider Fallbacks**: The per-provider Fallback Priority dialog (built-in and custom providers) has the same side-by-side two-list layout behind a draggable splitter — **Enabled priority** (first row is the Active model) and **Disabled / available**, each with its own ▲ Up / ▼ Down buttons, and draggable column headers throughout.
- **Deleted Providers Leave No Orphans**: Opening Advanced Fallback Priority now skips rows belonging to deleted custom providers (with a count tooltip); they are dropped for good on OK instead of lingering until Restore Defaults. Disabled rows also survive OK in both fallback windows (both lists are written back, not just Enabled).
- **No Shipped Model Names**: `addon/config.json` no longer ships `models` / `model_fallbacks` defaults (the code constants were already empty) — fresh installs start blank and Fetch fills them in. Existing installs keep their saved values (config migration never drops on-disk keys). Unchecking moves a row to Disabled (unchecking Active promotes the next enabled row); the last enabled model cannot be disabled. Fetched models land in Disabled; removals cannot empty the Enabled list.
- **Header Sorting in Per-Provider Fallbacks**: The per-provider Fallback Priority dialog (built-in and custom providers alike) now sorts by clicking the **Model Name**, **Thinking Level**, or **Timeout (s)** headers too (again to reverse). Thinking levels sort `off < low < medium < high`; per-model thinking/timeout values, check states, and selection follow their rows.
- **One Shared Fallback Window**: The per-provider, custom-provider, and Advanced Global fallback dialogs now run on a single `FallbackPriorityDialog` implementation (same table, search, header sorting, rank/group/sort, and row mechanics) instead of two divergent copies.
- **Per-Row Thinking/Timeout in Advanced Global List**: Global rows have their own **Thinking Level** and **Timeout (s)** columns (new `global_thinking_levels` / `global_model_timeouts` config keys, seeded from the per-provider values). They override the per-provider values for that row at runtime — including an explicit `off` — and are restored afterward, so other flows are unaffected.
- **Lingering Retries in Fallback Tests**: The per-provider and global Fallback Priority **Test** buttons now capture delayed responses — a model that hits a read timeout is re-dispatched in the background with an extended deadline while the test continues, and a late result rescues the test instead of reporting a bare timeout (same semantics as live generations, including the amber Lingering status).
- **Per-Request Elapsed Logging**: Every provider request now logs `AI-Hints: <provider>/<model> request took Xs.` at INFO level, covering all generation paths (manual, auto, pregen, batch, lingering retries) as well as model tests, so slow endpoints are visible in `ai_hints.log` without debug logging.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v7.1.2...v7.2.0

## 7.1.2 (2026-09-02)

### Fixed

- **Rate-Limit Key Burst Fix + Configurable Inter-Key Delay**: When an API request hits a 429 (rate limit), the add-on now pauses briefly before trying the next key instead of immediately hammering all remaining keys in rapid succession. This prevents the observed 3-second burst that burned through every key (blacklisting each for 10-20 minutes) when multiple separate-account keys were rate-limited at once. The pause is configurable via the new **Key Retry Delay after 429 (seconds)** setting in Settings → Advanced → Model Cooldowns & Blacklist, defaulting to 2 seconds, and now logs `AI-Hints: 429 rate limit — sleeping Xs before next key for provider/model` so the delay is visible in `ai_hints.log`.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v7.1.1...v7.1.2

## 7.1.1 (2026-08-31)

### Changed

- **Batch Status Shows Request Elapsed Time**: The batch dialog's Active Concurrent Threads list now shows how long each in-flight request has been running (e.g. `Processing [Card 1788091538494] (1m 20s)`), so a slow provider call is visibly alive instead of looking stuck.
- **Separate Initiate and Pause Buttons**: The batch tab's **🚀 Initiate Queue** and **⏸️ Pause/▶️ Resume** are now independent controls. Initiate stays enabled while a queue is running or paused and appends the new batch to the job list (processed in order), while Pause/Resume is a dedicated button shown only while a local queue is active.
- **Test-Suite Determinism**: The unit suite no longer hangs on a full `discover` run (the network-monitor thread now parks on an event instead of colliding with mocked `time.sleep`) and the shared `aqt`/`mw`/`logger` mocks are isolated/restored between test modules so the whole suite runs green (230 tests).

### Fixed

- **Batch Watchdog Grace Fix + No-Duplicate Requeue**: The local sequential queue watchdog now measures its grace period from the moment a single worker becomes the lone survivor (instead of a deadline anchored to pass start, which lapsed during any normal run and mislabeled benign "Waiting for peers" threads as hung — see the `Local Queue watchdog ... lingered idle` log). A released mid-request thread is given a bounded window to land its result before the Verification Pass, and cards still in flight are no longer requeued, preventing duplicate (billed) generations and phantom error counts. The watchdog log now distinguishes a genuinely busy request (`still busy with an empty queue`) from an idle waiter (`lingered idle with an empty queue`).
- **Corrupt-Output (U+FFFD) Detection**: Generated hints/options containing `U+FFFD` replacement characters are now detected and discarded with a warning, and the fallback loop retries the next model instead of writing garbage to cards. This guards against broken provider-side model/tokenizer output (e.g. some Ollama cloud models mixing scripts), independent of the add-on's always-clean UTF-8 transport.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v7.1.0...v7.1.1

## 7.1.0 (2026-08-29)

### Changed

- **Fallback Priority Dialog Moves Preserve Selection and All Models**: Moving multiple selected models up/down in a provider's Fallback Priority dialog no longer collapses the selection to a single row or drops sibling model entries from the list. The move now swaps selected rows with their neighbors in place (preserving each row's thinking level, timeout, checkbox state, and status highlights) and restores the full multi-row selection afterward. The same non-destructive, selection-preserving behavior applies to Rank Checked First.
- **Built-in Provider Restore Default Now Resets All Fields**: The Restore Default button in the built-in provider edit dialog now resets the provider's name, endpoint URL, models URL, model name, API key, headers, and body params to their original shipped defaults (previously it preserved the in-progress edited values for the model/key/headers/body fields, so changes were not actually reverted).
- **Global Fallback Priority Move Preserves Selection**: Reordering checked rows in the Advanced Global Fallback Priority dialog keeps the full multi-row selection intact instead of selecting only the first moved item.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v7.0.5...v7.1.0

## 7.0.5 (2026-08-28)

### Changed

- **Custom Provider Fetch Now Tolerates Non-`id` Model Fields & Casing Mismatches**: `fetch_models` now resolves a custom provider regardless of the casing used to look it up (so a provider stored as `aihubmix` is found when addressed as `Aihubmix`, `AIHubMix`, etc.), and a small `_model_id` helper accepts `id`, `model_id`, `model`, or `name` from the list-models response. Providers like **AIHubMix** — whose `/api/v1/models` returns objects keyed by `model_id` — were previously parsed as zero models and silently reported "No models found", even when the custom URL was configured correctly. Chat completions were never affected; only the Fetch Models step.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v7.0.4...v7.0.5

## 7.0.4 (2026-08-27)

### Added

- **New "Lingering" Logs Tab Filter**: The Logs tab Source dropdown now has a **Lingering** filter that isolates the `AI-Hints Linger: ...` lines (late-arriving results, higher-priority race wins, and total-failure rescue) without mixing them into Standard Addon or relying on a manual search.

### Changed

- **Reasoning-Model Responses Recovered (Cline BYOK & Minimax)**: The Cline BYOK gateway (`api.cline.bot`) wraps every chat completion in a top-level `{"data": {...}, "success": true}` envelope, so `_extract_content` / `_reasoning_texts` looked for `choices` at the wrong level and reported "returned no parseable hints/options" even when `message.content` held valid hints JSON. Both now unwrap a top-level `data` dict that contains `choices`. Additionally, reasoning models frequently leave `content` empty or blank and carry the JSON in `message.reasoning` / `message.reasoning_details[*].text`; `_extract_content` and a new `_parse_generation_result` fall back to those reasoning blocks when the primary content yields nothing. Wired into all four provider paths (custom, OpenAI-compatible, Anthropic, Gemini); non-reasoning providers are unchanged (content still wins).
- **No Hardcoded Model Names**: `DEFAULT_MODELS`, `MODEL_SUGGESTIONS`, `MODEL_FALLBACKS`, and `LEGACY_MODEL_REPLACEMENTS` are now **empty** — the add-on ships no default active model, dropdown suggestions, or fallback chains for built-in providers, since providers change their model lists frequently and any pre-shipped names only go stale and produce 404s. Set each provider's model via **Fetch Models** or by typing it in the **AI Providers** tab (persisted in `config["models"]`) and configure fallback chains in the global list. Existing installs keep their saved models; legacy names pass through and are still caught by the providers' own API deprecation flags and the "deprecated"/"legacy" substring checks.
- **Built-in Antigravity Provider & Proxy Fully Removed**: `proxy_manager.py` (start/stop/download lifecycle), the built-in `antigravity` provider branches in `ai_client.py` (models list, readiness, chat call, key handling, model fetch), the orphaned Antigravity UI widgets/handlers, the packaging exclusions for `antigravity-proxy-*` binaries, the `addon/bin/` proxy layout, and the dead **Antigravity Proxy** Logs-tab source filter are all gone. Antigravity-style local endpoints keep working through **Custom Providers**. Leftover `antigravity_proxy` values in existing `meta.json` files are inert.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v7.0.3...v7.0.4

## 7.0.3 (2026-08-27)

### Changed

- **Independent Fallback State**: Advanced Global Fallback Priority now keeps its model enabled/disabled states and fetched-model highlights separate from each provider's fallback dialog. Fetching or saving the global list no longer resets provider fallback checkboxes, ordering, or new-model indicators, and provider fallback changes no longer alter the global list.
- **Fetch All Preserves User Choices**: Fetch All appends newly discovered models without changing existing fallback order or enabled states. Newly fetched models remain disabled until explicitly enabled by the user.
- **Startup-Only Three-Level Rotation**: Logs now retain the current file plus three rotated session files (`ai_hints.log.1` through `.3`), while `meta.json` retains three startup backups (`meta.json.bak`, `.bak.1`, `.bak.2`). Rotations occur once when Anki starts, not on every configuration save; auto-clear removes only the current log.

### Removed

- **Removed Addon `bin` Creation**: The proxy fallback path no longer creates `addon/bin`; profile-scoped `ai_hints_bin` storage remains available for proxy and mutable runtime data.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v7.0.2...v7.0.3

## 7.0.2 (2026-08-27)

### Changed

- **`Test All` Now Tests Each Model Individually**: `generate_options` was called without `override_model`, so every row in a fallback test re-ran the provider's entire enabled fallback chain (active model first) instead of the specific row's model — making the run look stuck on the active model. Both the per-provider and global test loops now pass `override_model`, so each entry is validated against its own model.
- **Fetched Model Lists Drop Non-Chat Models**: `fetch_models` now filters out embeddings, OCR, moderation, TTS/transcription, realtime-audio and experimental `labs` models (e.g. `mistral-embed`, `mistral-ocr-*`, `voxtral-mini-tts-*`, `labs-leanstral-*`), so provider fallback lists no longer collect models that always fail the chat-completion test.

### Fixed

- **Model Test No Longer Crashes with `'NoneType' object has no attribute 'spawn'`**: Testing a provider/model could crash with this error after a read timeout. During a model test lingering is disabled, so the inner per-provider model loops would try to call `.spawn()` on a disabled (`None`) linger pool even though no background retry should be dispatched. All four inner loops (Gemini, OpenAI-compatible, Anthropic, custom) now only spawn the lingering retry when a linger pool actually exists — a model-test read timeout correctly surfaces the timeout instead of crashing.
- **Model-Test Runs No Longer Overlap or Spam**: Starting any model test now cancels any other in-flight test, so running mistral's fallback test and then trustedrouter's no longer interleaves their logs ("still testing mistral"). The fallback/global "Test All" loops now dedupe `(provider, model)` pairs, so a single failing model (e.g. a misconfigured `trustedrouter/free`) is reported once instead of hundreds of times, and a test loop is cancelled when its fallback dialog is closed.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v7.0.1...v7.0.2

## 7.0.1 (2026-08-26)

### Added

- **Add Custom Model to Per-Provider Fallback List**: The per-provider Fallback Priority dialog now has an **Add Model...** button that lets you type any custom model name directly into the list (useful for providers whose API doesn't support model fetching, or for manually adding models not yet fetched).

### Changed

- **Local Endpoint URL for Fetch/Test**: Fixed `'ConfigDialog' object has no attribute 'local_url_edit'` crash when fetching or testing models for the `local` provider in fallback dialogs. Local endpoint configuration now reads from `local_providers_data` and `config["local_endpoint"]` instead of non-existent UI widgets.

### Fixed

- **Global Fallback Priority Dialog Crash Fix**: Fixed `AttributeError: 'GlobalFallbackOrderDialog' object has no attribute '_build_remove_menu'` that crashed the Advanced Global Fallback Priority dialog on open. `_build_remove_menu` and `_build_test_menu` were `@staticmethod` methods on `FallbackOrderDialog` only — moved to module-level functions shared by both dialogs.
- **Global Fetch No Longer Aborts on Single Provider Failure**: One provider failing during Fetch All (e.g. bad URL, network error) no longer kills the entire fetch loop — each provider is wrapped in its own try/except so remaining providers continue fetching.
- **Malformed Provider URL Guard**: Providers with non-HTTP URLs (e.g. missing scheme) are now silently skipped during model fetch instead of crashing with `unknown url type` errors.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v7.0.0...v7.0.1

## 7.0.0 (2026-08-26)

### Changed

- **Undo / Redo for AI Updates (Ctrl+Alt+Z / Ctrl+Alt+Shift+Z)**: Every AI write now snapshots the previous per-card state before overwriting. In the reviewer, `Ctrl+Alt+Z` steps backward through them — first press restores the result that was replaced (e.g. the fast fallback candidate a lingering higher-priority model overwrote), the next removes the AI data entirely (original value); `Ctrl+Alt+Shift+Z` walks forward again. Scoped to the on-screen card, capped at 50 steps, and a fresh AI write clears that card's redo history.
- **Batch Generation Gets Its Own Timeout**: Batch workers inherited the short foreground `request_timeout` (e.g. 20s), killing slow-but-healthy models and burning quota on retries even though nobody watches a spinner. New `is_batch` client mode reads `batch_request_timeout` (default **120s**). Custom per-model / per-provider timeouts are now honored by **every** flow (explicit, pregen, batch) with extend-only semantics: a value greater than the flow's base budget wins; a smaller one never shortens it — so your ollama 45s cloud-model overrides also rescue slow calls in batch/pregen without ever shrinking their unattended budgets.
- **Moved-On Generations Saved Instead of Discarded**: Clicking Generate (or an auto-generation) and advancing to the next card before it finished used to throw the completed result away entirely ("Discarding to prevent bleed") — a wasted API call. The bleed-guard now only suppresses the UI update: the payload is saved silently to its own note (`update_ui=False`) and the pre-generation buffer is refilled.
- **Pregen Buffer Refills After Manual Generations**: Manual generations never triggered a buffer refill, starving pre-generation until some later auto event happened to fire (observed as "should have been already pregened" cards arriving raw). Every successful generation now triggers `_trigger_next_pregeneration()`, manual or auto.
- **Dead Antigravity Accounts Sync Removed**: The `antigravity-accounts.json` backup/restore mechanism (`_sync_accounts_file()` in `proxy_manager.py`) is gone along with its start/stop hooks, its test and `.gitignore` entries — the feature was unused (no accounts data stored, no proxy config) and a stale copy of the file (corrupted by an old test run leaking a `MagicMock` repr) was left behind in `addon/bin/`. Docs refreshed to reflect the canonical profile-scoped storage locations (`ai_hints_bin/` for logs, pregen cache).
- **Hotmouse Suspended While Model Picker Is Open**: Opening the Alt+click "Generate with a specific model" popup now suspends the Review Hotmouse addon (via its own suspend/resume API) so the mouse wheel scrolls the provider/model lists instead of flipping cards; it resumes automatically on every close path (Generate, Cancel, ✕, Esc, backdrop click), and stale popups are wiped + Hotmouse restored on card transitions as a safety net. Silent no-op when Hotmouse is not installed.
- **Alt+Click Picker Shows Disabled, Blacklisted & All Providers**: The "Generate with a specific model" dialog now lists **all** providers (including disabled/unready ones, marked ⛔), both checked *and* unchecked fallback models (dimmed `⊘ Disabled` group), and models whose keys are all on cooldown get a 🚫 marker — everything remains selectable for explicit generation. Forcing a model whose every key-combo is cooling down now retries those combos as a last resort instead of failing silently; providers with multiple API keys already skip only the failed key and keep using healthy ones.
- **Linger-on-Timeout Fallback Racing**: When a model hits a read timeout, the request is no longer thrown away — it is re-dispatched in a background thread with an extended deadline (3x the request timeout, clamped 180–900s, `timeout_linger_seconds` to override) while fallback continues immediately with the next candidate. If the slow request finishes before later candidates, its result is used (earliest candidate wins); if every candidate fails, generation waits out the lingering attempts instead of returning empty. Pure read timeouts also no longer blacklist a model (slow ≠ broken). Disable with `linger_on_timeout: false`; disabled for single-model tests and skipped on emergency stop / network loss.
- **Linger Now Catches First-Timeouts & Highest-Priority Result Wins**: Two gaps closed in the linger system. (1) A read timeout on the *first* model of a provider was silently absorbed by the inner model-fallback loop ("try the next model") and never reached the linger hooks — so the slow-but-alive request was never re-dispatched in the background; all four inner provider loops (Gemini, OpenAI-compatible, Anthropic, custom) now spawn the lingering retry on the very first model timeout. (2) Race policy: when a lower-priority candidate succeeded while a higher-priority (earlier on the fallback list) attempt was still running, the fast-but-lower result won and the smarter one was discarded on arrival. Generation now waits out the earlier attempt's extended deadline and prefers it (`higher-priority late result ... wins over ...`), falling back to the fast result only if it yields nothing; already-finished results are claimed instantly without waiting. The wait is surfaced on the card via a distinct amber **"⏳ Waiting for higher-priority model… (Stop)"** button state (still stoppable), and the whole behavior is configurable: `linger_race_policy` — `priority` (default, as described) or `first` (first usable result wins immediately, no waiting).
- **Instant Fallback Dialog for Large Providers**: The per-provider Fallback Priority dialog created two live widgets (thinking-level combo + timeout spinbox) for every row up front, so providers with hundreds of models (e.g. OpenRouter's ~400) took seconds to open. Widgets are now materialized lazily for visible rows only (values kept in name-keyed dicts and harvested back before every read/reorder), making the dialog open instantly regardless of model count.

### Fixed

- **Stale Card After Mid-Review Generation Fixed**: When a background/auto generation finished while its card was on screen, the refresh relied on Anki's async card-face swap — the setup pass could race the swap and leave the visible face stale (fresh data written to disk but not rendered until the next card transition; re-entering the reviewer showed it). `_apply_results_to_card` now re-pushes the finished payload to the frontend 400 ms after the redraw via the identity-checked push (`_push_hint_data_to_frontend`), so the data lands exactly once on the right card or no-ops if the user moved on.
- **Single Canonical Log File Fixed**: The file handler was bound at addon-import time — before the profile opened — so it landed on `addon/ai_hints.log` (holding only a few startup lines per session) while the Logs tab and Clear Log resolved the profile-scoped path once the profile was up: two divergent streams. The handler is now attached when the profile opens (`rebind_file_logging()`), rolling the previous session over there, so the on-disk file, Logs tab and Clear Log all operate on the exact same file; stale copies in the addon folder are no longer written and can be deleted.
- **Logs Tab No Longer Freezes Anki on Large Logs**: The Logs tab re-read the entire rotating log, filtered it several times, regex-linkified every line and rebuilt one giant HTML document **on the GUI thread every second** — freezing Anki and ballooning memory when a batch job had filled the log. Processing now streams the file in a background thread with bounded memory, renders at most the newest 4,000 matching lines (older ones collapse into a "N older matching lines hidden" notice), skips all work until the file or filters actually change, and stale results are discarded if filters change mid-scan. The header shows "matched / total lines" plus truncation info.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v6.4.0...v7.0.0

## 6.4.0 (2026-08-25)

### Changed

- **Configurable Hints/Options Order**: New **"Show Options Above Hints"** toggle (General tab, `options_before_hints` config key) renders the multiple-choice options section before the hints section on the card — **enabled by default** (existing installs are migrated via `config_version` 5); uncheck it for hints first, then options. The Show Hints / Show Options toggle buttons reorder to match, and the setting is synced into mobile templates (`optionsBeforeHints` in `aiHintsMobileConfig`) so AnkiDroid/AnkiMobile honor it too.

### Removed

- **Removed Obsolete Maintenance Buttons**: "📦 Migrate AI Data to First Fields" and "👻 Convert HTML to Hidden JSON" are removed from the Advanced tab (their behavior is covered by automatic on-review migration/formatting); docs updated accordingly.

### Fixed

- **Mobile Template Placement Fixed**: On note types without cloze-specific anchors, the mobile `AI-HINTS` block was appended to the **very end** of the back template, so AnkiDroid/AnkiMobile rendered hints/options *after* all back-side content. The block is now anchored between the front and back sections — right after `<hr id=answer>`, or after `{{FrontSide}}` when no divider exists (cloze tldraw/cloze anchoring keeps priority).
- **Media Script Sync Fixed**: One-Click Install failed with "expected bytes, _io.BytesIO found" because `col.media.write_data()` was passed a `BytesIO` wrapper while modern Anki expects raw `bytes`. Raw bytes are now written directly, with a fallback to a plain file write if the media-tracker API rejects or lacks the call.
- **Mobile Install During Sync Fixed**: Clicking **One-Click Install** right after **Remove from All Cards** failed with a generic "Failed to sync script file to media folder." — Remove triggers `mw.onSync()`, which closes the collection while it runs, and the installer hit the silent "no collection" path (no log, no reason). The installer/remover now wait (up to 2 minutes, with a status indicator) for the sync/profile to become available and proceed automatically; if script sync still fails, the dialog shows the actual cause and every failure path is logged.
- **Guarded JSON Parsing (GUI Freeze / Crash Fix)**: Oversized or deeply nested AI payloads could hold the GUI thread for seconds while parsing (the C-level `json` scanner holds the GIL) and abort via scanner recursion — observed crashes on 2026-08-18. All card-field and JS-bridge parse sites in `card_parser.py` / `reviewer_hooks.py` now route through `_safe_loads()`, which refuses payloads larger than 256 KB or nested deeper than 100 levels **before** parsing; small malformed payloads still raise ordinary catchable `JSONDecodeError`s.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v6.3.4...v6.4.0

## 6.3.4 (2026-08-23)

### Changed

- **Anki Terminator Patch Scoped (Critical)**: The global `anki.notes.Note` fields proxy is now installed **only** when the Anki Terminator webview is actually detected. Previously it patched every user's `Note.__init__`, risking cleaned-text write-backs on field round-trips even without Anki Terminator installed.
- **Atomic Sidecar Writes**: `pregen_cache.json` and the batch state file are now written atomically (temp file + `os.replace`), matching the meta.json corruption post-mortem pattern.
- **Multithreaded Batch Isolation**: In multithreaded batch mode each provider worker now gets its own `AIClient` instance — `_request_provider`/`_request_model` are per-request instance state and were being clobbered across threads.
- **Cooldown Parsing Hardened**: `_cooldown_seconds()` coerces string/`None` config values instead of raising inside error handling.
- **Browser Bulk Undo Checkpoints**: Browser bulk skip/unskip/clear operations now create undo checkpoints (parity with the sidebar actions).
- **Depth-Aware Hint-Block Parser**: `card_parser.py`'s non-greedy `.*?</div>` regexes are replaced with a depth-aware scanner everywhere. Legacy raw-HTML payloads no longer corrupt fields on update/clear, and unterminated blocks are skipped instead of swallowing the whole field.
- **Linearized Config Migration**: Startup migration in `addon/__init__.py` performs a single conditional config write instead of multiple overlapping ones.
- **Pregen Data Applied Before Frontend Setup**: In `on_show_question`, pre-generated data is injected before the frontend setup runs so the UI renders it on the same pass instead of one card late.
- **Interrupted Batches Restore Paused**: Interrupted batch queues are restored as **PAUSED** on startup instead of silently auto-resuming.
- **Proxy Manager Robustness**: A non-string `antigravity_accounts` value no longer crashes sync; `stop()` is shutdown-safe.
- **Gemini Auth via Header**: `fetch_models` sends the Gemini API key in the `x-goog-api-key` header instead of the URL query string; no-op legacy stub calls removed.
- **State Files Survive Addon Updates**: Mutable state files (`blacklist.json`, pregen cache, orphan scan state, logs, batch scan cursors) moved to a profile-level `ai_hints_bin` directory with a one-time migration from the addon folder, so they survive addon updates/deletions.

### Fixed

- **Batch Worker State Corruption Fix (Critical)**: The `local_queue_errors` setter in `batch_manager.py` contained a duplicated `__init__` block that reset `_db_lock`, diagnostics, and reloaded queue state from disk on **every failed card** — corrupting batch state and destroying mutual exclusion mid-run. The stray re-initialization is removed.
- **Worker Threads No Longer Touch the Collection (Critical)**: Batch verification and final-stats passes now hop to the main thread via `taskman` instead of accessing the collection from worker threads.
- **429 Streak Double-Increment Fix**: Rate-limit failure streaks were incremented twice per failure (once by the delay calculation). There is now a single authoritative increment in `_mark_combo_failed`.
- **Mobile Sync Template Write Fix**: `mobile_sync` writes the template via `mw.col.media.write_data` with an undo checkpoint.
- **Misc Hardening & Fixes**: "Clear log" actually clears the log file (was a logged-only no-op); the network monitor thread starts lazily; `USER_AGENT` derives from the VERSION file; API key parsing requires matching bracket pairs; batch status summary HTML-escapes job/provider/model strings; `trigger_js_click` JSON-escapes needles into generated JS; TTS patch imports bs4 lazily; latex_fixer submodule fixes a broken Greek-name character class in the `$...$` heuristic.
- **Regression Test Suite**: New `tests/test_review_fixes.py` with 27 regression tests mapped to review findings; full suite green.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v6.3.3...v6.3.4

## 6.3.3 (2026-08-21)

### Changed

- **Accurate Unskip Confirmation Count**: The deck menu's "Unskip AI for All Cards in Deck" prompt previously showed the deck's total card count; it now counts only the cards actually marked skipped (`_skipped` flag / skip marker), shows a tooltip and bails out when the deck has no skipped cards, so the number always matches what unskip will change.
- **Live Progress Bar for Skip Counting**: Scanning a large deck before the unskip prompt now shows Anki's native progress dialog with real progress (`Counting skipped cards... x/y`) instead of a static label, throttled to 10 updates/sec.
- **Faster Skip Counting**: Sibling cloze cards sharing one note are now grouped, so each note is loaded and parsed once per scan instead of once per card — identical exact result, fewer redundant loads on cloze-heavy decks.
- **Bleed Diagnostics**: New `debug_logging`-gated `[BLEED]` (card-load block source, scope attrs, payload keys, `_src` presence) and `[BLEED-WRITE]` (target card vs reviewer card match, generation type) log lines to trace reports of data bleeding between cards.

### Fixed

- **Batch Worker Crash Fix (Deleted Cards)**: Fixed a `NotFoundError: No such card` crash that killed the batch worker thread when a card was deleted while a batch/pregen queue still referenced its id. `_get_card_from_collection()` now treats deleted cards as missing (all callers already skip on `None`), and the pre-generation chain skips queued cards that no longer exist instead of aborting the whole queue.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v6.3.2...v6.3.3

## 6.3.2 (2026-08-20)

### Changed

- **High-Frequency Data Moved Out of meta.json**: The model cooldown/blacklist, per-deck batch scan cursors, and the orphaned-hints scan timestamp no longer live in `meta.json` (the file holding api_keys, providers and the whole user config). They now live in dedicated, atomically-written sidecar files — `blacklist.json`, `batch_scan_cursors.json`, `orphan_scan_state.json` — so a single bad write can no longer take down the entire config. Legacy values already in `meta.json` are migrated to the sidecar files on first run.
- **Delta-Only Config Writes**: All remaining save paths that built a full snapshot from `addonManager.getConfig()` (mobile install/remove, proxy antigravity-accounts sync, batch scan-cursor recording) now pass only the single changed key to the merge-safe writer, so a defaults-returning `getConfig()` can never overwrite the user's other settings.

### Fixed

- **meta.json Wipe Prevention (Critical)**: Fixed a second config-loss incident (2026-08-20) where `addon/meta.json` was destroyed during a batch run. The custom pretty-JSON writer opened the file with `"w"` (truncating it to 0 bytes) and dumped JSON while batch blacklist updates ran from many concurrent worker threads; a reader hitting the file mid-truncation saw an empty file, `read_meta_config()` fell back to `{}`, and the next write persisted a pure `config.json` defaults blob — wiping api_keys, custom providers, templates and tweaks. Fixes:
  - Config writes now go through Anki's atomic `addonManager.writeConfig` (the default, non-pretty path) instead of the hand-rolled truncating file write, and are serialized with a module-level lock, so the truncate/read race can no longer happen.
  - `write_pretty_config_preserve_keys()` keeps the merge-safe baseline: the on-disk config is the baseline, incoming keys win only when explicitly present, `api_keys` always keeps on-disk values for any key the incoming snapshot leaves empty, and the previous `meta.json` is copied to `addon/meta.json.bak` before every overwrite.
- Batch runs no longer perform any high-frequency writes to `meta.json` — the only write during a batch is the single full-config autosave at batch start, which is built directly from the on-disk config.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v6.3.1...v6.3.2

## 6.3.1 (2026-08-19)

### Changed

- **meta.json Write Audit Logging**: Every config write is now logged to `ai_hints.log` with the writer, package, on-disk vs written key counts, API-key count and scan-cursor count (`meta.json written [direct-file(preserve-merge)] ...`). If an incoming snapshot is missing keys the disk has, the preserved key names are logged too, so any future config-loss event is immediately diagnosable from the logs.

### Fixed

- **Config Loss Fix (Critical)**: Fixed a bug where the batch-start autosave (and other save paths) could overwrite your entire real configuration with the `config.json` defaults. When Anki's `addonManager.getConfig()` could not resolve the addon's own `meta.json` (package-name mismatch / transient unreadable file), it silently returned the default template; saving that template then destroyed custom providers, templates, tweaks and per-deck scan cursors from `addon/meta.json`. Recovery from the affected session (user config restored from the startup backup) is documented in the README. Fixes:
  - Config writes are now **merge-safe**: the on-disk config is the baseline and an incoming snapshot can never drop keys that already exist on disk (custom providers, templates, tweaks, `api_keys`, scan cursors). `api_keys` additionally keeps on-disk values for any provider the UI doesn't currently render.
  - The config dialog now builds its base directly from the on-disk `addon/meta.json` instead of Anki's name-based `getConfig()`, so it can never start from defaults while a real config exists.
  - The previous `meta.json` is copied to `addon/meta.json.bak` **before every write** (in addition to the startup backup), so a bad write can always be rolled back.
  - The orphaned-hints scan/cleanup save paths (6 more full-replace `writeConfig` calls) now go through the same merge-safe writer.
- **Batch Fast-Scan Cursor Fix**: A full batch scan of a deck that found nothing new to generate now still records the deck's scan cursor (previously it returned early without one), so the deck is never re-scanned in full again — subsequent runs use the incremental "only notes since last full scan" path instead of scanning the whole deck every time. Cursor reads/writes also now use the on-disk config directly and the merge-safe writer.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v6.3.0...v6.3.1

## 6.3.0 (2026-08-18)

### Changed

- **Reliable Batch Queue Recovery**: Added a watchdog that releases a batch pass when a provider thread hangs after all queued cards have been dispatched, allowing verification to requeue unfinished cards instead of stalling indefinitely.
- **Entire Collection Batch Source**: Batch generation and regenerate-by-model now support processing the entire collection in one run, in addition to decks and browser selections.
- **Improved Batch Controls and Status Scrolling**: Queue controls are grouped above the batch logs, the batch tab uses tighter spacing, and log/status views keep the newest activity visible without losing the user's scroll position during updates.
- **Scoped Regenerate-by-Model**: Regeneration can be limited to the selected deck or browser selection instead of always scanning the whole collection.
- **API Key Preservation During Background Saves**: Model blacklist updates now preserve all saved API keys even when the background operation uses a stale or sanitized configuration snapshot.
- **Contentless Card Safety**: Empty or clozeless cards are skipped before generation state, provider checks, network calls, or card refreshes, preventing recursive auto-generation crashes.
- **Startup Metadata Backup**: The previous `addon/meta.json` is copied to `addon/meta.json.bak` when a profile opens, before configuration migration or writes occur.

### Fixed

- **Fallback Highlight Fix**: Green, amber, and red model-status highlighting now follows the model when fallback rows are moved up or down instead of remaining attached to the old row.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v6.2.5...v6.3.0

## 6.2.5 (2026-08-18)

### Changed

- **Empty/Clozeless Cards Are Skipped Up Front**: Contentless cards are now detected at the very start of the generation path — **before** the card enters the generating set, **before** any network/provider checks, and **before** any card refresh. As a result, an empty card no longer shows the "generating" spinner, no longer makes a pointless API/network call, and no longer triggers a redundant card redraw. The card is still tagged `ai-hints::skipped` in the database so it is not retried.

### Fixed

- **Reviewer Unlimited-Recursion Crash Fix (Critical)**: Fixed a `RecursionError: maximum recursion depth exceeded` crash when auto-generating hints on a **contentless card** (e.g. a cloze card whose required deletion, like `{{c2::…}}`, is missing). The skip/refresh path re-fired `on_show_question`, which re-triggered auto-generation for the still hint-less card, looping until the interpreter gave up.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v6.2.4...v6.2.5

## 6.2.4 (2026-08-18)

### Changed

- **Multithreaded Batch On by Default**: "Concurrent Multi-Provider Generation (Multithreaded)" (`multithread_providers`) now defaults to **ON** for new installs.
- **Gitignore Coverage**: `meta.json` backup variations (`.bkp`, `meta.bkp.json`, `*.before_*`, etc.) are now ignored by git.

### Fixed

- **API Key Wipe Fix (Critical)**: Fixed two config save paths that could silently write empty API keys over your saved keys, wiping them from `meta.json`:
  - The settings dialog **tab-switch** handler was dumping the whole in-memory config straight to disk with no key protection.
  - `save_config` was rebuilding `api_keys` from **only the visible UI key fields**, dropping keys for any provider not currently rendered as a row (e.g. GitHub, Together and custom providers like CLIProxy/OpenCode Free).
  - A new `write_pretty_config_preserve_keys()` writer now merges your on-disk keys back in before saving, so an empty/missing key field can never blank an existing key. If you already lost keys during a batch or settings save, the recovery steps (and how to restore from a previous backup) are documented in the README.
- **Fallback "Restore Defaults" Crash Fix**: Fixed an `AttributeError: 'FallbackOrderDialog' object has no attribute 'list_widget'` crash when clicking **Restore Defaults** in a provider's Fallback Priority dialog (a leftover reference from the older list-based UI). Restore Defaults now correctly repopulates the model table.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v6.2.3...v6.2.4

## 6.2.3 (2026-08-16)

### Changed

- **Pregen Timeout Default Alignment**: The background pre-generation timeout default in the request client is aligned with the shipped config (120s), matching the active-review 60s default.

### Fixed

- **Custom Provider Batch Failure Fix**: Fixed a `NameError: name 'parsed' is not defined` bug in the custom-provider request path (`_call_custom_provider`) that caused **every** custom-provider call (OpenCode Free, CLIProxyAPI, etc.) to fail immediately. This was a major source of batch-generation failures — cards routed to a custom provider errored out and, combined with blacklisting and read-timeouts, could exhaust all retry passes. Custom-provider responses are now correctly parsed and validated before being returned.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v6.2.2...v6.2.3

## 6.2.2 (2026-08-16)

### Removed

- **Removed the "Unsaved Changes" Warning**: Closing the AI-Hints settings dialog (via Cancel, `Esc`, or the window's X) no longer pops up a "You have unsaved changes" confirmation box. The dialog now closes immediately.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v6.2.1...v6.2.2

## 6.2.1 (2026-08-16)

### Changed

- **Longer API Request Timeouts**: The default active-review (`request_timeout`) and pre-generation (`pregen_request_timeout`) timeouts are raised to **60s** and **120s** respectively. Slow free endpoints (e.g. teamorouter/orcarouter) can take ~26s for a real generation, so the old 10s/20s defaults caused read timeouts and forced fallback switches.
- **Config Migration to v4**: Existing installations are migrated automatically on load — `config_version` is bumped to `4` and the timeouts are forced to the new defaults (60s / 120s), overriding older saved values. New installs ship with the new defaults.
- **Keyless Provider Auto-Derivation**: The active-provider auto-derivation previously required an API key for every provider, so keyless providers (local endpoints, URL-only custom providers) could never become primary. These are now treated as ready without a key; only built-in providers require a key.
- **Cleaner Debug Logging**: Debug logging now logs the (constant) system prompt once and the full variable request/response payloads per call, so it is easy to inspect each request's actual content without drowning in repeated boilerplate.

### Fixed

- **Custom Provider Fallback Models Fix**: Custom providers now use the models you actually **checked/enabled** in the Fallback dialog instead of the provider's saved `model` field (which was auto-set to the first fetched model). Batched generation and the model picker follow the same enabled-fallback resolution, with the saved model used only as a last resort.
- **Custom Provider Test/Fetch Fixes (Before Save)**: Testing or fetching fallback models for a newly added/edited custom provider now works correctly even before the config is saved — it routes to the provider's *actual* endpoint, uses the *saved* API key (not stale UI state), and allows fetching fallback models for brand-new custom providers.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v6.2.0...v6.2.1

## 6.2.0 (2026-08-15)

### Changed

- **Per-Card Model Override (Alt+Click)**: **Alt+click** the **Generate/Regenerate** button during review to open a "Generate with a specific model" dialog. Pick any provider and any of its models to force that exact model for the current card's regeneration — bypassing the automatic fallback order for that single generation.
  - **Per-provider model lists**: A Provider dropdown cascades into that provider's Model dropdown, showing **all active models** (including models currently on cooldown/blacklist, so they can be retried explicitly).
  - **Remembers your last choice**: The dialog re-opens on your previously used provider + model whenever they are still available.
  - **Theme-aware UI**: The dialog matches Anki's dark (night) and light themes automatically.
  - **No scroll pass-through**: Wheel/touch input over the dialog is blocked so it never scrolls the reviewer or triggers Hotmouse-style wheel actions underneath, and `Esc` closes it.
- **Active Provider Auto-Derivation**: Removed the **Active AI Provider** dropdown from the General tab. The primary provider is now derived automatically from the first usable entry in the fallback priority list — the first enabled provider (non-disabled) that has an API key configured, or the first custom provider. One less setting to maintain; the priority order you already configure is what decides the active provider.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v6.1.6...v6.2.0

## 6.1.6 (2026-08-15)

### Changed

- **Config Simplification**: Removed the **Multiple-Formula Separator** and **MathJax Format** selections from the General settings. Multiple distinct formulas in a single option/correct answer are now always separated with a ` ; ` separator (enforced in the generation prompt), and generated math always uses Anki delimiters (`\( ... \)` / `\[ ... \]`). Reduces config surface; existing saved values are still honored at runtime.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v6.1.5...v6.1.6

## 6.1.5 (2026-08-15)

### Changed

- **Multiple-Formula Option Separator**: When an option (or the correct answer) contains two or more distinct but related formulas (e.g. a general efficiency formula plus its Carnot special case), the add-on now requires them to be separated with a ` ; ` separator instead of being mashed together inline. The rule is enforced in the default system prompt (with a GOOD/BAD example) and hard-coded into the generation prompt, so the model no longer produces output like `\eta = 1 - \frac{Q_C}{Q_H}\eta = 1 - \frac{T_C}{T_H}`.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v6.1.4...v6.1.5

## 6.1.4 (2026-08-13)

### Changed

- **Mobile Cloze Data Isolation**: A cloze card now ignores keyed JSON data belonging to another cloze ordinal. For example, a c2 card with only c1 data is treated as having no AI data and does not show stale hints, options, JSON, or other controls.

### Fixed

- **AnkiDroid Swipe Gesture Fix**: Mobile AI-Hints controls no longer use native button or `onclick` targets that AnkiDroid classifies as interactive and excludes from its swipe handler. Horizontal swipe gestures now work when started over hints, options, and Show Hints, Show Options, Refresh, and JSON controls.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v6.1.3...v6.1.4

## 6.1.3 (2026-08-13)

### Fixed

- **NameError Fix for Python 3.13 and Older**: Fixed a `NameError: name 'Set' is not defined` crash in `card_parser.py` that occurred when importing the addon on Python 3.13.14 and older. The uppercase type annotation `Set[int]` was replaced with standard lowercase `set[int]`. (Python 3.14 did not trigger this crash due to PEP 649/749 deferred annotation evaluation).

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v6.1.2...v6.1.3

## 6.1.2 (2026-08-13)

### Changed

- **Fresh-Show JSON Panel Collapse**: Standardized review persistence to collapse the JSON panel whenever a card is shown freshly (matching hints/options auto-show defaults), preventing it from bleeding expanded state across different card reviews in the same session.

### Fixed

- **Startup Crash Fix for Upgrading Users**: Fixed a startup crash where the configuration migration logic attempted to log info/error statements before the `logger` module was imported, which raised a `NameError` and caused the add-on to fail to load when upgrading from older settings versions.
- **Prevent Unsaved-Changes Prompt on Read-Only Widgets**: Fixed an issue where programmatic changes to read-only widgets in the Settings dialog (such as the batch status list view on the Batch tab, and the manual installation script edit box on the Mobile tab) triggered text-changed signals, incorrectly marking the dialog as dirty and prompting an "unsaved changes" warning when closing.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v6.1.1...v6.1.2

## 6.1.1 (2026-08-13)

### Fixed

- **Stale-Cloze Edit Notification**: If the content of a cloze deletion was changed after its AI hints/options were generated, the stored data no longer matches the immutable `_src` snapshot and is considered stale. Previously, editing such a card failed silently with an internal out-of-range error — you could enter edit mode but the save did nothing. The edit path now detects this stale state and shows a clear notification explaining that editing is disabled because the cloze content changed, and to regenerate the AI hints to update it. Generic out-of-range edit failures (e.g. a stale on-screen block) now also show a "could not save — data may be stale" tooltip instead of failing silently.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v6.1.0...v6.1.1

## 6.1.0 (2026-08-13)

### Changed

- **Back-Side Auto-Show Control**: New dedicated **answer-side** auto-show settings in the **General** tab — **Auto-show hints on answer side** (`auto_show_hints_answer`) and **Auto-show options on answer side** (`auto_show_options_answer`), both **enabled by default**. They control whether generated hints/options are expanded automatically when the answer side of a card is shown, independently of the front-side auto-show toggles.
- **Config Migration to v3**: Config upgraded to `config_version` 3. Existing installations are migrated automatically on load; hints and options default to auto-show on both card load and the back side.
- **Mobile Auto-Show Defaults**: AnkiDroid and AnkiMobile now respect the same front- and back-side auto-show defaults (emitted via the mobile config), keeping desktop and mobile behavior consistent.
- **Generation Disabled UI**: When both **Generate Hints** and **Generate Options** are turned off, the Generate/Regenerate button and its generation animation are now disabled, clearly signalling that AI generation is off.
- **Config Dialog Qt Compatibility**: The Settings window is now compatible with the latest Qt/PyQt (6.11): the "Unsaved Changes" prompt uses version-agnostic button roles and `exec()`/`exec_()`, fixing an `AttributeError` crash when closing with unsaved changes on newer Anki builds.
- **Save & Close Restored**: The config dialog bottom bar now shows **Save** (stays open), **Save & Close** (saves, syncs mobile, and closes), and **Cancel** (with unsaved-changes warning). The intermediate "Save & Sync" button was removed.

### Removed

- **Removed "Do Not Auto-Collapse" Option**: The redundant *"Do Not Auto-Collapse on Next Card"* option (`do_not_auto_collapse`) has been removed from the General settings and template. Its behaviour is superseded by the new auto-show defaults that reset per card.

### Fixed

- **Relearn / Fresh-Show Reset Fix**: Previously, collapsing a hint or option box during review would leave it collapsed on the *next* card or after a relearn/retry. A fresh-show token (`review_token`) now resets every card to the configured auto-show defaults on question display, so collapsed state never bleeds between cards.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v6.0.0...v6.1.0

## 6.0.0 (2026-08-12)

### Changed

- **Skipped-Card Reviewer Rendering**: Skipped cards now render their `AI generation skipped.` message reliably. Desktop shows all buttons (Generate/Regenerate, Clear, Refresh, JSON) alongside the message, while mobile (AnkiDroid/AnkiMobile) shows only the skipped message with no buttons. Previously the message could sit inside a hidden box (blank card) and new cards could drop their buttons after a null-data guard regression — both fixed.
- **Generation Master Switch (Hints / Options)**: Added two independent master toggles in the **General** settings — **Generate Hints** and **Generate Options (MCQ)**, both **enabled by default**. They control *every* generation path (manual, auto, pre-generation, and batch):
  - Unchecking **Generate Hints** stops hint generation only (options still produced).
  - Unchecking **Generate Options** stops MCQ/option generation only (hints still produced). The prompt is adjusted so the LLM only returns what is enabled.
  - Turning **both** off effectively disables the addon — no API calls are made anywhere (manual/auto/pregen/batch) until you re-enable a toggle.
  - Provider **Test** buttons in Settings still work while generation is disabled, so you can verify connectivity before re-enabling.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v5.8.6...v6.0.0

## 5.8.6 (2026-08-12)

### Fixed

- **Snapshot-Based Stale Cloze Detection Fix**: v5.8.5's stale-hint check compared the stored `correct_answer`/`options` against the cloze text, so **manually edited** hints/options were often mistaken for stale data and wiped. Stale detection now snapshots the actual cloze answer (`_src`) inside the hidden JSON block at generation/save time, then compares the *current* cloze text against that immutable snapshot — never against your (possibly edited) `correct_answer`/`options`. Manually edited hints and options are therefore preserved, while a genuinely changed/repurposed cloze is still caught and regenerated. Existing cards saved before `_src` existed are treated as valid (never content-invalidated), so legacy manual edits are safe.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v5.8.5...v5.8.6

## 5.8.5 (2026-08-12)

### Changed

- **Orphaned Cloze Key Purge**: Stale hint/option data for cloze deletions that no longer exist on a note is now automatically purged. When saving or updating hints, any keyed `cN` entry whose corresponding `{{cN::...}}` tag is missing from the note's text is removed from the hidden JSON block, preventing ghost data and stale cards.

### Fixed

- **Stale/Mismatched Hint Invalidation**: Cloze data whose saved `correct_answer`/`options` no longer match the actual text of the active cloze deletion is now rejected as stale on both the Python side (`find_hints_block`) and in the reviewer pre-generation cache (`_cached_hints_for_card`). If a cloze's answer was edited (e.g. copy-pasted or changed), the old hints/options are treated as invalid and regenerated instead of showing inaccurate data.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v5.8.4...v5.8.5

## 5.8.4 (2026-08-11)

### Fixed

- **AnkiWeb Multi-Cloze Detection Fix**: On AnkiWeb (ankiuser.net/study) every cloze card showed only the `c1` hints/options. AnkiWeb places the cloze number on the card container (`<div id="qa_box" class="card card2">`) instead of on `<body>`, so the mobile cloze detection never found it and always fell back to `c1`. `getCardOrd()` now also reads the `cardN` class from `#qa_box`, so c2/c3 cards render their own hints and options correctly on AnkiWeb.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v5.8.3...v5.8.4

## 5.8.3 (2026-08-11)

### Fixed

- **AnkiWeb (ankiuser.net/study) Option Reveal Fix**: Tapping a generated MCQ option on the AnkiWeb reviewer used to only save your selection — the card never flipped because AnkiWeb exposes no JavaScript reveal API (`pycmd` / `showAnswer()` do not exist there). The reveal now falls back to simulating a click on the reviewer's own **Show Answer** button (`#ansarea .btn.btn-primary.btn-lg`), so options flip the card and the correct/incorrect highlight renders on the back side exactly like on Desktop and the mobile apps.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v5.8.2...v5.8.3

## 5.8.2 (2026-08-11)

### Fixed

- **AnkiMobile "undefined" Tap Fix**: On AnkiMobile (iOS), tapping a generated MCQ option used to blank the card and show the literal text `undefined` at the top instead of flipping to the answer side. AnkiMobile has no JavaScript API for showing the answer, so the old `pycmd('ans')`/`showAnswer()` reveal call made the WebView navigate to a blank `undefined` page. The add-on now detects the AnkiMobile WebView bridge (`webkit.messageHandlers.cb`) and skips the JS reveal there — the option tap only saves your selection and the platform's native tap-to-reveal flips the card, so the correct/incorrect highlight still renders on the back side. Desktop and AnkiDroid are unaffected and keep their `pycmd('ans')`/`showAnswer()` reveal. Documented in the README's **Mobile Setup & Troubleshooting** section, including the requirement to keep a review tap zone set to "Show Answer".

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v5.8.1...v5.8.2

## 5.8.1 (2026-08-09)

### Changed

- **Together AI Provider Removed**: The Together provider has been fully removed from the provider list, default models, suggestions, fallbacks, legacy replacements, chat routing, and config. Together's API key authentication was often misconfigured (returning `HTTP 401 Unauthorized`), and the endpoint is better served through a Custom Provider for users who need it.
- **Token Usage Logging**: Every successful provider completion now logs its token usage (`prompt_tokens`/`completion_tokens`/`total_tokens`, or Anthropic-style `input_tokens`/`output_tokens`) to `ai_hints.log` (visible in the Logs tab), so you can monitor per-call API usage without querying the provider dashboard.
- **Custom Provider Improvements**: Custom (OpenAI-compatible) providers now work more reliably in the dialogs — the Fallback Priority dialog's **Fetch All** includes custom providers (not just built-ins), the Add Model dialog reads each custom provider's own `model`/`model_fallbacks` so they stay in sync with runtime routing, custom providers are auto-assigned default models on fetch/ready check, and the system prompt is omitted from the request log for privacy. **Fetch/Save URL**, **Test** and **Fetch Default Models** now also recognize custom providers.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v5.8.0...v5.8.1

## 5.8.0 (2026-08-08)

### Changed

- **Unified Remove Dropdown**: The fallback dialogs now have a single **Remove** button with a choose-type menu: *Remove Selected*, *Remove Deprecated*, *Remove No Longer Returned*, or *Remove Deprecated & No Longer Returned* together.
- **Unified Test Dropdown**: The per-provider and global fallback dialogs now have a single **Test** button with a dropdown: *Test Checked*, *Test Row*, or *Test All* (replacing the previous separate button cluster).
- **GitHub Models Provider Removed**: GitHub Models was fully retired by GitHub on 2026-07-30 (`models.github.ai` now returns 410 Gone). The GitHub provider has been removed from the provider list, default models, suggestions, fallbacks, and config.
- **Faster Large Fallback Lists**: Fallback dialogs with hundreds of models (e.g. OpenRouter's ~400 models) now open much faster — rows are bulk-populated with layout/repaint updates frozen instead of a relayout per row.

### Deprecated

- **Deprecated / New / Missing Model Highlighting**: After a model fetch, fallback lists now flag models visually — 🆕 newly fetched models (green), ⚠️ Deprecated models (red), and ⚠️ No Longer Returned models (amber, i.e. present before the fetch but missing from the latest API response). Deprecation is detected live from each provider's own API (OpenRouter `deprecation`, Gemini models that no longer expose `generateContent`, and generic `expires_at`/`deprecated` flags on custom/GitHub-style endpoints) plus legacy replacement mappings and name heuristics. No hardcoded model lists.

### Fixed

- **Crash Fix**: Fixed a `TypeError`/`AttributeError` in the Fallback dialog (`QTableWidget` has no `setCurrentRow`; moved to `setCurrentCell`), which crashed when setting the active model or reordering rows.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v5.7.1...v5.8.0

## 5.7.1 (2026-08-08)

### Changed

- **Incremental Per-Deck Batch Fast Scan**: Batch generation now skips notes created before this deck's last FULL batch scan by default. The cursor is tracked independently **per deck** (including all sub-decks) in `deck_last_scan_nid`, so scanning a sub-deck never wrongly skips its older cards based on another deck's timestamp. The cursor only advances after a full, eligible pass (no cards dropped to the safety limit, and not a browser-card selection).
- **Force FULL Scan Checkbox**: Added a **"🧹 Force FULL scan (ignore last-scan cursor)"** checkbox to the Batch tab to re-check every card in the deck, bypassing the incremental cursor.
- **Hint Tagging On by Default**: `tag_hinted_notes` now defaults to **ON**. Notes are tagged (`ai-hints`) when hints are generated and the tag is removed when hints are cleared or skipped. Tagging enables the fast batch-scan mode (untagged notes are the only ones scanned).
- **Tag All Cards with Hints Tool**: New **"🏷️ Tag All Cards with Hints"** button in the Advanced tab. Runs once to tag every note that already contains saved AI-Hints data, covering cards created before tagging was enabled. Skipped and cleared notes are NOT tagged.
- **Mobile JSON Button Always Available**: The 📝 **Show JSON** button is now always rendered whenever card data exists, including on AnkiDroid/AnkiMobile where the Python addon is inactive and the extra-buttons toggle is off. The "Show extra buttons" option now controls only the 🔄 Refresh button.
- **Batch Tab Layout**: Moved the **🚀 Initiate Queue**, **🛑 Stop & Discard Queue**, and **🔄 Refresh Status** buttons to the top of the "Running & Pending Batches" panel, above the batch list.

### Fixed

- **Valid Search Syntax Fix**: Fixed the batch fast-scan filter, which used the unsupported `nid:>` search operator. Anki 26.x rejects `nid:>` / `nid:1-5` with `"expected only digits and commas in nid:"` (causing an error every run and a full-deck fallback scan). New note ids are now resolved in Python and queried via the valid comma-list form (`deck:"..." nid:111,222`).

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v5.7.0...v5.7.1

## 5.7.0 (2026-07-29)

### Changed

- **Per-Model Thinking Level**: Fallback priority dialog now has a Thinking Level dropdown (`off`/`low`/`medium`/`high`) per model. Default is `off`. Controls model reasoning traces on thinking-capable models like GPT-OSS or Qwen3.
- **Per-Model Timeout**: Each model in the fallback list has a Timeout spinbox (seconds) that overrides the provider/global request timeout.
- **Multi-Select Test Row**: Ctrl+click or Shift+click to select multiple rows in the fallback table, then click **Test Row** to test them all at once. Renamed old "Test Selected" to "Test Checked" for clarity.
- **Body Params for Custom Providers**: Added "Body Params (JSON)" field to custom provider configuration, allowing extra fields (e.g. `{"think": "low"}`) to be sent in the API request body.
- **No API Key Required for Custom/Local Providers**: Custom providers and named local providers no longer force an API key entry — leave blank for unauthenticated endpoints like Ollama.
- **Editable Custom Provider Name**: Provider names can now be changed after creation via the Edit button (previously read-only).
- **Debug Prompt Logging**: When "Debug logging" is enabled in the Logs tab, full request and response payloads are logged to `ai_hints.log`.
- **Fallback Table Redesign**: Replaced QListWidget with QTableWidget in the Fallback priority dialog for proper per-column thinking level and timeout controls.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v5.6.0...v5.7.0

## 5.6.0 (2026-07-28)

### Changed

- **Inline Editor Keyboard Shortcuts**: Added Anki editor-style keyboard shortcuts (Ctrl+M,M → `\( \)`, Ctrl+M,E → `\[ \]`, Ctrl+M,C → `\(\ce{}\)`, Ctrl+T,T → `\( \)`, Ctrl+T,E → `\[ \]`, Ctrl+T,M → `\[\begin{}...\end{}\]`, Ctrl+B → `<b>`, Ctrl+I → `<i>`, Ctrl+U → `<u>`) to the inline editing textarea during review. Uses a chord-based key system with `e.stopPropagation()` and 1500ms chord timeout.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v5.5.0...v5.6.0

## 5.5.0 (2026-07-26)

### Changed

- **GitHub Models Provider**: Added GitHub Models (`models.github.ai/inference`) as a new AI provider with access to DeepSeek, OpenAI, Meta, Mistral, and Microsoft models through GitHub's inference API.
- **Custom Provider Models URL**: Added a separate "Models URL (optional)" field in the Custom Provider dialog, allowing users to specify a distinct URL for model discovery independent of the chat completion endpoint.
- **Custom Provider Routing Priority**: Custom provider endpoint configurations now take priority over built-in provider routing, so mapping a custom URL to a built-in provider name correctly routes through the custom provider path.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v5.4.1...v5.5.0

## 5.4.1 (2026-07-26)

### Changed

- **Per-Provider Timeout Relocation**: The per-provider request timeout setting has been moved to the **AI Providers** tab, shown next to each provider row. Fallback model testing and search were also improved.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v5.4.0...v5.4.1

## 5.4.0 (2026-07-26)

### Changed

- **Default Front-Side MCQ Selection**: Bare `1–9` keys now select the corresponding option on the question side by default.
- **Answer-Side Rating Preservation**: Anki’s normal `1–4` rating shortcuts remain unchanged on the answer side.

### Fixed

- **Shortcut Collision Fix**: Existing Anki numeric shortcuts are wrapped instead of skipped, allowing front-side selection while preserving answer-side actions.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v5.3.5...v5.4.0

## 5.3.5 (2026-07-26)

### Changed

- **Offline Generation Handling**: Stop fallback provider/model attempts when connectivity is lost, preventing cascaded DNS and timeout errors.
- **Offline UI Reset**: Clear the foreground generation animation when an offline response is received.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v5.3.4...v5.3.5

## 5.3.4 (2026-07-23)

### Changed

- **Custom Provider Key Sync**: Adding or editing a custom provider immediately syncs the API key into the live config and active provider row, eliminating the need to re-enter the key after creation.
- **Custom Endpoint URL Auto-normalization**: Custom provider URLs automatically get `/chat/completions` appended if omitted, so both `https://aihubmix.com/v1` and `https://aihubmix.com/v1/chat/completions` work without manual correction.

### Fixed

- **QLineEdit Deleted Crash on Save**: Fixed `RuntimeError: wrapped C/C++ object of type QLineEdit has been deleted` when saving settings after adding/editing a custom provider. `refresh_custom_list()` now resets `api_key_edits` alongside `model_edits` when rebuilding provider rows, and the save routine safely falls back to the last persisted value for any stale deleted widget reference.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v5.3.3...v5.3.4

## 5.3.3 (2026-07-23)

### Added

- **Warning Emoji Variant Support**: Added support for both `⚠️` (U+26A0 with variation selector) and `⚠` (U+26A0) warning symbols in factual error detection and UI button rendering.

### Changed

- **Custom Provider Key Syncing**: Adding or editing a custom provider now automatically populates and syncs its API key across the settings dialog, removing duplicate key entry steps.
- **Custom Endpoint URL Auto-Normalization**: Custom provider endpoint URLs automatically append `/chat/completions` if omitted (supporting both `https://domain.com/v1` and `https://domain.com/v1/chat/completions`).

### Fixed

- **QComboBox Qt Object Deletion Fix**: Resolved a `RuntimeError` crash when saving non-modal fallback dialogs after parent widget destruction.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v5.3.2...v5.3.3

## 5.3.2 (2026-07-16)

### Changed

- **Stop Foreground Generation by Clicking Again**: Clicking the active **Generate** button a second time now stops the in-progress foreground generation.

### Fixed

- **Prompt Updates & Commutator Fix**: Refreshed the default prompt configuration and fixed commutator-related generation handling.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v5.3.1...v5.3.2

## 5.3.1 (2026-07-16)

### Changed

- **Packaged Release**: Re-released the add-on package with an updated `latex_fixer` submodule pointer.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v5.3.0...v5.3.1

## 5.3.0 (2026-07-14)

### Changed

- **Debug Logging Toggle in Logs Tab**: Added a **"Debug logging"** checkbox directly in the Settings → Logs tab. Enabling it immediately switches the logger to `DEBUG` level (no restart required), making it easy to trace low-level events such as the TTS patch activity without editing raw JSON config.

### Fixed

- **Bulk TTS Hints Preservation**: Fixed a bug where running bulk TTS generation (PiperTTS addon 428593773) caused the `ai-hints-json` data block to be stripped from note fields. A new patch on `bulk_to_notes.add_audio_to_card` re-reads the freshest note from the database before and after each save to guarantee the hints div is always preserved, even under race conditions or stale note-object scenarios.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v5.2.0...v5.3.0

## 5.2.0 (2026-07-14)

### Changed

- **Optimized Reviewer Startup Polling**: Reduced the initial script loading polling check interval from 50ms to 10ms, speeding up reviewer card display and hints rendering latency on the first card of a session.

### Fixed

- **Reviewer Card-Transition DOM Bleed Fix**: Resolved an issue where stale AI hints and metadata from previously viewed cards bled into empty cards, which blocked automatic generation (autogen) and pre-generation (pregen) until restarting Anki or returning to the deck browser.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v5.1.1...v5.2.0

## 5.1.1 (2026-07-13)

### Fixed

- **LaTeX False-Positive Fix for Text Conjunctions**: Fixed a bug where hints containing `&amp;` as a text conjunction (e.g. "Commerce &amp; Industry", "Power &amp; Coal") were incorrectly parsed as LaTeX matrix column separators and wrapped in math delimiters. The `isWordAmp` guard regex now accounts for optional spaces around `&amp;` and `&` in word contexts.
- **Windows / Python 3.13 Config Crash Fix**: Fixed `NameError: name 'Optional' is not defined` in `batch_manager.py` that crashed the Settings dialog on Anki 26.05 (Windows). Added `Optional` to the `typing` imports.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v5.1.0...v5.1.1

## 5.1.0 (2026-07-13)

### Changed

- **Auto-Rate Option Selections with Custom Delays**: Added `Auto Rate Good on Correct Option` and `Auto Rate Again on Wrong Option` settings under the General settings UI tab. If active, selecting an option on the front/question side automatically rates the card as 'Good' or 'Again' after a user-specified delay duration (by default, 0.0s instant for correct selection, 1.0s delay for wrong selection to review card details first). Both are disabled by default. Supports full undo integration—cancels pending rating timers on card switches and locks pycmd auto-rating triggers for 0.8s following an undo event to prevent accidental card skips.
- **Math Parser Boundary Match Improvement**: Refactored the JavaScript LaTeX delimiters wrapper regex to enforce boundary matching (`/\\\b[A-Za-z]+\b/`). This prevents regular English/Malayalam hyphenated words (like "Re-entry") containing control character sequences from being incorrectly formatted as LaTeX, restoring normal edit-mode control.

### Fixed

- **Inline Editing Lock Fix**: Selection click auto-rate triggers are disabled on option items when holding Ctrl/Cmd (which starts inline editing) or when the option text block is already actively in edit mode.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v5.0.3...v5.1.0

## 5.0.3 (2026-07-13)

### Fixed

- **Settings UI Argument Forwarding Fix**: Updated lazy loader wrapper parameter signatures (`on_config_dialog`) to dynamically forward variable positional and keyword arguments (*args and **kwargs) down to the config layout, fixing TypeError crashes when launching batch dialog menus from browser selections.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v5.0.2...v5.0.3

## 5.0.2 (2026-07-13)

### Changed

- **Startup Speed Optimization**: Deferred eager/premature imports of the main configuration dialog and provider modules until they are actually opened or triggered. This decreases import load time from over 1.15 seconds to under 0.32 seconds (a 3.5x speed boost), preventing resource contention at Anki startup.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v5.0.1...v5.0.2

## 5.0.1 (2026-07-12)

### Changed

- **Checkable Multiple Modifiers**: Replaced single modifier dropdowns in the Shortcuts settings tab with checkboxes for Ctrl, Alt, Shift, and Meta, allowing compound modifiers (like `Ctrl+Alt`) to be configured independently for both primary shortcuts and option selection shortcuts.
- **Python Keypress Interception**: Options selection hotkeys are now registered on the Python side, intercepting shortcuts (like `Ctrl+Alt+1-9`) and routing them to the card view before Anki's global handlers can catch them.

### Fixed

- **Default Modifier Change**: Changed default MCQ options selection modifier key combination to `Ctrl+Alt` to prevent collisions.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v5.0.0...v5.0.1

## 5.0.0 (2026-07-12)

### Changed

- **Interactive MCQ Option Selection**: Click or tap on generated MCQ options during review to test your knowledge.
- **De-deferred Color Highlighting**: Clicked options are saved in state and colored on the back (answer) side of the card—highlighting green for correct, red for incorrect (with the true correct answer highlighted green next to it).
- **Keyboard Selection Shortcuts**: Press number keys `1-9` on the front/question side to select options and automatically flip the card. Reviewer rating hotkeys continue to function on the back side as normal.
- **Improved Option Box Styling**: Added distinct rounded boundaries, padding, and subtle light mode / night mode hover shading to option list items.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v4.5.0...v5.0.0

## 4.5.0 (2026-07-09)

### Changed

- **Model Blacklist Cooldown Sorting**: Added a new "Sort By" dropdown selection box in the Advanced Settings panel. Users can now sort active provider/model cooldown locks and failure streaks alphabetically by **Name**, by remaining cooldown duration (**Time Remaining Descending/Ascending**), or by the magnitude of consecutive API rate-limiting failure **Streaks**.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v4.4.1...v4.5.0

## 4.4.1 (2026-07-08)

### Changed

- **High-Quality Exam Distractor Guidelines**: Re-engineered the default system prompt to strictly forbid fabricated, synthetic, or fake facts, names, dates, or formulas across all subjects.
- **Subject-Specific MCQ Rules**: Integrated universal and subject-specific MCQ test design rules (Math calculation traps, Science conceptual misconceptions, Language faux-amis, and PSC Cluster sequencing) to generate challenging, high-quality exam distractors resembling actual board and competitive exams.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v4.4.0...v4.4.1

## 4.4.0 (2026-07-08)

### Changed

- **Time-based Orphaned Card Scan Optimization**: Introduced a new toggle options checkbox (`[x] Only scan notes modified since last clean scan`) to speed up orphaned card checking. The scanner uses Anki's native `edited:X` search parameters combined with config-managed timestamp tracking to scan only notes modified since the last clean run, making checks almost instantaneous.

### Fixed

- **Circular Import Fix**: Resolved a circular import `ImportError` when running "Clean Orphaned Hints..." directly from Tools or browser context menus outside the config UI.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v4.3.6...v4.4.0

## 4.3.6 (2026-07-08)

### Changed

- **Semicolon cloze deletion separator**: Switched the multi-cloze same-ID answer separator from a comma (`, `) to a semicolon (` ; `) to prevent collisions with standard text punctuation and digit separators. Updated the default system prompt, backend card parser, and reviewer JavaScript to format and parse multiple cloze answers using the new delimiter.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v4.3.5...v4.3.6

## 4.3.5 (2026-07-07)

### Changed

- **Ampersand matrix collision avoidance**: Updated the reviewer matrix column detector to ignore standard textual ampersands (e.g., `"AEW&C"`, `"R&D"`), fixing Malayalam options from being incorrectly wrapped and broken.

### Fixed

- **Malayalam dotted-circle rendering fixes**: Simplified LaTeX math detection regex to prevent catastrophic backtracking and infinite loops when compiling cards.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v4.3.4...v4.3.5

## 4.3.4 (2026-07-07)

### Changed

- **Dollar-sign delimiter normalization**: The reviewer webview now automatically converts AI-generated `$...$` (inline) and `$$...$$` (display) math delimiters to Anki-standard `\(...\)` and `\[...\]` at render time, so mixed-delimiter hints and options (e.g. `"the new $x'$-axis"`) display correctly without any manual fixup.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v4.3.3...v4.3.4

## 4.3.3 (2026-07-07)

### Changed

- **Tabular option formatting**: Instructed the default system prompt to output multi-row/tabular lists of values (e.g. microprocessor status signal tables) using line breaks (`\n`) matching the row structure of the question rather than formatting them all in a single line. Added `white-space: pre-wrap` to the reviewer CSS so newline characters render as actual line breaks.
- **`<anki-mathjax>` tags in options/hints**: Updated `escapeHtml` to unescape `&lt;anki-mathjax&gt;` back to real tags and strip backslash escaping introduced by LLM markdown output.
- **Matrix environment auto-wrapping**: Fixed rendering of options that use `\begin{pmatrix}...\end{pmatrix}` syntax (without outer `\(` delimiters) — the entire option is now automatically wrapped in `\(...)` so MathJax compiles it correctly.
- **Column-aligned matrix detection**: Options encoded as `&`-separated column values (e.g. from Anki's native HTML entity `&amp;`) are now auto-wrapped in `\begin{matrix}...\end{matrix}` environments. HTML comparison entities (`&lt;`, `&gt;`, etc.) are correctly excluded from this detection.

### Fixed

- **Targeted math inline formatting**: Fixed a bug where a whole hint sentence containing a bare LaTeX expression (like `\overline{M}`) was wrapped in inline math delimiters (`\(` and `\)`), causing MathJax to strip all spaces and render the whole sentence in math-italic font. Now only the specific LaTeX math segments are wrapped.
- **Double-delimiter bug fix**: Fixed a bug where hints already containing inline `\(` math (e.g. `"...the scale \(\lambda_L\)."`) were incorrectly getting an extra `\(` prefix, producing broken `\(\(\lambda_L\)\)` output. Mixed inline-math text is now returned as-is.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v4.3.2...v4.3.3

## 4.3.2 (2026-07-07)

### Changed

- **STEM pre-factors / constants outlier balancing**: Updated prompt rules to require that physical and mathematical pre-factors or constants (such as $\frac{1}{i\hbar}$ or $2\pi$) be balanced evenly (e.g. 2-vs-2 split) across multiple-choice options to prevent them from becoming visual outliers.

### Fixed

- **Fix div wrapper deletion bug**: Fixed a bug where clearing a single card's hints (e.g. `c1` only) from a multi-card note also stripped out the hidden `<div class="ai-hints-json" ...>` container wrapper, leaving raw JSON visible as plain text on the card.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v4.3.1...v4.3.2

## 4.3.1 (2026-07-05)

### Changed

- **Refined Timeout & Fallback Logic**: Added configurable active-review (`request_timeout`) and background pre-generation (`pregen_request_timeout`) timeout settings. Refined the fallback logic to fail-fast on host unreachable network errors, while allowing read operation timeouts to try other models of the same provider with a maximum cap of 2 consecutive failures.
- **Smarter Auto-Regeneration Controls**: Integrated the `auto_regenerate_if_modified` option in the General settings UI to automatically refresh hints/options when edited notes are newer than their saved generation time.
- **Sequence Distractor Generation Refinement**: Updated the default system prompt to request actual, unmodified adjacent sequence provisions (e.g. adjacent constitutional amendments) as distractors instead of forcing grammatical prefix-aligned placeholders.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

## 4.3.0 (2026-07-02)

### Added

- **Multi-Local Provider Support**: Local AI can now be configured as multiple endpoints with independent enable/disable state, ordering, and per-endpoint fetch/test actions from the Providers tab.

### Changed

- **Batch Queue Recovery**: Saved local batch queues now rehydrate after Anki restarts, so interrupted queues can resume from disk instead of only surviving in-memory sessions.
- **Release Cleanup**: Removed stale single-endpoint local UI references and aligned packaging metadata for the new release.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

## 4.2.4 (2026-07-02)

### Changed

- **Front-Side Shortcut Flexibility**: AI-Hints shortcuts now work with or without the configured modifier on the question/front side, while the answer/back side still requires the modifier so Anki rating keys remain safe.
- **Smarter Auto-Regeneration Controls**: Added modified-card regeneration alongside version-gated and time-gated regeneration, so edited notes can refresh stale AI data automatically when auto-generation is enabled.
- **Configurable Request Timeouts**: Added separate active-review and pregeneration API timeout settings. Host/network failures now fail fast, while read timeouts can still try limited model fallbacks.
- **Inline Editing Escape Save Documentation**: Clarified that `Escape` saves changed inline edits and reverts only unchanged edits.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

## 4.2.3 (2026-07-01)

### Fixed

- **Bug-Fix Re-Release**: Re-packaged the v4.2.2 build with the same fixes (Inline Editing Escape Save, cloze placement alignment, JSON block persistence).

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v4.2.2...v4.2.3

## 4.2.2 (2026-07-01)

### Changed

- **Escape Key Saves Inline Edits**: Pressing the `Escape` key inside the inline editor now saves the edit (using `saveEdit()`) instead of discarding changes, with automatic reversion if the value remains unchanged.
- **Rendering Bypass & DOM Persistence**: Prevented the note fields cleanup patch from stripping out the hidden JSON blocks during card rendering, and updated reviewer hooks to preserve JSON blocks in the webview DOM.
- **Formula Generation Enhancements**: Updated system prompt instructions to allow modifying both sides of equations to generate realistic distractor formulas, and added the physics Binet equation as a reference pattern.
- **UI Cleanups**: Removed the "Generate" button from the review bottom bar and disabled showing results in popup windows for a cleaner, inline-only review experience.

### Fixed

- **Visual Alignment & Card Layout Fixes**: Ensured that the hints/options container is placed directly between the Front and Back sides (or right after the Cloze text field) on both desktop Anki and AnkiDroid, preventing it from incorrectly shifting to the bottom of the card (after the `Extra` field).

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v4.2.1...v4.2.2

## 4.2.1 (2026-07-01)

### Changed

- **Generalized Proximity and Symmetry Rules**: Refined and generalized system prompt rules in `config.json` for numbers, percentages, years, dates, and measurements to ensure clean distractor formatting.
- **Symmetric Distractor Options**: Balanced sections and months using pattern guides to avoid predictable default prefixes.

### Fixed

- **Visual Outlier Prevention**: Enforced the strict "Odd One Out" rule in prompt instructions to prevent single visual or structural outliers from giving away the correct answer.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v4.2.0...v4.2.1

## 4.2.0 (2026-06-29)

### Changed

- **Queued Batch Jobs**: Batch generation now supports multiple queued jobs instead of rejecting new requests while one queue is active. The Batch tab shows the active job, pending jobs, and controls to reorder, cancel, or clear queued jobs.
- **Expanded Bulk Skip/Unskip Actions**: Added unskip actions for selected browser cards, browser sidebar groups, and deck browser deck menus, alongside the existing skip/clear workflows.
- **JSON-Only Storage Cleanup**: Removed the legacy `storage_mode` configuration path and updated migration/batch code to use the hidden JSON storage engine consistently.

### Fixed

- **Skip Clears Stale AI Data**: Marking a card as skipped now replaces that card's saved AI payload with a clean skipped marker, preventing old hints/options from lingering under skipped state.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v4.1.0...v4.2.0

## 4.1.0 (2026-06-29)

### Changed

- **Decoupled System Prompt**: Separated the core system prompt from user-specific instructions. The core prompt is now loaded dynamically from `config.json` at runtime, ensuring prompt updates are applied automatically upon addon updates. Custom instructions are now stored in `additional_system_instructions` in `meta.json` and appended to the core prompt.
- **Persistent Profile-Relative Batch State**: Relocated the batch queue state file (`ai_hints_batch_state.json`) from the addon folder to the user's active Anki profile directory. Added automatic startup migration for existing queue states and deferred loading to prevent conflicts during startup.
- **Config-Managed Model Blacklist**: Migrated the model lockout/blacklist cache from a volatile local file (`blacklist.json`) to the persistent `meta.json` config under `"model_blacklist_data"`, preserving cooldown states during upgrades.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v4.0.1...v4.1.0

## 4.0.1 (2026-06-28)

### Fixed

- **LaTeX Control-Character Restoration Fix**: Fixed LaTeX formatting issues caused by restoring control characters parsed from unescaped LLM JSON, ensuring math output survives un-escaped JSON responses.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v4.0.0...v4.0.1

## 4.0.0 (2026-06-25)

### Changed

- **Inline Editing of Hints and Options**: Introduced interactive inline editing for hints and multiple-choice options directly during review. Holding `Ctrl` (or `Cmd` on macOS) highlights editable items on hover. Ctrl-clicking (or Cmd-clicking) an item turns it into an inline editor (`<textarea>`). Edits are saved on `Enter`, blur, or `Escape` when the value changed, which surgically updates the note's JSON block in the Anki database, synchronizes the `correct_answer` field if the correct option (index 0) was modified, updates the generated hint cache, and pushes the updated data back to the frontend dynamically with zero page flicker.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v3.8.2...v4.0.0

## 3.8.2 (2026-06-22)

### Fixed

- **Tools Menu Clean Orphans Fix**: Fixed a `TypeError: bad argument type for built-in operation` crash when running the "Clean Orphaned Hints..." maintenance tool from the Tools menu. This was caused by PyQt passing a boolean argument to the trigger slot, which overrode the default query string. We now strictly validate and sanitize the parameter type.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v3.8.1...v3.8.2

## 3.8.1 (2026-06-21)

### Fixed

- **Pregenerated Card Momentum Scrolling Fix**: Resolved a bug where trackpad kinetic/momentum scrolling on the previous card automatically triggered the "Show Answer" gesture (revealing the cloze) on the next card if that card was pregenerated. We now update the webview dynamically via direct JS push for pregenerated cards, avoiding recursive page reloads and event loop disruption.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v3.8.0...v3.8.1

## 3.8.0 (2026-06-20)

### Changed

- **Targeted Clean Orphans Maintenance**: Added the ability to run "Clean Orphaned Hints..." directly from the Card Browser context menu (scoping to the selected cards) or from the Deck Browser cogwheel menu (scoping to the selected deck and its subdecks).
- **Non-Modal Cleanup Dialog**: Configured the orphaned hints cleanup dialog to be non-modal so that users can interact with Anki and the card browser while reviewing and cleaning orphaned hints.
- **Card Browser Row Fetch Robustness**: Enhanced `browser_did_fetch_row` hook error handling to gracefully handle cases where row cells are missing, avoiding hook deactivation by Anki.
- **Unified Cogwheel Menu Integration**: Moved the batch generation menu entry and added the "Clean Orphaned Hints..." action to the deck selector cogwheel sub-menu in the deck browser.

### Fixed

- **Anki Terminator Companion Conflict Fix**: Fixed a bug where the third-party `Anki_Terminator_Performance_Companion` addon overwrote the `clean_ai_hints_from_text` function with a buggy version that stripped cloze tags (e.g. converting `{{c1::വിൺ}}` to empty placeholders/whitespace). We now declare `_companion_optimized = True` to prevent this override safely.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v3.7.0...v3.8.0

## 3.7.0 (2026-06-19)

### Changed

- **Organized Card Browser Context Menu**: Moved "✨ Batch Generation..." and "Clear AI-Hints" into a clean "AI Hints" nested sub-menu to avoid cluttering Anki's main context menu.
- **Bulk Skip AI Generation**: Added a new "Skip AI for Selected Cards" action inside the card browser's "AI Hints" sub-menu. This allows marking multiple selected cards as skipped in the database in a single click.
- **Clear Skipped State Integration**: Verified and tested that the "Clear AI-Hints" action correctly clears the skipped state from the cards, preparing them for generation.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v3.6.5...v3.7.0

## 3.6.5 (2026-06-19)

### Changed

- **Improved Skip Visibility in Reviewer UI**: Pregeneration and manual generation now correctly record `_skipped: True` to the database and refresh the current card instead of silently discarding empty cards. This clears the stuck generating spinner and updates the reviewer UI with the skip status.

### Fixed

- **Fix Sequential Queue Loop on Empty Cards**: Workers in the batch sequential queue now save a skipped state (`_skipped: True`) to the database when a card exists but has empty content (e.g. missing Cloze deletion). This stops verification passes from endlessly re-queuing the card and hitting the maximum pass limit.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v3.6.4...v3.6.5

## 3.6.4 (2026-06-18)

### Changed

- **Robust Math/Image Cloze Parsing**: Fixed sequential queue processing skipping cloze cards that contain images or formulas by returning an explicit existence boolean instead of checking if the text content is empty.
- **HTML Image Descriptor Preservation**: Enhanced `_clean_html` to convert `<img>` tags into descriptive textual placeholders (e.g. `[Image: filename - alt]`) rather than stripping them completely. This preserves context for math clozes and allows the LLM to generate higher quality hints.
- **Stuck/Failed Card ID Visibility**: Added real-time tracking and visual display of failed card IDs in the batch generation status summary. Clickable card links are shown for active, dormant, and completed queue runs.
- **Startup Connection Stability**: Delayed sequential queue auto-resume until after the local proxy daemon is fully initialized.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v3.6.3...v3.6.4

## 3.6.3 (2026-06-14)

### Changed

- **Interactive Warning-Removal Action**: Added an interactive warning-removal button inline next to warning hints during card review, letting you dismiss factual-error warnings directly on the card.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v3.6.2...v3.6.3

## 3.6.2 (2026-06-11)

### Changed

- **Optimized Default Logging Level**: Set the default log verbosity to INFO to reduce noise, and made the debug/verbose logging level configurable.
- **Batch Scan Progress Dialog**: Added a `QProgressDialog` that shows progress while scanning cards for batch generation.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v3.6.1...v3.6.2

## 3.6.1 (2026-06-11)

### Added

- **Gemini 3.5 Flash Support**: Added support for Google's new `gemini-3.5-flash` model as the default Gemini and Antigravity provider model.

### Changed

- **Granular API Key Blacklisting**: Refactored the key rotation blacklist to block specific model-key-provider combinations rather than entire keys or models globally.
- **Manual Test Bypass**: The settings test buttons now bypass the blacklist and force live testing, auto-clearing the cooldown if the test succeeds.
- **Native Gemini Batch Integration**: Updated the Gemini batch submission and status checking to use and respect the new granular combination blacklist.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v3.6.0...v3.6.1

## 3.6.0 (2026-06-10)

### Changed

- **Pregeneration Button Redesign**: Fixed pregeneration button animation and styling. Restored original green colors for light mode and night mode with explicit overrides for maximum text readability and visual consistency.
- **Prompt Optimization & Factual Warning**: Updated the system prompt to enforce exactly 3 hints across all card types. If the front or back contains factual errors, the 3rd (last) hint is formatted with a warning symbol `⚠️` to indicate exactly what is wrong and explain the correct information.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v3.5.0...v3.6.0

## 3.5.0 (2026-06-10)

### Changed

- **Multiple API Keys Rotation**: Configure multiple API keys per provider in a new visual Manage Keys dialog. Keys can be assigned custom labels/names for clearer logging.
- **Enabled/Disabled Key States**: Temporarily disable backup keys using checkboxes in the GUI without removing them from your settings.
- **Persistent Key Cooldowns**: API key blacklists are now written to `blacklist.json` on disk to survive Anki restarts. Added an optimized global cache flag to prevent redundant disk I/O.
- **Orphan Hints Detection**: Added robust detection and cleanup of orphaned hints in card parser.
- **Clean Test Logs**: Isolated unit test logs to prevent mock API failures from polluting your production log file.

### Fixed

- **Python 3.11+ Closure Fix**: Resolved a `NameError` crash occurring in asynchronous exception closures on Python 3.11+.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v3.4.1...v3.5.0

## 3.4.1 (2026-06-09)

### Changed

- **Optimized Prompt Efficiency**: Re-engineered system prompts for maximum token efficiency (~1k tokens saved per request) while improving distractor quality via Sequential Parallelism.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v3.4.0...v3.4.1

## 3.4.0 (2026-06-08)

### Changed

- **Persistent Pre-generation Cache**: Background hints now survive Anki restarts and Undo operations. Data is strictly retained until successfully added to a card.
- **Manual Cache Maintenance**: Added a "🧹 Clear Pregen Cache" button to the Advanced settings tab.
- **Enhanced Data Integrity**: Eliminated "data bleed" between cards and sessions by ensuring strictly isolated DOM cleanup on every load.
- **Fallback Visibility**: Added visual 🚫 Blacklisted badges in fallback priority dialogs to instantly identify models on cooldown.
- **Interactive Logs**: 13-digit card IDs in the logs are now clickable, and a new "Refresh" button has been added to the Logs tab.
- **Skip AI Feature**: Added the ability to permanently skip AI generation for specific cards with a single click.
- **Orphaned Hint Cleanup**: New maintenance tool to scan and remove AI-Hints data for notes that have been deleted or modified.
- **Improved Cloze Parsing**: Robust depth-aware parsing for complex nested cloze deletions.

### Fixed

- **Infinite Regeneration Fix**: Completely refactored cloze matching to use robust card keys, resolving issues with summary-style AI answers.
- **Stability Fixes**: Resolved IndentationError and TypeError regressions in the reviewer hooks.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v3.3.2...v3.4.0

## 3.3.2 (2026-06-08)

### Changed

- **Optimized UI Refresh**: Prevented redundant re-rendering of reviewer card HTML to improve performance and stability during background generation.
- **Adjusted Fallback Delay**: Set the default model fallback cooldown to 10 minutes to better handle transient API rate limits.

### Fixed

- **Fixed Math Cloze Loop**: Resolved an endless regeneration loop for cards containing math formatting inside cloze deletions. The system now robustly handles LaTeX normalization during answer verification.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v3.3.1...v3.3.2

## 3.3.1 (2026-06-08)

### Changed

- **LaTeX Repair Disabled by Default**: Set the "Repair AI LaTeX Errors" setting to `off` by default. This preserves standard math normalization (delimiters, JSON escaping) while making aggressive repairs opt-in for maximum stability with modern models like Claude 3.7 or Gemini 2.0.
- **Improved Log Ignoration**: Updated `.gitignore` to more robustly handle rotated log files (`.log.1`, `.log.2`) and ensured critical metadata files remain tracked.
- **Test Suite Stability**: Resolved unit test regressions in `CardParser` and improved coverage for LaTeX normalization and JSON-only storage.
- **Cleaned Up Batch Logic**: Removed stray code and improved reliability of multi-threaded generation hooks.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v3.3.0...v3.3.1

## 3.3.0 (2026-06-08)

### Changed

- **Granular Batch Queue Control**: You can now see the next 5 cards in the pending batch queue directly in the status area, with individual **[✖ Discard]** buttons to remove specific cards without stopping the whole process.
- **Deck-Specific Maintenance Scoping**: Added a searchable deck selector to the **Advanced** tab. All maintenance tools (Migration, Unicode Fixer, Orphan Cleanup, and Naked JSON Purge) can now be scoped to a specific deck or run on the entire collection.
- **"👻 Convert HTML to Hidden JSON" Tool**: Introduced a new heuristic parser that can "read" visible legacy HTML hint boxes (including those in Malayalam and other complex languages) and convert them into the optimized, invisible JSON format to clean up your editor.
- **Aggressive Consolidation Logic**: Enhanced the core saving engine to prevent "stacked boxes" caused by race conditions during multi-threaded generation. It now forces data to merge into a single, keyed JSON block.
- **3-Level Log Rotation**: Implemented a robust 3-level log rotation system (`ai_hints.log`, `.1`, `.2`). Logs now automatically rotate on every Anki startup, ensuring each session starts with a fresh log file while preserving recent history.
- **Improved UI Clarity**: Renamed the "Stop Queue" button to **"Stop & Discard Queue"** to better reflect its full action of halting the process and clearing the remaining items.

### Fixed

- **Stability Fixes**: Resolved several `AttributeError` crashes in the configuration UI and improved frontend randomization robustness for card re-shows and background data pushes.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v3.2.0...v3.3.0

## 3.2.0 (2026-06-07)

### Changed

- **Automatic Multi-Pass Batch Verification**: Introduced a "chain-reaction" verification loop that automatically identifies and retries cards that failed to generate hints. The system now performs up to 10 sequential passes until the entire requested batch is complete, ensuring maximum reliability against transient network or API errors.
- **Enhanced Collection Maintenance Logging**: Added explicit, high-level `INFO` logging for all collection-wide tools in the **Advanced** tab. You can now track the start, progress (including user cancellations), and final summary of AI Data Migrations, Unicode Escape Conversions, Orphaned Hints Cleanups, and Naked JSON Purges directly in the **Logs** tab.
- **Enforced Language Consistency**: Updated the system prompt to strictly require that AI hints and distractors are generated in the **same language** as the question content. This prevents the AI from defaulting to English when processing cards in other languages (e.g., Spanish, Malayalam, etc.).
- **Finalized Log Streamlining**: Demoted low-level operational logs (like raw JSON payloads and internal polling status) to the `DEBUG` level. This keeps the standard `INFO` view focused exclusively on card generation milestones and significant configuration changes.
- **Improved Batch Status Summary**: Updated the Batch tab to display real-time pass tracking (e.g., `Pass #2`) and overall success statistics across the entire verification cycle.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v3.1.3...v3.2.0

## 3.1.3 (2026-06-06)

### Changed

- **Time-Gated Auto-Regeneration**: Added support for automatically regenerating hints that are older than a specific date/time. Configurable in the General settings tab (`auto_regenerate_if_old_time` and `auto_regenerate_min_time`).

### Fixed

- **Fix Copy-Paste Cloze Contamination**: Implemented a deep answer-matching validation check that compares the stored `correct_answer` inside the hidden JSON payload against the actual text of active cloze deletions on the note, instantly purging mismatched/copied cloze data.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v3.1.2...v3.1.3

## 3.1.2 (2026-06-05)

### Changed

- **Refresh Options Randomization on Review Retries**: Modified option-shuffling to generate and persist a new random seed on the card's front side, ensuring that options are reshuffled on every review retry while maintaining layout consistency between front and back sides of the same review.

### Fixed

- **Fix Browser Search Bug in Config UI**: Fixed an `AttributeError` that occurred when clicking "Show Card" on orphaned hints, by utilizing a version-agnostic browser search call.
- **HTML Code Tag Options Highlight Fix**: Corrected answer normalization to preserve code-containing HTML tags like `<a>`, `<link>`, and `<url>` (while still stripping formatting wrappers). This prevents different HTML code options from being normalized to the same text and mistakenly highlighted as correct.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v3.1.1...v3.1.2

## 3.1.1 (2026-06-05)

### Changed

- **Batch Queue Handover & Peer Coordination**: Modified concurrent queue threads to wait for peers when the queue is empty. This prevents race conditions where late-failed/requeued cards are left unattended, ensuring active threads successfully hand over failed cards to other working providers.
- **Batch Queue Rate-Limit Handling**: Modified sequential batch queue worker threads to pause/sleep when a provider is rate-limited or blacklisted, preventing it from popping and immediately failing pending cards in the queue.
- **Provider Isolation in Diagnostic Tests**: Enforced `only_this_provider=True` during manual connection and model testing to isolate provider checks, preventing successful fallback routing from misrepresenting status.
- **GUI Thread Status Tracking**: Added detailed thread status labels (`⏳ Rate Limited / Cooldown`, `⏸️ Paused`, `Processing`, etc.) in the active concurrent threads list to ensure better diagnostic visibility.

### Fixed

- **Fix Thread Hang/Deadlock on Queue Completion**: Fixed a bug where rate-limited or blacklisted provider threads remained stuck in infinite sleep/cooldown loops after the batch queue was fully processed, preventing the queue from finishing. Threads now check if the queue is empty and exit cleanly.
- **Hugging Face Compatibility Fix**: Removed the `response_format` JSON parameter from Hugging Face API requests to prevent structured-outputs `400 Bad Request` errors on non-supporting endpoints.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v3.1.0...v3.1.1

## 3.1.0 (2026-06-05)

### Changed

- **Manual Regeneration UI Refresh**: Fixed the post-regeneration display issue by forcing a clean card refresh on manual regeneration, guaranteeing the card is redrawn with the newly generated elements embedded.
- **Persistent JSON Panel State**: Stored the JSON panel's open status in persistent session storage (`state.showJson`), preventing the panel from closing automatically when background pre-generation status updates trigger container re-renders.
- **MCQ Formatting & Structural Symmetry**: Enforced MCQ best practices, options symmetry, distractor formatting rules, and mathematical sign balance directly in the AI client's generation prompts.
- **UI & Logging Enhancements**:
  - Render clickable URLs (turning plain text log links into functional HTML anchors) in the logs tab.
  - Replaced intrusive toast notifications with tooltip-style hover errors when prioritizing API connection tests.
  - Propagated detailed HTTP error messages down to provider testing outputs to assist in configuring providers.
  - Kept provider registration URLs clickable even when the provider checkbox is disabled.
- **Concurrent Multi-Provider Batch Generation**: Added concurrent multi-provider generation with single-provider fallback queues in the batch manager to process queues faster.
- **Deck Browser Cogwheel Integration**: Added batch generation option directly in the deck browser cogwheel menu with updated queue selection status UI.
- **Startup Backup Log Cleanup**: Modified startup log clearing to also clean or delete backup log files (`ai_hints.log.1`).

### Fixed

- **Card Review State Resets**: Fixed a bug where option/hint elements remained expanded during card review retries/fails. The front side of the card now resets states to user defaults when rendering.
- **Thread-Safety & Deadlock Prevention**: Fixed background thread-safety database access and stopped queue deadlock, added auto-saving of configuration on batch start, fixed NoneType error in fallback models retrieval, and added model success info logs.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v3.0.1...v3.1.0

## 3.0.1 (2026-06-04)

### Changed

- **Enhanced MathJax and LaTeX Rendering**:
  - Dynamically convert LaTeX math delimiters to `<anki-mathjax>` tags in the reviewer template for proper typesetting.
  - Added support for bare LaTeX equations without delimiters up to 1000 characters.
  - Added `tex2jax_process` class to math tags and containers to bypass Anki's global MathJax ignore wrapper.
  - Fixed MathJax math formula rendering in reviewer template.
- **Improved Fallback Fetch Logic**: Updated the fallback fetch logic.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v3.0.0...v3.0.1

## 3.0.0 (2026-06-03)

### Added

- **Batch Testing Support**: Added a **Test All Models** button to sequentially test and report live status for all active/configured providers at once.

### Changed

- **Major Architecture Overhaul**: Transitioned to a more robust background generation and UI synchronization engine.
- **Advanced Global Fallback Priority (Global Flat List)**: Introduced a new global flat-list configuration dialog to custom-arrange model fallbacks across different providers. Features an interactive toggle switch to enable the global priority list, which dynamically manages fallback sequences across all your configured AI accounts.
- **Dual-State Generation Animations**: The 'Generate' button now features two distinct pulsing states:
    - **Blue Pulse**: Indicates the current card is actively generating. The button is temporarily disabled to prevent duplicate requests.
    - **Green Pulse**: Indicates the AI is pre-generating upcoming cards in the background. The button remains **fully interactive**, allowing you to force-generate the current card without waiting for the background tasks.
- **Continuous Buffer Refilling**: The pre-generation engine now automatically refills your configured buffer (e.g. 10 cards) in a background chain reaction, ensuring your next few minutes of review are always ready instantly.
- **Smart Tooltip Positioning & Formatting**:
    - Replaced the large, obstructive test result overlays with mouse-relative tooltips that always appear to the right of your cursor, ensuring model names and checkboxes remain visible.
    - Tooltips now use width-constrained HTML with word-wrapping and monospace fonts, making detailed AI JSON responses significantly easier to read.
- **Improved UI Modality & Sync**: The Advanced Fallback dialog is now application-modal to prevent configuration conflicts, and it features a live "Fetch All" bridge that updates status indicators in real-time as background threads complete.
- **Log Streamlining**: Dramatically reduced log noise by moving internal "Filtering out" and "Auto-show" messages to the DEBUG level, leaving the INFO log clear for actual generation progress.
- **Interactive Drag & Drop Reordering**: Enabled native internal drag-and-drop reordering inside the QListWidget for fallback priority lists, plus a **Restore Defaults** option to reset to factory defaults.
- **Dynamic Fetch and Stop Controls**: Implemented dynamic button text changes (`Fetch All` -> `Stop Fetch All` / `Test All` -> `Stop Test All`) for the fallback configuration windows, complete with background thread task cancellation.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v2.8.4...v3.0.0

## 2.8.4 (2026-06-02)

### Changed

- **Consolidated Redundant Logging**: Replaced noisy, multi-line disabled provider filter logs with a single combined log line, dramatically reducing log clutter and spam during generation and pre-generation cycles.

### Fixed

- **Fixed Model Fallbacks Logic**: Corrected a critical logic issue where the model fallback tree was cut short upon any specific model's failure (e.g. rate limit, 503 service unavailable, or connection timeout), jumping immediately to the next provider instead of retrying with other valid fallback models for the same provider as intended.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v2.8.3...v2.8.4

## 2.8.3 (2026-06-02)

### Fixed

- **Critical Fix: Settings Saving & Persisting Bug**: Resolved a severe packaging issue where the crucial `config.json` template was accidentally omitted from AnkiWeb packages, causing settings to fail to persist and resetting user preferences, API keys, and models.

### Security

- **Excluded Local Configs/Credentials from Releases**: Strictly barred local development `meta.json` files, logs, and temporary state databases from being bundled in release builds, fully protecting user security and privacy during upgrades.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v2.8.2...v2.8.3

## 2.8.2 (2026-06-01)

### Changed

- **Full Undo Checkpointing & UI Refreshes**: Wrapped all database-modifying maintenance tools (Migrate Data, Convert Unicode Escapes, Clean Orphans, and Purge Naked JSON) in standard Anki undo checkpoints (`mw.checkpoint`) with full support for database restoration (`Ctrl+Z`) and UI live refreshes (`mw.reset()`).

### Fixed

- **Purge Stale Naked JSON Blocks**: Added a new graphical maintenance tool under the **Advanced** tab to safely scan your collection and purge unwrapped raw JSON text blocks while keeping correctly wrapped AI-Hints data completely untouched.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

## 2.8.1 (2026-06-01)

### Fixed

- **Qt Namespace Bug Fix**: Fixed a critical `AttributeError` crash (`type object 'Qt' has no attribute 'ItemData'`) when opening the Config GUI under newer PyQt6/PyQt5 environments, correcting it to the proper `Qt.ItemDataRole` namespace.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

## 2.8.0 (2026-06-01)

### Added

- **Responsive Scrollbar Support**: Added smooth scrollareas wrapping the Advanced, Mobile, and Batch tabs, ensuring the config dialog stays perfectly usable and readable on compact screen sizes and high-DPI displays.

### Changed

- **Unified Providers Layout**: Merged the API keys groups and priority rows into a clean, card-like block layout. You can now configure keys (with eye toggles 👁️), active models, and priority-order in a single location, removing redundant provider lists.
- **Enable/Disable Providers**: Added checkbox toggles next to each provider in the priority list to easily turn them off completely. Disabled providers are bypassed during standard generation and fallbacks even if their API keys are configured.
- **Manage Fallback Models**: Made fallback models inside the "Fallbacks" priority dialog checkable, allowing users to temporarily disable specific models from the fallback tree without removing them.
- **Model Blacklist & Cooldowns Manager**: Introduced a new management UI under the **Advanced** tab that displays active cooldown remaining times, permits clearing specific or all model failures, and allows configuring the standard failure lockout duration down to **5 minutes** (from the previous 1-hour hard default).

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

## 2.7.1 (2026-06-01)

### Fixed

- **Cloze Custom Hint Detection**: Fixed a bug where cloze deletions with custom hints (like `{{c1::Shankari Prasad::case}}` which renders as `[case]` on the front side) failed to be identified as the card's front side. The template's client-side heuristic now robustly detects all active cloze deletions (both standard `[...]` and custom bracketed hints like `[case]` or `[year]`) on the front side of cards.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v2.7.0...v2.7.1

## 2.7.0 (2026-05-31)

### Changed

- **Configurable N-Card Pregeneration Buffer**: Implemented an upcoming review queue peeking engine that maintains a configurable buffer of pregenerated hints (up to `N` cards, defaulting to `3`) in the background. Added a visual spinner in the General configuration tab to easily customize your pregeneration buffer size to prevent lagging during rapid reviews.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v2.6.3...v2.7.0

## 2.6.3 (2026-05-31)

### Added

- **Interactive Ko-fi Support Widget**: Restored the beautiful interactive script-based Ko-fi widget in the "Support Authors" tab via an embedded `AnkiWebView`, allowing users to directly support the addon with a native experience.

### Fixed

- **Cloze Answer-Side Detection Heuristic**: Fixed a bug where correct options failed to highlight and hints remained collapsed on the back/answer side of Cloze deletion cards on mobile (AnkiDroid/AnkiMobile) or when the Python addon is not running. Implemented a robust, client-side HTML heuristic that identifies the answer side when all `.cloze` elements have been revealed (i.e., none of them contain the `[...]` placeholder).

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v2.6.2...v2.6.3

## 2.6.2 (2026-05-30)

### Changed

- **Compact Dynamic Sizing**: Scaled option and hint lists down to 80% (`0.8em`) of the native card font size to ensure compact, perfectly proportioned, and responsive layout across all templates.
- **AnkiDroid Cloze Ordinal Sync**: Fixed mobile synced reviewer always showing `c1` data on AnkiDroid/AnkiMobile. Correctly extracts active cloze index (`card1`, `card2`, etc.) directly from `document.body` classes when the Python backend is absent.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v2.6.1...v2.6.2

## 2.6.1 (2026-05-29)

### Changed

- **Batch Startup-Pause State**: Interrupted batch queues will now automatically restore upon Anki startup in a **PAUSED** state, waiting for you to explicitly resume them instead of auto-starting immediately.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v2.6.0...v2.6.1

## 2.6.0 (2026-05-28)

### Changed

- **Auto-Resume Interrupted Queues**: Added state persistence for the local sequential batch generation queue. If Anki is closed or terminated while a queue is actively running, it will automatically resume generating upon Anki startup.
- **Clean Browser Columns & Sort Fields**: Registered a new Anki browser column format hook (`browser_did_fetch_row`) and enhanced the HTML/JSON cleaner to strip tag-stripped JSON blocks. This prevents raw JSON strings from displaying in the Browser's "Sort Field" column or other columns.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

## 2.5.3 (2026-05-25)

### Changed

- **Anti-Synthetic Distractor Logic**: Updated the system prompt with a strict "Real-World Accuracy" constraint. This prevents the AI from creating "made-up" distractors by simply swapping words (e.g., turning "Concurrent List" into "Integrated List") and forces it to use real, existing concepts from the same domain instead.
- **Improved Cloze Context**: Replaced active cloze answers with a `[...]` placeholder on the front side. This prevents the AI from seeing the correct answer in the question context, drastically improving option quality for secondary clozes (like `c2`).
- **Enhanced AI Transparency**: Updated logs to display the full, un-truncated "Front" and "Back" payloads sent to the AI, making it easier to audit prompt quality.
- **Robust Model Detection**: Improved detection of cloze note types by checking Anki's internal model type flags.

### Fixed

- **Eliminated Prompt Pollution**: Fixed a critical bug where existing AI-Hints JSON data was being sent back to the LLM as part of the card text. The cleaner now aggressively strips all previous hint/option data before generation, ensuring the AI only focuses on the actual card content.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

## 2.5.2 (2026-05-25)

### Changed

- **Enhanced Distractor Guidelines**: Updated the default system prompt with the **Temporal & Field Parallelism Trap** (for Nobel Prizes and historical events) and the **Prevent Overlapping Clues** constraint to avoid similar options that give away answers.

### Fixed

- **AnkiDroid Option Randomization Fix**: Added a dynamic `hashCode` content resolver to ensure every card reviewed on AnkiDroid gets a unique state key and random shuffling seed, resolving the stuck-option bug.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v2.5.1...v2.5.2

## 2.5.1 (2026-05-24)

### Changed

- **Anki Terminator Integration**: Added monkey-patch support for the "Anki Terminator" add-on. Intercepts card text field access and sanitizes AI-Hints hidden divs and container markup, ensuring seamless co-existence without UI disruption.
- **Strict Field Extraction**: Restructured card content parsing to strictly target standard Front/Back fields for standard/reversed card extraction, ensuring auxiliary/storage fields are not sent to the LLM.
- **Robust Template Detection**: Refactored front field detection to robustly match field references containing spaces or filters (like `{{type:Back}}` or `{{ Back }}`).

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

## 2.5.0 (2026-05-23)

### Added

- **Enhanced Cloze Support**: Added support for `c2`/`c3` keyed hints, allowing independent AI hints for different cloze deletions on the same note.

### Changed

- **Flicker-Free UI**: Re-engineered the template rendering engine to be fully idempotent. Eliminated the annoying "flash" and intermittent click failures by preventing redundant DOM reconstructions during card transitions and state updates.
- **Improved UI Layout**: Refactored the configuration dialog's "General" tab to prevent layout squishing and improved the visual polish of the reviewer buttons with smoother transitions and animations.
- **PyQt6 Compatibility**: Updated internal dialog execution calls for better compatibility with modern Anki versions.
- **Unicode Stability**: Fixed potential `UnicodeDecodeError` when reading addon metadata.
- **Smart Render Guards**: Added protection against re-rendering while editing fields and implemented more aggressive stale data pruning.

### Fixed

- **Reversed Template Fix**: Corrected front/back detection for "Basic (and reversed card)" templates to ensure hints are generated for the correct face.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

## 2.3.5 (2026-05-21)

### Changed

- **Robust Note Updates**: Updated note saving logic to use `mw.col.update_note(note)` instead of the deprecated `note.flush()` method to ensure database consistency.
- **Enhanced Data Extraction**: Implemented robust field-scanning extraction methods for the migration utility.
- **First Field Storage Priority**: Forced AI hints storage to the first field of all cards (improving front-side card rendering compatibility).
- **Data Migration Tool**: Added a dedicated migration utility in the config dialog to scan, clean, and move all existing AI hints to the first fields of notes safely with progress and stop/resume controls.
- **Reviewer Refresh Races**: Resolved races in reviewer AI hints refresh logic.
- **Data Ghosting Resolution**: Restored multi-block rendering to completely resolve Web-review card data ghosting.

### Fixed

- **Log Viewer Decoding Fix**: Added `errors="replace"` to the log file reading logic in the configuration dialog to prevent Anki from raising a `UnicodeDecodeError` when logs contain invalid UTF-8/ANSI characters.
- **Crash Fix**: Resolved a `TypeError` crash in `CardParser.__init__` caused by obsolete configuration arguments (`target_fields` and `note_type_fields`).
- **Card Shuffling Fix**: Ensured the correct answer option is tracked through the shuffle logic.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v2.3.3...v2.3.5

## 2.3.3 (2026-05-19)

### Changed

- **Optimized Startup**: Delayed heavy initialization of the Antigravity Proxy and Mobile Sync to prevent resource contention and potential crashes during Anki startup.
- **Resource Efficiency**: Replaced the heavy `AnkiWebView` used for the Ko-fi widget with a native `QPushButton` to reduce memory overhead and improve UI responsiveness.
- **Stable Update Notifications**: Added a delay to automatic support dialog popups after updates and fixed the tab index to correctly open the "Support Authors" tab.
- **Cross-Platform Keyboard Shortcuts**: Implemented review screen keyboard shortcuts for both Desktop (native python hook) and Mobile/Standalone (JavaScript keydown listener).
- **Customizable Default Mappings**: Swapped default toggle mappings so `Alt+2` toggles hints and `Alt+3` toggles options.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v2.3.2...v2.3.3

## 2.3.2 (2026-05-18)

### Changed

- **Offline Template Resolution**: Corrected a major bug where template installers injected prompt fields instead of storage fields, enabling full offline card reviewer button rendering.
- **Self-Healing Daemon Startup**: Automatically kills previous session's zombie proxy process on start to release Port 3000 conflicts.
- **Polished Card UI**: Hidden 'Clear' buttons offline/mobile, and unconditionally hidden duplicate static HTML blocks to ensure styling parity.
- **Reduced Rendering Overhead**: Removed redundant re-render triggers in the backend to improve performance and reduce UI flickering.
- **Unified UI System**: Desktop and Mobile now share the exact same rendering engine (`template.js`), ensuring consistent features (like shuffling and MathJax) across all devices.
- **Smart Auto-Updates**: Once you click "One-Click Install", the addon automatically keeps your mobile script and templates up to date whenever you update the addon or change settings.
- **Compact Emoji Mode**: Optional ultra-compact UI for mobile that uses pure emojis (💡, 🎯, 🗑️) instead of text labels.
- **Edit Field Compatibility**: Improved compatibility with "Edit Field During Review Native" — UI updates now pause while you are typing to prevent focus loss.
- **Robust Clearing**: Re-engineered the "Clear" logic to be HTML-aware, aggressively removing redundant `<br>` tags and empty lines to keep your cards perfectly clean.
- **Improved Navigation**: Added separate "Save", "Save & Close", and "Cancel" buttons to the configuration dialog.
- **Performance**: Optimized rendering and state management to eliminate "ghost data" and flickering during card transitions.

### Fixed

- **Propagation & Tap Delay Prevention**: Restructured `template.js` reviewer buttons to block event propagation (`e.stopPropagation()` / `e.preventDefault()`), eliminating click delays and double-clicking issues.
- **Python 3.14 exit-crash prevention**: Cleaned timers and shutdown daemon in `profile_will_close` hook to stop PyQt6/sip crash.
- **Critical Stability Fix**: Implemented a singleton guard in the UI script to prevent multiple instances from running simultaneously, resolving reported crashes in Anki's web engine (SIGABRT).

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v2.2.0...v2.3.2

## 2.2.0 (2026-05-13)

### Changed

- **Improved Pre-generation Strategy**: Implemented smarter queue-peeking for Anki v3 scheduler.
- **Robust Network Monitoring**: Added background network status monitor.
- **Global Emergency Stop**: Added instant-kill signal for all AI generations.
- **Optimized Provider Failover**: Enhanced 404/Timeout recovery.
- **Missing Cloze Handling**: Graceful detection and skipping for cards with missing clozes.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v2.1.0...v2.2.0

## 2.1.0 (2026-05-12)

### Changed

- **Persistent Model Blacklisting**: Model failures, rate limits, and quota exhaustion states now persist across Anki restarts via a local `blacklist.json` file.
- **Enhanced Fallback UI**: Added a dedicated **[Fallbacks]** button for every AI provider, a new priority-manager dialog to manually reorder fallback models, and [Test] buttons inside the fallback selector.
- **Improved Failover Logic**: Removed the "Trying anyway" bypass to strictly skip blacklisted models, allowing faster failover to working providers.
- **Robust Rate-Limit Recovery**: Blacklist entries are now automatically cleared if a model succeeds during a manual test.
- **Clean Packaging**: Build exclusions ensure local cache files (`blacklist.json`, `batch_state.json`, `antigravity-accounts.json`) are never bundled into the distributed package.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v2.0.0...v2.1.0

## 2.0.0 (2026-05-12)

### Changed

- **Instant-Open Config UI**: Implemented lazy-loading for note types and fields, cutting configuration window opening time from seconds to milliseconds.
- **Optimized Anki Startup**: Background tasks (proxy daemon startup, log clearing) are now deferred until after the profile is loaded.
- **Interactive Model Testing**: Added [Test] buttons next to every AI provider to verify API keys, connectivity, and generation quality before saving.
- **Live Proxy Status Indicator**: Added a real-time, color-coded status tracker (**● Running** / **○ Stopped**) for the Antigravity Proxy daemon in the configuration tab.
- **Intelligent Dropdown Synchronization**: The "Active AI Provider" and per-model dropdowns now strictly follow custom priority order and the intelligence-ranked fallback hierarchy.
- **Proxy Manager Stability**: Resolved an `UnboundLocalError` that could prevent the Antigravity daemon from starting on certain platforms.

### Fixed

- **Python 3.14 Compatibility**: Fixed a startup crash caused by legacy hook names in the latest Python/Anki builds.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v1.3.1...v2.0.0

## 1.3.1 (2026-05-09)

### Changed

- **Packaging Optimization**: Optimized the distributed package size and cleaned up vendored `json_repair` files.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v1.3.0...v1.3.1

## 1.3.0 (2026-05-09)

### Changed

- **json_repair Integration**: Integrated the `json_repair` library for robust AI response parsing, along with a robust AI hallucination sanitizer and front-side detection fixes.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v1.2.1...v1.3.0

## 1.2.1 (2026-05-09)

### Changed

- **AI Hallucination Sanitizer**: Added robust hallucination sanitization, prefix removal, and front-side detection fixes.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v1.2.0...v1.2.1

## 1.2.0 (2026-05-09)

### Fixed

- **Front-Side Detection Fix**: Corrected front-side detection and improved the UI.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v1.1.4...v1.2.0

## 1.1.4 (2026-05-09)

### Changed

- **Stability, Custom Undo Labels & FSRS Compatibility**: Improved overall stability, added custom undo labels, and ensured compatibility with FSRS schedulers.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v1.1.3...v1.1.4

## 1.1.3 (2026-05-08)

### Changed

- **Restored Card-Refreshing Logic**: Restored the original, highly stable card-refreshing logic via standard `getCard` re-assignments.

### Fixed

- **Reviewer Undo Fix**: Added safe Anki checkpoints for the **Generate** and **Clear** actions so background note database modifications register in Anki's undo history (Ctrl+Z no longer kicks you back to the deck overview).

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v1.1.2...v1.1.3

## 1.1.2 (2026-05-08)

### Added

- **Multi-Cloze Support**: Hints and options for each cloze deletion are now stored independently using `c1`, `c2` keys in a single unified JSON block, and the reviewer dynamically selects the data for the active cloze.

### Changed

- **Math Rendering Improvements**: Fixed dangling/broken LaTeX delimiters (auto-corrected to `\(...\)`), improved math wrapping for `\mathbf`/`\text{}` expressions, and stricter deduplication of mathematically identical options.

### Fixed

- **Review UX**: Hints and options no longer auto-reveal on return visits; buttons must be pressed to show them each time. Fixed a JS `SyntaxError` that could prevent the add-on from appearing on the review screen.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v1.1.0...v1.1.2

## 1.1.0 (2026-05-08)

### Changed

- **Standardized LaTeX Generation**: Standardized math output using `$` delimiters and improved MCQ reliability.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v1.0.6...v1.1.0

## 1.0.6 (2026-05-08)

### Added

- **Multi-Cloze Support**: Added specialized handling for cards containing multiple cloze deletions with the same ID.

### Changed

- **Aggressive Hiding**: Ensured hints and options stay strictly hidden on existing cards until manually revealed or just generated.

### Fixed

- **Stability Improvements**: Fixed an issue where hints would "disappear" after pressing "Show Answer" due to stale card rendering.
- **Enhanced LaTeX Fixer**: Improved the `ai-latex-fixer` library to handle nested delimiters and better standardize multi-part math strings.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v1.0.5...v1.0.6

## 1.0.5 (2026-05-07)

### Changed

- **Expert SRS Mode**: Upgraded the AI to follow Dr. Wozniak's 20 Rules of Formulating Knowledge, specializing in the Minimum Information Principle and concise hint generation.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v1.0.4...v1.0.5

## 1.0.4 (2026-05-07)

### Changed

- **Enhanced Logging**: Added model names to logs, a log search filter, and structured changelog documentation.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v1.0.3...v1.0.4

## 1.0.3 (2026-05-07)

### Changed

- **Dynamic Models & Custom Priority**: Added dynamic model fetching from provider APIs, customizable fallback priority, and improved LaTeX output cleaning.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.

**Full Changelog:** https://github.com/athulkrishna2015/AI-Hints/compare/v1.0.2...v1.0.3

## 1.0.2 (2026-05-07)

### Changed

- **MathJax Rendering**: Updated MathJax delimiter instructions and hardened AI hint rendering.

### Upgrade & Install
- **AnkiWeb (Recommended):** In Anki, go to **Tools -> Add-ons -> Check for Updates** (code `2119980872`), then **restart Anki** for the new menu options to appear.
- **Manual:** Download the `.ankiaddon` file from the release assets below, double-click it to install, and **restart Anki**.
