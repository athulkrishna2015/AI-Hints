/**
 * AI-Hints Unified Template Script
 * This script handles AI Hints rendering for ALL platforms (Desktop, AnkiDroid, AnkiMobile, Web).
 * 
 * If Python (addon) is detected, it enables full control (Generate, Clear, etc.).
 * Otherwise, it provides a standalone viewer for mobile.
 */
(function() {
    // Track loaded status for diagnostics
    window.aiHintsUnifiedLoaded = true;

    // 1. Configuration & Styling
    const STYLES = `
        .ai-hints-container { margin-top: 10px; text-align: left; font-family: inherit; clear: both; font-size: inherit; touch-action: pan-x pan-y; }
        .ai-hints-content-box { margin-top: 8px; padding: 8px; border-radius: 8px; display: none; touch-action: pan-x pan-y; }
        .ai-hints-content-active { display: block; border: 1px dashed #aaa; background-color: rgba(128,128,128,0.06); }
        .ai-hints-btn-box { display: flex; flex-wrap: wrap; gap: 6px; justify-content: center; touch-action: pan-x pan-y; }
        .ai-hints-btn-box.ai-hints-btn-box-compact { flex-wrap: nowrap; gap: 4px; justify-content: center; align-items: center; overflow-x: auto; -webkit-overflow-scrolling: touch; scrollbar-width: none; }
        .ai-hints-btn-box.ai-hints-btn-box-compact::-webkit-scrollbar { display: none; }
        .ai-hints-btn-box.ai-hints-btn-box-compact .ai-hints-btn { flex: 0 0 auto; white-space: nowrap; padding: 4px 8px; min-width: 30px; text-align: center; }
        .ai-hints-btn { padding: 4px 10px; cursor: pointer; border-radius: 6px; border: 1px solid #999; background-color: #f0f0f0; color: #222; font-size: 12px; font-weight: 500; transition: background-color 0.15s ease, box-shadow 0.15s ease; -webkit-tap-highlight-color: transparent; user-select: none; -webkit-user-select: none; touch-action: manipulation; }
        .ai-hints-btn:hover { background-color: #e0e0e0; }
        .ai-hints-btn:active { background-color: #d0d0d0; transform: translateY(1px); }
        .ai-hints-btn:disabled, .ai-hints-btn.ai-hints-btn-disabled, .ai-hints-btn[aria-disabled="true"] { opacity: 0.5; cursor: default; }
        .ai-hints-list, .ai-hints-hint-list { margin-top: 6px; padding-left: 0; margin-bottom: 0; list-style-type: none; touch-action: pan-x pan-y; }
        .ai-hints-list li, .ai-hints-hint-list li { margin-bottom: 4px; line-height: 1.3; white-space: pre-wrap; font-style: normal !important; touch-action: pan-x pan-y; }
        .ai-hints-list li { 
            cursor: pointer; 
            padding: 6px 12px; 
            background-color: rgba(0, 0, 0, 0.03); 
            border: 1px solid rgba(0, 0, 0, 0.1); 
            border-radius: 6px; 
            transition: background-color 0.15s ease, border-color 0.15s ease;
        }
        .ai-hints-list li:hover { 
            background-color: rgba(0, 0, 0, 0.07); 
            border-color: rgba(0, 0, 0, 0.2); 
        }
        .nightMode .ai-hints-list li { 
            background-color: rgba(255, 255, 255, 0.05); 
            border-color: rgba(255, 255, 255, 0.1); 
        }
        .nightMode .ai-hints-list li:hover { 
            background-color: rgba(255, 255, 255, 0.1); 
            border-color: rgba(255, 255, 255, 0.2); 
        }
        .ai-hints-correct { 
            border: 1px solid #2ecc71 !important; 
            border-left: 4px solid #2ecc71 !important; 
            background-color: rgba(46, 204, 113, 0.12) !important; 
            padding-left: 12px !important; 
            font-weight: 600; 
            border-radius: 6px; 
        }
        .ai-hints-selected-correct { 
            border: 1px solid #2ecc71 !important; 
            border-left: 4px solid #2ecc71 !important; 
            background-color: rgba(46, 204, 113, 0.18) !important; 
            padding-left: 12px !important; 
            font-weight: 600; 
            border-radius: 6px; 
        }
        .ai-hints-selected-wrong { 
            border: 1px solid #e74c3c !important; 
            border-left: 4px solid #e74c3c !important; 
            background-color: rgba(231, 76, 60, 0.18) !important; 
            padding-left: 12px !important; 
            font-weight: 600; 
            border-radius: 6px; 
        }
        .nightMode .ai-hints-correct {
            background-color: rgba(46, 204, 113, 0.15) !important;
        }
        .nightMode .ai-hints-selected-correct {
            background-color: rgba(46, 204, 113, 0.22) !important;
        }
        .nightMode .ai-hints-selected-wrong {
            background-color: rgba(231, 76, 60, 0.22) !important;
        }
        .nightMode .ai-hints-content-active { background-color: rgba(255,255,255,0.04); border-color: #555; }
        .nightMode .ai-hints-btn { background-color: #333; color: #eee; border-color: #666; }
        .nightMode .ai-hints-btn:hover { background-color: #444; }
        .ai-hints-title { font-weight: bold; margin-bottom: 2px; display: block; font-size: 11px; opacity: 0.7; text-transform: uppercase; letter-spacing: 0.5px; }
        .ai-hints-json-view { margin-top: 10px; padding: 8px; background: rgba(0,0,0,0.05); border-radius: 5px; font-family: monospace; font-size: 11px; white-space: pre-wrap; overflow-x: auto; }
        .nightMode .ai-hints-json-view { background: rgba(255,255,255,0.05); }
        .ai-hints-btn-generating { animation: ai-hints-pulse 1.5s ease-in-out infinite; background: linear-gradient(90deg, #f8fafc 0%, #dbeafe 50%, #f8fafc 100%); background-size: 200% 100%; color: #111827; border-color: #60a5fa; will-change: background-position; }
        .nightMode .ai-hints-btn-generating { background: linear-gradient(90deg, #172554 0%, #1d4ed8 50%, #172554 100%); background-size: 200% 100%; color: #ffffff; border-color: #93c5fd; will-change: background-position; }
        .ai-hints-btn-pregenerating { animation: ai-hints-pregen-pulse 2s ease-in-out infinite; background: linear-gradient(90deg, #f0fdf4 0%, #dcfce7 50%, #f0fdf4 100%) !important; background-size: 200% 100%; border-color: #86efac !important; will-change: background-position; }
        .nightMode .ai-hints-btn-pregenerating { background: linear-gradient(90deg, #064e3b 0%, #166534 50%, #064e3b 100%) !important; background-size: 200% 100%; border-color: #22c55e !important; }
        .ai-hints-btn-lingering { animation: ai-hints-lingering-pulse 2.5s ease-in-out infinite; background: linear-gradient(90deg, #fffbeb 0%, #fef3c7 50%, #fffbeb 100%) !important; background-size: 200% 100%; border-color: #fbbf24 !important; will-change: background-position; }
        .nightMode .ai-hints-btn-lingering { background: linear-gradient(90deg, #451a03 0%, #b45309 50%, #451a03 100%) !important; background-size: 200% 100%; border-color: #f59e0b !important; }
        .ai-hints-btn-warning { border-color: #f39c12 !important; background-color: #fff9e6 !important; color: #d35400 !important; box-shadow: 0 0 4px rgba(243, 156, 18, 0.4); }
        .ai-hints-btn-warning:hover { background-color: #fef5d1 !important; }
        .nightMode .ai-hints-btn-warning { border-color: #f39c12 !important; background-color: #2c2514 !important; color: #f39c12 !important; box-shadow: 0 0 4px rgba(243, 156, 18, 0.4); }
        .nightMode .ai-hints-btn-warning:hover { background-color: #3e331b !important; }
        @keyframes ai-hints-pulse { 0% { background-position: 100% 0; } 100% { background-position: -100% 0; } }
        @keyframes ai-hints-pregen-pulse { 0% { background-position: 100% 0; } 100% { background-position: -100% 0; } }
        @keyframes ai-hints-lingering-pulse { 0% { background-position: 100% 0; } 100% { background-position: -100% 0; } }
        .ai-hints-ctrl-active .ai-hints-hint-list li:hover,
        .ai-hints-ctrl-active .ai-hints-list li:hover {
            cursor: pointer;
            background-color: rgba(255, 235, 59, 0.15) !important;
            border-radius: 4px;
        }
        .nightMode.ai-hints-ctrl-active .ai-hints-hint-list li:hover,
        .nightMode.ai-hints-ctrl-active .ai-hints-list li:hover {
            background-color: rgba(255, 235, 59, 0.08) !important;
        }
        .ai-hints-inline-editor {
            width: 100%;
            min-height: 40px;
            font-family: inherit;
            font-size: inherit;
            color: inherit;
            background: #fff;
            border: 1px solid #007acc;
            border-radius: 4px;
            padding: 4px;
            box-sizing: border-box;
            resize: vertical;
            outline: none;
        }
        .nightMode .ai-hints-inline-editor {
            background: #2b2b2b;
            border-color: #007acc;
            color: #eee;
        }
        .ai-hints-editing {
            list-style-type: none !important;
            padding-left: 0 !important;
        }
        .ai-hints-add-item {
            display: none;
            list-style: none;
            cursor: pointer;
            opacity: 0.65;
            /* Sits on the section's own header line, immediately after the
               "Options:" / "Hints:" text, so revealing it adds no height and
               pushes nothing below it. */
            font-size: 0.72em;
            line-height: 1;
            padding: 0 5px;
            border: 1px solid rgba(0, 0, 0, 0.15);
            border-radius: 3px;
            background: #f9f9f9;
            white-space: nowrap;
        }
        .nightMode .ai-hints-add-item { background: #2b2b2b; border-color: #555; }
        .ai-hints-section { position: relative; }
        /* The header row already exists for the label, so the chip rides along
           in it. A section rendered without a label has no row to reuse, so its
           wrapper collapses to zero height and the chip overflows it instead of
           adding a line. */
        .ai-hints-head { display: flex; align-items: center; justify-content: flex-start; gap: 6px; height: 14px; }
        .ai-hints-head--bare { height: 0; align-items: flex-start; }
        .ai-hints-head > .ai-hints-title { margin-bottom: 0; }
        .ai-hints-model-label {
            font-size: 0.68em;
            font-weight: normal;
            letter-spacing: 0;
            text-transform: none;
            opacity: 0.65;
            white-space: nowrap;
        }
        .ai-hints-ctrl-active .ai-hints-add-item { display: inline-block; vertical-align: middle; }
        /* The editor textarea lives inside this chip, so it must stay visible after
           Ctrl is released. Editing expands it into a panel over the list, which
           keeps the header line height unchanged while typing. */
        .ai-hints-add-item.ai-hints-editing {
            display: block;
            /* Panel over the list rather than in flow, so typing into it does
               not shift the card either. */
            position: absolute;
            left: 4px;
            right: 4px;
            top: 18px;
            z-index: 6;
            font-size: 0.9em;
            opacity: 1;
            padding: 4px;
            box-shadow: 0 2px 8px rgba(0, 0, 0, 0.25);
        }
        .nightMode .ai-hints-add-item.ai-hints-editing { box-shadow: 0 2px 8px rgba(0, 0, 0, 0.6); }
        .ai-hints-ctrl-active .ai-hints-add-item:hover {
            background-color: rgba(255, 235, 59, 0.15) !important;
            border-radius: 3px;
        }
        .nightMode.ai-hints-ctrl-active .ai-hints-add-item:hover {
            background-color: rgba(255, 235, 59, 0.08) !important;
        }
        /* Per-item delete affordance, shown only while Ctrl/Cmd is held. Floated
           right so it sits at the end of the item without needing a positioning
           context, and so wrapping text flows around it instead of under it. */
        .ai-hints-del-item {
            display: none;
            float: right;
            cursor: pointer;
            user-select: none;
            -webkit-user-select: none;
            color: #dc3545;
            font-size: 0.8em;
            font-weight: bold;
            line-height: 1;
            padding: 2px 4px;
            margin-left: 8px;
            border-radius: 3px;
        }
        .ai-hints-ctrl-active .ai-hints-del-item { display: inline-block; }
        .ai-hints-ctrl-active .ai-hints-del-item:hover {
            background-color: #dc3545;
            color: #fff;
        }
        .nightMode .ai-hints-del-item { color: #ff6b6b; }
        .nightMode.ai-hints-ctrl-active .ai-hints-del-item:hover { color: #fff; }
    `;

    // 2. State & Helpers
    const isAddonActive = !!window.aiHintsUiConfig;
    const isCompanionMode = () => Boolean(window.__AI_HINTS_COMPANION__) || (isAddonActive && typeof window.aiHintsOpenCompanion === 'function');
    const shouldUseEmojis = () => !isAddonActive || isCompanionMode();
    const useGestureTransparentControls = () => !isAddonActive || isCompanionMode();
    const isAnkiMobile = () => typeof window.anki !== 'undefined' &&
        typeof window.webkit !== 'undefined' &&
        !!(window.webkit.messageHandlers && window.webkit.messageHandlers.cb);
    const SWIPE_MOVE_THRESHOLD_PX = 10;
    const POST_SWIPE_CLICK_SUPPRESS_MS = 400;
    // Shield stationary taps on buttons/hints/options from bubbling to
    // AnkiDroid's reviewer tap gestures while leaving touchstart/touchmove
    // (and swiped touchend) untouched so swipe gestures pass through cleanly.
    const attachTapShieldAllowSwipe = (el, opts) => {
        if (!el || typeof el.addEventListener !== 'function') return;
        const shouldAllowTapBubble = opts && typeof opts.shouldAllowTapBubble === 'function'
            ? opts.shouldAllowTapBubble
            : null;
        let startX = 0;
        let startY = 0;
        let tracking = false;
        let didSwipe = false;
        let suppressClickUntil = 0;

        el.addEventListener('touchstart', (event) => {
            const touches = event && event.touches;
            if (!touches || touches.length !== 1) {
                tracking = false;
                didSwipe = true;
                return;
            }
            startX = touches[0].clientX;
            startY = touches[0].clientY;
            tracking = true;
            didSwipe = false;
        }, { passive: true });

        el.addEventListener('touchmove', (event) => {
            if (!tracking || didSwipe) return;
            const touches = event && event.touches;
            if (!touches || touches.length !== 1) {
                didSwipe = true;
                return;
            }
            const dx = touches[0].clientX - startX;
            const dy = touches[0].clientY - startY;
            if (Math.hypot(dx, dy) > SWIPE_MOVE_THRESHOLD_PX) {
                didSwipe = true;
            }
        }, { passive: true });

        el.addEventListener('touchend', (event) => {
            const wasSwipe = didSwipe;
            const wasTracking = tracking;
            tracking = false;
            didSwipe = false;
            if (wasSwipe) {
                suppressClickUntil = Date.now() + POST_SWIPE_CLICK_SUPPRESS_MS;
                return;
            }
            if (wasTracking && !(shouldAllowTapBubble && shouldAllowTapBubble(event))) {
                event.stopPropagation();
            }
        }, { passive: true });

        el.addEventListener('touchcancel', () => {
            tracking = false;
            didSwipe = false;
        }, { passive: true });

        el.addEventListener('click', (event) => {
            if (Date.now() < suppressClickUntil) {
                suppressClickUntil = 0;
                event.preventDefault();
                event.stopImmediatePropagation();
            }
        }, true);

        el.addEventListener('click', (event) => {
            if (!(shouldAllowTapBubble && shouldAllowTapBubble(event))) {
                event.stopPropagation();
            }
        });
    };
    const setControlDisabled = (control, disabled) => {
        const isDisabled = !!disabled;
        control.disabled = isDisabled;
        if (isDisabled) {
            control.setAttribute('aria-disabled', 'true');
            control.classList.add('ai-hints-btn-disabled');
        } else {
            if (typeof control.removeAttribute === 'function') control.removeAttribute('aria-disabled');
            control.classList.remove('ai-hints-btn-disabled');
        }
    };

    if (isAddonActive) {
        const updateActiveState = (e, isDown) => {
            const keys = ['Control', 'Meta'];
            if (keys.includes(e.key)) {
                if (isDown) document.body.classList.add('ai-hints-ctrl-active');
                else document.body.classList.remove('ai-hints-ctrl-active');
            }
        };
        window.addEventListener('keydown', (e) => updateActiveState(e, true));
        window.addEventListener('keyup', (e) => updateActiveState(e, false));
        window.addEventListener('blur', () => document.body.classList.remove('ai-hints-ctrl-active'));
    }

    function hashCode(str) {
        let hash = 0;
        for (let i = 0; i < str.length; i++) {
            const char = str.charCodeAt(i);
            hash = ((hash << 5) - hash) + char;
            hash |= 0;
        }
        return Math.abs(hash).toString(36);
    }

    // Read a rendered list item's HTML for the scraping fallback, minus the
    // Ctrl-only affordances appended inside it (the per-item ✕), so UI
    // chrome is never scraped back in as card content.
    function scrapeItemHtml(li) {
        const clone = li.cloneNode(true);
        clone.querySelectorAll('.ai-hints-del-item').forEach(n => n.remove());
        return clone.innerHTML;
    }
    
    function getPersistence() {
        return {
            save: (key, val) => { try { localStorage.setItem('ai_hints_' + key, JSON.stringify(val)); } catch(e){} },
            get: (key) => { try { return JSON.parse(localStorage.getItem('ai_hints_' + key)); } catch(e){ return null; } }
        };
    }

    function isAnswerSide() {
        // 1. Python configuration first (if available and positive)
        if (window.aiHintsUiConfig && window.aiHintsUiConfig.is_answer_side) {
            return true;
        }

        // 2. Check cloze blanks (for Cloze cards on mobile/desktop without Python)
        const clozes = document.querySelectorAll('.cloze');
        if (clozes.length > 0) {
            let hasBlank = false;
            for (let i = 0; i < clozes.length; i++) {
                const txt = clozes[i].textContent.trim();
                if (txt.includes('[...]') || (txt.startsWith('[') && txt.endsWith(']'))) {
                    hasBlank = true;
                    break;
                }
            }
            if (!hasBlank) return true;
        }

        // 3. Reliable standard templates separator (always present on back side of standard cards)
        if (document.getElementById('answer') || document.querySelector('#answer')) {
            return true;
        }

        // 4. Body class indicator (standard reviewer back side)
        if (document.body.classList.contains('answer')) {
            return true;
        }

        // 5. If we have Python and it explicitly said we are NOT on the answer side,
        // we can confidently return false here and ignore generic class selectors like `.answer`.
        if (isAddonActive && window.aiHintsUiConfig && typeof window.aiHintsUiConfig.is_answer_side !== 'undefined') {
            return window.aiHintsUiConfig.is_answer_side;
        }

        // 6. Generic class selector fallback for mobile/offline mode
        return !!document.querySelector('.answer');
    }

    function getCardOrd() {
        // If Python backend is active, use the exact ordinal passed by Anki Desktop.
        if (isAddonActive && window.aiHintsCurrentCard && window.aiHintsCurrentCard.ord !== undefined && window.aiHintsCurrentCard.ord !== null) {
            return window.aiHintsCurrentCard.ord;
        }

        // CRITICAL FOR MOBILE Sync (AnkiDroid, AnkiMobile, Web Reviewer):
        // When Python is not running, we must dynamically detect which cloze deletion is active.
        // 1. Try body class name: Anki and AnkiDroid set classes like 'card1' (for c1), 'card2' (for c2),
        //    etc., directly on the <body> tag. This is the most reliable way to find the current cloze.
        const bodyClass = document.body.className;
        const bodyMatch = bodyClass.match(/\bcard(\d+)\b/);
        if (bodyMatch) {
            return parseInt(bodyMatch[1]) - 1;
        }

        // 2. AnkiWeb (ankiuser.net/study) does NOT put the card class on <body>; it puts
        //    it on the card container instead (e.g. <div id="qa_box" class="card card1">).
        //    Without this check every cloze card would resolve to ord 0 (c1 data only).
        const qaBox = document.getElementById('qa_box');
        if (qaBox) {
            const qaBoxMatch = (qaBox.className || '').match(/\bcard(\d+)\b/);
            if (qaBoxMatch) {
                return parseInt(qaBoxMatch[1]) - 1;
            }
        }

        // 3. Fallback to active cloze class: Some custom templates might tag clozes with classes like 'c1', 'c2'.
        //    Note: Standard Anki/AnkiDroid only uses class='cloze' without numbering, so this is just a backup.
        const cloze = document.querySelector('.cloze');
        if (cloze) {
            const match = cloze.className.match(/\bc(\d+)\b/);
            if (match) return parseInt(match[1]) - 1;
        }
        return (window.aiHintsCurrentCard && window.aiHintsCurrentCard.ord !== undefined && window.aiHintsCurrentCard.ord !== null) ? window.aiHintsCurrentCard.ord : 0;
    }

    function shuffle(array, seed) {
        let m = array.length, t, i;
        const random = () => {
            const x = Math.sin(seed++) * 10000;
            return x - Math.floor(x);
        };
        while (m) {
            i = Math.floor(random() * m--);
            t = array[m]; array[m] = array[i]; array[i] = t;
        }
        return array;
    }

    function escapeHtml(text) {
        if (!text) return "";
        // Clean up escaped anki-mathjax tags like \<anki-mathjax> or \</anki-mathjax>
        let cleaned = text
            .replace(/\\<anki-mathjax/gi, "<anki-mathjax")
            .replace(/\\<\/anki-mathjax/gi, "</anki-mathjax>");
        let escaped = cleaned
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;");
        return escaped
            .replace(/&lt;b&gt;/gi, "<b>")
            .replace(/&lt;\/b&gt;/gi, "</b>")
            .replace(/&lt;i&gt;/gi, "<i>")
            .replace(/&lt;\/i&gt;/gi, "</i>")
            .replace(/&lt;u&gt;/gi, "<u>")
            .replace(/&lt;\/u&gt;/gi, "</u>")
            .replace(/&lt;code&gt;/gi, "<code>")
            .replace(/&lt;\/code&gt;/gi, "</code>")
            .replace(/&lt;strong&gt;/gi, "<strong>")
            .replace(/&lt;\/strong&gt;/gi, "</strong>")
            .replace(/&lt;em&gt;/gi, "<em>")
            .replace(/&lt;\/em&gt;/gi, "</em>")
            .replace(/&lt;anki-mathjax(\s+block=(?:"true"|'true'|true))?\s*&gt;/gi, "<anki-mathjax$1>")
            .replace(/&lt;\/anki-mathjax&gt;/gi, "</anki-mathjax>");
    }

    // Detect Anki dark (night) mode so the popup matches the current theme.
    function isDarkTheme() {
        try {
            const bg = getComputedStyle(document.body).backgroundColor;
            if (bg && bg !== 'rgba(0, 0, 0, 0)' && bg !== 'transparent') {
                const m = bg.match(/(\d+),\s*(\d+),\s*(\d+)/);
                if (m) {
                    const lum = (Number(m[1]) * 299 + Number(m[2]) * 587 + Number(m[3]) * 114) / 1000;
                    return lum < 128;
                }
            }
        } catch (e) {}
        return document.body.classList.contains('nightMode');
    }

    // Alt+click model picker: lets the user generate with a specific provider + model.
    function openModelPicker(onSelect) {
        const uiCfg = window.aiHintsUiConfig || {};
        const choices = Array.isArray(uiCfg.model_choices) ? uiCfg.model_choices : [];
        if (!choices.length) return;

        const existing = document.querySelector('.ai-hints-model-picker');
        if (existing) existing.remove();

        const dark = isDarkTheme();
        const C = dark ? {
            overlay: 'rgba(0,0,0,0.6)',
            win: '#202020',
            text: '#e8e8e8',
            headerBg: '#2b2b2b',
            footerBg: '#2b2b2b',
            border: '#3c3c3c',
            label: '#aaa',
            inputBg: '#333',
            inputBorder: '#555',
            close: '#9a9a9a',
            cancelBg: '#494949',
            cancelText: '#e8e8e8',
            genBg: '#4a6db5',
            genText: '#fff',
            selFg: '#e8e8e8',
            disabledOpt: '#9a6f6f'
        } : {
            overlay: 'rgba(0,0,0,0.45)',
            win: '#fff',
            text: '#222',
            headerBg: '#f7f7f7',
            footerBg: '#f7f7f7',
            border: '#e3e3e3',
            label: '#666',
            inputBg: '#fff',
            inputBorder: '#ccc',
            close: '#888',
            cancelBg: '#e0e0e0',
            cancelText: '#222',
            genBg: '#4a90d9',
            genText: '#fff',
            selFg: '#222',
            disabledOpt: '#b04a4a'
        };

        // --- Overlay / dimmed backdrop ---
        const overlay = document.createElement('div');
        overlay.className = 'ai-hints-model-picker';
        overlay.style.cssText = 'position:fixed;top:0;left:0;right:0;bottom:0;z-index:99999;display:flex;align-items:center;justify-content:center;padding:20px;background:' + C.overlay + ';';

        // Suspend Hotmouse while the popup is open so wheel events scroll the
        // lists instead of triggering card actions; resumed on every close path.
        const notifyHotmouse = (state) => {
            if (!isAddonActive || typeof pycmd !== 'function') return;
            try { pycmd(JSON.stringify({ action: 'ai_hints_model_picker', state: state })); } catch (e) {}
        };
        const closePicker = () => {
            if (!overlay.parentNode) return;
            overlay.remove();
            notifyHotmouse('closed');
        };
        notifyHotmouse('open');

        // --- Window ---
        const win = document.createElement('div');
        win.style.cssText = 'background:' + C.win + ';color:' + C.text + ';border:1px solid ' + C.border + ';border-radius:12px;box-shadow:0 10px 40px rgba(0,0,0,0.35);width:100%;max-width:400px;max-height:90vh;overflow-y:auto;overflow-x:hidden;font-family:inherit;';

        // --- Header ---
        const header = document.createElement('div');
        header.style.cssText = 'display:flex;align-items:center;justify-content:space-between;padding:12px 16px;border-bottom:1px solid ' + C.border + ';background:' + C.headerBg + ';';
        const title = document.createElement('span');
        title.textContent = "Generate with a specific model";
        title.style.cssText = 'font-weight:600;font-size:14px;color:' + C.text + ';';
        const closeBtn = document.createElement('button');
        closeBtn.textContent = '✕';
        closeBtn.title = "Close";
        closeBtn.style.cssText = 'border:none;background:transparent;color:' + C.close + ';font-size:16px;cursor:pointer;line-height:1;padding:2px 6px;';
        closeBtn.onclick = () => closePicker();
        header.appendChild(title);
        header.appendChild(closeBtn);
        win.appendChild(header);

        // --- Body ---
        const body = document.createElement('div');
        body.style.cssText = 'padding:16px;color:' + C.text + ';';

        const fieldLabel = (t) => {
            const lbl = document.createElement('label');
            lbl.textContent = t;
            lbl.style.cssText = 'display:block;font-size:12px;font-weight:600;color:' + C.label + ';margin:0 0 4px;';
            return lbl;
        };
        const selectStyle = 'width:100%;padding:8px 10px;border:1px solid ' + C.inputBorder + ';border-radius:6px;background:' + C.inputBg + ';color:' + C.selFg + ';font-size:13px;box-sizing:border-box;';

        // Provider select
        body.appendChild(fieldLabel("Provider"));
        const providerSel = document.createElement('select');
        providerSel.style.cssText = selectStyle;
        // Match the model dropdown's native popup styling. color-scheme is
        // applied to modelSel too; the provider popup needs it explicitly.
        if (dark) providerSel.style.colorScheme = 'dark';
        // The provider list is rendered by the platform's native select UI.
        // Give it the same minimum popup dimensions/readability as the model
        // list without changing the model selector's own native sizing.
        providerSel.style.fontSize = '16px';
        providerSel.style.minHeight = '40px';
        choices.forEach((c) => {
            const opt = document.createElement('option');
            opt.value = c.provider;
            // Disabled providers stay selectable: picking one forces an
            // explicit generation attempt with that provider.
            opt.textContent = c.provider + (c.enabled === false ? '  ⛔ (disabled)' : '');
            if (c.enabled === false) opt.style.color = C.disabledOpt;
            providerSel.appendChild(opt);
        });
        const last = getPersistence().get('lastModelOverride') || {};
        let initProviderIdx = choices.findIndex((c) => c.provider === last.provider);
        providerSel.selectedIndex = initProviderIdx >= 0 ? initProviderIdx : 0;
        body.appendChild(providerSel);

        // Model select
        body.appendChild(fieldLabel("Model"));
        const modelSel = document.createElement('select');
        modelSel.style.cssText = selectStyle + 'margin-top:12px;';
        if (dark) modelSel.style.colorScheme = 'dark';
        body.appendChild(modelSel);

        const fillModels = (preferredModel) => {
            const c = choices[providerSel.selectedIndex];
            modelSel.innerHTML = '';
            const cooling = new Set(c.blacklisted || []);
            const all = [];
            const addGroup = (label, arr, dim) => {
                if (!arr || !arr.length) return;
                const group = document.createElement('optgroup');
                group.label = label;
                arr.forEach((m) => {
                    all.push(m);
                    const isCooling = !dim && cooling.has(m);
                    const opt = document.createElement('option');
                    opt.value = m;
                    opt.textContent =
                        (isCooling ? '🚫 ' : dim ? '⊘ ' : '') + m +
                        (isCooling ? '  (on cooldown)' : dim ? '  (disabled)' : '');
                    if (dim || isCooling) opt.style.color = C.disabledOpt;
                    group.appendChild(opt);
                });
                modelSel.appendChild(group);
            };
            addGroup('Enabled', c.models, false);
            // Unchecked fallback models: selectable for explicit generation,
            // visually distinguished from the enabled set.
            addGroup('Disabled', c.disabled_models, true);
            let idx = all.indexOf(preferredModel);
            modelSel.selectedIndex = idx >= 0 ? idx : 0;
            modelSel.disabled = !all.length;
        };
        providerSel.addEventListener('change', () => fillModels(''));
        // Remember the last used provider/model and preselect it on open.
        fillModels(providerSel.selectedIndex === initProviderIdx ? last.model : '');

        // Per-generation variant overrides (this run only; "Saved" keeps the
        // per-model variant configured in Settings). Sent to Python as a
        // sanitized variant dict alongside provider/model.
        const variantLabel = fieldLabel("Variant (this generation only)");
        variantLabel.style.marginTop = '12px';
        body.appendChild(variantLabel);
        const mkVariantSelect = (options) => {
            const sel = document.createElement('select');
            sel.style.cssText = selectStyle + 'margin-top:6px;';
            if (dark) sel.style.colorScheme = 'dark';
            // Native select popups must never bubble to the overlay's
            // click-to-close handler.
            sel.addEventListener('click', (ev) => ev.stopPropagation());
            sel.addEventListener('mousedown', (ev) => ev.stopPropagation());
            options.forEach(([val, label]) => {
                const opt = document.createElement('option');
                opt.value = val;
                opt.textContent = label;
                sel.appendChild(opt);
            });
            body.appendChild(sel);
            return sel;
        };
        const tempSel = mkVariantSelect([['', 'Temperature: Saved'], ['0', '0'], ['0.3', '0.3'], ['0.7', '0.7'], ['1', '1.0'], ['1.5', '1.5']]);
        const thinkSel = mkVariantSelect([['', 'Thinking: Saved'], ['off', 'Off'], ['low', 'Low'], ['medium', 'Medium'], ['high', 'High']]);
        const maxTokSel = mkVariantSelect([['', 'Max tokens: Saved'], ['1024', '1024'], ['2048', '2048'], ['4096', '4096'], ['8192', '8192'], ['16384', '16384']]);
        const lastVariant = (last && last.variant) || {};
        if (lastVariant.temperature !== undefined) tempSel.value = String(lastVariant.temperature);
        if (lastVariant.thinking) thinkSel.value = String(lastVariant.thinking);
        if (lastVariant.max_tokens !== undefined) maxTokSel.value = String(lastVariant.max_tokens);

        win.appendChild(body);

        // --- Footer ---
        const footer = document.createElement('div');
        footer.style.cssText = 'display:flex;justify-content:flex-end;gap:8px;padding:12px 16px;border-top:1px solid ' + C.border + ';background:' + C.footerBg + ';';

        const btnStyle = (bg, color) => 'padding:8px 14px;border:none;border-radius:6px;background:' + bg + ';color:' + color + ';font-size:13px;font-weight:600;cursor:pointer;';

        const cancelBtn = document.createElement('button');
        cancelBtn.textContent = "Cancel";
        cancelBtn.style.cssText = btnStyle(C.cancelBg, C.cancelText);
        cancelBtn.onclick = () => closePicker();

        const genBtn2 = document.createElement('button');
        genBtn2.textContent = "Generate";
        genBtn2.style.cssText = btnStyle(C.genBg, C.genText);
        genBtn2.onclick = () => {
            const provider = choices[providerSel.selectedIndex].provider;
            const model = modelSel.selectedIndex >= 0 ? modelSel.value : '';
            const variant = {};
            if (tempSel.value !== '') variant.temperature = parseFloat(tempSel.value);
            if (thinkSel.value !== '') variant.thinking = thinkSel.value;
            if (maxTokSel.value !== '') variant.max_tokens = parseInt(maxTokSel.value, 10);
            getPersistence().save('lastModelOverride', { provider: provider, model: model, variant: variant });
            closePicker();
            onSelect(provider, model, variant);
        };

        footer.appendChild(cancelBtn);
        footer.appendChild(genBtn2);
        win.appendChild(footer);

        overlay.appendChild(win);

        // Block scroll pass-through to the reviewer while the popup is open.
        overlay.addEventListener('wheel', (ev) => { ev.preventDefault(); ev.stopPropagation(); }, { passive: false });
        overlay.addEventListener('touchmove', (ev) => { ev.preventDefault(); ev.stopPropagation(); }, { passive: false });
        overlay.addEventListener('keydown', (ev) => {
            if (ev.key === 'Escape') { closePicker(); return; }
            ev.stopPropagation();
        }, true);

        // Guard every dropdown in the picker: interacting with a native
        // select (opening its popup) must not reach the backdrop handler.
        [providerSel, modelSel].forEach((sel) => {
            sel.addEventListener('click', (ev) => ev.stopPropagation());
            sel.addEventListener('mousedown', (ev) => ev.stopPropagation());
        });
        overlay.addEventListener('click', (ev) => {
            if (ev.target && ev.target.tagName === 'SELECT') return;
            if (ev.target === overlay) closePicker();
        });
        document.body.appendChild(overlay);
    }

    function renderMath(el) {
        if (typeof MathJax !== 'undefined') {
            try {
                if (typeof MathJax.typesetPromise === 'function') MathJax.typesetPromise([el]);
                else if (typeof MathJax.Hub !== 'undefined') MathJax.Hub.Queue(["Typeset", MathJax.Hub, el]);
            } catch (e) {}
        }
    }

    // Helper to ensure mathematical formulas are parsed correctly by Anki's MathJax engine.
    // Handles three cases:
    //   1. Outer \(...\) or \[...\] wrapping entire string — strip, process internals, re-wrap.
    //   2. Text already contains inline \( markers — return as-is (MathJax handles them).
    //   3. Bare LaTeX with no delimiters — wrap whole if pure-math, or wrap individual segments.
    function convertMathDelimitersToTags(text) {
        if (!text) return "";
        let processed = text.trim();

        // Normalize AI-generated dollar delimiters → standard LaTeX delimiters.
        // Do this first so all downstream logic only needs to handle \( and \[.
        // $$ ... $$ → \[ ... \]  (display math)
        processed = processed.replace(/\$\$([^$]+?)\$\$/g, '\\[$1\\]');
        // $ ... $ → \( ... \)  (inline math), avoiding currency ranges like "$5 to $10"
        // by rejecting leading/trailing whitespace and currency-like phrases starting with digits + prose.
        processed = processed.replace(/(?<!\\)\$(?!\s)([^$\n]*?\S)\$(?!\d)/g, (match, inner) => {
            if (/^\d[\d,.]*\s+[A-Za-z]/.test(inner)) return match;
            return '\\(' + inner + '\\)';
        });
        
        // Strip existing delimiters ONLY if the entire string is wrapped in them
        let hasOuterDelimiters = false;
        if (processed.startsWith('\\(') && processed.endsWith('\\)')) {
            processed = processed.substring(2, processed.length - 2);
            hasOuterDelimiters = true;
        } else if (processed.startsWith('\\[') && processed.endsWith('\\]')) {
            processed = processed.substring(2, processed.length - 2);
            hasOuterDelimiters = true;
        } else if (processed.startsWith('$$') && processed.endsWith('$$')) {
            processed = processed.substring(2, processed.length - 2);
            hasOuterDelimiters = true;
        } else if (processed.startsWith('$') && processed.endsWith('$')) {
            processed = processed.substring(1, processed.length - 1);
            hasOuterDelimiters = true;
        }

        // Process segments (e.g., split by comma or newline) to wrap bare matrices in begin/end matrix blocks
        let parts = processed.split(/(,|\n|<br\s*\/?>)/);
        let updatedParts = parts.map(part => {
            let trimmed = part.trim();
            // Match only matrix column separators (& or &amp;) but ignore HTML entities like &lt;, &gt;, &quot;, etc.
            // Match matrix column separators (unescaped '&' or '&amp;') only when acting as LaTeX matrix column delimiters.
            // A LaTeX matrix column separator is typically surrounded by math variables, numbers, backslash commands, or brackets.
            // English/Malayalam text ampersands (e.g. "AEW&C", "AEW&amp;C", "Research & Development") should be ignored.
            let hasMatrixSeparator = false;
            const ampMatch = trimmed.match(/(?:&amp;|&)/g);
            if (ampMatch) {
                // Check if the ampersand is a math matrix separator by ensuring it is NOT part of a word or common abbreviation.
                // Standard LaTeX matrix separators have math terms/numbers/delimiters on both sides, rather than letters immediately adjacent.
                const mathAmpRegex = /(?:[0-9\-+\\(\)\]\}A-Za-z\s])(?:&amp;|&)(?:\s*[0-9\-+\\(\[\{A-Za-z])/;
                // If it looks like a word boundary (e.g. AEW&C, R&D, &lt; or &gt;, or a text conjunction like "Commerce & Industry"), it is not a matrix separator.
                const isWordAmp = /(?:[A-Za-z]{2,}(?:\s*&amp;\s*|\s*&\s*)[A-Za-z]|[A-Za-z](?:\s*&amp;\s*|\s*&\s*)[A-Za-z]{2,}|&(?:lt|gt|quot|apos|nbsp);)/i.test(trimmed);
                // Prose veto: a segment containing a real word (3+ letters in
                // ANY script, LaTeX commands stripped first) is prose, not a
                // matrix row. Without this, single-letter flanks like
                // "(B&C) ക്ലാസ്സിൽ..." slipped past isWordAmp and the whole
                // sentence was typeset as \begin{matrix} — garbling every
                // combining character around the ampersand.
                const proseText = trimmed.replace(/\\[a-zA-Z]+/g, ' ');
                // \p{L} alone misses Indic scripts, whose vowel signs and
                // virama are combining marks (\p{M}) splitting words into
                // single-letter runs; count letters+marks as word chars.
                const hasProseWord = /[\p{L}\p{M}]{3,}/u.test(proseText);
                if (mathAmpRegex.test(trimmed) && !isWordAmp && !hasProseWord) {
                    hasMatrixSeparator = true;
                }
            }
            if (hasMatrixSeparator && !trimmed.includes('\\begin{')) {
                // Keep original leading/trailing whitespace
                let leading = part.match(/^\s*/)[0];
                let trailing = part.match(/\s*$/)[0];
                return leading + '\\begin{matrix}' + trimmed + '\\end{matrix}' + trailing;
            }
            return part;
        });
        processed = updatedParts.join("");

        // If outer delimiters were stripped, re-wrap the (now possibly matrix-wrapped) content
        if (hasOuterDelimiters) {
            return '\\(' + processed + '\\)';
        }

        // Case: entire string is pure math (starts with \begin{...}) — wrap it all
        if (/^[^a-z]*\\begin\{/.test(processed)) {
            return '\\(' + processed + '\\)';
        }

        // Case: text already contains inline \( or \[ delimiters — return as-is
        // (MathJax will typeset them; we must NOT add extra wrapping)
        if (/\\\(|\\\[/.test(processed)) {
            return processed;
        }

        // Case: bare LaTeX with no delimiters — auto-wrap if it contains math indicators
        const mathIndicators = /\\\b[A-Za-z]+\b|[\^\_]\{|\\int|\\sqrt|\\frac|\\sin|\\cos|\\omega|\\pi|\\lambda|\\theta|\\alpha|\\beta|\\gamma|\\delta|\\partial/;
        if (mathIndicators.test(processed)) {
            // Only wrap if it doesn't have spaces (is a single equation block)
            if (!/\s/.test(processed)) {
                return '\\(' + processed + '\\)';
            }
        }
        return processed;
    }

    function appendDeleteItem(li) {
        // innerHTML cannot preserve listeners. Canceling an inline edit must
        // restore one fresh delete node, never a dead serialized copy.
        const stale = li.querySelector('.ai-hints-del-item');
        if (stale) stale.remove();
        const delItem = document.createElement('span');
        delItem.className = 'ai-hints-del-item';
        delItem.textContent = '✕';
        delItem.title = 'Delete this ' + (li.dataset.type === 'hints' ? 'hint' : 'option');
        delItem.addEventListener('click', (event) => {
            event.preventDefault();
            event.stopPropagation();
            event.stopImmediatePropagation();
            if (li.dataset.editing === 'true') return;
            // No confirmation: this is undoable with Ctrl+Alt+Z,
            // same as an AI write or an inline edit.
            if (typeof pycmd === 'function') {
                pycmd(JSON.stringify({
                    action: "ai_hints_edit_item",
                    type: li.dataset.type,
                    index: parseInt(li.dataset.idx, 10),
                    value: ""
                }));
            }
        });
        li.appendChild(delItem);
    }

    function renderSection(parent, title, items, isCorrectFn, seed, showTitle, correctIndex, selectedOptionIdx, modelName) {
        if (!items || items.length === 0) return null;
        
        const section = document.createElement('div');
        // Add 'tex2jax_process' to bypass Anki's global 'tex2jax_ignore' card wrapper
        section.className = 'ai-hints-section tex2jax_process';
        section.style.display = 'none';

        // Header row: the section label and the Ctrl-only "+ Add" chip share one line,
        // so the chip can appear without changing the section's height.
        const head = document.createElement('div');
        head.className = showTitle ? 'ai-hints-head' : 'ai-hints-head ai-hints-head--bare';
        if (showTitle) {
            const label = document.createElement('span');
            label.className = 'ai-hints-title';
            label.textContent = title;
            head.appendChild(label);
            if (title.toLowerCase().includes('option') && modelName) {
                const modelLabel = document.createElement('span');
                modelLabel.className = 'ai-hints-model-label';
                modelLabel.textContent = modelName;
                modelLabel.title = 'Generated by ' + modelName;
                head.appendChild(modelLabel);
            }
        }
        section.appendChild(head);

        const list = document.createElement('ul');
        list.className = title.toLowerCase().includes('hint') ? 'ai-hints-hint-list' : 'ai-hints-list';
        const listItems = items.map((text, index) => {
            const li = document.createElement('li');
            li.dataset.idx = index;
            li.dataset.type = title.toLowerCase().includes('hint') ? 'hints' : 'options';
            li.dataset.rawText = text;
            li.innerHTML = convertMathDelimitersToTags(escapeHtml(text));
                
            const isCorrect = (correctIndex !== undefined && correctIndex !== null && index === correctIndex) || (isCorrectFn && isCorrectFn(text));
                
            // If this option is currently selected (or was selected on the question side)
            const isSelected = selectedOptionIdx !== undefined && selectedOptionIdx !== null && selectedOptionIdx === index;
                
            if (isSelected) {
                li.className = isCorrect ? 'ai-hints-selected-correct' : 'ai-hints-selected-wrong';
            } else if (isCorrect) {
                if (selectedOptionIdx !== undefined && selectedOptionIdx !== null) {
                    // If any option was chosen, reveal the correct one in green
                    li.className = 'ai-hints-selected-correct';
                } else {
                    // Standard correct highlight
                    li.className = 'ai-hints-correct';
                }
            }
                
            if (useGestureTransparentControls()) {
                // Tap stays local to the hint/option; swipe still passes to AnkiDroid.
                li.classList.add('tappable');
                const isOptionItem = title.toLowerCase().includes('option');
                attachTapShieldAllowSwipe(
                    li,
                    isOptionItem ? { shouldAllowTapBubble: () => isAnkiMobile() && !isAnswerSide() } : null
                );
            }

            if (title.toLowerCase().includes('option')) {
                li.addEventListener('click', (event) => {
                    // A click landing on the per-item ✕ must never start inline
                    // editing, even when Ctrl/Cmd is still held (Anki's webview
                    // can deliver a stray modifier-less click right after a fast
                    // Ctrl+click). Route it through the delete handler below.
                    if (event.target && event.target.classList &&
                        event.target.classList.contains('ai-hints-del-item')) {
                        // Let the delItem's own handler (which calls
                        // stopImmediatePropagation) do the work; never start
                        // inline editing from a click on the delete button.
                        return;
                    }
                    if (isAddonActive && (event.ctrlKey || event.metaKey)) {
                        event.preventDefault();
                        event.stopPropagation();
                        startInlineEditing(li);
                        return;
                    }
                        
                    // Ignore click if the element is currently in editing mode
                    if (li.dataset.editing === 'true') return;
                        
                    // Ignore if we are already showing answer/locked
                    if (isAnswerSide()) return;

                    // Save the selected option index in state
                    const ord = getCardOrd();
                    let cardId = window.aiHintsCurrentCard ? window.aiHintsCurrentCard.id : 'temp';
                    if (cardId === 'temp') {
                        const firstJson = document.querySelector('.ai-hints-json');
                        if (firstJson) {
                            cardId = 'h' + hashCode(firstJson.textContent);
                        } else {
                            const qa = document.getElementById('qa') || document.body;
                            cardId = 'h' + hashCode(qa.innerText || qa.textContent || '');
                        }
                    }
                    const stateKey = 'state_' + cardId + '_' + ord;
                    const persistence = getPersistence();
                    const state = persistence.get(stateKey) || {};
                    state.selectedOptionIdx = index;
                    persistence.save(stateKey, state);

                    // Reveal back side of the card immediately.
                    // AnkiMobile (iOS) has NO JavaScript API for showing the answer:
                    // calling pycmd('ans') or showAnswer() there navigates the WebView
                    // to a blank page showing the literal string "undefined". So on iOS
                    // we skip the JS reveal and let the native tap-to-reveal flip the
                    // card (the saved selection still renders on the answer side).
                    // Desktop and AnkiDroid use the platform JS APIs below as before.
                    if (!isAnkiMobile()) {
                        if (typeof pycmd === 'function') {
                            pycmd('ans');
                        } else if (typeof window.anki !== 'undefined' && typeof window.anki.showAnswer === 'function') {
                            window.anki.showAnswer();
                        } else if (typeof showAnswer === 'function') {
                            showAnswer();
                        } else {
                            // AnkiWeb exposes no JS reveal API, so simulate the user
                            // pressing the review screen's own "Show Answer" button
                            // (rendered inside #ansarea by the AnkiWeb web app).
                            const ansBtn = document.querySelector('#ansarea .btn.btn-primary.btn-lg') ||
                                document.querySelector('.btn.btn-primary.btn-lg');
                            if (ansBtn && /show answer/i.test(ansBtn.textContent || '')) {
                                ansBtn.click();
                            }
                        }
                    }
                });
            } else if (isAddonActive) {
                li.addEventListener('click', (event) => {
                    if (event.ctrlKey || event.metaKey) {
                        event.preventDefault();
                        event.stopPropagation();
                        startInlineEditing(li);
                    }
                });
            }

            // Ctrl-only ✕ that deletes this hint/option outright. An empty
            // value is already the removal signal for ai_hints_edit_item,
            // so this reuses the same handler as the inline editor rather
            // than adding a second Python path.
            if (isAddonActive) appendDeleteItem(li);
            return li;
        });
        if (title.toLowerCase().includes('option')) shuffle(listItems, seed);
        listItems.forEach(li => list.appendChild(li));
        // Ctrl+click the "+ Add" chip (on the header line, beside the label) to append
        // a new hint/option. Hidden until Ctrl/Cmd is held, so it never shows up
        // during normal review.
        if (isAddonActive) {
            const addLi = document.createElement('span');
            addLi.className = 'ai-hints-add-item';
            addLi.dataset.type = title.toLowerCase().includes('hint') ? 'hints' : 'options';
            addLi.dataset.addNew = 'true';
            addLi.textContent = '+ Add';
            addLi.addEventListener('click', (event) => {
                if (event.ctrlKey || event.metaKey) {
                    event.preventDefault();
                    event.stopPropagation();
                    startInlineEditing(addLi);
                }
            });
            head.appendChild(addLi);
        }
        section.appendChild(list);
        parent.appendChild(section);
        return section;
    }

    function decodeHtmlEntities(text) {
        const raw = (text || "").toString();
        if (typeof document !== 'undefined' && document.createElement) {
            try {
                const textarea = document.createElement('textarea');
                textarea.innerHTML = raw;
                if (textarea.value) return textarea.value;
            } catch (e) {}
        }
        return raw
            .replace(/&nbsp;/gi, ' ')
            .replace(/&amp;/gi, '&')
            .replace(/&lt;/gi, '<')
            .replace(/&gt;/gi, '>')
            .replace(/&quot;/gi, '"')
            .replace(/&#39;/gi, "'")
            .replace(/&apos;/gi, "'");
    }

    function normalizeAnswerText(value) {
        let text = decodeHtmlEntities(value)
            .replace(/<br\s*\/?>/gi, ' ')
            .replace(/<\/?(?:anki-mathjax|mjx-container|span|div|p|b|strong|em|i|u|code)[^>]*>/gi, ' ')
            .replace(/\u00a0/g, ' ')
            .replace(/[“”]/g, '"')
            .replace(/[‘’]/g, "'")
            .replace(/[−–—]/g, '-')
            // Provider option lists sometimes omit quotation marks that are
            // present around a nickname in correct_answer (e.g. Bunker Roy).
            // Quotes are presentation punctuation here, not answer content.
            .replace(/["']/g, '')
            .trim()
            .toLowerCase();

        text = text.replace(/^(?:answer|option|choice)\s*[:.)-]\s*/i, '');

        let changed = true;
        while (changed) {
            changed = false;
            const before = text;
            text = text
                .replace(/^\\\(([\s\S]*)\\\)$/g, '$1')
                .replace(/^\\\[([\s\S]*)\\\]$/g, '$1')
                .replace(/^\${1,2}([\s\S]*)\${1,2}$/g, '$1')
                .replace(/^<anki-mathjax>([\s\S]*)<\/anki-mathjax>$/i, '$1')
                .trim();
            changed = text !== before;
        }

        return text
            .replace(/\\displaystyle\b/g, '')
            .replace(/\s+/g, ' ')
            .trim();
    }

    function answersMatch(optionText, correctAnswer) {
        const option = normalizeAnswerText(optionText);
        const correct = normalizeAnswerText(correctAnswer);
        if (!option || !correct) return false;
        if (option === correct) return true;

        const compact = (s) => s.replace(/\s+/g, '');
        return compact(option) === compact(correct);
    }

    function pruneStaleJsonBlocks() {
        document.querySelectorAll('.ai-hints-json').forEach(e => {
            const inQa = document.getElementById('qa')?.contains(e);
            const isDirectBodyChild = e.parentNode === document.body;
            if (isDirectBodyChild || (document.getElementById('qa') && !inQa)) {
                e.remove();
            }
        });
    }

    function blockBelongsToCurrentCard(block, data, cardKey, cardId, ord) {
        if (!block) return true;
        if (!isAddonActive) {
            if (data) {
                const isKeyed = typeof data === 'object' && !Array.isArray(data) &&
                    !data.hints && !data.options && Object.keys(data).some(key => /^c\d+$/.test(key));
                if (isKeyed && !data[cardKey]) return false;
                if (!isKeyed && String(ord) !== '0') return false;
            }
            return true;
        }
        if (!window.aiHintsCurrentCard || cardId === 'temp') return true;

        const blockCardId = block.getAttribute ? block.getAttribute('data-ai-hints-card-id') : null;
        if (blockCardId && String(blockCardId) !== String(cardId)) return false;

        const blockOrd = block.getAttribute ? block.getAttribute('data-ai-hints-card-ord') : null;
        if (blockOrd !== null && blockOrd !== undefined && blockOrd !== '' && String(blockOrd) !== String(ord)) return false;

        const isKeyed = data && typeof data === 'object' && !Array.isArray(data) &&
            !data.hints && !data.options && Object.keys(data).some(key => /^c\d+$/.test(key));
        if (isKeyed && !data[cardKey]) return false;
        if (!blockCardId && !isKeyed && String(ord) !== '0') return false;

        return true;
    }

    function clearRenderedContainers() {
        const selector = isAddonActive ? '.ai-hints-container' : '.ai-hints-container-rendered';
        document.querySelectorAll(selector).forEach(e => e.remove());
    }

    function resetJsonRenderMarkers() {
        document.querySelectorAll('.ai-hints-json').forEach(e => delete e.dataset.aiHintsRendered);
    }

    function pruneForeignJsonBlocks(cardId, ord) {
        if (!isAddonActive || !window.aiHintsCurrentCard || cardId === 'temp') return;
        document.querySelectorAll('.ai-hints-json').forEach(block => {
            const blockCardId = block.getAttribute ? block.getAttribute('data-ai-hints-card-id') : null;
            const blockOrd = block.getAttribute ? block.getAttribute('data-ai-hints-card-ord') : null;
            const idMismatch = blockCardId && String(blockCardId) !== String(cardId);
            const ordMismatch = blockOrd !== null && blockOrd !== undefined && blockOrd !== '' && String(blockOrd) !== String(ord);
            if (idMismatch || ordMismatch) block.remove();
        });
    }

    function isAiHintsNode(node) {
        if (!node || node.nodeType !== 1) return false;
        const tag = node.tagName;
        if (tag === 'AI-HINTS' || tag === 'SCRIPT' || tag === 'STYLE') return true;
        return !!(node.classList && (
            node.classList.contains('ai-hints-json') ||
            node.classList.contains('ai-hints-container') ||
            node.classList.contains('ai-hints-container-rendered')
        ));
    }

    function isIgnorablePlacementNode(node) {
        if (!node) return true;
        if (node.nodeType === 3 || node.nodeType === 8) return !/\S/.test(node.textContent || "");
        if (node.nodeType !== undefined && node.nodeType !== 1) return true;
        return isAiHintsNode(node);
    }

    function hasMeaningfulSiblingAfter(node) {
        let cursor = node ? node.nextSibling : null;
        while (cursor) {
            if (!isIgnorablePlacementNode(cursor)) return true;
            cursor = cursor.nextSibling;
        }
        return false;
    }

    function isTrailingFallbackAnchor(node) {
        return !!(node && node.parentNode && !hasMeaningfulSiblingAfter(node));
    }

    function isInlineContinuation(node) {
        if (!node || node.nodeType !== 1) return false;
        return /^(A|ABBR|B|BDI|BDO|CITE|CODE|EM|I|KBD|MARK|MJX-CONTAINER|Q|S|SAMP|SMALL|SPAN|STRONG|SUB|SUP|TIME|U|VAR|ANKI-MATHJAX)$/.test(node.tagName);
    }

    function topLevelChildWithin(node, root) {
        let current = node;
        while (current && current.parentNode && current.parentNode !== root && current.parentNode !== document.body) {
            current = current.parentNode;
        }
        return current;
    }

    function findClozeBetweenPoint(qa) {
        const root = qa || document.body;
        const clozes = root && root.querySelectorAll ? root.querySelectorAll('.cloze') : document.querySelectorAll('.cloze');
        if (!clozes || clozes.length === 0) return null;

        const anchor = topLevelChildWithin(clozes[clozes.length - 1], root);
        if (!anchor || !anchor.parentNode) return null;

        let cursor = anchor.nextSibling;
        while (cursor) {
            if (isIgnorablePlacementNode(cursor)) {
                cursor = cursor.nextSibling;
                continue;
            }
            if (cursor.nodeType === 1 && cursor.tagName === 'BR') {
                return { parent: cursor.parentNode, before: cursor.nextSibling };
            }
            if (cursor.nodeType === 1 && !isInlineContinuation(cursor)) {
                return { parent: cursor.parentNode, before: cursor };
            }
            cursor = cursor.nextSibling;
        }

        return { parent: anchor.parentNode, before: anchor.nextSibling };
    }

    function findGenericBetweenPoint(qa) {
        const root = qa || document.body;
        const nodes = root ? Array.from(root.childNodes || root.children || []) : [];
        for (const node of nodes) {
            if (node.nodeType === 1 && node.tagName === 'BR' && hasMeaningfulSiblingAfter(node)) {
                return { parent: node.parentNode, before: node.nextSibling };
            }
        }
        return null;
    }

    function insertAtPoint(container, point) {
        if (!point || !point.parent) return false;
        point.parent.insertBefore(container, point.before || null);
        return true;
    }

    function findAnswerBetweenPoint(block, qa) {
        const hr = document.getElementById('answer') || document.querySelector('hr');
        if (hr && hr.parentNode) return { parent: hr.parentNode, before: hr.nextSibling };

        if (block && block.parentNode && !isTrailingFallbackAnchor(block)) {
            return { parent: block.parentNode, before: block.nextSibling };
        }

        return findClozeBetweenPoint(qa) || findGenericBetweenPoint(qa);
    }

    function retryInitForCard(cardId, ord) {
        if (!isAddonActive) return false;
        const key = String(cardId) + '_' + String(ord);
        window.aiHintsRetryState = window.aiHintsRetryState || {};
        const attempts = window.aiHintsRetryState[key] || 0;
        if (attempts >= 8) return false;
        window.aiHintsRetryState[key] = attempts + 1;
        setTimeout(() => {
            const currentId = window.aiHintsCurrentCard ? window.aiHintsCurrentCard.id : 'temp';
            const currentOrd = getCardOrd();
            if (String(currentId) === String(cardId) && String(currentOrd) === String(ord)) {
                init();
            }
        }, 75);
        return true;
    }

    function isEditableFocused() {
        const a = document.activeElement;
        return !!(a && (
            a.isContentEditable ||
            a.tagName === 'INPUT' ||
            a.tagName === 'TEXTAREA'
        ));
    }

    // A render requested while an editable element is focused (inline
    // editor, or AnkiDroid returning focus to the reviewer after editing
    // the card) used to be dropped on the floor: aiHintsSetup had already
    // removed the visible container and recorded the setup key, so nothing
    // re-rendered the hints UI until the next card transition (tapping
    // Answer was what "released" the card). Defer instead: remember the
    // latest requested render and run it once focus leaves the editable
    // element. A single poller serves all deferred requests; newer ones
    // simply replace the pending callback.
    function deferInitUntilEditableClears(run) {
        window.aiHintsDeferredInit = run;
        if (window.aiHintsDeferredInitTimer) return;
        const poll = () => {
            window.aiHintsDeferredInitTimer = null;
            const pending = window.aiHintsDeferredInit;
            if (!pending) return;
            if (isEditableFocused()) {
                window.aiHintsDeferredInitTimer = setTimeout(poll, 50);
                return;
            }
            window.aiHintsDeferredInit = null;
            pending();
        };
        window.aiHintsDeferredInitTimer = setTimeout(poll, 50);
    }

    // 3. Main Init
    function initInternal(manualData, isManualAction, authoritative) {
        // manualData presence indicates an update from Python after generation.
        // authoritative means Python already validated the note/cache for this
        // exact card, so raw .ai-hints-json blocks in the DOM must NOT be used
        // as a fallback. This is what prevents a stale cN entry from a removed
        // or edited cloze from being rendered as if it belonged to this card.
        const hasOverrideData = !!manualData;
        const hasAuthoritativeData = authoritative === true;
        
        pruneStaleJsonBlocks();
        
        // COMPATIBILITY: Don't re-render if user is currently editing a field.
        // Defer rather than drop: the render runs as soon as focus leaves the
        // editable element, instead of waiting for a card transition.
        if (!hasOverrideData && isEditableFocused()) {
            deferInitUntilEditableClears(() => init(manualData, isManualAction, authoritative));
            return false;
        }

        const ord = getCardOrd();
        let cardId = window.aiHintsCurrentCard ? window.aiHintsCurrentCard.id : 'temp';
        if (cardId === 'temp') {
            const firstJson = document.querySelector('.ai-hints-json');
            if (firstJson) {
                cardId = 'h' + hashCode(firstJson.textContent);
            } else {
                const qa = document.getElementById('qa') || document.body;
                cardId = 'h' + hashCode(qa.innerText || qa.textContent || '');
            }
        }
        const cardKey = 'c' + (ord + 1);
        const onAnswer = isAnswerSide();

        // Check if we already have a container rendered for this card and state
        // to avoid unnecessary clearing which causes flicker.
        const existingContainer = document.querySelector('.ai-hints-container-rendered');
        const sameCard = existingContainer && 
                        existingContainer.getAttribute('data-ai-hints-card-id') === String(cardId) &&
                        existingContainer.getAttribute('data-ai-hints-card-ord') === String(ord);
        
        // If we are already rendered and this is not a manual override, we might be able to bail early.
        // Authoritative empty state must bypass this so a container rendered
        // from a stale raw block is cleared and replaced with the empty state.
        if (!hasAuthoritativeData && !hasOverrideData && sameCard && window.aiHintsLastAnswerState === onAnswer) {
            // Further check: do we have new JSON blocks that need rendering?
            const unrenderedBlocks = Array.from(document.querySelectorAll('.ai-hints-json')).filter(block => {
                try {
                    if (block.dataset.aiHintsRendered) return false;
                    const blockData = JSON.parse(block.textContent);
                    return blockBelongsToCurrentCard(block, blockData, cardKey, cardId, ord);
                } catch (e) { return false; }
            });
            
            if (unrenderedBlocks.length === 0) {
                // Already rendered for this card/state and no new data blocks found.
                return;
            }
        }

        // Remove every visible hints container before scanning data so stale buttons cannot flash or be scraped.
        clearRenderedContainers();

        resetJsonRenderMarkers();
        pruneForeignJsonBlocks(cardId, ord);

        const jsonBlocks = document.querySelectorAll('.ai-hints-json');
        const containers = document.querySelectorAll('.ai-hints-container');
        
        // Configuration
        const uiCfg = window.aiHintsUiConfig || {};
        const mobileCfg = window.aiHintsMobileConfig || {};

        // Effective auto-show defaults. On desktop they come from the Python
        // uiConfig; on mobile (no Python) they come from aiHintsMobileConfig so
        // that AnkiDroid/AnkiMobile respect the same card-load and back-side
        // auto-show defaults.
        const autoShow = {
            hints: isAddonActive ? !!uiCfg.auto_show_hints : !!mobileCfg.autoShowHints,
            options: isAddonActive ? !!uiCfg.auto_show_options : !!mobileCfg.autoShowOptions,
            hintsAnswer: isAddonActive ? !!uiCfg.auto_show_hints_answer : !!mobileCfg.autoShowHintsAnswer,
            optionsAnswer: isAddonActive ? !!uiCfg.auto_show_options_answer : !!mobileCfg.autoShowOptionsAnswer
        };

        // If no data blocks and no containers, and not in active addon mode, we still need to potentially 
        // show the "Generate" button if that's enabled, or check for HTML containers.
        // Standalone mobile/AnkiWeb cards still render the three default
        // controls when no add-on bridge or JSON block is present. The hints,
        // options and JSON views remain empty until card data is available.

        // Always hide original static containers from the page when rendering the interactive UI
        containers.forEach(c => {
            if (!c.classList.contains('ai-hints-container-rendered')) {
                c.style.display = 'none';
            }
        });

        // Keep compact icon-only controls on standalone mobile and Android
        // Companion screens while preserving desktop Anki text labels.
        const isCompanion = isCompanionMode();
        const useEmojis = shouldUseEmojis();
        const gestureTransparent = useGestureTransparentControls();
        const showExtra = isAddonActive || mobileCfg.showExtraButtons || onAnswer;

        const labels = {
            generate: useEmojis ? "✨" : ((isAddonActive && !manualData) ? "Generate AI Hints" : "Regenerate"),
            hints: useEmojis ? "💡" : "Show Hints",
            options: useEmojis ? "🎯" : "Show Options",
            refresh: useEmojis ? "🔄" : "Refresh",
            json: useEmojis ? "📝" : "JSON",
            clear: useEmojis ? "🗑️" : "Clear",
            skip: useEmojis ? "⏭️" : "Skip AI",
            hideHints: useEmojis ? "💡" : "Hide Hints",
            hideOptions: useEmojis ? "🎯" : "Hide Options"
        };

        if (!document.getElementById('ai-hints-unified-styles')) {
            const s = document.createElement('style');
            s.id = 'ai-hints-unified-styles';
            let finalStyles = STYLES;
            if (uiCfg && typeof uiCfg.hints_font_size === 'string' &&
                /^\d+(?:\.\d+)?(?:px|em|rem|%|pt)$/i.test(uiCfg.hints_font_size.trim())) {
                finalStyles += `\n.ai-hints-container { font-size: ${uiCfg.hints_font_size.trim()} !important; }`;
            }
            s.textContent = finalStyles;
            document.head.appendChild(s);
        }

        const stateKey = 'state_' + cardId + '_' + ord;
        const persistence = getPersistence();
        const savedState = persistence.get(stateKey);
        
        // Detect a genuinely fresh card show. review_token increments on every
        // new question display (including the same card reappearing via relearn
        // within the current review session), so a token change means we must
        // reset to the auto-show defaults instead of blindly reusing the previous
        // expanded/collapsed state from the last time this card was shown.
        const tokenChanged = (uiCfg.review_token !== undefined &&
                              window.aiHintsLastReviewToken !== undefined &&
                              window.aiHintsLastReviewToken !== uiCfg.review_token);
        window.aiHintsLastReviewToken = uiCfg.review_token;

        // Track if this is a 'Fresh' card show by checking if the ID/Ord changed 
        // since the last time init() was called in this WebView session.
        // This is transient and NOT in persistence, so it resets when card changes.
        const isFreshCardShow = tokenChanged ||
                                (window.aiHintsLastInitCardId !== String(cardId) || 
                                 window.aiHintsLastInitOrd !== String(ord));
        window.aiHintsLastInitCardId = String(cardId);
        window.aiHintsLastInitOrd = String(ord);

        const isFirstLoad = !savedState;

        let state = savedState || { 
            hints: false, 
            options: false, 
            seed: Math.floor(Math.random() * 1000000), 
            cleared: false, 
            showJson: false 
        };

        // Apply auto-show defaults on the first load AND whenever the card is
        // shown freshly again (e.g. relearn in the same review session), so it
        // does not follow the previous back-side expanded state. The JSON panel
        // is also collapsed on a fresh show so it cannot stay open from a prior
        // review of the same card in this session.
        if (isFirstLoad || isFreshCardShow) {
            state.hints = autoShow.hints;
            state.options = autoShow.options;
            state.showJson = false;
        }

        if (!onAnswer) {
            // Generate a NEW seed if:
            // 1. We just arrived at this card from a different one (isFreshCardShow).
            // 2. This is the very first time we see this card in persistence (isFirstLoad).
            // 3. The user explicitly clicked "Regenerate" (isManualAction).
            // This ensures re-shows in the same session get fresh randomization, 
            // while preventing 'jumping' during background pushes on the same card view.
            if (isFreshCardShow || isFirstLoad || isManualAction === true) {
                state.seed = Math.floor(Math.random() * 1000000);
                state.selectedOptionIdx = null;
            }
            persistence.save(stateKey, state);
        }

        if (state.cleared && !isAddonActive) {
            // If cleared in this session, ensure static boxes remain hidden and return
            containers.forEach(c => c.style.display = 'none');
            return;
        }

        // Auto-reveal logic
        if (isManualAction === true) {
            if (uiCfg.manual_show_hints) state.hints = true;
            if (uiCfg.manual_show_options) state.options = true;
            persistence.save(stateKey, state);
        } else if (isManualAction === false) {
            if (autoShow.hints) state.hints = true;
            if (autoShow.options) state.options = true;
            persistence.save(stateKey, state);
        } else if (isFirstLoad) {
            if (autoShow.hints) state.hints = true;
            if (autoShow.options) state.options = true;
            persistence.save(stateKey, state);
        }

        // Back/answer side: controlled by the dedicated back-side auto-show
        // config. Each of hints/options is shown only if its back-side setting
        // is enabled; both can be turned off independently of card load.
        if (onAnswer) {
            state.hints = autoShow.hintsAnswer;
            state.options = autoShow.optionsAnswer;
        }

        // Process existing blocks or containers. When Python supplied
        // authoritative data (even explicit null for "no valid data"), never
        // scan the DOM for a fallback payload: the raw note block may contain a
        // stale cN entry left behind by an external cloze edit.
        let targetBlocks;
        if (manualData || hasAuthoritativeData) {
            targetBlocks = [null];
        } else {
            targetBlocks = Array.from(jsonBlocks).filter(block => {
                try {
                    const blockData = JSON.parse(block.textContent);
                    if (blockBelongsToCurrentCard(block, blockData, cardKey, cardId, ord)) return true;
                } catch (e) {}
                return false;
            });
        }

        // Mobile Fallback: If no JSON blocks were found but we have HTML containers, treat them as targets
        if (targetBlocks.length === 0 && !isAddonActive && containers.length > 0) {
            targetBlocks = Array.from(containers).filter(c => {
                // Skip if it's already one we rendered
                if (c.classList.contains('ai-hints-container-rendered')) return false;
                // Check if it belongs to this card (if it has the attributes)
                return blockBelongsToCurrentCard(c, null, cardKey, cardId, ord);
            });
        }

        if (targetBlocks.length === 0 && isAddonActive) {
            if (!hasOverrideData && jsonBlocks.length > 0) {
                if (retryInitForCard(cardId, ord)) return;
            }
            targetBlocks = [null];
        } else if (isAddonActive && targetBlocks.length > 1) targetBlocks = targetBlocks.slice(0, 1);

        if (targetBlocks.length === 0 && !isAddonActive && !hasOverrideData && jsonBlocks.length === 0 && containers.length === 0) {
            targetBlocks = [null];
        }

        // Ensure we clear every placeholder (e.g., {{FrontSide}} + back-side anchors on answer side)
        if (typeof document.querySelectorAll === 'function') {
            document.querySelectorAll('ai-hints').forEach(p => { p.innerHTML = ''; });
        } else {
            const placeholder = document.querySelector('ai-hints');
            if (placeholder) placeholder.innerHTML = '';
        }

        targetBlocks.forEach(block => {
            if (block && block.dataset.aiHintsRendered) return;
            try {
                let data = manualData;
                if (!data && block) {
                    if (block.classList.contains('ai-hints-json')) {
                        data = JSON.parse(block.textContent);
                        const isKeyed = data && typeof data === 'object' && !Array.isArray(data) &&
                            !data.hints && !data.options && Object.keys(data).some(key => /^c\d+$/.test(key));
                        if (isKeyed) {
                            data = data[cardKey] || null;
                        }
                    } else if (block.classList.contains('ai-hints-container')) {
                        // Scraping fallback for HTML-only containers
                        data = { hints: [], options: [] };
                        // Exclude the Ctrl-only "+ Add" affordance rows.
                        block.querySelectorAll('.ai-hints-hint-list li:not(.ai-hints-add-item)').forEach(li => data.hints.push(scrapeItemHtml(li)));
                        block.querySelectorAll('.ai-hints-list li:not(.ai-hints-add-item)').forEach(li => data.options.push(scrapeItemHtml(li)));
                        // Hide the original static block so we can replace it with our interactive one
                        block.style.display = 'none';
                    }
                }
                const generatedModel = data && typeof data._model === 'string' ? data._model.trim() : '';
                
                // Track this setup to prevent redundant calls from Python
                window.aiHintsLastSetupKey = JSON.stringify({ 
                    card: { id: String(cardId), ord: ord }, 
                    hints: data || null,
                    authoritative: hasAuthoritativeData
                });
                window.aiHintsLastAnswerState = onAnswer;

                const hasContent = data && (data.hints || data.options);
                const container = document.createElement('div');
                container.className = 'ai-hints-container ai-hints-container-rendered';
                // AnkiDroid treats any contentEditable attribute, including
                // "false", as an interactive gesture target. Keep this
                // protection on desktop, but omit it on mobile (both standalone
                // and Companion) so swipes pass through hints and options.
                if (!gestureTransparent) container.setAttribute('contenteditable', 'false');
                container.setAttribute('data-ai-hints-card-id', String(cardId));
                if (ord !== undefined && ord !== null) container.setAttribute('data-ai-hints-card-ord', String(ord));
                if (hasAuthoritativeData) {
                    // Marker lets aiHintsSetup distinguish a correct
                    // authoritative-empty container from a stale one that was
                    // rendered from a raw note block.
                    container.setAttribute('data-ai-hints-authoritative', manualData ? 'data' : 'empty');
                }
                
                const btnBox = document.createElement('div');
                btnBox.className = useEmojis ? 'ai-hints-btn-box ai-hints-btn-box-compact' : 'ai-hints-btn-box';
                container.appendChild(btnBox);

                // AnkiDroid ignores gestures that start on BUTTON elements or on
                // elements with an onclick property. Use gesture-transparent
                // controls on mobile (both standalone and Companion) while
                // retaining native buttons on desktop. The 'tappable' class
                // tells AnkiDroid's new reviewer (and AnkiMobile) to pass taps
                // through to the control so the tap triggers its action instead
                // of a reviewer tap gesture, while swipes starting on the
                // control still register as reviewer swipe gestures.
                const createControl = () => {
                    const control = document.createElement(gestureTransparent ? 'div' : 'button');
                    control.className = gestureTransparent ? 'ai-hints-btn tappable' : 'ai-hints-btn';
                    if (gestureTransparent) {
                        control.setAttribute('role', 'button');
                        control.setAttribute('tabindex', '0');
                        attachTapShieldAllowSwipe(control);
                    }
                    return control;
                };
                const setControlHandler = (control, handler) => {
                    if (gestureTransparent) control.addEventListener('click', handler);
                    else control.onclick = handler;
                };

                const contentBox = document.createElement('div');
                contentBox.className = 'ai-hints-content-box';
                container.appendChild(contentBox);

                const showTitles = data && data.hints && data.hints.length > 0 && data.options && data.options.length > 0;
                const correctIndex = (
                    onAnswer &&
                    data &&
                    data.correct_answer &&
                    data.options &&
                    data.options.length > 0 &&
                    answersMatch(data.options[0], data.correct_answer)
                ) ? 0 : null;

                // Section order: hints first by default; options first when
                // configured (desktop uiConfig or mobile aiHintsMobileConfig).
                const optionsFirst = !!(isAddonActive ? uiCfg.options_before_hints : mobileCfg.optionsBeforeHints);
                let hSection = null;
                let oSection = null;
                if (optionsFirst) {
                    oSection = renderSection(contentBox, "Options:", (data ? data.options : []), (txt) => 
                        onAnswer && data.correct_answer && answersMatch(txt, data.correct_answer),
                        state.seed, showTitles, correctIndex, state.selectedOptionIdx, generatedModel
                    );
                    hSection = renderSection(contentBox, "Hints:", (data ? data.hints : []), null, 0, showTitles);
                } else {
                    hSection = renderSection(contentBox, "Hints:", (data ? data.hints : []), null, 0, showTitles);
                    oSection = renderSection(contentBox, "Options:", (data ? data.options : []), (txt) => 
                        onAnswer && data.correct_answer && answersMatch(txt, data.correct_answer),
                        state.seed, showTitles, correctIndex, state.selectedOptionIdx, generatedModel
                    );
                }

                const updateVisibility = () => {
                    // Only show the box/background when at least one section actually
                    // exists AND is expanded. This prevents an empty highlighted box
                    // when, e.g., only hints were generated but state.options is true
                    // on the answer side (options section is null).
                    // Skipped cards always render their message, so keep the box open.
                    const anyVisible = !!data?._skipped || (hSection && state.hints) || (oSection && state.options);
                    contentBox.className = anyVisible ? 'ai-hints-content-box ai-hints-content-active' : 'ai-hints-content-box';
                    if (hSection) hSection.style.display = state.hints ? 'block' : 'none';
                    if (oSection) oSection.style.display = state.options ? 'block' : 'none';
                };

                // Desktop & Companion: Generate Button
                if (isAddonActive) {
                    const genBtn = createControl();
                    genBtn.dataset.aiHintsAction = 'generate';
                    genBtn.textContent = hasContent ? (useEmojis ? "✨" : "Regenerate") : labels.generate;
                    genBtn.title = hasContent ? "Regenerate AI hints" : "Generate AI hints";
                    genBtn.setAttribute('aria-label', genBtn.title);
                    // Resting label, used to restore the button after a failed/offline
                    // attempt. The click handler overwrites textContent with the
                    // optimistic "Generating..." label, so capturing it later is wrong.
                    genBtn.dataset.restLabel = genBtn.textContent;

                    // If both hints and options generation are disabled, generation
                    // is fully off: disable the button and never show its animation.
                    const generationEnabled = uiCfg.generation_enabled !== false;
                    if (!generationEnabled) {
                        setControlDisabled(genBtn, true);
                        genBtn.title = "AI generation is disabled — enable hints or options in Settings.";
                    }

                    if (generationEnabled && uiCfg.is_lingering) {
                        genBtn.textContent = useEmojis ? "⏳" : "⏳ Waiting for higher-priority model… (Stop)";
                        setControlDisabled(genBtn, false);
                        genBtn.title = "Click to stop generation";
                        genBtn.classList.add('ai-hints-btn-lingering');
                    } else if (generationEnabled && uiCfg.is_generating) {
                        genBtn.textContent = useEmojis ? "✨" : "✨ Generating... (Stop)";
                        setControlDisabled(genBtn, false);
                        genBtn.title = "Click to stop generation";
                        genBtn.classList.add('ai-hints-btn-generating');
                    } else if (uiCfg.is_pregenerating) {
                        // Background pre-gen active for another card
                        genBtn.classList.add('ai-hints-btn-pregenerating');
                        genBtn.title = "Background pre-generation active...";
                    }

                    // On touch, a long press opens the model picker. Keep this
                    // gesture local to Generate: the bridge's generic long-press
                    // handler synthesizes Ctrl-clicks for inline text editing.
                    let modelPickerHoldTimer = null;
                    let modelPickerHoldTriggered = false;
                    const generateWithSelectedModel = (provider, model, variant) => {
                        genBtn.classList.add('ai-hints-btn-generating');
                        genBtn.textContent = useEmojis ? '✨' : '✨ Generating... (Stop)';
                        genBtn.title = 'Click to stop generation';
                        if (typeof pycmd === 'function') {
                            const payload = {action: 'ai_hints_generate_override', provider, model};
                            if (variant && Object.keys(variant).length) payload.variant = variant;
                            pycmd(JSON.stringify(payload));
                        }
                    };
                    const startModelPickerHold = (event) => {
                        if (event.type === 'pointerdown') {
                            if (event.pointerType === 'mouse') return;
                        }
                        if (modelPickerHoldTimer !== null) clearTimeout(modelPickerHoldTimer);
                        modelPickerHoldTriggered = false;
                        modelPickerHoldTimer = setTimeout(() => {
                            modelPickerHoldTimer = null;
                            modelPickerHoldTriggered = true;
                            openModelPicker(generateWithSelectedModel);
                        }, 500);
                    };
                    const cancelModelPickerHold = () => {
                        if (modelPickerHoldTimer !== null) clearTimeout(modelPickerHoldTimer);
                        modelPickerHoldTimer = null;
                    };
                    genBtn.addEventListener('pointerdown', startModelPickerHold, true);
                    genBtn.addEventListener('pointerup', cancelModelPickerHold, true);
                    genBtn.addEventListener('pointercancel', cancelModelPickerHold, true);
                    genBtn.addEventListener('pointerleave', cancelModelPickerHold, true);
                    const openModelPickerForTouch = () => {
                        if (modelPickerHoldTriggered) return;
                        modelPickerHoldTriggered = true;
                        setTimeout(() => { modelPickerHoldTriggered = false; }, 600);
                        openModelPicker(generateWithSelectedModel);
                    };
                    genBtn.addEventListener('click', (event) => {
                        if (modelPickerHoldTriggered) {
                            modelPickerHoldTriggered = false;
                            event.preventDefault();
                            event.stopImmediatePropagation();
                            return;
                        }
                    }, true);
                    genBtn.addEventListener('touchstart', (event) => {
                        if (!event.touches || event.touches.length !== 1) return;
                        if (modelPickerHoldTimer !== null) clearTimeout(modelPickerHoldTimer);
                        modelPickerHoldTriggered = false;
                        modelPickerHoldTimer = setTimeout(() => {
                            modelPickerHoldTimer = null;
                            openModelPickerForTouch();
                        }, 500);
                    }, {passive: true, capture: true});
                    genBtn.addEventListener('touchmove', cancelModelPickerHold, {passive: true, capture: true});
                    genBtn.addEventListener('touchend', cancelModelPickerHold, {passive: true, capture: true});
                    genBtn.addEventListener('touchcancel', cancelModelPickerHold, {passive: true, capture: true});
                    genBtn.addEventListener('contextmenu', (event) => {
                        event.preventDefault();
                        cancelModelPickerHold();
                        openModelPickerForTouch();
                    });
                    
                    setControlHandler(genBtn, (e) => {
                        if (e) { e.stopPropagation(); e.preventDefault(); }
                        if (genBtn.disabled || genBtn.getAttribute('aria-disabled') === 'true') return;
                        if (genBtn.classList.contains('ai-hints-btn-generating') || genBtn.classList.contains('ai-hints-btn-lingering')) {
                            setControlDisabled(genBtn, true);
                            genBtn.textContent = useEmojis ? "⏹️" : "Stopping...";
                            if (typeof pycmd === 'function') pycmd('ai_hints_cancel');
                        } else if (e && e.altKey) {
                            openModelPicker((provider, model, variant) => {
                                setControlDisabled(genBtn, false);
                                genBtn.textContent = useEmojis ? "✨" : "✨ Generating... (Stop)";
                                genBtn.title = "Click to stop generation";
                                genBtn.classList.remove('ai-hints-btn-pregenerating');
                                genBtn.classList.add('ai-hints-btn-generating');
                                if (typeof pycmd === 'function') {
                                    const payload = {action: 'ai_hints_generate_override', provider: provider, model: model};
                                    if (variant && Object.keys(variant).length) payload.variant = variant;
                                    pycmd(JSON.stringify(payload));
                                }
                            });
                        } else {
                            setControlDisabled(genBtn, false);
                            genBtn.textContent = useEmojis ? "✨" : "✨ Generating... (Stop)";
                            genBtn.title = "Click to stop generation";
                            // Switch to foreground style immediately
                            genBtn.classList.remove('ai-hints-btn-pregenerating');
                            genBtn.classList.add('ai-hints-btn-generating');
                            if (typeof pycmd === 'function') pycmd('ai_hints_generate');
                        }
                    });
                    btnBox.appendChild(genBtn);

                    // Skip Button (only if not already generated or skipped)
                    if (!hasContent && !data?._skipped) {
                        const skipBtn = createControl();
                        skipBtn.dataset.aiHintsAction = 'skip';
                        skipBtn.textContent = labels.skip;
                        skipBtn.title = "Skip AI generation for this card permanently";
                        skipBtn.setAttribute('aria-label', skipBtn.title);
                        setControlHandler(skipBtn, (e) => {
                            if (e) { e.stopPropagation(); e.preventDefault(); }
                            if (confirm("Skip AI generation for this card? This will add an empty marker to prevent auto-generation.")) {
                                pycmd('ai_hints_skip');
                            }
                        });
                        btnBox.appendChild(skipBtn);
                    }
                }

                const saveState = () => {
                    persistence.save(stateKey, state);
                };

                if (data?._skipped) {
                    const msg = document.createElement('div');
                    msg.style.padding = '8px';
                    msg.style.fontSize = '12px';
                    msg.style.opacity = '0.6';
                    msg.style.fontStyle = 'italic';
                    msg.textContent = "AI generation skipped.";
                    contentBox.appendChild(msg);
                    contentBox.className = 'ai-hints-content-box ai-hints-content-active';
                }

                const hasWarning = data && Array.isArray(data.hints) && data.hints.some(h => h && (h.includes('⚠️') || h.includes('⚠')));

                if (hasContent) {
                    const addHintsBtn = hSection ? () => {
                        const btn = createControl();
                        btn.dataset.aiHintsAction = 'toggle-hints';
                        if (hasWarning) {
                            btn.classList.add('ai-hints-btn-warning');
                        }
                        const getHintsBtnText = (visible) => {
                            let txt = visible ? labels.hideHints : labels.hints;
                            if (hasWarning) {
                                txt = '⚠️ ' + txt;
                            }
                            return txt;
                        };
                        btn.textContent = getHintsBtnText(state.hints);
                        setControlHandler(btn, (e) => {
                            if (e) { e.stopPropagation(); e.preventDefault(); }
                            state.hints = !state.hints;
                            btn.textContent = getHintsBtnText(state.hints);
                            updateVisibility();
                            if (state.hints) renderMath(hSection);
                            saveState();
                        });
                        btnBox.appendChild(btn);
                    } : null;

                    const addOptionsBtn = oSection ? () => {
                        const btn = createControl();
                        btn.dataset.aiHintsAction = 'toggle-options';
                        btn.textContent = state.options ? labels.hideOptions : labels.options;
                        setControlHandler(btn, (e) => {
                            if (e) { e.stopPropagation(); e.preventDefault(); }
                            state.options = !state.options;
                            btn.textContent = state.options ? labels.hideOptions : labels.options;
                            updateVisibility();
                            if (state.options) renderMath(oSection);
                            saveState();
                        });
                        btnBox.appendChild(btn);
                    } : null;

                    // Toggle buttons follow the same order as the sections.
                    if (optionsFirst) {
                        if (addOptionsBtn) addOptionsBtn();
                        if (addHintsBtn) addHintsBtn();
                    } else {
                        if (addHintsBtn) addHintsBtn();
                        if (addOptionsBtn) addOptionsBtn();
                    }

                    updateVisibility();
                    if (state.hints && hSection) renderMath(hSection);
                    if (state.options && oSection) renderMath(oSection);
                    if (hasOverrideData) saveState();
                } else if (!isAddonActive && !data?._skipped) {
                    // Before the Companion bridge existed, standalone templates
                    // always showed these controls. Keep them visible on
                    // AnkiDroid/AnkiWeb even when no bridge supplied card data.
                    const addUnavailableControl = (action, label, title) => {
                        const btn = createControl();
                        btn.dataset.aiHintsAction = action;
                        btn.textContent = label;
                        btn.title = title;
                        setControlHandler(btn, (event) => {
                            if (event) { event.stopPropagation(); event.preventDefault(); }
                            if (typeof window.ankiShowToast === 'function') {
                                window.ankiShowToast('AI-Hints card data is not available. Sync the note with AI-Hints first.');
                            }
                        });
                        btnBox.appendChild(btn);
                    };
                    addUnavailableControl('toggle-hints', labels.hints, 'No hints are available for this card');
                    addUnavailableControl('toggle-options', labels.options, 'No options are available for this card');
                }

                // Clear stays available for existing/skipped data even when this
                // cloze currently has no renderable hints/options. It can also
                // remove a stale marker left by an earlier transient missing-cloze
                // observation.
                if (isAddonActive && data) {
                    const clrBtn = createControl();
                    clrBtn.dataset.aiHintsAction = 'clear';
                    clrBtn.textContent = labels.clear;
                    clrBtn.title = "Permanently clear hints from this card";
                    setControlHandler(clrBtn, (e) => {
                        if (e) { e.stopPropagation(); e.preventDefault(); }
                        if (confirm("Permanently delete hints from this card?")) pycmd('ai_hints_clear');
                    });
                    btnBox.appendChild(clrBtn);
                }

                if (showExtra && !(data?._skipped && !isAddonActive)) {
                    const refBtn = createControl();
                    refBtn.dataset.aiHintsAction = 'refresh';
                    refBtn.textContent = labels.refresh;
                    setControlHandler(refBtn, (e) => {
                        if (e) { e.stopPropagation(); e.preventDefault(); }
                        if (isAddonActive) {
                            if (typeof pycmd === 'function') pycmd('ai_hints_refresh');
                        } else {
                            container.remove();
                            if (block) delete block.dataset.aiHintsRendered;
                            state.seed = Date.now();
                            persistence.save(stateKey, state);
                            init();
                        }
                    });
                    btnBox.appendChild(refBtn);
                }

                // Show JSON button: always available whenever there is card data, including on
                // mobile (AnkiDroid/AnkiMobile) where the Python addon is not active and the
                // extra-buttons toggle may be off.
                if (state.showJson && data) {
                    const view = document.createElement('pre');
                    view.className = 'ai-hints-json-view';
                    view.textContent = JSON.stringify(data, null, 2);
                    container.appendChild(view);
                }

                // Show JSON button: always available on mobile, even if a standalone
                // card currently has no parsed JSON block.
                if (!isAddonActive && !data && !data?._skipped) {
                    const jsonBtn = createControl();
                    jsonBtn.dataset.aiHintsAction = 'show-json';
                    jsonBtn.textContent = labels.json;
                    jsonBtn.title = 'No JSON data is available for this card';
                    setControlHandler(jsonBtn, (event) => {
                        if (event) { event.stopPropagation(); event.preventDefault(); }
                        if (typeof window.ankiShowToast === 'function') {
                            window.ankiShowToast('AI-Hints card data is not available. Sync the note with AI-Hints first.');
                        }
                    });
                    btnBox.appendChild(jsonBtn);
                } else if (data && !(data?._skipped && !isAddonActive)) {
                    const jsonBtn = createControl();
                    jsonBtn.dataset.aiHintsAction = 'show-json';
                    jsonBtn.textContent = labels.json;
                    jsonBtn.title = "Show raw JSON data";
                    let companionHoldTimer = null;
                    let companionHoldTriggered = false;
                    const hasCompanionBridge = isAddonActive && typeof window.aiHintsOpenCompanion === 'function';
                    const openCompanionFromJson = async () => {
                        companionHoldTriggered = true;
                        setTimeout(() => { companionHoldTriggered = false; }, 600);
                        if (typeof window.aiHintsOpenCompanion === 'function') {
                            await window.aiHintsOpenCompanion();
                        }
                    };
                    const startCompanionHold = (event) => {
                        if (!hasCompanionBridge) return;
                        if (event && event.type === 'mousedown' && event.button !== 0) return;
                        if (companionHoldTimer !== null) clearTimeout(companionHoldTimer);
                        companionHoldTriggered = false;
                        companionHoldTimer = setTimeout(() => {
                            companionHoldTimer = null;
                            openCompanionFromJson();
                        }, 500);
                    };
                    const cancelCompanionHold = () => {
                        if (companionHoldTimer !== null) clearTimeout(companionHoldTimer);
                        companionHoldTimer = null;
                    };
                    if (hasCompanionBridge) {
                        jsonBtn.addEventListener('pointerdown', startCompanionHold);
                        jsonBtn.addEventListener('pointerup', cancelCompanionHold);
                        jsonBtn.addEventListener('pointercancel', cancelCompanionHold);
                        jsonBtn.addEventListener('pointerleave', cancelCompanionHold);
                    }
                    jsonBtn.addEventListener('click', (event) => {
                        if (companionHoldTriggered) {
                            companionHoldTriggered = false;
                            event.preventDefault();
                            event.stopPropagation();
                        }
                    }, true);
                    if (hasCompanionBridge) jsonBtn.addEventListener('contextmenu', (event) => {
                        event.preventDefault();
                        cancelCompanionHold();
                        if (!companionHoldTriggered) openCompanionFromJson();
                    });
                    setControlHandler(jsonBtn, (e) => {
                        if (e) { e.stopPropagation(); e.preventDefault(); }
                        if (companionHoldTriggered) {
                            companionHoldTriggered = false;
                            return;
                        }
                        let view = container.querySelector('.ai-hints-json-view');
                        if (view) {
                            view.remove();
                            state.showJson = false;
                        }
                        else {
                            view = document.createElement('pre');
                            view.className = 'ai-hints-json-view';
                            view.textContent = JSON.stringify(data, null, 2);
                            container.appendChild(view);
                            state.showJson = true;
                        }
                        saveState();
                    });
                    btnBox.appendChild(jsonBtn);
                }

                // Inject into page
                const qa = document.getElementById('qa') || document.body;
                const target = document.querySelector('ai-hints');
                const displayPosition = uiCfg.answer_display_position || 'between';
                const useTarget = target && target.tagName === 'AI-HINTS' &&
                    !(onAnswer && displayPosition === 'between' && isTrailingFallbackAnchor(target));
                const betweenPoint = (onAnswer && displayPosition === 'between') ? findAnswerBetweenPoint(block, qa) : null;
                if (useTarget) {
                    target.innerHTML = ''; // Ensure placeholder is clean
                    target.appendChild(container);
                } else if (betweenPoint && insertAtPoint(container, betweenPoint)) {
                    // Place answer-side controls between the prompt/text field and answer/extra content.
                } else if (onAnswer && displayPosition === 'bottom' && qa) {
                    // On answer side, if configured, append at the very bottom of the card
                    qa.appendChild(container);
                } else if (block && block.parentNode) {
                    block.parentNode.insertBefore(container, block.nextSibling);
                } else if (qa) {
                    qa.appendChild(container);
                }

                if (block) block.dataset.aiHintsRendered = "true";
                if (onAnswer && hasContent) {
                    renderMath(container);
                    // Check if clicked option is correct and auto-grade rating is enabled
                    if (state.selectedOptionIdx !== undefined && state.selectedOptionIdx !== null) {
                        const clickedText = data.options[state.selectedOptionIdx];
                        const matches = clickedText && data.correct_answer && answersMatch(clickedText, data.correct_answer);
                        if (matches) {
                            if (uiCfg.rate_good_on_correct) {
                                const delay = typeof uiCfg.rate_good_delay_ms !== 'undefined' ? uiCfg.rate_good_delay_ms : 0;
                                const scheduledCardId = String(cardId);
                                if (window.aiHintsAutoRateTimeout) clearTimeout(window.aiHintsAutoRateTimeout);
                                window.aiHintsAutoRateTimeout = setTimeout(() => {
                                    window.aiHintsAutoRateTimeout = null;
                                    const activeId = window.aiHintsCurrentCard ? String(window.aiHintsCurrentCard.id) : 'temp';
                                    if (activeId !== scheduledCardId || !isAnswerSide()) return;
                                    if (typeof pycmd === 'function') {
                                        pycmd('ai_hints_rate_good');
                                    }
                                }, delay);
                            }
                        } else {
                            if (uiCfg.rate_again_on_wrong) {
                                const delay = typeof uiCfg.rate_again_delay_ms !== 'undefined' ? uiCfg.rate_again_delay_ms : 1000;
                                const scheduledCardId = String(cardId);
                                if (window.aiHintsAutoRateTimeout) clearTimeout(window.aiHintsAutoRateTimeout);
                                window.aiHintsAutoRateTimeout = setTimeout(() => {
                                    window.aiHintsAutoRateTimeout = null;
                                    const activeId = window.aiHintsCurrentCard ? String(window.aiHintsCurrentCard.id) : 'temp';
                                    if (activeId !== scheduledCardId || !isAnswerSide()) return;
                                    if (typeof pycmd === 'function') {
                                        pycmd('ai_hints_rate_again');
                                    }
                                }, delay);
                            }
                        }
                    }
                }

            } catch (e) { console.error("AI-Hints Error:", e); }
        });
        return true;
    }

    // Safety wrapper: init() hides the original static containers before
    // rendering their replacements, so an unexpected throw mid-init would
    // leave the card showing nothing but its (dark) background until the
    // next transition. On error, restore the static containers so the
    // card content is always visible.
    function init(manualData, isManualAction, authoritative) {
        try {
            return initInternal(manualData, isManualAction, authoritative);
        } catch (e) {
            console.error("AI-Hints Error (init):", e);
            try {
                document.querySelectorAll('.ai-hints-container').forEach(c => {
                    if (!c.classList.contains('ai-hints-container-rendered')) c.style.display = '';
                });
            } catch (restoreErr) { /* nothing else sensible to do */ }
            return false;
        }
    }

    let chordKey = '';
    let chordTimer = null;

    function clearChord() {
        chordKey = '';
        if (chordTimer) {
            clearTimeout(chordTimer);
            chordTimer = null;
        }
    }

    function startChord(key) {
        clearChord();
        chordKey = key;
        chordTimer = setTimeout(clearChord, 1000);
    }

    function wrapSelectionInTextarea(textarea, before, after) {
        const start = textarea.selectionStart;
        const end = textarea.selectionEnd;
        const text = textarea.value;
        const selected = text.substring(start, end);
        const wrapped = before + selected + after;

        textarea.value = text.substring(0, start) + wrapped + text.substring(end);
        textarea.selectionStart = start + before.length;
        textarea.selectionEnd = start + before.length + selected.length;
        textarea.focus();
    }

    function processChord(secondKey, event, textarea) {
        if (!chordKey) return false;
        const seq = chordKey + secondKey;
        clearChord();

        switch (seq) {
            case 'mm': wrapSelectionInTextarea(textarea, '\\(', '\\)'); event.preventDefault(); return true;
            case 'me': wrapSelectionInTextarea(textarea, '\\[', '\\]'); event.preventDefault(); return true;
            case 'mc': wrapSelectionInTextarea(textarea, '\\(\\ce{', '}\\)'); event.preventDefault(); return true;
            case 'tt': wrapSelectionInTextarea(textarea, '\\(', '\\)'); event.preventDefault(); return true;
            case 'te': wrapSelectionInTextarea(textarea, '\\[', '\\]'); event.preventDefault(); return true;
            case 'tm': wrapSelectionInTextarea(textarea, '\\[\\begin{', '}\\end{}\\]'); event.preventDefault(); return true;
        }
        return false;
    }

    function startInlineEditing(el) {
        if (el.dataset.editing === 'true') return;
        el.dataset.editing = 'true';
        el.classList.add('ai-hints-editing');

        // The delete button is transient UI, not card content, and its
        // listener cannot be serialized into innerHTML.
        const activeDelete = el.querySelector('.ai-hints-del-item');
        if (activeDelete) activeDelete.remove();
        const originalHtml = el.innerHTML;
        const input = document.createElement('textarea');
        input.className = 'ai-hints-inline-editor';
        input.value = el.dataset.rawText || "";
        
        // Emulate Anki editor keyboard shortcuts in the textarea
        input.onkeydown = (e) => {
            e.stopPropagation();

            const key = e.key.toLowerCase();
            const isCtrl = e.ctrlKey || e.metaKey;

            // Save & close on Enter (no Shift); cancel & revert on Escape (HIG standard)
            if (key === 'enter' && !e.shiftKey) {
                e.preventDefault();
                saveEdit();
                return;
            }
            if (key === 'escape') {
                e.preventDefault();
                cancelEdit();
                return;
            }

            // If a chord sequence is active, check if this key completes it
            if (chordKey && (key === 'm' || key === 'e' || key === 'c' || key === 't')) {
                if (processChord(key, e, input)) return;
            } else {
                clearChord();
            }

            // Start a new chord sequence
            if (isCtrl && (key === 'm' || key === 't')) {
                e.preventDefault();
                startChord(key);
                return;
            }

            // Single-key Ctrl shortcuts
            if (isCtrl) {
                switch (key) {
                    case 'b': wrapSelectionInTextarea(input, '<b>', '</b>'); e.preventDefault(); return;
                    case 'i': wrapSelectionInTextarea(input, '<i>', '</i>'); e.preventDefault(); return;
                    case 'u': wrapSelectionInTextarea(input, '<u>', '</u>'); e.preventDefault(); return;
                }
            }
        };

        el.innerHTML = '';
        el.appendChild(input);
        input.focus();
        input.select();
        
        function saveEdit() {
            const newValue = input.value.trim();
            const isAdd = el.dataset.addNew === 'true';

            if (isAdd) {
                el.dataset.editing = 'false';
                el.classList.remove('ai-hints-editing');
                if (newValue) {
                    if (typeof pycmd === 'function') {
                        pycmd(JSON.stringify({
                            action: "ai_hints_add_item",
                            type: el.dataset.type,
                            value: newValue
                        }));
                    }
                } else {
                    // Blank add -> nothing to save; restore the placeholder.
                    el.textContent = '+ Add';
                }
                return;
            }

            if (newValue !== el.dataset.rawText) {
                const type = el.dataset.type;
                const idx = el.dataset.idx;
                
                // Clear editing state first so blur doesn't call it again
                el.dataset.editing = 'false';
                el.classList.remove('ai-hints-editing');
                
                // Send JSON payload back to Python
                if (typeof pycmd === 'function') {
                    pycmd(JSON.stringify({
                        action: "ai_hints_edit_item",
                        type: type,
                        index: parseInt(idx),
                        value: newValue
                    }));
                }
            } else {
                cancelEdit();
            }
        }

        function cancelEdit() {
            el.dataset.editing = 'false';
            el.classList.remove('ai-hints-editing');
            el.innerHTML = originalHtml;
            if (isAddonActive && el.dataset.addNew !== 'true') appendDeleteItem(el);
        }
        
        input.onblur = () => {
            setTimeout(() => {
                if (el.dataset.editing === 'true') {
                    saveEdit();
                }
            }, 100);
        };
    }

    // API for Python
    window.aiHintsUpdateData = (data, isManualAction) => {
        // Only clear the global is_generating flag if this update actually came from a card 
        // that belongs on the screen. Pre-generations should not touch the global flag.
        const ord = getCardOrd();
        const cardId = window.aiHintsCurrentCard ? window.aiHintsCurrentCard.id : 'temp';
        const dataCardId = (data && data._id) ? data._id : null;
        const dataCardOrd = (data && data._ord !== undefined) ? data._ord : null;

        const isCurrentCard = !dataCardId || (String(dataCardId) === String(cardId) && 
                              (dataCardOrd === null || String(dataCardOrd) === String(ord)));

        if (dataCardId && !isCurrentCard) {
            // Data for a different card (pre-generation finishing after
            // next-card/undo) must never render on the current card.
            return;
        }
        if (isCurrentCard && window.aiHintsUiConfig) {
            window.aiHintsUiConfig.is_generating = false;
            window.aiHintsUiConfig.is_lingering = false;
        }
        init(data, isManualAction);
    };
    window.aiHintsClearData = () => {
        if (window.aiHintsAutoRateTimeout) {
            clearTimeout(window.aiHintsAutoRateTimeout);
            window.aiHintsAutoRateTimeout = null;
        }
        window.aiHintsLastSetupKey = undefined;
        window.aiHintsSetupToken = undefined;
        
        // Clear all state keys for this specific card
        const ord = getCardOrd();
        let cardId = window.aiHintsCurrentCard ? window.aiHintsCurrentCard.id : 'temp';
        if (cardId === 'temp') {
            const firstJson = document.querySelector('.ai-hints-json');
            if (firstJson) {
                cardId = 'h' + hashCode(firstJson.textContent);
            } else {
                const qa = document.getElementById('qa') || document.body;
                cardId = 'h' + hashCode(qa.innerText || qa.textContent || '');
            }
        }
        const prefix = 'state_' + cardId + '_' + ord;
        const persistence = getPersistence();
        
        try {
            // On mobile, we set a 'cleared' flag to keep it hidden for this session
            if (!isAddonActive) {
                const state = persistence.get(prefix) || {};
                state.cleared = true;
                persistence.save(prefix, state);
            } else {
                sessionStorage.removeItem('ai_hints_' + prefix);
            }
        } catch(e){}
        
        document.querySelectorAll('.ai-hints-container').forEach(e => e.remove());
        document.querySelectorAll('.ai-hints-json').forEach(e => e.remove());
        
        init(); 
    };
    window.aiHintsSetGenerating = (active, status, errorMsg, cardId, isPregen) => {
        const currentCardId = window.aiHintsCurrentCard ? String(window.aiHintsCurrentCard.id) : 'temp';
        const strCardId = cardId ? String(cardId) : null;
        const isThisCard = strCardId === currentCardId;
        
        window.aiHintsBackgroundGenerations = window.aiHintsBackgroundGenerations || new Set();
        
        if (active) {
            if (isThisCard || !strCardId) {
                if (window.aiHintsUiConfig) window.aiHintsUiConfig.is_generating = true;
            } else if (strCardId) {
                window.aiHintsBackgroundGenerations.add(strCardId);
                if (window.aiHintsUiConfig) window.aiHintsUiConfig.is_pregenerating = true;
            }
        } else {
            // An offline/failed request can arrive after the click handler has
            // optimistically started the foreground animation.  Clear the
            // foreground flag explicitly before handling background work so a
            // stale UI config cannot restart the spinner.
            if (isThisCard && window.aiHintsUiConfig) {
                window.aiHintsUiConfig.is_generating = false;
            }
            if (isThisCard || !strCardId) {
                if (window.aiHintsUiConfig) window.aiHintsUiConfig.is_generating = false;
            }
            if (strCardId) window.aiHintsBackgroundGenerations.delete(strCardId);
            if (window.aiHintsUiConfig) {
                // Background animation only if we have active background tasks
                window.aiHintsUiConfig.is_pregenerating = (window.aiHintsBackgroundGenerations.size > 0);
            }
        }

        // Lingering: a higher-priority candidate timed out once and generation is
        // blocked on its extended-deadline retry (distinct amber animation).
        if (active && status === 'Lingering' && isThisCard) {
            if (window.aiHintsUiConfig) window.aiHintsUiConfig.is_lingering = true;
        } else if (isThisCard && (!active || status !== 'Lingering')) {
            if (window.aiHintsUiConfig) window.aiHintsUiConfig.is_lingering = false;
        }

        const uiCfg = window.aiHintsUiConfig || {};
        const useEmojis = shouldUseEmojis();

        // If generation is fully disabled, keep generate/regenerate buttons
        // disabled and strip any generating/pre-generating animation classes.
        const generationEnabled = uiCfg.generation_enabled !== false;
        if (!generationEnabled) {
            uiCfg.is_generating = false;
            uiCfg.is_pregenerating = false;
            uiCfg.is_lingering = false;
        }

        let genBtns = document.querySelectorAll('.ai-hints-btn');
        if (active && genBtns.length === 0) {
            init();
            genBtns = document.querySelectorAll('.ai-hints-btn');
        }
        
        genBtns.forEach(btn => {
            const isGenBtn = (btn.dataset && btn.dataset.aiHintsAction === 'generate') ||
                btn.textContent.includes("AI Hints") || btn.textContent.includes("Regenerate") ||
                btn.classList.contains('ai-hints-btn-generating') || btn.classList.contains('ai-hints-btn-pregenerating') ||
                btn.classList.contains('ai-hints-btn-lingering');
            if (!generationEnabled) {
                if (isGenBtn) {
                    setControlDisabled(btn, true);
                    btn.classList.remove('ai-hints-btn-generating');
                    btn.classList.remove('ai-hints-btn-pregenerating');
                    btn.classList.remove('ai-hints-btn-lingering');
                    btn.title = "AI generation is disabled — enable hints or options in Settings.";
                }
                return;
            }
            if (isGenBtn) {
                
                if (uiCfg.is_lingering) {
                    setControlDisabled(btn, false);
                    btn.textContent = useEmojis ? "⏳" : "⏳ Waiting for higher-priority model… (Stop)";
                    btn.title = "A higher-priority model timed out once; waiting for its extended-deadline retry. Click to stop.";
                    btn.classList.remove('ai-hints-btn-generating');
                    btn.classList.remove('ai-hints-btn-pregenerating');
                    btn.classList.add('ai-hints-btn-lingering');
                } else if (uiCfg.is_generating) {
                    setControlDisabled(btn, false);
                    btn.textContent = useEmojis ? "✨" : "✨ Generating... (Stop)";
                    btn.title = "Click to stop generation";
                    btn.classList.remove('ai-hints-btn-pregenerating');
                    btn.classList.remove('ai-hints-btn-lingering');
                    btn.classList.add('ai-hints-btn-generating');
                } else if (uiCfg.is_pregenerating) {
                    setControlDisabled(btn, false);
                    btn.classList.remove('ai-hints-btn-generating');
                    btn.classList.remove('ai-hints-btn-lingering');
                    btn.classList.add('ai-hints-btn-pregenerating');
                } else {
                    setControlDisabled(btn, false);
                    btn.classList.remove('ai-hints-btn-generating');
                    btn.classList.remove('ai-hints-btn-pregenerating');
                    btn.classList.remove('ai-hints-btn-lingering');
                    
                    if (isThisCard && (status === 'Failed' || status === 'Offline')) {
                        // Restore the button's resting label, NOT the text it happens
                        // to show now: on a failed/offline attempt that is the
                        // optimistic "Generating... (Stop)" label whose animation class
                        // was just removed, which left a fake generating button with no
                        // pulse background.
                        const oldTxt = btn.dataset.restLabel || btn.textContent;
                        btn.textContent = useEmojis ? "❌" : ("❌ " + (status || "Failed"));
                        if (errorMsg) btn.title = errorMsg;
                        setTimeout(() => { if (!btn.isConnected || btn.classList.contains('ai-hints-btn-generating') || btn.classList.contains('ai-hints-btn-lingering')) return; btn.textContent = oldTxt; btn.title = ""; }, 3000);
                    } else if (!active && isThisCard) {
                        // Just finished normally for this card
                        init();
                    }
                }
            }
        });
    };
    window.aiHintsSetup = (card, hints, uiConfig, authoritative) => {
        // Python is the authority on whether the current card has valid hints.
        // When authoritative is true, an explicit null means "no valid data",
        // not "fall back to whatever .ai-hints-json block is in the DOM".
        const hasAuthoritativeData = authoritative === true;
        pruneStaleJsonBlocks();
        if (window.aiHintsAutoRateTimeout) {
            clearTimeout(window.aiHintsAutoRateTimeout);
            window.aiHintsAutoRateTimeout = null;
        }
        let calcId = card ? card.id : 'temp';
        const ord = card ? card.ord : getCardOrd();
        if (calcId === 'temp') {
            const firstJson = document.querySelector('.ai-hints-json');
            if (firstJson) {
                calcId = 'h' + hashCode(firstJson.textContent);
            } else {
                const qa = document.getElementById('qa') || document.body;
                calcId = 'h' + hashCode(qa.innerText || qa.textContent || '');
            }
        }

        if (uiConfig) {
            window.aiHintsUiConfig = uiConfig;
        } else if (window.aiHintsUiConfig) {
            // If no new config provided, reset generation state for the new card
            window.aiHintsUiConfig.is_generating = false;
            window.aiHintsUiConfig.is_pregenerating = false;
            window.aiHintsUiConfig.is_lingering = false;
        }

        const setupKey = JSON.stringify({ card: { id: String(calcId), ord: ord }, hints: hints || null, authoritative: hasAuthoritativeData });
        const currentAnswerState = isAnswerSide();
        const existingContainer = document.querySelector('.ai-hints-container');
        const hasData = hints != null || (!hasAuthoritativeData && document.querySelector('.ai-hints-json'));
        const isEmptyContainer = existingContainer && !existingContainer.querySelector('.ai-hints-list') && !existingContainer.querySelector('.ai-hints-hint-list');
        const existingCardId = existingContainer && existingContainer.getAttribute ? existingContainer.getAttribute('data-ai-hints-card-id') : null;
        const existingCardOrd = existingContainer && existingContainer.getAttribute ? existingContainer.getAttribute('data-ai-hints-card-ord') : null;
        const sameRenderedCard = existingContainer && card &&
            String(existingCardId) === String(card.id) &&
            (existingCardOrd === null || existingCardOrd === undefined || existingCardOrd === '' || String(existingCardOrd) === String(card.ord));
        const existingAuthoritative = existingContainer && existingContainer.getAttribute
            ? existingContainer.getAttribute('data-ai-hints-authoritative')
            : null;

        // A correct authoritative-empty container is idempotent; keep it to
        // avoid flicker on repeated hook calls for a card with no valid data.
        if (hasAuthoritativeData && hints == null && sameRenderedCard &&
            existingAuthoritative === 'empty' &&
            window.aiHintsLastAnswerState === currentAnswerState) {
            window.aiHintsLastSetupKey = setupKey;
            window.aiHintsCurrentCard = card;
            return;
        }

        // If we have an existing container but we are doing a fresh setup (e.g. card changed),
        // we must ensure we don't bail out due to a stale setupKey.
        // Authoritative-null must always be allowed through so a container
        // rendered from a stale raw block is replaced.
        if (!(hasAuthoritativeData && hints == null) &&
            window.aiHintsLastSetupKey === setupKey && existingContainer &&
            (!hasData || !isEmptyContainer) && window.aiHintsLastAnswerState === currentAnswerState) {
            return;
        }

        // Non-authoritative null (e.g. the front-side hook firing after the
        // back-side already rendered) must not erase a valid data container.
        // Authoritative null is different: Python has explicitly reported that
        // this card has no valid data, so a data container is stale.
        if (!hasAuthoritativeData && hints == null && sameRenderedCard && !isEmptyContainer && !hasData) {
            window.aiHintsLastSetupKey = setupKey;
            window.aiHintsLastAnswerState = currentAnswerState;
            window.aiHintsCurrentCard = card;
            return;
        }

        // Never tear down the visible container (which may hold the inline
        // editor the user is typing in) for a setup that init() would refuse
        // to render while an editable element is focused. Defer the whole
        // setup until blur instead of dropping it; previously the container
        // was removed, the setup key recorded, and the content only came
        // back on the next card transition (e.g. showing the answer).
        if (isEditableFocused()) {
            deferInitUntilEditableClears(() => window.aiHintsSetup(card, hints, uiConfig, authoritative));
            return;
        }

        window.aiHintsLastSetupKey = setupKey;
        window.aiHintsLastAnswerState = currentAnswerState;
        window.aiHintsCurrentCard = card;

        if (existingContainer) {
            document.querySelectorAll('.ai-hints-container').forEach(e => e.remove());
        }
        document.querySelectorAll('.ai-hints-json').forEach(e => delete e.dataset.aiHintsRendered);
        init(hints, undefined, hasAuthoritativeData);
    };

    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', () => init());
    else init();
    if (typeof window.__aiHintsOnRendererReady === 'function') {
        try { window.__aiHintsOnRendererReady(); } catch (e) {}
    }
    
    if (window.aiHintsInterval) {
        clearInterval(window.aiHintsInterval);
        window.aiHintsInterval = null;
    }
    
    if (!isAddonActive) {
        window.aiHintsInterval = setInterval(() => {
            // Detect card change in standalone mode (no Python to trigger setup)
            const currentId = window.aiHintsCurrentCard ? window.aiHintsCurrentCard.id : 'temp';
            const currentOrd = getCardOrd();
            
            // Check for clues in the DOM that the card changed
            const cloze = document.querySelector('.cloze');
            const clozeClass = cloze ? cloze.className : '';
            
            const stateToken = currentId + '_' + currentOrd + '_' + clozeClass;
            if (window.aiHintsLastStateToken && window.aiHintsLastStateToken !== stateToken) {
                // Card or cloze changed! Reset state to force re-scan of JSON blocks
                window.aiHintsLastSetupKey = undefined;
                window.aiHintsCurrentCard = { id: currentId, ord: currentOrd };
                document.querySelectorAll('.ai-hints-container-rendered').forEach(e => e.remove());
                document.querySelectorAll('.ai-hints-json').forEach(e => delete e.dataset.aiHintsRendered);
            }
            window.aiHintsLastStateToken = stateToken;
            
            init();
        }, 500);
    }

    // Cross-Platform Keyboard Shortcuts handler
    if (!window.aiHintsKeyboardListenerAdded) {
        window.aiHintsKeyboardListenerAdded = true;
        document.addEventListener('keydown', (event) => {
            // Ignore if user is editing/typing in any input field
            if (document.activeElement && (
                document.activeElement.isContentEditable || 
                document.activeElement.tagName === 'INPUT' || 
                document.activeElement.tagName === 'TEXTAREA'
            )) {
                return;
            }

            const uiCfg = window.aiHintsUiConfig || {};
            const mobileCfg = window.aiHintsMobileConfig || {};
            const defaultShortcuts = {
                modifier: "alt",
                generate: "1",
                "toggle-options": "3",
                "toggle-hints": "2",
                clear: "4",
                refresh: "5",
                "show-json": "6"
            };
            const shortcuts = Object.assign({}, defaultShortcuts, uiCfg.shortcuts || mobileCfg.shortcuts || {});

            // Check modifier key
            const reqModifier = (shortcuts.modifier || 'alt').toLowerCase();
            const noModifierPressed = !event.altKey && !event.ctrlKey && !event.shiftKey && !event.metaKey;
            let modifierMatch = !isAnswerSide() && noModifierPressed;
            if (reqModifier === 'none') {
                modifierMatch = noModifierPressed;
            } else if (reqModifier === 'alt') {
                modifierMatch = modifierMatch || (event.altKey && !event.ctrlKey && !event.shiftKey && !event.metaKey);
            } else if (reqModifier === 'ctrl') {
                modifierMatch = modifierMatch || (event.ctrlKey && !event.altKey && !event.shiftKey && !event.metaKey);
            } else if (reqModifier === 'shift') {
                modifierMatch = modifierMatch || (event.shiftKey && !event.altKey && !event.ctrlKey && !event.metaKey);
            } else if (reqModifier === 'meta') {
                modifierMatch = modifierMatch || (event.metaKey && !event.altKey && !event.ctrlKey && !event.shiftKey);
            }

            // Match configurable numeric keys to select options
            const optMod = (shortcuts["select-options-modifier"] || "none").toLowerCase();
            const optKeys = (shortcuts["select-options-keys"] || "1-9").trim().toLowerCase();
            
            // Check if options modifier matches (supports compound modifiers separated by '+')
            let optModMatch = false;
            const mods = optMod.split("+").map(m => m.trim());
            const hasCtrl = mods.includes("ctrl");
            const hasAlt = mods.includes("alt");
            const hasShift = mods.includes("shift");
            const hasMeta = mods.includes("meta");
            const isNone = optMod === "none" || mods.includes("none");

            if (isNone) {
                optModMatch = !event.altKey && !event.ctrlKey && !event.shiftKey && !event.metaKey;
            } else {
                const ctrlOk = hasCtrl ? event.ctrlKey : !event.ctrlKey;
                const altOk = hasAlt ? event.altKey : !event.altKey;
                const shiftOk = hasShift ? event.shiftKey : !event.shiftKey;
                const metaOk = hasMeta ? event.metaKey : !event.metaKey;
                optModMatch = ctrlOk && altOk && shiftOk && metaOk;
            }

            // Check if pressed key matches selection range
            let keyMatch = false;
            let digitVal = null;
            if (/^[1-9]$/.test(event.key)) {
                const num = parseInt(event.key);
                digitVal = num;
                if (optKeys === "1-9") {
                    keyMatch = num >= 1 && num <= 9;
                } else if (optKeys.includes("-")) {
                    const rangeParts = optKeys.split("-");
                    const start = parseInt(rangeParts[0]);
                    const end = parseInt(rangeParts[1]);
                    if (!isNaN(start) && !isNaN(end)) {
                        keyMatch = num >= start && num <= end;
                    }
                } else {
                    // Match exact digit sequence or character
                    keyMatch = optKeys.split(",").map(k => k.trim()).includes(event.key);
                }
            }

            // On the question side, bare number keys select visible options.
            // Keep the answer side untouched so Anki retains its normal 1-4
            // rating shortcuts.  A configured modifier (such as Ctrl+Alt)
            // remains supported for users who prefer it.
            const frontBareOptionMatch = !isAnswerSide() && noModifierPressed;
            if ((frontBareOptionMatch || optModMatch) && keyMatch && !isAnswerSide() && digitVal !== null) {
                const listItems = document.querySelectorAll('.ai-hints-list li:not(.ai-hints-add-item)');
                const index = digitVal - 1;
                if (listItems && listItems[index]) {
                    event.preventDefault();
                    event.stopPropagation();
                    listItems[index].click();
                    return;
                }
            }

            if (!modifierMatch) return;

            // Match keys
            const pressedKey = event.key.toLowerCase();
            
            // Helper to click button based on text/emoji
            const clickButton = (textPart, emoji) => {
                const btns = document.querySelectorAll('.ai-hints-btn');
                for (const btn of btns) {
                    const txt = btn.textContent || "";
                    if (txt.includes(textPart) || txt.includes(emoji)) {
                        btn.click();
                        return true;
                    }
                }
                return false;
            };

            // Check actions
            if (shortcuts.generate && pressedKey === shortcuts.generate.toLowerCase()) {
                event.preventDefault();
                clickButton("Generate", "✨") || clickButton("Regenerate", "✨");
            } else if (shortcuts["toggle-hints"] && pressedKey === shortcuts["toggle-hints"].toLowerCase()) {
                event.preventDefault();
                clickButton("Hints", "💡");
            } else if (shortcuts["toggle-options"] && pressedKey === shortcuts["toggle-options"].toLowerCase()) {
                event.preventDefault();
                clickButton("Options", "🎯");
            } else if (shortcuts.clear && pressedKey === shortcuts.clear.toLowerCase()) {
                event.preventDefault();
                clickButton("Clear", "🗑️");
            } else if (shortcuts.refresh && pressedKey === shortcuts.refresh.toLowerCase()) {
                event.preventDefault();
                clickButton("Refresh", "🔄");
            } else if (shortcuts["show-json"] && pressedKey === shortcuts["show-json"].toLowerCase()) {
                event.preventDefault();
                clickButton("JSON", "📝");
            }
        }, true);
    }
})();
