/*
 * AI-Hints Companion — reviewer bridge
 *
 * Installed into card templates as:
 *   <script src="http://127.0.0.1:8766/bridge.js?t=<per-install secret>"></script>
 *   <script src="http://127.0.0.1:8766/template.js"></script>
 *
 * The secret in the script URL authenticates every bridge API call; a web
 * page can reach 127.0.0.1 but cannot read the user's card templates.
 *
 * This file must run BEFORE template.js and must synchronously define
 * window.aiHintsUiConfig, because template.js samples it at parse time.
 * Everything after that is asynchronous: identify the card through
 * AnkiDroid's JavaScript API, ask the companion app for the card state, and
 * then hand it to the unmodified add-on renderer.
 */
(function () {
    "use strict";

    // Mark Companion mode synchronously before template.js parses so it uses
    // compact emoji buttons, single-line layout, and swipe-transparent controls.
    window.__AI_HINTS_COMPANION__ = true;

    // AnkiDroid can inject <script src=".../bridge.js"> multiple times in the
    // same WebView (e.g. {{FrontSide}} + back template on answer side, or when
    // advancing cards in place). Reuse the active instance instead of spawning
    // competing timers and EventSource connections.
    if (window.__aiHintsBridgeInstance && typeof window.__aiHintsBridgeInstance.onReinject === "function") {
        window.__aiHintsBridgeInstance.onReinject();
        return;
    }

    var script = document.currentScript || (function () {
        var tags = document.getElementsByTagName("script");
        for (var i = tags.length - 1; i >= 0; i--) {
            if (tags[i].src && tags[i].src.indexOf("/bridge.js") !== -1) return tags[i];
        }
        return null;
    })();
    var BASE = script && script.src
        ? script.src.replace(/\/bridge\.js(?:[?#].*)?$/, "")
        : "http://127.0.0.1:8766";
    var TOKEN = (function () {
        var match = script && script.src ? script.src.match(/[?&]t=([^&#]+)/) : null;
        return match ? decodeURIComponent(match[1]) : "";
    })();
    function authHeaders(extra) {
        var headers = extra || {};
        if (TOKEN) headers["X-AI-Hints-Token"] = TOKEN;
        return headers;
    }

    var CARD = { nid: null, id: null, cid: null, ord: 0, ordFromApi: false, isAnswer: false };
    var events = null;
    var genPollTimer = null;
    var genPollTries = 0;
    var lastPollLingering = false;
    var booted = false;
    var lastSignature = "";
    var inFlightSignature = "";
    var stateSeq = 0;
    var bootPollTimer = null;
    var qaObserver = null;
    var domCheckTimer = null;
    var pendingState = null;
    var pendingApplyTimer = null;
    var banner = null;

    // Last successful /state payload. The floating action panel is rendered
    // from this, so it only appears once the bridge has actually answered.
    var lastState = null;
    var lastHints = null;
    var isGenerating = false;
    var toolbar = null;
    var panel = null;
    var panelOpen = false;
    var modelSheet = null;
    var toolbarButtons = {};

    // ---------------------------------------------------------------- ui config
    // Defaults mirror _get_ui_config() in reviewer_hooks.py. template.js reads
    // this synchronously, so every key it touches must exist here.
    window.aiHintsUiConfig = window.aiHintsUiConfig || {
        show_on_card: true,
        auto_reveal: false,
        auto_show_hints: false,
        auto_show_options: true,
        auto_show_hints_answer: true,
        auto_show_options_answer: true,
        options_before_hints: true,
        generation_enabled: true,
        rate_good_on_correct: false,
        rate_again_on_wrong: false,
        rate_good_delay_ms: 0,
        rate_again_delay_ms: 1000,
        manual_show_hints: true,
        manual_show_options: false,
        mathjax_format: "delimiters",
        fix_latex: false,
        review_token: "",
        is_generating: false,
        is_pregenerating: false,
        is_lingering: false,
        is_answer_side: undefined,
        hints_font_size: "",
        answer_display_position: "between",
        has_data: false,
        model_choices: [],
        shortcuts: {}
    };

    // ------------------------------------------------------------------ pycmd
    var nativePycmd = typeof window.pycmd === "function" ? window.pycmd : null;

    window.pycmd = function (command) {
        try {
            if (command === "ans") {
                revealAnswer();
                return;
            }
            if (command === "ai_hints_rate_good") {
                answerEase(3);
                return;
            }
            if (command === "ai_hints_rate_again") {
                answerEase(1);
                return;
            }

            var payload = null;
            if (typeof command === "string" && command.charAt(0) === "{") {
                try { payload = JSON.parse(command); } catch (e) { payload = null; }
            }
            var action = payload && payload.action ? payload.action : command;

            if (typeof action !== "string" || action.indexOf("ai_hints_") !== 0) {
                if (nativePycmd) nativePycmd(command);
                return;
            }
            if (action === "ai_hints_model_picker") {
                // Desktop-only hotmouse pause signal; nothing to do on touch.
                return;
            }

            var mapped;
            switch (action) {
                case "ai_hints_generate": mapped = { action: "generate" }; break;
                case "ai_hints_cancel": mapped = { action: "cancel" }; break;
                case "ai_hints_clear": mapped = { action: "clear" }; break;
                case "ai_hints_skip": mapped = { action: "skip" }; break;
                case "ai_hints_unskip": mapped = { action: "unskip" }; break;
                case "ai_hints_remove_warning": mapped = { action: "remove_warning" }; break;
                case "ai_hints_undo": mapped = { action: "undo" }; break;
                case "ai_hints_redo": mapped = { action: "redo" }; break;
                case "ai_hints_refresh": mapped = { action: "refresh", isAnswer: CARD.isAnswer }; break;
                case "ai_hints_edit_item":
                    if (!payload) return;
                    mapped = {
                        action: "edit_item",
                        type: payload.type,
                        index: payload.index,
                        value: payload.value
                    };
                    break;
                case "ai_hints_add_item":
                    if (!payload) return;
                    mapped = { action: "add_item", type: payload.type, value: payload.value };
                    break;
                case "ai_hints_generate_override":
                    if (!payload) return;
                    mapped = {
                        action: "generate_override",
                        provider: payload.provider,
                        model: payload.model,
                        variant: payload.variant
                    };
                    break;
                default:
                    return;
            }
            sendCommand(mapped);
        } catch (e) {
            console.error("AI-Hints bridge: pycmd failed", e);
        }
    };

    // ------------------------------------------------------------- AnkiDroid JS
    var api = null;

    function getApi() {
        if (api && api !== null) return api;
        // AnkiDroid declares `class AnkiDroidJS` at top level, which lives in
        // the global lexical environment rather than as a property on `window`.
        var AnkiDroidJSCtor = (typeof AnkiDroidJS !== "undefined")
            ? AnkiDroidJS
            : (typeof window.AnkiDroidJS !== "undefined" ? window.AnkiDroidJS : null);
        if (AnkiDroidJSCtor) {
            var versions = ["0.0.3", "0.0.2"];
            for (var v = 0; v < versions.length; v++) {
                try {
                    api = new AnkiDroidJSCtor({
                        version: versions[v],
                        developer: "ai-hints-companion"
                    });
                    // Some AnkiDroid versions expose only a subset of methods
                    // on the initialized API object. The new study screen can
                    // omit the legacy globals while retaining this object.
                    return api;
                } catch (e) {
                    api = null;
                }
            }
        }
        // Fallback: old synchronous API
        if (typeof window.ankiGetCardNid === "function") {
            api = { ankiGetCardNid: function () { return window.ankiGetCardNid(); } };
            return api;
        }
        return null;
    }

    function hasCardId(value) {
        return value !== null && value !== undefined && String(value) !== "" &&
            String(value) !== "-1" && String(value) !== "unknown" && Number(value) > 0;
    }

    async function getCurrentIdentity() {
        var nid = await apiCall("ankiGetCardNid");
        if (hasCardId(nid)) {
            return { nid: parseInt(nid, 10), ord: detectOrd(), fromCardId: false, cid: null };
        }
        // New study screen builds may provide the current card ID but not the
        // legacy note-ID method. Resolve the note through the bridge's
        // authorized AnkiDroid database port, never from rendered text alone.
        var cid = await apiCall("ankiGetCardId");
        if (!hasCardId(cid)) {
            return null;
        }
        var cidStr = String(cid);
        try {
            var result = await postJson("/card_identity", { cid: parseInt(cid, 10) });
            return result && result.ok && hasCardId(result.nid)
                ? { nid: parseInt(result.nid, 10), ord: parseInt(result.ord, 10) || 0, fromCardId: true, cid: cidStr }
                : null;
        } catch (e) {
            return null;
        }
    }

    async function apiCall(name) {
        var bridge = getApi();
        if (!bridge || typeof bridge[name] !== "function") return null;
        try {
            var result = await bridge[name]();
            if (result && typeof result === "object" && Object.prototype.hasOwnProperty.call(result, "value")) {
                return result.success === false ? null : result.value;
            }
            return result;
        } catch (e) {
            return null;
        }
    }

    // -------------------------------------------------------------- card identity
    function detectOrd() {
        var match = (document.body && document.body.className || "").match(/\bcard(\d+)\b/);
        if (match) return Math.max(0, parseInt(match[1], 10) - 1);
        var qa = document.getElementById("qa_box");
        if (qa) {
            match = (qa.className || "").match(/\bcard(\d+)\b/);
            if (match) return Math.max(0, parseInt(match[1], 10) - 1);
        }
        var cloze = document.querySelector(".cloze");
        if (cloze) {
            match = (cloze.className || "").match(/\bc(\d+)\b/);
            if (match) return Math.max(0, parseInt(match[1], 10) - 1);
        }
        return 0;
    }

    function detectAnswerDom() {
        if (document.getElementById("answer")) return true;
        if (document.body && document.body.classList && document.body.classList.contains("answer")) return true;
        if (document.querySelector("#qa_box.answer")) return true;
        return false;
    }

    async function detectAnswer() {
        var fromApi = await apiCall("ankiIsDisplayingAnswer");
        if (typeof fromApi === "boolean") return fromApi;
        return detectAnswerDom();
    }

    // ------------------------------------------------------------------- bridge IO
    function toast(message) {
        if (typeof window.ankiShowToast === "function") {
            try { window.ankiShowToast(String(message)); return; } catch (e) { /* fall through */ }
        }
        showBanner(message);
    }

    function showBanner(message) {
        if (banner && banner.parentNode) banner.parentNode.removeChild(banner);
        banner = document.createElement("div");
        banner.id = "ai-hints-bridge-banner";
        banner.textContent = message;
        banner.style.cssText = [
            "display:block", "margin:8px 0", "padding:10px 12px", "border-radius:10px",
            "font:13px/1.35 sans-serif", "background:rgba(180,83,9,.95)", "color:#fff",
            "box-shadow:0 4px 14px rgba(0,0,0,.25)"
        ].join(";");
        banner.addEventListener("click", function () {
            // Ask the companion's foreground bridge service to open the app.
            // The warning is also used for actual request failures; make the
            // action useful in either case instead of merely dismissing it.
            fetch(BASE + "/open-app", { method: "POST", headers: authHeaders({ "Content-Type": "application/json" }), body: "{}" }).catch(function () {});
        });
        banner.style.cursor = "pointer";
        banner.title = "Tap to open AI-Hints Companion";
        var host = document.getElementById("qa") || document.body || document.documentElement;
        host.appendChild(banner);
    }

    function hideBanner() {
        if (banner && banner.parentNode) banner.parentNode.removeChild(banner);
        banner = null;
    }

    async function postJson(path, payload) {
        var response = await fetch(BASE + path, {
            method: "POST",
            headers: authHeaders({ "Content-Type": "application/json; charset=utf-8" }),
            body: JSON.stringify(payload)
        });
        if (!response.ok) throw new Error("HTTP " + response.status);
        return await response.json();
    }

    function resetGeneratingUi(reason) {
        isGenerating = false;
        stopGenPoll();
        updateToolbar();
        if (typeof window.aiHintsSetGenerating === "function") {
            window.aiHintsSetGenerating(false, null, reason || null, CARD.id, false);
        }
    }

    // Polling fallback for generation completion. AnkiDroid 2.26's New Study
    // Screen WebView does not deliver EventSource messages, so the SSE
    // "generating: false" event that resets the spinner (and the "data" event
    // carrying fresh hints) can be lost. fetch() POSTs work fine there, so
    // poll /state until the server reports generation finished, then apply
    // that state (which re-renders with fresh hints or the resting button).
    function stopGenPoll() {
        if (genPollTimer) clearInterval(genPollTimer);
        genPollTimer = null;
        genPollTries = 0;
        lastPollLingering = false;
    }

    function detectDeck() {
        var meta = document.getElementById("ai-hints-meta");
        return meta ? String(meta.getAttribute("data-deck") || "") : "";
    }

    function startGenPoll() {
        if (genPollTimer || CARD.nid === null) return;
        genPollTries = 0;
        lastPollLingering = false;
        var pollNid = CARD.nid;
        var pollOrd = CARD.ord;
        var pollInFlight = false;
        genPollTimer = setInterval(async function () {
            if (pollInFlight) return;
            genPollTries++;
            if (CARD.nid === null || CARD.nid !== pollNid || CARD.ord !== pollOrd || genPollTries > 900) {
                stopGenPoll();
                return;
            }
            pollInFlight = true;
            try {
                var payload = await postJson("/state", {
                    nid: pollNid, ord: pollOrd, isAnswer: CARD.isAnswer, deck: detectDeck()
                });
                if (CARD.nid !== pollNid || CARD.ord !== pollOrd) return;
                if (!payload || !payload.ok || !payload.uiConfig) return;
                if (payload.uiConfig.is_generating || payload.uiConfig.is_lingering) {
                    var lingering = !!payload.uiConfig.is_lingering;
                    if (lingering !== lastPollLingering) {
                        lastPollLingering = lingering;
                        if (typeof window.aiHintsSetGenerating === "function") {
                            window.aiHintsSetGenerating(
                                true,
                                lingering ? "Lingering" : null,
                                null,
                                CARD.id,
                                false
                            );
                        }
                        updateToolbar();
                    }
                    return;
                }
                var hadHints = !!payload.hints;
                stopGenPoll();
                isGenerating = false;
                applyState(payload);
                if (!hadHints && payload.uiConfig.generation_error && typeof window.aiHintsSetGenerating === "function") {
                    window.aiHintsSetGenerating(false, "Failed",
                        payload.uiConfig.generation_error, CARD.id, false);
                }
            } catch (e) { /* keep polling until the try budget runs out */ } finally {
                pollInFlight = false;
            }
        }, 2000);
    }

    async function sendCommand(payload) {
        if (CARD.nid === null) {
            // Try resolving once on demand (e.g. if user tapped before boot finished)
            var resolved = await resolveViaBridge();
            if (resolved !== null) {
                CARD.nid = resolved.nid;
                CARD.ord = resolved.ord;
                CARD.ordFromApi = !!resolved.ordFromApi;
                CARD.isAnswer = await detectAnswer();
            }
        }
        if (CARD.nid === null) {
            resetGeneratingUi("Cannot identify card");
            showBanner("AI-Hints: cannot identify this card. Reinstall templates in AI-Hints app or disable 'New study screen' in AnkiDroid settings.");
            return null;
        }
        return postJson("/cmd", {
            nid: CARD.nid,
            ord: CARD.ord,
            command: payload
        }).then(function (result) {
            if (result && result.ok === false && result.error) {
                toast("AI-Hints: " + result.error);
            }
            if (result && result.ok === false && (payload.action === "generate" || payload.action === "generate_override")) {
                isGenerating = false;
                stopGenPoll();
                updateToolbar();
                explainFailure(result);
            }
            if (result && result.ok && payload.action === "refresh") {
                lastSignature = "";
                applyState(result);
            }
            if (result && result.ok && (payload.action === "generate" || payload.action === "generate_override")) {
                isGenerating = true;
                updateToolbar();
                startGenPoll();
            }
            return result;
        }).catch(function () {
            isGenerating = false;
            stopGenPoll();
            updateToolbar();
            showBanner("AI-Hints companion app is not running. Start it, then reload the card.");
            if (window.aiHintsSetGenerating) {
                window.aiHintsSetGenerating(false, "Offline", "Companion app not running", CARD.id, false);
            }
            return null;
        });
    }

    // ------------------------------------------------------------------- state
    function stopPendingApply() {
        if (pendingApplyTimer) {
            clearInterval(pendingApplyTimer);
            pendingApplyTimer = null;
        }
    }

    function hasRenderedCurrentCard() {
        if (CARD.nid === null) return false;
        var rendered = document.querySelector(".ai-hints-container-rendered");
        if (!rendered) return false;
        var renderedId = rendered.getAttribute("data-ai-hints-card-id");
        var renderedOrd = rendered.getAttribute("data-ai-hints-card-ord");
        var expectedId = CARD.id !== null && CARD.id !== undefined ? String(CARD.id) : String(CARD.nid);
        if (renderedId !== expectedId && renderedId !== String(CARD.nid)) return false;
        if (renderedOrd !== null && renderedOrd !== "" && renderedOrd !== String(CARD.ord)) return false;
        return true;
    }

    function applyState(payload) {
        if (!payload || !payload.ok) return;
        var card = payload.card || { id: String(CARD.nid), ord: CARD.ord };
        // Never render another card's state: a /state response or queued
        // payload from before a next-card/undo transition must not bleed
        // into the card now on screen.
        var payloadNid = card.nid !== undefined && card.nid !== null ? card.nid : card.id;
        if (CARD.nid !== null && payloadNid !== undefined && payloadNid !== null &&
                String(payloadNid) !== String(CARD.nid)) {
            return;
        }
        if (card.ord !== undefined && card.ord !== null && Number(card.ord) !== Number(CARD.ord)) {
            return;
        }
        CARD.id = card.id;
        lastState = payload;
        lastHints = payload.hints === undefined ? null : payload.hints;

        var config = payload.uiConfig || window.aiHintsUiConfig;
        config.is_answer_side = CARD.isAnswer;
        isGenerating = !!config.is_generating || !!config.is_lingering;

        if (typeof window.aiHintsSetup === "function") {
            pendingState = null;
            stopPendingApply();
            window.aiHintsSetup(card, lastHints, config, true);
            restoreLiveOnlyButtons();
        } else {
            // template.js may still be loading asynchronously; queue this state
            // and apply it as soon as window.aiHintsSetup is registered.
            pendingState = payload;
            if (!pendingApplyTimer) {
                var waitTries = 0;
                pendingApplyTimer = setInterval(function () {
                    waitTries++;
                    if (typeof window.aiHintsSetup === "function" && pendingState) {
                        var queued = pendingState;
                        pendingState = null;
                        stopPendingApply();
                        applyState(queued);
                    } else if (waitTries >= 60) {
                        stopPendingApply();
                    }
                }, 50);
            }
        }
        ensureToolbar();
        updateToolbar();
        hideBanner();
    }

    window.__aiHintsOnRendererReady = function () {
        if (pendingState && typeof window.aiHintsSetup === "function") {
            var queued = pendingState;
            pendingState = null;
            stopPendingApply();
            applyState(queued);
        } else if (CARD.nid !== null && !hasRenderedCurrentCard()) {
            if (lastState && lastState.card && String(lastState.card.nid || lastState.card.id) === String(CARD.nid) && Number(lastState.card.ord || 0) === Number(CARD.ord)) {
                applyState(lastState);
            } else {
                refreshState(true);
            }
        }
    };

    function refreshHintsState(data) {
        lastHints = data === undefined ? null : data;
        if (lastState) lastState.hints = lastHints;
        updateToolbar();
    }

    async function refreshState(force) {
        removeLegacyFloatingActions();
        if (CARD.nid === null) return;
        CARD.isAnswer = await detectAnswer();
        // Preserve authoritative ord resolved from /card_identity; DOM classes
        // under AnkiDroid's new study screen can omit cardN and reset ord to 0.
        if (!CARD.ordFromApi) {
            CARD.ord = detectOrd();
        }
        var signature = CARD.nid + ":" + CARD.ord + ":" + (CARD.isAnswer ? "a" : "q");
        if (!force && signature === lastSignature && hasRenderedCurrentCard()) return;
        if (!force && signature === inFlightSignature) return;
        inFlightSignature = signature;

        var reqSeq = ++stateSeq;
        var reqNid = CARD.nid;
        var reqOrd = CARD.ord;
        var reqIsAnswer = CARD.isAnswer;
        try {
            var payload = await postJson("/state", {
                nid: reqNid,
                ord: reqOrd,
                isAnswer: reqIsAnswer,
                deck: detectDeck()
            });
            if (reqSeq !== stateSeq || CARD.nid !== reqNid || CARD.ord !== reqOrd) return;
            inFlightSignature = "";
            if (!payload || !payload.ok) {
                lastSignature = "";
                await explainFailure(payload);
                return;
            }
            lastSignature = signature;
            applyState(payload);
            connectEvents();
        } catch (e) {
            if (reqSeq === stateSeq) {
                inFlightSignature = "";
                lastSignature = "";
            }
            showBanner("AI-Hints companion app is not running. Start it, then reload the card.");
        }
    }

    async function explainFailure(payload) {
        var message = payload && payload.error ? String(payload.error) : "unknown error";
        try {
            var health = await (await fetch(BASE + "/health", { headers: authHeaders() })).json();
            if (health && health.backend && !health.backend.available && health.backend.reason) {
                message = health.backend.reason;
            }
        } catch (e) { /* keep the original message */ }
        showBanner("AI-Hints: " + message);
    }

    // ------------------------------------------------------------------- events
    var eventReconnectTimer = null;
    var eventReconnectDelay = 1000;

    function connectEvents() {
        if (events && events.readyState !== 2) return;
        if (CARD.nid === null) return;
        if (typeof window.EventSource !== "function") return;
        if (events) {
            try { events.close(); } catch (e) {}
            events = null;
        }
        try {
            events = new EventSource(BASE + "/events?nid=" + encodeURIComponent(CARD.nid) + (TOKEN ? "&t=" + encodeURIComponent(TOKEN) : ""));
        } catch (e) {
            events = null;
            return;
        }
        var activeSource = events;
        events.onopen = function () {
            var wasReconnecting = eventReconnectDelay > 1000;
            eventReconnectDelay = 1000;
            if (wasReconnecting) {
                refreshState(true);
            }
        };
        events.onmessage = function (message) {
            var event;
            try { event = JSON.parse(message.data); } catch (e) { return; }
            handleEvent(event);
        };
        events.onerror = function () {
            if (activeSource.readyState === 2) {
                try { activeSource.close(); } catch (e) {}
                if (events === activeSource) events = null;
                if (!eventReconnectTimer && CARD.nid !== null) {
                    var delay = eventReconnectDelay;
                    eventReconnectDelay = Math.min(eventReconnectDelay * 2, 15000);
                    eventReconnectTimer = setTimeout(function () {
                        eventReconnectTimer = null;
                        connectEvents();
                    }, delay);
                }
            }
        };
    }

    function handleEvent(event) {
        if (!event || !event.type) return;
        // Events are emitted per note; a generation finishing for the
        // previous card (next card / undo) must not apply to this card.
        if (event.nid !== undefined && event.nid !== null && String(event.nid) !== String(CARD.nid)) {
            return;
        }
        if (event.cardId !== undefined && event.cardId !== null && String(event.cardId) !== String(CARD.nid)) {
            return;
        }
        if (event.ord !== undefined && event.ord !== null && Number(event.ord) !== Number(CARD.ord)) {
            return;
        }
        switch (event.type) {
            case "generating":
                isGenerating = !!event.active;
                if (event.active) startGenPoll(); else stopGenPoll();
                updateToolbar();
                if (typeof window.aiHintsSetGenerating === "function") {
                    window.aiHintsSetGenerating(
                        !!event.active,
                        event.status || null,
                        event.error || null,
                        event.cardId || null,
                        !!event.isPregen
                    );
                }
                break;
            case "data":
                isGenerating = false;
                stopGenPoll();
                if (lastState && lastState.uiConfig) {
                    lastState.uiConfig.has_data = !!event.data;
                }
                refreshHintsState(event.data);
                if (typeof window.aiHintsUpdateData === "function") {
                    window.aiHintsUpdateData(event.data, !!event.isManual);
                }
                setTimeout(updateToolbar, 0);
                break;
            case "clear":
                refreshHintsState(null);
                if (typeof window.aiHintsClearData === "function") window.aiHintsClearData();
                setTimeout(updateToolbar, 0);
                break;
            case "cancelled":
                isGenerating = false;
                stopGenPoll();
                updateToolbar();
                if (typeof window.aiHintsSetGenerating === "function") {
                    window.aiHintsSetGenerating(false, null, null, CARD.id, false);
                }
                break;
            case "toast":
                toast(event.message || "");
                break;
            default:
                break;
        }
    }

    // ------------------------------------------------------------- answer actions
    window.aiHintsOpenCompanion = async function (tab) {
        try {
            var response = await fetch(BASE + "/open-app", {
                method: "POST",
                headers: authHeaders({ "Content-Type": "application/json; charset=utf-8" }),
                body: JSON.stringify({ tab: tab || "" })
            });
            var result = await response.json();
            if (!response.ok || !result || !result.ok) {
                throw new Error((result && result.error) || "bridge did not open the app");
            }
            return true;
        } catch (error) {
            console.warn("AI-Hints Companion could not be opened:", error);
            toast("AI-Hints Companion could not open. Start it from its app icon, then try again.");
            return false;
        }
    };

    function revealAnswer() {
        if (typeof window.showAnswer === "function") {
            try { window.showAnswer(); return; } catch (e) { /* fall through */ }
        }
        var b = getApi();
        if (b && typeof b.ankiShowAnswer === "function") {
            try { b.ankiShowAnswer(); return; } catch (e) { /* fall through */ }
        }
    }

    function answerEase(ease) {
        var b = getApi();
        if (b) {
            var name = "ankiAnswerEase" + ease;
            try { if (typeof b[name] === "function") { b[name](); return; } } catch (e) { /* fall through */ }
        }
        var legacy = window["buttonAnswerEase" + ease];
        if (typeof legacy === "function") {
            try { legacy(); return; } catch (e) { /* fall through */ }
        }
        toast("AI-Hints: this AnkiDroid version cannot answer cards from JavaScript.");
    }

    // ------------------------------------------------------- reviewer action panel
    // Desktop exposes an "AI Hints" button in the reviewer bottom bar with a menu
    // (Show Hint, Show Options, Refresh, Regenerate, Skip, Settings). AnkiDroid
    // offers no third-party toolbar API, so the same controls live in a floating
    // panel inside the card. It is only created after /state succeeds, which is
    // what "the bridge is active" means here.
    function ensureToolbar() {
        // The reviewer template already provides inline actions. Do not add
        // the former floating sparkle button or its duplicate action popup.
        // Remove by id as well as by reference: an older bridge instance can
        // leave its DOM nodes behind after this script has been re-injected.
        var staleToolbar = document.getElementById("ai-hints-action-panel");
        if (staleToolbar && staleToolbar.parentNode) staleToolbar.parentNode.removeChild(staleToolbar);
        var staleFab = document.getElementById("ai-hints-fab");
        if (staleFab && staleFab.parentNode) staleFab.parentNode.removeChild(staleFab);
        if (toolbar && toolbar.parentNode) toolbar.parentNode.removeChild(toolbar);
        if (panel && panel.parentNode) panel.parentNode.removeChild(panel);
        toolbar = null;
        panel = null;
        panelOpen = false;
        toolbarButtons = {};
    }

    // Remove DOM left behind by an older bridge instance if AnkiDroid
    // re-injects the script into the same WebView.
    function removeLegacyFloatingActions() {
        ["ai-hints-fab", "ai-hints-action-panel"].forEach(function (id) {
            var element = document.getElementById(id);
            if (element && element.parentNode) element.parentNode.removeChild(element);
        });
    }

    function panelButton(label, title, handler) {
        var button = document.createElement("button");
        button.type = "button";
        button.textContent = label;
        button.title = title;
        button.setAttribute("aria-label", title);
        button.style.cssText = [
            "min-height:36px", "padding:7px 8px", "border-radius:9px",
            "border:1px solid rgba(0,0,0,.14)", "background:#fff", "color:#111",
            "font:600 12px/1.15 sans-serif", "text-align:center"
        ].join(";");
        button.addEventListener("click", function (event) {
            event.preventDefault();
            event.stopPropagation();
            handler();
        });
        return button;
    }

    function updateToolbar() {
        if (!toolbar) return;
        var hints = lastHints && Array.isArray(lastHints.hints) ? lastHints.hints : [];
        var options = lastHints && Array.isArray(lastHints.options) ? lastHints.options : [];
        var skipped = !!(lastHints && lastHints._skipped);
        var hasAny = hints.length > 0 || options.length > 0;

        toolbarButtons.generate.textContent = isGenerating
            ? "\u23f9 Stop"
            : (hasAny ? "\u21bb Regenerate" : "\u2728 Generate");
        toolbarButtons.generate.title = isGenerating
            ? "Cancel the running generation"
            : "Generate hints and options for this card";

        toolbarButtons.hints.style.display = hints.length ? "" : "none";
        toolbarButtons.options.style.display = options.length ? "" : "none";
        toolbarButtons.hints.textContent = rendererLabel("hints", "Hints");
        toolbarButtons.options.textContent = rendererLabel("options", "Options");

        toolbarButtons.skip.textContent = skipped ? "Unskip" : "Skip";
        toolbarButtons.skip.title = skipped
            ? "Allow AI generation for this card again"
            : "Skip AI generation for this card";
        toolbarButtons.clear.disabled = !lastHints;
        toolbarButtons.clear.style.opacity = lastHints ? "1" : ".45";
        toolbarButtons.model.disabled = false;
        toolbarButtons.model.style.opacity = "1";
        toolbarButtons.refresh.disabled = false;
        toolbarButtons.refresh.style.opacity = "1";
    }

    function rendererLabel(kind, fallback) {
        var button = findRendererControl(kind);
        if (!button) return fallback;
        var label = (button.textContent || "").trim();
        return label || fallback;
    }

    function findRendererControl(kind) {
        var buttons = document.querySelectorAll(".ai-hints-container .ai-hints-btn");
        var expectedAction = kind === "hints" ? "toggle-hints" : "toggle-options";
        var pattern = kind === "hints" ? /hints?/i : /options?/i;
        for (var i = 0; i < buttons.length; i++) {
            var action = buttons[i].getAttribute ? (buttons[i].getAttribute("data-ai-hints-action") || "") : "";
            if (action === expectedAction) {
                return buttons[i];
            }
            var text = (buttons[i].textContent || "").trim();
            if (pattern.test(text) && !/generate|regenerate|clear|skip|refresh|json/i.test(text)) {
                return buttons[i];
            }
        }
        return null;
    }

    function clickRendererControl(kind) {
        var button = findRendererControl(kind);
        if (!button) {
            toast("AI-Hints: nothing to show here yet.");
            return;
        }
        try {
            button.click();
        } catch (e) {
            toast("AI-Hints: could not toggle " + kind + ".");
        }
        setTimeout(updateToolbar, 0);
    }

    // ------------------------------------------------------------- model picker
    function openModelSheet() {
        closeModelSheet();
        var choices = (lastState && lastState.uiConfig && lastState.uiConfig.model_choices) || [];
        if (!choices.length) {
            toast("AI-Hints: no models configured. Select a provider and model after configuring them in the companion app.");
        }

        modelSheet = document.createElement("div");
        modelSheet.id = "ai-hints-model-sheet";
        modelSheet.style.cssText = [
            "position:fixed", "inset:0", "z-index:99998", "background:rgba(0,0,0,.45)",
            "display:flex", "align-items:flex-end", "justify-content:center"
        ].join(";");

        var sheet = document.createElement("div");
        sheet.style.cssText = [
            "width:100%", "max-width:520px", "max-height:82vh", "overflow:auto",
            "background:#fff", "color:#111", "border-radius:16px 16px 0 0",
            "padding:14px", "font:13px/1.3 sans-serif", "box-shadow:0 -6px 30px rgba(0,0,0,.3)"
        ].join(";");

        var title = document.createElement("div");
        title.textContent = "Generate with\u2026";
        title.style.cssText = "font-weight:700;font-size:15px;margin-bottom:10px";
        sheet.appendChild(title);

        function selectStyle() {
            return "display:block;width:100%;margin-top:6px;padding:10px;border-radius:10px;" +
                "border:1px solid rgba(0,0,0,.16);background:#fff;color:#111;font:500 13px sans-serif";
        }
        function fieldLabel(text) {
            var label = document.createElement("div");
            label.textContent = text;
            label.style.cssText = "margin:12px 0 0;font-weight:600;color:#334155";
            sheet.appendChild(label);
        }
        fieldLabel("Provider");
        var providerSelect = document.createElement("select");
        providerSelect.style.cssText = selectStyle();
        choices.forEach(function (choice) {
            var option = document.createElement("option");
            option.value = String(choice.provider || "");
            option.textContent = String(choice.provider || "") + (choice.enabled === false ? " (no key)" : "");
            providerSelect.appendChild(option);
        });
        sheet.appendChild(providerSelect);

        fieldLabel("Model");
        var modelSelect = document.createElement("select");
        modelSelect.style.cssText = selectStyle();
        sheet.appendChild(modelSelect);
        var choiceForProvider = function () { return choices[providerSelect.selectedIndex] || {}; };
        var fillModels = function () {
            var choice = choiceForProvider();
            modelSelect.innerHTML = "";
            [["Enabled", choice.models || []], ["Disabled", choice.disabled_models || []]].forEach(function (groupData) {
                if (!groupData[1].length) return;
                var group = document.createElement("optgroup");
                group.label = groupData[0];
                groupData[1].forEach(function (model) {
                    var option = document.createElement("option");
                    option.value = model;
                    option.textContent = (choice.blacklisted || []).indexOf(model) >= 0
                        ? model + " (on cooldown)" : model;
                    group.appendChild(option);
                });
                modelSelect.appendChild(group);
            });
            fillVariantDefaults();
        };

        fieldLabel("Variant (this generation only)");
        function addVariantSelect(labelText, items) {
            var select = document.createElement("select");
            select.style.cssText = selectStyle();
            items.forEach(function (item) {
                var option = document.createElement("option");
                option.value = item[0]; option.textContent = item[1];
                select.appendChild(option);
            });
            select.setAttribute("aria-label", labelText);
            sheet.appendChild(select);
            return select;
        }
        var temperatureSelect = addVariantSelect("Temperature", [["", "Temperature: Saved"], ["0", "0"], ["0.3", "0.3"], ["0.7", "0.7"], ["1", "1.0"], ["1.5", "1.5"]]);
        var thinkingSelect = addVariantSelect("Thinking", [["", "Thinking: Saved"], ["off", "Off"], ["low", "Low"], ["medium", "Medium"], ["high", "High"]]);
        var maxTokensSelect = addVariantSelect("Max tokens", [["", "Max tokens: Saved"], ["1024", "1024"], ["2048", "2048"], ["4096", "4096"], ["8192", "8192"], ["16384", "16384"]]);
        function fillVariantDefaults() {
            var choice = choiceForProvider();
            var model = modelSelect.value;
            var saved = (choice.variants && choice.variants[model]) || {};
            temperatureSelect.options[0].textContent = saved.temperature === undefined
                ? "Temperature: Saved" : "Temperature: Saved (" + saved.temperature + ")";
            thinkingSelect.options[0].textContent = saved.thinking
                ? "Thinking: Saved (" + saved.thinking + ")"
                : saved.reasoning_effort
                ? "Thinking: Saved (" + saved.reasoning_effort + ")"
                : saved.thinking_budget !== undefined ? "Thinking: Saved (budget " + saved.thinking_budget + ")" : "Thinking: Saved";
            maxTokensSelect.options[0].textContent = saved.max_tokens === undefined
                ? "Max tokens: Saved" : "Max tokens: Saved (" + saved.max_tokens + ")";
            temperatureSelect.value = ""; thinkingSelect.value = ""; maxTokensSelect.value = "";
        }
        modelSelect.addEventListener("change", fillVariantDefaults);
        providerSelect.addEventListener("change", fillModels);
        fillModels();
        var rememberedChoice = null;
        try { rememberedChoice = JSON.parse(localStorage.getItem("ai_hints_lastModelOverride") || "null"); } catch (e) {}
        if (rememberedChoice) {
            var rememberedProviderIndex = choices.findIndex(function (c) { return c.provider === rememberedChoice.provider; });
            if (rememberedProviderIndex >= 0) {
                providerSelect.selectedIndex = rememberedProviderIndex;
                fillModels();
                if (rememberedChoice.model) {
                    var hasRememberedModel = Array.prototype.some.call(
                        modelSelect.options,
                        function (opt) { return opt.value === rememberedChoice.model; }
                    );
                    if (hasRememberedModel) modelSelect.value = rememberedChoice.model;
                }
                fillVariantDefaults();
                var rememberedVariant = rememberedChoice.variant || {};
                if (rememberedVariant.temperature !== undefined) temperatureSelect.value = String(rememberedVariant.temperature);
                if (rememberedVariant.thinking) thinkingSelect.value = String(rememberedVariant.thinking);
                if (rememberedVariant.max_tokens !== undefined) maxTokensSelect.value = String(rememberedVariant.max_tokens);
            }
        }

        var generateChoice = document.createElement("button");
        generateChoice.type = "button";
        generateChoice.textContent = "Generate";
        generateChoice.style.cssText = "display:block;width:100%;margin-top:12px;padding:10px;border:0;border-radius:10px;background:#2563eb;color:white;font:600 13px sans-serif";
        generateChoice.addEventListener("click", function (event) {
            event.preventDefault(); event.stopPropagation();
            var choice = choiceForProvider();
            var variant = {};
            if (temperatureSelect.value !== "") variant.temperature = Number(temperatureSelect.value);
            if (thinkingSelect.value !== "") variant.thinking = thinkingSelect.value;
            if (maxTokensSelect.value !== "") variant.max_tokens = Number(maxTokensSelect.value);
            try { localStorage.setItem("ai_hints_lastModelOverride", JSON.stringify({ provider: choice.provider, model: modelSelect.value, variant: variant })); } catch (e) {}
            closeModelSheet();
            isGenerating = true;
            updateToolbar();
            sendCommand({ action: "generate_override", provider: choice.provider, model: modelSelect.value, variant: variant });
        });
        sheet.appendChild(generateChoice);

        var openApp = document.createElement("button");
        openApp.type = "button";
        openApp.textContent = "Open Companion App";
        openApp.style.cssText = [
            "display:block", "width:100%", "margin:10px 0 4px", "padding:10px",
            "border-radius:10px", "border:1px solid rgba(37,99,235,.35)",
            "background:#dbeafe", "color:#1e3a8a", "font:600 13px/1.2 sans-serif",
            "text-align:center"
        ].join(";");
        openApp.addEventListener("click", function (event) {
            event.preventDefault();
            event.stopPropagation();
            fetch(BASE + "/open-app", { method: "POST", headers: authHeaders({ "Content-Type": "application/json" }), body: "{}" }).catch(function () {});
        });
        sheet.appendChild(openApp);

        var cancel = document.createElement("button");
        cancel.type = "button";
        cancel.textContent = "Cancel";
        cancel.style.cssText = "display:block;width:100%;margin-top:8px;padding:10px;border:1px solid rgba(0,0,0,.12);border-radius:10px;background:#e2e8f0;color:#111;font:600 13px sans-serif";
        cancel.addEventListener("click", function (event) {
            event.preventDefault(); event.stopPropagation(); closeModelSheet();
        });
        sheet.appendChild(cancel);

        modelSheet.appendChild(sheet);
        modelSheet.addEventListener("click", function (event) {
            if (event.target === modelSheet) closeModelSheet();
        });
        (document.body || document.documentElement).appendChild(modelSheet);
    }

    function closeModelSheet() {
        if (modelSheet && modelSheet.parentNode) modelSheet.parentNode.removeChild(modelSheet);
        modelSheet = null;
    }

    // ---------------------------------------------------------------- confirm
    // AnkiDroid's WebView does not always surface window.confirm(), so the
    // panel asks in-page instead of depending on it.
    function askConfirm(message, onYes) {
        var overlay = document.createElement("div");
        overlay.style.cssText = [
            "position:fixed", "inset:0", "z-index:99999", "background:rgba(0,0,0,.45)",
            "display:flex", "align-items:center", "justify-content:center", "padding:20px"
        ].join(";");

        var box = document.createElement("div");
        box.style.cssText = [
            "width:100%", "max-width:340px", "padding:16px", "border-radius:14px",
            "background:#fff", "color:#111", "font:14px/1.4 sans-serif",
            "box-shadow:0 10px 34px rgba(0,0,0,.35)"
        ].join(";");

        var text = document.createElement("div");
        text.textContent = message;
        text.style.cssText = "margin-bottom:14px";
        box.appendChild(text);

        var row = document.createElement("div");
        row.style.cssText = "display:flex;gap:8px;justify-content:flex-end";

        function close() {
            if (overlay.parentNode) overlay.parentNode.removeChild(overlay);
        }

        var cancel = panelButton("Cancel", "Close without changing anything", close);
        var ok = panelButton("Continue", "Apply this action", function () {
            close();
            onYes();
        });
        row.appendChild(cancel);
        row.appendChild(ok);
        box.appendChild(row);
        overlay.appendChild(box);
        overlay.addEventListener("click", function (event) {
            if (event.target === overlay) close();
        });
        (document.body || document.documentElement).appendChild(overlay);
    }

    // ------------------------------------------------------- inline buttons
    // The inline button row is exactly the vendor renderer's (desktop add-on)
    // buttons. Companion-only controls (model picker) live in the floating
    // panel behind the FAB, not in the inline row.

    // The renderer's inline edit / add / model picker are desktop mouse gestures
    // (Ctrl+click, Alt+click). On touch, a long press synthesizes them.
    var pressTimer = null;
    var pressTarget = null;
    var swallowClickUntil = 0;
    var syntheticClick = false;

    function clearPress() {
        if (pressTimer) clearTimeout(pressTimer);
        pressTimer = null;
        pressTarget = null;
    }

    document.addEventListener("touchstart", function (event) {
        if (!event.touches || event.touches.length !== 1) return;
        var touch = event.touches[0];
        pressTarget = { x: touch.clientX, y: touch.clientY };
        pressTimer = setTimeout(function () {
            var x = pressTarget ? pressTarget.x : 0;
            var y = pressTarget ? pressTarget.y : 0;
            pressTarget = null;
            pressTimer = null;
            var element = document.elementFromPoint(x, y);
            if (!element) return;
            // Preserve native text selection: only synthesize modifier-clicks
            // on controls whose renderer handlers explicitly use them. A long
            // press on ordinary card text must remain available to select text.
            var target = element.closest && element.closest(
                ".ai-hints-container .ai-hints-btn, .ai-hints-container .ai-hints-add-item, " +
                ".ai-hints-container li, .ai-hints-container [data-ai-hints-action]"
            );
            if (!target) return;
            var action = target.getAttribute("data-ai-hints-action") || "";
            var inlineTarget = target.matches("li, .ai-hints-add-item");
            var alt = target.classList.contains("ai-hints-btn") && action !== "generate";
            // Generate has a dedicated hold handler in the shared renderer.
            if (action === "generate" || (!inlineTarget && !alt)) return;
            swallowClickUntil = Date.now() + 600;
            if (navigator.vibrate) { try { navigator.vibrate(12); } catch (e) {} }
            var synthetic = new MouseEvent("click", {
                bubbles: true,
                cancelable: true,
                view: window,
                ctrlKey: !alt,
                metaKey: false,
                altKey: alt
            });
            syntheticClick = true;
            try {
                element.dispatchEvent(synthetic);
            } finally {
                syntheticClick = false;
            }
        }, 480);
    }, { passive: true });

    ["touchend", "touchcancel", "touchmove", "scroll"].forEach(function (name) {
        document.addEventListener(name, clearPress, { passive: true, capture: true });
    });

    document.addEventListener("click", function (event) {
        if (syntheticClick) return;
        if (Date.now() < swallowClickUntil) {
            event.preventDefault();
            event.stopPropagation();
            swallowClickUntil = 0;
        }
    }, true);

    function extractCardFrontText() {
        var root = document.getElementById("qa") || document.body;
        if (!root) return "";
        var clone = root.cloneNode(true);
        var drop = clone.querySelectorAll(
            ".ai-hints-container, .ai-hints-json, #ai-hints-bridge-banner, " +
            "#ai-hints-meta, #ai-hints-action-panel, #ai-hints-fab, " +
            "#ai-hints-model-sheet, script, style, button, ae-tldraw"
        );
        for (var i = 0; i < drop.length; i++) {
            if (drop[i].parentNode) drop[i].parentNode.removeChild(drop[i]);
        }
        // If on the answer side, keep only content before <hr id="answer"> when present,
        // even when <hr id="answer"> is nested inside a wrapper element.
        var hr = clone.querySelector("hr#answer");
        if (hr) {
            var cur = hr;
            while (cur && cur !== clone) {
                var next = cur.nextSibling;
                while (next) {
                    var after = next.nextSibling;
                    if (next.parentNode) next.parentNode.removeChild(next);
                    next = after;
                }
                var parent = cur.parentNode;
                if (cur === hr && parent) parent.removeChild(cur);
                cur = parent;
            }
        }
        // Replace <br> and separate block elements with spaces so textContent
        // matches engine.py's _norm_text() (which turns <br> and tags into spaces).
        var brs = clone.querySelectorAll("br");
        for (var b = 0; b < brs.length; b++) {
            if (brs[b].parentNode) {
                brs[b].parentNode.replaceChild(document.createTextNode(" "), brs[b]);
            }
        }
        var blocks = clone.querySelectorAll("div, p, li, tr, h1, h2, h3, h4, h5, h6");
        for (var k = 0; k < blocks.length; k++) {
            blocks[k].appendChild(document.createTextNode(" "));
        }
        return (clone.textContent || "").replace(/\s+/g, " ").trim();
    }

    function isSkippedCard() {
        // Generation was intentionally skipped for this card; the standalone
        // "AI generation skipped." message already says so, and live controls
        // are not needed, so an identity failure must not warn here.
        var blocks = document.querySelectorAll(".ai-hints-json");
        for (var i = 0; i < blocks.length; i++) {
            if ((blocks[i].textContent || "").indexOf("_skipped") !== -1) return true;
        }
        var containers = document.querySelectorAll(".ai-hints-container");
        for (var j = 0; j < containers.length; j++) {
            if ((containers[j].textContent || "").indexOf("AI generation skipped") !== -1) return true;
        }
        return false;
    }

    var lastResolveFailText = "";
    var lastResolveFailAt = 0;

    async function resolveViaBridge() {
        var meta = document.getElementById("ai-hints-meta");
        var deck = meta ? (meta.getAttribute("data-deck") || "") : "";
        var noteType = meta ? (meta.getAttribute("data-type") || "") : "";
        var text = extractCardFrontText();
        if (!text) return null;
        // The 700ms card watcher would otherwise re-run the same failing
        // search several times a second; back off per unchanged card text.
        if (text === lastResolveFailText && Date.now() - lastResolveFailAt < 5000) {
            return null;
        }
        try {
            var res = await postJson("/resolve", {
                deck: deck,
                noteType: noteType,
                text: text,
                ord: detectOrd()
            });
            if (res && res.ok && res.nid) {
                lastResolveFailText = "";
                return {
                    nid: parseInt(res.nid, 10),
                    ord: parseInt(res.ord, 10) || 0,
                    ordFromApi: true
                };
            }
        } catch (e) { /* bridge unreachable or ambiguous */ }
        lastResolveFailText = text;
        lastResolveFailAt = Date.now();
        return null;
    }

    function hideLiveOnlyButtons() {
        var buttons = document.querySelectorAll(".ai-hints-container .ai-hints-btn");
        for (var i = 0; i < buttons.length; i++) {
            var action = buttons[i].getAttribute ? (buttons[i].getAttribute("data-ai-hints-action") || "") : "";
            var text = (buttons[i].textContent || "").trim();
            if (action === "generate" || action === "clear" || action === "skip" || action === "refresh" ||
                /^(generate|regenerate|clear|skip|unskip|refresh|cancel)$/i.test(text)) {
                buttons[i].style.display = "none";
                buttons[i].setAttribute("data-ai-hints-hidden-offline", "1");
            }
        }
    }

    function restoreLiveOnlyButtons() {
        var buttons = document.querySelectorAll(".ai-hints-container .ai-hints-btn[data-ai-hints-hidden-offline='1']");
        for (var i = 0; i < buttons.length; i++) {
            buttons[i].style.display = "";
            buttons[i].removeAttribute("data-ai-hints-hidden-offline");
        }
    }

    // ------------------------------------------------------------------- boot
    var apiReady = false;
    var lastDomAnswer = false;
    var lastOrd = 0;
    var lastFrontText = "";
    var pollBusy = false;

    function resetCardSession(nextNid, nextOrd, ordFromApi, nextCid) {
        stateSeq++; // invalidate any in-flight /state request for the old card
        CARD.nid = parseInt(nextNid, 10);
        CARD.ord = parseInt(nextOrd, 10) || 0;
        CARD.ordFromApi = !!ordFromApi;
        CARD.cid = nextCid || null;
        CARD.id = String(CARD.nid);
        lastState = null;
        lastHints = null;
        pendingState = null;
        stopPendingApply();
        stopGenPoll();
        isGenerating = false;
        if (events) {
            try { events.close(); } catch (e) {}
            events = null;
        }
        lastSignature = "";
        inFlightSignature = "";
        removeLegacyFloatingActions();
    }

    async function checkCardAndDom(forceRefresh) {
        if (!booted || pollBusy) return;
        pollBusy = true;
        try {
            if (!apiReady && getApi()) {
                apiReady = true;
            }
            var nextNid = null;
            var nextOrd = null;
            var nextOrdFromApi = false;
            var nextCid = null;
            var identity = null;
            if (apiReady) {
                identity = await getCurrentIdentity();
                if (identity && hasCardId(identity.nid)) {
                    nextNid = identity.nid;
                    nextOrd = identity.ord;
                    nextOrdFromApi = !!identity.fromCardId;
                    nextCid = identity.cid || null;
                }
            }
            if (!hasCardId(nextNid)) {
                var currentText = extractCardFrontText();
                if (CARD.nid === null || (currentText && currentText !== lastFrontText)) {
                    lastFrontText = currentText;
                    var resolved = await resolveViaBridge();
                    if (resolved) {
                        nextNid = resolved.nid;
                        nextOrd = resolved.ord;
                        nextOrdFromApi = !!resolved.ordFromApi;
                    }
                    nextCid = null;
                }
            } else {
                var latestText = extractCardFrontText();
                if (latestText) lastFrontText = latestText;
            }

            if (hasCardId(nextNid)) {
                var cardChanged = (
                    CARD.nid === null ||
                    Number(nextNid) !== Number(CARD.nid) ||
                    (nextOrd !== null && Number(nextOrd) !== Number(CARD.ord)) ||
                    (nextCid && CARD.cid && String(nextCid) !== String(CARD.cid))
                );
                if (cardChanged) {
                    resetCardSession(nextNid, nextOrd !== null ? nextOrd : detectOrd(), nextOrdFromApi, nextCid);
                    await refreshState(true);
                    lastDomAnswer = detectAnswerDom();
                    lastOrd = CARD.ord;
                    return;
                }
            }

            if (CARD.nid === null) {
                if (isSkippedCard()) hideBanner();
                return;
            }

            var answer = detectAnswerDom();
            var ord = CARD.ordFromApi ? CARD.ord : detectOrd();
            var missingContainer = !hasRenderedCurrentCard();
            if (forceRefresh || answer !== lastDomAnswer || ord !== lastOrd || missingContainer) {
                lastDomAnswer = answer;
                lastOrd = ord;
                if (!CARD.ordFromApi) CARD.ord = ord;
                // If #qa was replaced in place for the same card & side and we
                // already have a valid cached state, re-apply immediately to
                // avoid flicker, then verify against /state.
                if (missingContainer && !forceRefresh && answer === CARD.isAnswer && lastState &&
                    lastState.card && String(lastState.card.nid || lastState.card.id) === String(CARD.nid) &&
                    Number(lastState.card.ord || 0) === Number(CARD.ord)) {
                    applyState(lastState);
                }
                lastSignature = "";
                await refreshState(true);
            }
        } finally {
            pollBusy = false;
        }
    }

    function scheduleDomCheck(forceRefresh) {
        if (domCheckTimer) clearTimeout(domCheckTimer);
        domCheckTimer = setTimeout(function () {
            domCheckTimer = null;
            checkCardAndDom(!!forceRefresh);
        }, 80);
    }

    function startCardWatcher() {
        lastDomAnswer = detectAnswerDom();
        lastOrd = CARD.ord;
        lastFrontText = extractCardFrontText();

        if (!qaObserver && typeof window.MutationObserver === "function") {
            try {
                qaObserver = new window.MutationObserver(function () {
                    scheduleDomCheck(false);
                });
                var qaRoot = document.getElementById("qa") || document.body;
                if (qaRoot) {
                    qaObserver.observe(qaRoot, { childList: true, subtree: false });
                }
                if (document.body) {
                    qaObserver.observe(document.body, { attributes: true, attributeFilter: ["class"] });
                }
            } catch (e) {
                qaObserver = null;
            }
        }

        if (bootPollTimer) { clearInterval(bootPollTimer); bootPollTimer = null; }
        bootPollTimer = setInterval(function () {
            checkCardAndDom(false);
        }, 700);
    }

    async function boot() {
        if (booted) return;
        booted = true;

        apiReady = false;
        for (var _a = 0; _a < 4 && !apiReady; _a++) {
            if (getApi()) { apiReady = true; break; }
            await new Promise(function (resolve) { setTimeout(resolve, 200); });
        }

        var nid = null;
        var identity = null;
        if (apiReady) {
            for (var _b = 0; _b < 10; _b++) {
                identity = await getCurrentIdentity();
                if (identity && hasCardId(identity.nid)) {
                    nid = identity.nid;
                    break;
                }
                await new Promise(function (resolve) { setTimeout(resolve, 250); });
            }
        }
        var resolvedFromBridge = null;
        if (!hasCardId(nid)) {
            resolvedFromBridge = await resolveViaBridge();
            if (resolvedFromBridge) {
                nid = resolvedFromBridge.nid;
            }
            identity = null;
        }
        if (!hasCardId(nid)) {
            hideLiveOnlyButtons();
            if (isSkippedCard()) {
                startCardWatcher();
                return;
            }
            showBanner(
                "AI-Hints: could not get this card's ID from AnkiDroid. Check API access and " +
                "reinstall templates from the AI-Hints app; New study screen can stay enabled."
            );
            // Still start the card watcher so navigating to the next card or
            // delayed AnkiDroidJS readiness recovers automatically.
            startCardWatcher();
            return;
        }
        resetCardSession(
            nid,
            identity ? identity.ord : (resolvedFromBridge ? resolvedFromBridge.ord : detectOrd()),
            Boolean((identity && identity.fromCardId) || (resolvedFromBridge && resolvedFromBridge.ordFromApi)),
            identity && identity.fromCardId ? (identity.cid || null) : null
        );
        CARD.isAnswer = await detectAnswer();
        await refreshState(true);
        startCardWatcher();
    }

    window.__aiHintsBridgeInstance = {
        onReinject: function () {
            removeLegacyFloatingActions();
            if (!booted) {
                boot();
                return;
            }
            // Re-attach observer if AnkiDroid replaced #qa or body children.
            if (qaObserver) {
                try { qaObserver.disconnect(); } catch (e) {}
                qaObserver = null;
            }
            startCardWatcher();
            lastSignature = "";
            scheduleDomCheck(true);
        }
    };

    window.addEventListener("pagehide", function () {
        stopGenPoll();
        stopPendingApply();
        if (domCheckTimer) { clearTimeout(domCheckTimer); domCheckTimer = null; }
        if (qaObserver) { try { qaObserver.disconnect(); } catch (e) {} qaObserver = null; }
        if (bootPollTimer) { clearInterval(bootPollTimer); bootPollTimer = null; }
        if (eventReconnectTimer) { clearTimeout(eventReconnectTimer); eventReconnectTimer = null; }
        if (events) {
            try { events.close(); } catch (e) {}
            events = null;
        }
    });

    window.addEventListener("pageshow", function (event) {
        if (event && event.persisted) {
            startCardWatcher();
            connectEvents();
            refreshState(true);
        }
    });

    removeLegacyFloatingActions();
    window.aiHintsBoot = function () { if (!booted) boot(); };
    // AnkiDroid injects card HTML into #qa after window.load has already fired,
    // so boot immediately when the document is already ready.
    if (document.readyState === "complete" || document.readyState === "interactive") {
        setTimeout(function () { if (!booted) boot(); }, 0);
    } else {
        window.addEventListener("load", function () { if (!booted) boot(); });
    }
})();
