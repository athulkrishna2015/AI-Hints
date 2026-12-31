
const fs = require('fs');
const path = require('path');

/**
 * Mock DOM Environment Factory
 */
function createMockDOM(env) {
    const { isAddonActive, hasData, isAnswerSide, clozes, clozeLayout, data, showExtraButtons = true } = env;
    
    let renderedBlocks = [];
    let jsonBlocks = [];
    let staticContainers = [];
    const listeners = {};

    function relinkChildren(parent) {
        const children = parent.children || [];
        parent.childNodes = children;
        children.forEach((child, index) => {
            child.parentNode = parent;
            child.previousSibling = children[index - 1] || null;
            child.nextSibling = children[index + 1] || null;
        });
    }

    function trackRenderedNode(node) {
        if (node && node.className && node.className.includes('ai-hints-container') && !renderedBlocks.includes(node)) {
            renderedBlocks.push(node);
        }
    }

    function makeText(text) {
        return {
            nodeType: 3,
            textContent: text,
            parentNode: null,
            previousSibling: null,
            nextSibling: null
        };
    }

    function makeElement(tag) {
        const attrs = {};
        const el = {
            nodeType: 1,
            tagName: tag.toUpperCase(),
            className: '',
            classList: {
                add: (cls) => {
                    if (!el.className.split(/\s+/).includes(cls)) {
                        el.className = `${el.className} ${cls}`.trim();
                    }
                },
                remove: (cls) => {
                    el.className = el.className.split(/\s+/).filter(item => item && item !== cls).join(' ');
                },
                contains: (cls) => el.className.split(/\s+/).includes(cls)
            },
            textContent: '',
            innerHTML: '',
            style: {},
            dataset: {},
            attrs,
            children: [],
            childNodes: [],
            parentNode: null,
            previousSibling: null,
            nextSibling: null,
            setAttribute: (name, value) => {
                attrs[name] = String(value);
                if (name === 'class') el.className = String(value);
            },
            getAttribute: (name) => attrs[name] || null,
            _listeners: {},
            addEventListener: (type, fn, opts) => {
                const capture = typeof opts === 'boolean' ? opts : Boolean(opts && opts.capture);
                if (!el._listeners[type]) el._listeners[type] = [];
                el._listeners[type].push({ fn, capture });
            },
            removeEventListener: (type, fn, opts) => {
                const capture = typeof opts === 'boolean' ? opts : Boolean(opts && opts.capture);
                if (!el._listeners[type]) return;
                el._listeners[type] = el._listeners[type].filter(l => !(l.fn === fn && l.capture === capture));
            },
            dispatchEvent: (event) => {
                const ev = Object.assign({
                    target: el,
                    currentTarget: el,
                    defaultPrevented: false,
                    _propagationStopped: false,
                    _immediateStopped: false,
                    stopPropagation() { this._propagationStopped = true; },
                    stopImmediatePropagation() { this._propagationStopped = true; this._immediateStopped = true; },
                    preventDefault() { this.defaultPrevented = true; }
                }, event);
                const list = el._listeners[ev.type] || [];
                for (const l of list.filter(x => x.capture)) {
                    if (ev._immediateStopped) break;
                    l.fn(ev);
                }
                for (const l of list.filter(x => !x.capture)) {
                    if (ev._immediateStopped) break;
                    l.fn(ev);
                }
                if (ev.type === 'click' && !ev._immediateStopped && typeof el.onclick === 'function') {
                    el.onclick(ev);
                }
                return ev;
            },
            click: () => {
                el.dispatchEvent({ type: 'click' });
            },
            appendChild: (child) => {
                child.parentNode = el;
                el.children.push(child);
                relinkChildren(el);
                trackRenderedNode(child);
            },
            insertBefore: (child, ref) => {
                child.parentNode = el;
                const idx = ref ? el.children.indexOf(ref) : -1;
                if (idx >= 0) el.children.splice(idx, 0, child);
                else el.children.push(child);
                relinkChildren(el);
                trackRenderedNode(child);
            },
            querySelector: (sel) => {
                const cleanSel = sel.replace('.', '');
                let found = null;
                const search = (node) => {
                    if (found) return;
                    if (node.tagName === cleanSel.toUpperCase()) { found = node; return; }
                    if (node.className && node.className.includes(cleanSel)) { found = node; return; }
                    if (node.children) node.children.forEach(search);
                };
                search(el);
                return found;
            },
            querySelectorAll: (sel) => {
                const cleanSel = sel.replace('.', '');
                const found = [];
                const search = (node) => {
                    if (node !== el) {
                        if (node.tagName === cleanSel.toUpperCase()) found.push(node);
                        else if (node.className && node.className.includes(cleanSel)) found.push(node);
                    }
                    if (node.children) node.children.forEach(search);
                };
                search(el);
                return found;
            },
            remove: () => {
                renderedBlocks = renderedBlocks.filter(item => item !== el);
                staticContainers = staticContainers.filter(item => item !== el);
                jsonBlocks = jsonBlocks.filter(item => item !== el);
                if (el.parentNode && el.parentNode.children) {
                    el.parentNode.children = el.parentNode.children.filter(item => item !== el);
                    relinkChildren(el.parentNode);
                }
            },
            contains: (node) => {
                if (node === el) return true;
                let found = false;
                const walk = (child) => {
                    if (found) return;
                    if (child === node) { found = true; return; }
                    if (child.children) child.children.forEach(walk);
                };
                if (el.children) el.children.forEach(walk);
                return found;
            }
        };
        return el;
    }

    const bodyEl = makeElement('body');
    const qaEl = makeElement('div');
    qaEl.setAttribute('id', 'qa');
    bodyEl.appendChild(qaEl);

    function addJsonBlock(data = { hints: ["H1"], options: ["O1"] }, attrs = {}) {
        const jsonBlock = makeElement('div');
        jsonBlock.className = 'ai-hints-json';
        jsonBlock.textContent = JSON.stringify(data);
        jsonBlock.attrs = attrs;
        jsonBlock.getAttribute = (name) => attrs[name] || null;
        Object.entries(attrs).forEach(([name, value]) => jsonBlock.setAttribute(name, value));
        jsonBlock.remove = () => {
            jsonBlocks = jsonBlocks.filter(item => item !== jsonBlock);
            if (jsonBlock.parentNode && jsonBlock.parentNode.children) {
                jsonBlock.parentNode.children = jsonBlock.parentNode.children.filter(item => item !== jsonBlock);
                relinkChildren(jsonBlock.parentNode);
            }
        };
        jsonBlocks.push(jsonBlock);
        qaEl.appendChild(jsonBlock);
        return jsonBlock;
    }

    if (clozeLayout) {
        qaEl.appendChild(makeText("Prompt before "));
        const cloze = makeElement('span');
        cloze.className = 'cloze';
        cloze.textContent = (clozes && clozes[0]) || "Revealed answer";
        qaEl.appendChild(cloze);
        qaEl.appendChild(makeText(" prompt after"));
        qaEl.appendChild(makeElement('br'));
        qaEl.appendChild(makeText("Extra field"));
    }

    function addStaticContainer(attrs = {}) {
        const container = makeElement('div');
        container.className = 'ai-hints-container';
        Object.entries(attrs).forEach(([name, value]) => container.setAttribute(name, value));
        staticContainers.push(container);
        return container;
    }
    if (hasData) addJsonBlock(data);
    const persistence = {};

    global.sessionStorage = {
        setItem: (key, val) => { persistence[key] = val; },
        getItem: (key) => persistence[key] || null,
        removeItem: (key) => { delete persistence[key]; }
    };

    global.document = {
        head: { appendChild: () => {} },
        body: bodyEl,
        getElementById: (id) => {
            if (id === 'qa') return qaEl;
            return null;
        },
        querySelectorAll: (selector) => {
            if (selector === '.ai-hints-container' || selector === '.ai-hints-container-rendered') {
                return renderedBlocks.concat(staticContainers).filter(el => el.className && (el.className.includes('ai-hints-container') || el.className.includes('ai-hints-container-rendered')));
            }
            if (selector === '.ai-hints-json') return jsonBlocks;
            if (selector === '.ai-hints-btn') {
                const btns = [];
                const search = (el) => {
                    if (el.tagName === 'BUTTON' || (el.className && el.className.includes('ai-hints-btn'))) btns.push(el);
                    if (el.children) el.children.forEach(search);
                };
                renderedBlocks.forEach(search);
                return btns;
            }
            if (selector === '.cloze') {
                const realClozes = bodyEl.querySelectorAll('.cloze');
                if (realClozes.length) return realClozes;
                return (clozes || []).map(txt => ({ textContent: txt, className: 'cloze' }));
            }
            return [];
        },
        querySelector: (selector) => {
            if (selector === '.answer' && isAnswerSide) return { className: 'answer' };
            if (selector === 'hr') return bodyEl.querySelector('hr');
            if (selector === '.ai-hints-container' || selector === '.ai-hints-container-rendered') {
                return renderedBlocks.concat(staticContainers).find(el => el.className && (el.className.includes('ai-hints-container') || el.className.includes('ai-hints-container-rendered'))) || null;
            }
            if (selector === 'ai-hints') return bodyEl.querySelector('ai-hints');
            return null;
        },
        createElement: makeElement,
        readyState: 'complete',
        addEventListener: (name, handler) => {
            listeners[name] = listeners[name] || [];
            listeners[name].push(handler);
        }
    };

    if (!global.window) global.window = {};
    global.window = {
        ...global.window,
        aiHintsUiConfig: isAddonActive ? (global.window.aiHintsUiConfig || { is_generating: false }) : null,
        aiHintsMobileConfig: !isAddonActive ? { useEmojis: true, showExtraButtons } : null,
        aiHintsLastSetupKey: undefined,
        aiHintsRetryState: undefined,
        aiHintsKeyboardListenerAdded: undefined,
        addEventListener: () => {},
        removeEventListener: () => {},
        focus: () => {}
    };

    if (isAddonActive) {
        global.pycmd = (cmd) => console.log(`[MOCK PYCMD] Executing: ${cmd}`);
    } else {
        delete global.pycmd;
    }

    return {
        getRendered: () => renderedBlocks,
        getBodyChildren: () => qaEl.children,
        getJsonBlocks: () => jsonBlocks,
        addJsonBlock,
        addStaticContainer,
        triggerKeydown: (event) => {
            const handlers = listeners.keydown || [];
            const fullEvent = Object.assign({
                key: '',
                altKey: false,
                ctrlKey: false,
                shiftKey: false,
                metaKey: false,
                preventDefaultCalled: false,
                preventDefault() { this.preventDefaultCalled = true; }
            }, event);
            handlers.forEach(handler => handler(fullEvent));
            return fullEvent;
        }
    };
}

const scriptPath = path.join(__dirname, '..', 'addon', 'web', 'template.js');
const scriptContent = fs.readFileSync(scriptPath, 'utf8');

console.log("--- TEST 1: DESKTOP MODE (Addon Active) ---");
const desktop = createMockDOM({ isAddonActive: true, hasData: true });
eval(scriptContent);
const desktopContainer = desktop.getRendered().find(el => el.className && el.className.includes('ai-hints-container'));
const desktopBtns = desktopContainer.querySelector('.ai-hints-btn-box').querySelectorAll('button');
const desktopLabels = desktopBtns.map(b => b.textContent);
console.log("Buttons found:", desktopLabels.join(', '));
if (!desktopLabels.includes("Regenerate")) throw new Error("Missing Regenerate button on Desktop");
if (!desktopLabels.includes("Clear")) throw new Error("Missing Clear button on Desktop");

console.log("\n--- TEST 2: MOBILE MODE (Standalone) ---");
const mobile = createMockDOM({ isAddonActive: false, hasData: true });
eval(scriptContent);
const mobileContainer = mobile.getRendered().find(el => el.className && el.className.includes('ai-hints-container'));
const mobileBtns = mobileContainer.querySelector('.ai-hints-btn-box').querySelectorAll('.ai-hints-btn');
const mobileLabels = mobileBtns.map(b => b.textContent);
console.log("Buttons found:", mobileLabels.join(', '));
if (mobileLabels.includes("Regenerate") || mobileLabels.includes("Generate AI Hints")) 
    throw new Error("Generate button should NOT appear on Mobile");
if (mobileLabels.includes("🗑️") || mobileLabels.includes("Clear"))
    throw new Error("Clear button should NOT appear on Mobile");
if (mobileLabels.includes("💡 Hints")) console.log("Emoji support verified");
if (mobileBtns.some(btn => btn.tagName === 'BUTTON' || typeof btn.onclick === 'function'))
    throw new Error("Mobile controls must not be native buttons or onclick targets, otherwise AnkiDroid blocks swipes");
if (mobileContainer.getAttribute('contenteditable') !== null)
    throw new Error("Mobile AI-Hints container must not expose contenteditable to AnkiDroid gesture detection");

console.log("\n--- TEST 3: NO DATA (Desktop) ---");
const noData = createMockDOM({ isAddonActive: true, hasData: false });
eval(scriptContent);
const allRendered = noData.getRendered();
const noDataContainer = allRendered.find(el => el.className && el.className.includes('ai-hints-container'));
if (!noDataContainer) throw new Error("Container not found in Desktop mode with no data");
const noDataBtns = noDataContainer.querySelector('.ai-hints-btn-box').querySelectorAll('button');
console.log("Buttons found:", noDataBtns.map(b => b.textContent).join(', '));
if (noDataBtns[0].textContent !== "Generate AI Hints") throw new Error("Should show 'Generate' when no data");

console.log("\n--- TEST 3b: STANDALONE NO DATA STILL SHOWS DEFAULT CONTROLS ---");
const noBridgeNoData = createMockDOM({ isAddonActive: false, hasData: false, showExtraButtons: false });
eval(scriptContent);
const noBridgeContainer = noBridgeNoData.getRendered().find(el => el.className && el.className.includes('ai-hints-container'));
if (!noBridgeContainer) throw new Error("Standalone no-data card should render a default controls container");
const noBridgeLabels = noBridgeContainer.querySelector('.ai-hints-btn-box').querySelectorAll('.ai-hints-btn').map(btn => btn.textContent);
for (const label of ['💡', '🎯', '📝']) {
    if (!noBridgeLabels.includes(label)) throw new Error(`Standalone no-data card missing default control ${label}`);
}
console.log("\n--- TEST 3c: DESKTOP DEFAULT BUTTONS UNCHANGED ---");
const desktopNoDataLabels = noDataBtns.map(btn => btn.textContent);
if (!desktopNoDataLabels.includes('Generate AI Hints') || !desktopNoDataLabels.includes('Skip AI')) {
    throw new Error('Desktop generate/skip controls must remain unchanged');
}

console.log("\n--- TEST 3d: MOBILE EXTRA CONTROLS USE EMOJI LABELS ---");
const extraMobile = createMockDOM({ isAddonActive: false, hasData: true, showExtraButtons: true });
eval(scriptContent);
const extraMobileLabels = extraMobile.getRendered().find(el => el.className && el.className.includes('ai-hints-container'))
    .querySelector('.ai-hints-btn-box').querySelectorAll('.ai-hints-btn').map(btn => btn.textContent);
for (const label of ['💡', '🎯', '🔄', '📝']) {
    if (!extraMobileLabels.includes(label)) throw new Error(`Mobile extra controls should use compact emoji labels: ${extraMobileLabels}`);
}

const desktopGenerating = createMockDOM({ isAddonActive: true, hasData: false });
global.window.aiHintsUiConfig = { is_generating: false };
eval(scriptContent);
const desktopGenContainer = desktopGenerating.getRendered().find(el => el.className && el.className.includes('ai-hints-container'));
const desktopGenButtons = desktopGenContainer.querySelector('.ai-hints-btn-box').querySelectorAll('button');
if (desktopGenButtons[0].textContent !== 'Generate AI Hints') throw new Error('Desktop generate label must remain unchanged');

console.log("\n--- TEST 4: AUTO-REVEAL CONFIG (Desktop) ---");
global.window.aiHintsCurrentCard = { id: 'card_reveal_test', ord: 0 };
// This is the global uiCfg that the eval'd script will use
global.window.aiHintsUiConfig = {
    manual_show_hints: true,
    manual_show_options: false,
    auto_reveal: false,
    is_generating: false
};
const revealTest = createMockDOM({ isAddonActive: true, hasData: true });
// Re-eval to ensure init() is defined with the new global window state
eval(scriptContent);

// Simulate receiving new data after manual generation
window.aiHintsUpdateData({ hints: ["Hint revealed!"], options: ["Option hidden"] }, true);

// Find the last container (the one created by aiHintsUpdateData)
const allRenders = revealTest.getRendered();
const revealedContainer = allRenders[allRenders.length - 1];
const hListReveal = revealedContainer.querySelector('.ai-hints-hint-list');
const oListReveal = revealedContainer.querySelector('.ai-hints-list');

console.log("Hints display style:", hListReveal.parentNode.style.display);
console.log("Options display style:", oListReveal.parentNode.style.display);

if (hListReveal.parentNode.style.display !== 'block') throw new Error("Hints should be automatically revealed");
if (oListReveal.parentNode.style.display === 'block') throw new Error("Options should remain hidden");

console.log("\n--- TEST 6: DUPLICATE SETUP IS IDEMPOTENT ---");
global.window.aiHintsUiConfig = { is_generating: false };
const idempotentTest = createMockDOM({ isAddonActive: true, hasData: false });
eval(scriptContent);
const setupCard = { id: 'stable_card', ord: 0 };
const setupHints = { hints: ["Stable"], options: ["Option"] };
window.aiHintsSetup(setupCard, setupHints);
const firstSetupCount = idempotentTest.getRendered().filter(el => el.className && el.className.includes('ai-hints-container')).length;
window.aiHintsSetup(setupCard, setupHints);
const secondSetupCount = idempotentTest.getRendered().filter(el => el.className && el.className.includes('ai-hints-container')).length;
if (secondSetupCount !== firstSetupCount) throw new Error("Duplicate setup should not rebuild rendered containers");

console.log("\n--- TEST 7: STALE SCOPED JSON IS IGNORED ---");
global.window.aiHintsCurrentCard = { id: 'current_card', ord: 0 };
global.window.aiHintsUiConfig = { is_generating: false };
const scopedStaleTest = createMockDOM({ isAddonActive: true, hasData: false });
scopedStaleTest.addJsonBlock(
    { hints: ["Old card"], options: ["Old option"] },
    { 'data-ai-hints-card-id': 'previous_card', 'data-ai-hints-card-ord': '0' }
);
eval(scriptContent);
const scopedStaleLabels = scopedStaleTest.getRendered().find(el => el.className && el.className.includes('ai-hints-container')).querySelector('.ai-hints-btn-box').querySelectorAll('button').map(b => b.textContent);
if (scopedStaleTest.getJsonBlocks().length !== 0) throw new Error("Stale scoped JSON block should be removed");
if (!scopedStaleLabels.includes("Generate AI Hints")) throw new Error("Current empty card should not render previous card data");
if (scopedStaleLabels.includes("Regenerate")) throw new Error("Previous card data should not make current card look generated");

console.log("\n--- TEST 8: STALE HTML CONTAINER IS CLEARED DURING CARD TRANSITION ---");
global.window.aiHintsCurrentCard = { id: 'new_card', ord: 0 };
global.window.aiHintsUiConfig = { is_generating: false };
const transitionTest = createMockDOM({ isAddonActive: true, hasData: false });
transitionTest.addStaticContainer({ 'data-ai-hints-card-id': 'old_card', 'data-ai-hints-card-ord': '0' });
transitionTest.addJsonBlock(
    { hints: ["New card"], options: ["New option"] },
    { 'data-ai-hints-card-id': 'new_card', 'data-ai-hints-card-ord': '0' }
);
eval(scriptContent);
const transitionContainers = transitionTest.getRendered().filter(el => el.className && el.className.includes('ai-hints-container'));
if (transitionContainers.length !== 1) throw new Error("Exactly one current-card container should be rendered");
const transitionLabels = transitionContainers[0].querySelector('.ai-hints-btn-box').querySelectorAll('button').map(b => b.textContent);
if (!transitionLabels.includes("Regenerate")) throw new Error("Current card data should render after stale HTML is cleared");

console.log("\n--- TEST 9: DUPLICATE CURRENT JSON RENDERS ONE CONTAINER ---");
global.window.aiHintsCurrentCard = { id: 'dup_card', ord: 0 };
global.window.aiHintsUiConfig = { is_generating: false };
const duplicateDataTest = createMockDOM({ isAddonActive: true, hasData: false });
duplicateDataTest.addJsonBlock(
    { hints: ["First"], options: ["A"] },
    { 'data-ai-hints-card-id': 'dup_card', 'data-ai-hints-card-ord': '0' }
);
duplicateDataTest.addJsonBlock(
    { hints: ["Second"], options: ["B"] },
    { 'data-ai-hints-card-id': 'dup_card', 'data-ai-hints-card-ord': '0' }
);
eval(scriptContent);
const duplicateContainers = duplicateDataTest.getRendered().filter(el => el.className && el.className.includes('ai-hints-container'));
if (duplicateContainers.length !== 1) throw new Error("Duplicate current-card JSON blocks should still render one container");

console.log("\n--- TEST 10: UNSCOPED KEYED JSON FOR SECOND FIELD IS DETECTED ---");
global.window.aiHintsCurrentCard = { id: 'keyed_card', ord: 1 };
global.window.aiHintsUiConfig = { is_generating: false };
const unscopedKeyedTest = createMockDOM({ isAddonActive: true, hasData: false });
unscopedKeyedTest.addJsonBlock({
    c1: { hints: ["First ord"], options: ["First option"] },
    c2: { hints: ["Second field hint"], options: ["Second field option"] }
});
eval(scriptContent);
const keyedContainer = unscopedKeyedTest.getRendered().find(el => el.className && el.className.includes('ai-hints-container'));
const keyedLabels = keyedContainer.querySelector('.ai-hints-btn-box').querySelectorAll('button').map(b => b.textContent);
if (!keyedLabels.includes("Regenerate")) throw new Error("Unscoped keyed c2 JSON should render for card ord 1");
const keyedHints = keyedContainer.querySelector('.ai-hints-hint-list').querySelectorAll('li').map(li => li.innerHTML || li.textContent);
if (!keyedHints.includes("Second field hint")) throw new Error("Card ord 1 should read c2 data from unscoped keyed JSON");

console.log("\n--- TEST 11: UNMATCHED JSON DOES NOT RENDER EMPTY GENERATE STATE ---");
global.window.aiHintsCurrentCard = { id: 'waiting_card', ord: 0 };
global.window.aiHintsUiConfig = { is_generating: false };
const retryTest = createMockDOM({ isAddonActive: true, hasData: false });
retryTest.addJsonBlock(
    { c2: { hints: ["Other ord"], options: ["Other option"] } }
);
eval(scriptContent);
const retryContainers = retryTest.getRendered().filter(el => el.className && el.className.includes('ai-hints-container'));
if (retryContainers.length !== 0) throw new Error("Unmatched pending JSON should wait instead of showing Generate");

console.log("\n--- TEST 11B: EXHAUSTED RETRY FALLS BACK TO BUTTONS ---");
global.window.aiHintsCurrentCard = { id: 'waiting_done_card', ord: 0 };
global.window.aiHintsUiConfig = { is_generating: false };
const exhaustedRetryTest = createMockDOM({ isAddonActive: true, hasData: false });
global.window.aiHintsRetryState = { waiting_done_card_0: 8 };
exhaustedRetryTest.addJsonBlock(
    { c2: { hints: ["Other ord"], options: ["Other option"] } }
);
eval(scriptContent);
const exhaustedContainer = exhaustedRetryTest.getRendered().find(el => el.className && el.className.includes('ai-hints-container'));
if (!exhaustedContainer) throw new Error("Exhausted retry should render fallback buttons");
const exhaustedLabels = exhaustedContainer.querySelector('.ai-hints-btn-box').querySelectorAll('button').map(b => b.textContent);
if (!exhaustedLabels.includes("Generate AI Hints")) throw new Error("Exhausted retry should show Generate fallback");

console.log("\n--- TEST 12: NULL FRONT SETUP DOES NOT ERASE CURRENT DATA CONTAINER ---");
global.window.aiHintsCurrentCard = { id: 'front_card', ord: 0 };
global.window.aiHintsUiConfig = { is_generating: false };
const frontSetupTest = createMockDOM({ isAddonActive: true, hasData: false });
eval(scriptContent);
window.aiHintsSetup({ id: 'front_card', ord: 0 }, { hints: ["Front data"], options: ["Front option"] });
const frontCountBefore = frontSetupTest.getRendered().filter(el => el.className && el.className.includes('ai-hints-container')).length;
window.aiHintsSetup({ id: 'front_card', ord: 0 }, null);
const frontContainers = frontSetupTest.getRendered().filter(el => el.className && el.className.includes('ai-hints-container'));
if (frontContainers.length !== frontCountBefore) throw new Error("Null setup should not remove current data container");
const frontLabels = frontContainers[0].querySelector('.ai-hints-btn-box').querySelectorAll('button').map(b => b.textContent);
if (!frontLabels.includes("Regenerate")) throw new Error("Current data container should stay in Regenerate state after null setup");

console.log("\n--- TEST 13: BACK SIDE CORRECT OPTION HIGHLIGHT NORMALIZES MATH AND ENTITIES ---");
global.window.aiHintsCurrentCard = { id: 'answer_card', ord: 0 };
global.window.aiHintsUiConfig = { is_generating: false, is_answer_side: true };
const highlightTest = createMockDOM({ isAddonActive: true, hasData: false, isAnswerSide: true });
highlightTest.addJsonBlock(
    {
        hints: ["Compare the expressions"],
        options: ["\\( x < y \\)", "$z$"],
        correct_answer: "$x &lt; y$"
    },
    { 'data-ai-hints-card-id': 'answer_card', 'data-ai-hints-card-ord': '0' }
);
eval(scriptContent);
const highlightContainer = highlightTest.getRendered().find(el => el.className && el.className.includes('ai-hints-container'));
const highlightedItems = highlightContainer.querySelector('.ai-hints-list').querySelectorAll('li').filter(li => li.className === 'ai-hints-correct');
if (highlightedItems.length !== 1) throw new Error("Exactly one correct option should be highlighted on the back side");
if (highlightedItems[0].innerHTML !== "\\( x &lt; y \\)") throw new Error("The normalized matching option should be highlighted");

console.log("\n--- TEST 13B: BACK SIDE CORRECT OPTION HIGHLIGHT IGNORES QUOTE PUNCTUATION ---");
global.window.aiHintsCurrentCard = { id: 'quoted_answer_card', ord: 0 };
global.window.aiHintsUiConfig = { is_generating: false, is_answer_side: true };
const quotedHighlightTest = createMockDOM({ isAddonActive: true, hasData: false, isAnswerSide: true });
quotedHighlightTest.addJsonBlock(
    {
        hints: ["Test hint"],
        options: [
            "രാജേന്ദ്ര സിംഗ് (Rajendra Singh)",
            "സഞ്ജിത് ബങ്കർ റോയ് (Sanjit Bunker Roy)",
            "സോനം വാങ്ചുക് (Sonam Wangchuk)"
        ],
        correct_answer: "സഞ്ജിത് 'ബങ്കർ' റോയ് (Sanjit 'Bunker' Roy)"
    },
    { 'data-ai-hints-card-id': 'quoted_answer_card', 'data-ai-hints-card-ord': '0' }
);
eval(scriptContent);
const quotedHighlightContainer = quotedHighlightTest.getRendered().find(el => el.className && el.className.includes('ai-hints-container'));
const quotedHighlighted = quotedHighlightContainer.querySelector('.ai-hints-list').querySelectorAll('li').filter(li => li.className === 'ai-hints-correct');
if (quotedHighlighted.length !== 1) throw new Error("Correct option should match when correct_answer includes nickname quotes absent from the option");
if (!quotedHighlighted[0].innerHTML.includes("Sanjit Bunker Roy")) throw new Error("The unquoted matching option should be highlighted");

console.log("\n--- TEST 14: FIRST OPTION CORRECT MARKER SURVIVES SHUFFLE ---");
global.window.aiHintsCurrentCard = { id: 'shuffle_card', ord: 0 };
global.window.aiHintsUiConfig = { is_generating: false, is_answer_side: true };
const shuffleHighlightTest = createMockDOM({ isAddonActive: true, hasData: false, isAnswerSide: true });
shuffleHighlightTest.addJsonBlock(
    {
        hints: ["The first option is the answer before shuffle"],
        options: ["Correct", "Distractor A", "Distractor B", "Distractor C"],
        correct_answer: "Correct"
    },
    { 'data-ai-hints-card-id': 'shuffle_card', 'data-ai-hints-card-ord': '0' }
);
eval(scriptContent);
const shuffleContainer = shuffleHighlightTest.getRendered().find(el => el.className && el.className.includes('ai-hints-container'));
const shuffledItems = shuffleContainer.querySelector('.ai-hints-list').querySelectorAll('li');
const shuffledHighlighted = shuffledItems.filter(li => li.className === 'ai-hints-correct');
if (shuffledHighlighted.length !== 1) throw new Error("Exactly one shuffled option should keep the correct class");
if (shuffledHighlighted[0].innerHTML !== "Correct") throw new Error("The pre-shuffle first option should remain highlighted after shuffle");

console.log("\n--- TEST 14b: AMPERSAND IN PROSE IS NOT A MATRIX SEPARATOR ---");
global.window.aiHintsCurrentCard = { id: 'amp_card', ord: 0 };
global.window.aiHintsUiConfig = { is_generating: false, is_answer_side: true };
const ampTest = createMockDOM({ isAddonActive: true, hasData: false, isAnswerSide: true });
ampTest.addJsonBlock(
    { hints: ["ബിസിനസ്സ് (B&C) ക്ലാസ്സിൽ വെള്ളം കുടിക്കുന്നു"], options: ["A", "B"], correct_answer: "A" },
    { 'data-ai-hints-card-id': 'amp_card', 'data-ai-hints-card-ord': '0' }
);
eval(scriptContent);
const ampContainer = ampTest.getRendered().find(el => el.className && el.className.includes('ai-hints-container'));
const ampHtml = ampContainer.querySelectorAll('li').map(li => li.innerHTML).join(' ');
if (ampHtml.includes('begin{matrix}')) throw new Error("Prose ampersand must not be wrapped as a LaTeX matrix (garbles non-Latin text)");
if (!ampHtml.includes('ബിസിനസ്സ്')) throw new Error("Malayalam hint text should render verbatim");

// Positive control: a bare symbol-only matrix row still wraps.
global.window.aiHintsCurrentCard = { id: 'amp_card2', ord: 0 };
const ampTest2 = createMockDOM({ isAddonActive: true, hasData: false, isAnswerSide: true });
ampTest2.addJsonBlock(
    { hints: ["\\alpha & \\beta"], options: ["A", "B"], correct_answer: "A" },
    { 'data-ai-hints-card-id': 'amp_card2', 'data-ai-hints-card-ord': '0' }
);
eval(scriptContent);
const ampContainer2 = ampTest2.getRendered().find(el => el.className && el.className.includes('ai-hints-container'));
const ampHtml2 = ampContainer2.querySelectorAll('li').map(li => li.innerHTML).join(' ');
if (!ampHtml2.includes('begin{matrix}')) throw new Error("Bare LaTeX matrix row should still be wrapped in begin{matrix}");

console.log("\n--- TEST 14c: MODEL PICKER VARIANT SELECTION ---");
global.window.aiHintsCurrentCard = { id: 'picker_card', ord: 0 };
global.window.aiHintsUiConfig = {
    is_generating: false,
    model_choices: [{ provider: 'openai', enabled: true, models: ['gpt-x'], disabled_models: [], blacklisted: [] }]
};
const pickerTest = createMockDOM({ isAddonActive: true, hasData: false });
pickerTest.addJsonBlock(
    { hints: ["H"], options: ["A", "B"], correct_answer: "A" },
    { 'data-ai-hints-card-id': 'picker_card', 'data-ai-hints-card-ord': '0' }
);
const pickerCmds = [];
global.pycmd = (c) => pickerCmds.push(c);
eval(scriptContent);
const pickerContainer = pickerTest.getRendered().find(el => el.className && el.className.includes('ai-hints-container'));
const pickerGenBtn = pickerContainer.querySelector('.ai-hints-btn-box').querySelectorAll('button')
    .find(b => typeof b.onclick === 'function');
if (!pickerGenBtn) throw new Error("Generate button with onclick not found (picker test precondition)");
pickerGenBtn.onclick({ altKey: true, stopPropagation: () => {}, preventDefault: () => {} });
let pickerOverlay = null;
(function findOverlay(node) {
    if (!node || pickerOverlay) return;
    if (node.className && node.className.includes('ai-hints-model-picker')) { pickerOverlay = node; return; }
    (node.children || []).forEach(findOverlay);
})(global.document.body);
if (!pickerOverlay) throw new Error("Alt+Generate should open the model picker overlay");
const allSelects = [];
(function collect(node) {
    if (!node || !node.children) return;
    node.children.forEach((ch) => { if (ch.tagName === 'SELECT') allSelects.push(ch); collect(ch); });
})(pickerOverlay);
const findSelect = (marker) => allSelects.find(s => (s.children || []).some(o => (o.textContent || '').includes(marker)));
const tempSelT = findSelect('Temperature');
const thinkSelT = findSelect('Thinking');
const maxTokSelT = findSelect('Max tokens');
if (!tempSelT || !thinkSelT || !maxTokSelT) throw new Error("Picker must expose Temperature/Thinking/Max tokens variant selects");
tempSelT.value = '0.7';
thinkSelT.value = 'high';
maxTokSelT.value = '4096';
let pickerGenBtn2 = null;
(function findBtn(node) {
    if (!node || !node.children || pickerGenBtn2) return;
    node.children.forEach((ch) => {
        if (ch.tagName === 'BUTTON' && ch.textContent === 'Generate') pickerGenBtn2 = ch;
        findBtn(ch);
    });
})(pickerOverlay);
if (!pickerGenBtn2) throw new Error("Picker Generate button not found");
pickerGenBtn2.onclick();
const overrideCmd = pickerCmds.find(c => typeof c === 'string' && c.includes('ai_hints_generate_override'));
if (!overrideCmd) throw new Error(`Picker Generate should send ai_hints_generate_override, got: ${pickerCmds.join(' | ')}`);
const overridePayload = JSON.parse(overrideCmd);
if (!overridePayload.variant || overridePayload.variant.temperature !== 0.7
    || overridePayload.variant.thinking !== 'high' || overridePayload.variant.max_tokens !== 4096) {
    throw new Error(`Variant payload mismatch: ${overrideCmd}`);
}
// Picker robustness: window must scroll instead of clipping the variant
// selects off-screen, and select interactions must not bubble to the
// backdrop click-to-close handler (dropdown click closed the popup).
if (!scriptContent.includes('max-height:90vh')) throw new Error("Picker window must cap height and scroll");
if (!scriptContent.includes("ev.target.tagName === 'SELECT'")) throw new Error("Picker overlay must ignore clicks originating from selects");
if (!scriptContent.includes("sel.addEventListener('click'")) throw new Error("Picker selects must stopPropagation on click");
delete global.pycmd;

console.log("\n--- TEST 15: CLOZE FRONT SIDE DETECTION (contains [...]) ---");
global.window.aiHintsCurrentCard = { id: 'cloze_front', ord: 0 };
global.window.aiHintsUiConfig = { is_generating: false };
const clozeFrontTest = createMockDOM({ isAddonActive: true, hasData: false, isAnswerSide: false, clozes: ["[...] under Article 213"] });
clozeFrontTest.addJsonBlock(
    {
        hints: ["Test hint"],
        options: ["Opt A", "Opt B"],
        correct_answer: "Opt A"
    },
    { 'data-ai-hints-card-id': 'cloze_front', 'data-ai-hints-card-ord': '0' }
);
eval(scriptContent);
const clozeFrontContainer = clozeFrontTest.getRendered().find(el => el.className && el.className.includes('ai-hints-container'));
const clozeFrontHighlighted = clozeFrontContainer.querySelector('.ai-hints-list').querySelectorAll('li').filter(li => li.className === 'ai-hints-correct');
if (clozeFrontHighlighted.length !== 0) throw new Error("No option should be highlighted on the front side of a cloze card");

console.log("\n--- TEST 16: CLOZE BACK SIDE DETECTION (does NOT contain [...]) ---");
global.window.aiHintsCurrentCard = { id: 'cloze_back', ord: 0 };
global.window.aiHintsUiConfig = { is_generating: false };
const clozeBackTest = createMockDOM({ isAddonActive: true, hasData: false, isAnswerSide: false, clozes: ["The Governor of a state under Article 213"] });
clozeBackTest.addJsonBlock(
    {
        hints: ["Test hint"],
        options: ["The Governor of a state", "Opt B"],
        correct_answer: "The Governor of a state"
    },
    { 'data-ai-hints-card-id': 'cloze_back', 'data-ai-hints-card-ord': '0' }
);
eval(scriptContent);
const clozeBackContainer = clozeBackTest.getRendered().find(el => el.className && el.className.includes('ai-hints-container'));
const clozeBackHighlighted = clozeBackContainer.querySelector('.ai-hints-list').querySelectorAll('li').filter(li => li.className === 'ai-hints-correct');
if (clozeBackHighlighted.length !== 1) throw new Error("The correct option should be highlighted on the back side of a cloze card via the cloze text heuristic");
if (clozeBackHighlighted[0].innerHTML !== "The Governor of a state") throw new Error("The matching option should be highlighted");

console.log("\n--- TEST 17: CLOZE BACK SIDE PLACEMENT BEFORE EXTRA WITHOUT HR ---");
global.window.aiHintsCurrentCard = { id: 'cloze_place', ord: 0 };
global.window.aiHintsUiConfig = { is_generating: false, answer_display_position: 'between' };
const clozePlacementTest = createMockDOM({
    isAddonActive: true,
    hasData: false,
    isAnswerSide: false,
    clozes: ["The Governor of a state"],
    clozeLayout: true
});
clozePlacementTest.addJsonBlock(
    {
        hints: ["Test hint"],
        options: ["The Governor of a state", "Opt B"],
        correct_answer: "The Governor of a state"
    },
    { 'data-ai-hints-card-id': 'cloze_place', 'data-ai-hints-card-ord': '0' }
);
eval(scriptContent);
const clozePlacementContainer = clozePlacementTest.getRendered().find(el => el.className && el.className.includes('ai-hints-container'));
const clozePlacementChildren = clozePlacementTest.getBodyChildren();
const clozePlacementIndex = clozePlacementChildren.indexOf(clozePlacementContainer);
const clozeExtraIndex = clozePlacementChildren.findIndex(node => node.textContent === "Extra field");
const clozeJsonIndex = clozePlacementChildren.findIndex(node => node.className === "ai-hints-json");
if (clozePlacementIndex < 0) throw new Error("Cloze placement test should render a container");
if (!(clozePlacementIndex < clozeExtraIndex)) throw new Error("Cloze answer controls should render before Extra when no HR exists");
if (!(clozePlacementIndex < clozeJsonIndex)) throw new Error("Cloze answer controls should not be placed after trailing fallback JSON");

console.log("\n--- TEST 18: CLOZE FRONT SIDE DETECTION WITH CUSTOM HINTS (e.g. [case]) ---");
global.window.aiHintsCurrentCard = { id: 'cloze_front_hint', ord: 0 };
global.window.aiHintsUiConfig = { is_generating: false };
const clozeFrontHintTest = createMockDOM({ isAddonActive: true, hasData: false, isAnswerSide: false, clozes: ["[case]"] });
clozeFrontHintTest.addJsonBlock(
    {
        hints: ["Test hint"],
        options: ["Shankari Prasad", "Golak Nath"],
        correct_answer: "Shankari Prasad"
    },
    { 'data-ai-hints-card-id': 'cloze_front_hint', 'data-ai-hints-card-ord': '0' }
);
eval(scriptContent);
const clozeFrontHintContainer = clozeFrontHintTest.getRendered().find(el => el.className && el.className.includes('ai-hints-container'));
const clozeFrontHintHighlighted = clozeFrontHintContainer.querySelector('.ai-hints-list').querySelectorAll('li').filter(li => li.className === 'ai-hints-correct');
if (clozeFrontHintHighlighted.length !== 0) throw new Error("No option should be highlighted on the front side of a cloze card containing a custom hint like [case]");

console.log("\n--- TEST 19: HTML CODE TAGS ARE ESCAPED IN OPTIONS ---");
global.window.aiHintsCurrentCard = { id: 'html_escape_card', ord: 0 };
global.window.aiHintsUiConfig = { is_generating: false, is_answer_side: true };
const htmlEscapeTest = createMockDOM({ isAddonActive: true, hasData: false, isAnswerSide: true });
htmlEscapeTest.addJsonBlock(
    {
        hints: ["Test html"],
        options: ["<a href=\"url\">My Page</a>", "<b>Bold Text</b>"],
        correct_answer: "<a href=\"url\">My Page</a>"
    },
    { 'data-ai-hints-card-id': 'html_escape_card', 'data-ai-hints-card-ord': '0' }
);
eval(scriptContent);
const htmlEscapeContainer = htmlEscapeTest.getRendered().find(el => el.className && el.className.includes('ai-hints-container'));
const htmlEscapeItems = htmlEscapeContainer.querySelector('.ai-hints-list').querySelectorAll('li');
const hasEscapedLink = htmlEscapeItems.some(item => item.innerHTML.indexOf('&lt;a') !== -1);
const hasPreservedBold = htmlEscapeItems.some(item => item.innerHTML.indexOf('<b>Bold') !== -1);
if (!hasEscapedLink) throw new Error("HTML tags in options should be escaped to display as text");
if (!hasPreservedBold) throw new Error("Safe formatting tags should be preserved in options");

console.log("\n--- TEST 20: ONLY THE CORRECT HTML CODE TAG OPTION IS HIGHLIGHTED ---");
global.window.aiHintsCurrentCard = { id: 'html_correct_card', ord: 0 };
global.window.aiHintsUiConfig = { is_generating: false, is_answer_side: true };
const htmlCorrectTest = createMockDOM({ isAddonActive: true, hasData: false, isAnswerSide: true });
htmlCorrectTest.addJsonBlock(
    {
        hints: ["Test HTML"],
        options: [
            "<a href=\"url\">link text</a>",
            "<a src=\"url\">link text</a>",
            "<link href=\"url\">link text</link>",
            "<url href=\"link text\">link text</url>"
        ],
        correct_answer: "<a href=\"url\">link text</a>"
    },
    { 'data-ai-hints-card-id': 'html_correct_card', 'data-ai-hints-card-ord': '0' }
);
eval(scriptContent);
const htmlCorrectContainer = htmlCorrectTest.getRendered().find(el => el.className && el.className.includes('ai-hints-container'));
const htmlCorrectItems = htmlCorrectContainer.querySelector('.ai-hints-list').querySelectorAll('li');
const highlightedCorrect = htmlCorrectItems.filter(li => li.className === 'ai-hints-correct');
if (highlightedCorrect.length !== 1) throw new Error("Exactly one correct HTML option should be highlighted");
if (highlightedCorrect[0].innerHTML.indexOf('&lt;a href=') === -1) throw new Error("The highlighted option should be the correct escaped anchor tag");

console.log("\n--- TEST 21: FRONT SIDE SHORTCUTS DO NOT REQUIRE MODIFIER ---");
global.window.aiHintsCurrentCard = { id: 'front_shortcuts', ord: 0 };
global.window.aiHintsUiConfig = { is_generating: false, shortcuts: { modifier: "alt", "toggle-hints": "2" } };
const frontShortcutTest = createMockDOM({ isAddonActive: true, hasData: false, isAnswerSide: false });
frontShortcutTest.addJsonBlock(
    { hints: ["Shortcut hint"], options: ["Shortcut option"] },
    { 'data-ai-hints-card-id': 'front_shortcuts', 'data-ai-hints-card-ord': '0' }
);
eval(scriptContent);
const frontShortcutEvent = frontShortcutTest.triggerKeydown({ key: '2' });
const frontShortcutContainer = frontShortcutTest.getRendered().find(el => el.className && el.className.includes('ai-hints-container'));
const frontHintsSection = frontShortcutContainer.querySelector('.ai-hints-hint-list').parentNode;
if (!frontShortcutEvent.preventDefaultCalled) throw new Error("Front-side bare shortcut should be handled");
if (frontHintsSection.style.display !== 'block') throw new Error("Front-side bare shortcut should toggle hints");

console.log("\n--- TEST 22: ANSWER SIDE SHORTCUTS STILL REQUIRE MODIFIER ---");
global.window.aiHintsCurrentCard = { id: 'answer_shortcuts', ord: 0 };
global.window.aiHintsUiConfig = { is_generating: false, is_answer_side: true, auto_show_hints_answer: true, auto_show_options_answer: true, shortcuts: { modifier: "alt", "toggle-hints": "2" } };
const answerShortcutTest = createMockDOM({ isAddonActive: true, hasData: false, isAnswerSide: true });
answerShortcutTest.addJsonBlock(
    { hints: ["Shortcut hint"], options: ["Shortcut option"] },
    { 'data-ai-hints-card-id': 'answer_shortcuts', 'data-ai-hints-card-ord': '0' }
);
eval(scriptContent);
const answerShortcutContainer = answerShortcutTest.getRendered().find(el => el.className && el.className.includes('ai-hints-container'));
const answerHintsButton = answerShortcutContainer.querySelector('.ai-hints-btn-box').querySelectorAll('button').find(btn => (btn.textContent || '').includes('Hints'));
const answerBareEvent = answerShortcutTest.triggerKeydown({ key: '2' });
if (answerBareEvent.preventDefaultCalled) throw new Error("Answer-side bare rating key should not be intercepted");
if ((answerHintsButton.textContent || '').includes('Show Hints')) throw new Error("Answer-side hints start visible and should not be toggled by bare key");
const answerAltEvent = answerShortcutTest.triggerKeydown({ key: '2', altKey: true });
if (!answerAltEvent.preventDefaultCalled) throw new Error("Answer-side configured modifier shortcut should be handled");
if (!(answerHintsButton.textContent || '').includes('Show Hints')) throw new Error("Answer-side Alt shortcut should toggle hints");

console.log("\n--- TEST 23: IGNORE GENERIC CLASS SELECTORS WHEN PYTHON EXPLICITLY SAYS NOT ANSWER SIDE ---");
global.window.aiHintsCurrentCard = { id: 'c_ignore_class', ord: 0 };
global.window.aiHintsUiConfig = { is_generating: false, is_answer_side: false, auto_show_hints: false, auto_show_options: false };
const ignoreClassTest = createMockDOM({ isAddonActive: true, hasData: true, isAnswerSide: true });
eval(scriptContent);
const ignoreContainer = ignoreClassTest.getRendered().find(el => el.className && el.className.includes('ai-hints-container'));
const ignoreHintsSec = ignoreContainer.querySelector('.ai-hints-hint-list').parentNode;
const ignoreOptsSec = ignoreContainer.querySelector('.ai-hints-list').parentNode;
console.log("Hints display style (expect none):", ignoreHintsSec.style.display);
console.log("Options display style (expect none):", ignoreOptsSec.style.display);
if (ignoreHintsSec.style.display !== 'none') throw new Error("Hints should NOT auto-reveal on front side even if .answer class exists");
if (ignoreOptsSec.style.display !== 'none') throw new Error("Options should NOT auto-reveal on front side even if .answer class exists");

console.log("\n--- TEST 24: ANSWER SIDE RESPECTS DEDICATED BACK-SIDE CONFIG (BOTH OFF) ---");
global.window.aiHintsCurrentCard = { id: 'answer_both_off', ord: 0 };
global.window.aiHintsUiConfig = { is_generating: false, is_answer_side: true, auto_show_hints: true, auto_show_options: true, auto_show_hints_answer: false, auto_show_options_answer: false };
const ansBothOff = createMockDOM({ isAddonActive: true, hasData: true, isAnswerSide: true });
ansBothOff.addJsonBlock(
    { hints: ["H"], options: ["O"] },
    { 'data-ai-hints-card-id': 'answer_both_off', 'data-ai-hints-card-ord': '0' }
);
eval(scriptContent);
const ansBothOffCont = ansBothOff.getRendered().find(el => el.className && el.className.includes('ai-hints-container'));
const ansBothOffHints = ansBothOffCont.querySelector('.ai-hints-hint-list').parentNode;
const ansBothOffOpts = ansBothOffCont.querySelector('.ai-hints-list').parentNode;
if (ansBothOffHints.style.display !== 'none') throw new Error("Answer side: hints should be hidden when back-side auto_show_hints is off (even if card-load is on)");
if (ansBothOffOpts.style.display !== 'none') throw new Error("Answer side: options should be hidden when back-side auto_show_options is off (even if card-load is on)");

console.log("\n--- TEST 25: ANSWER SIDE RESPECTS DEDICATED BACK-SIDE CONFIG (HINTS ONLY) ---");
global.window.aiHintsCurrentCard = { id: 'answer_hints_only', ord: 0 };
global.window.aiHintsUiConfig = { is_generating: false, is_answer_side: true, auto_show_hints: false, auto_show_options: false, auto_show_hints_answer: true, auto_show_options_answer: false };
const ansHintsOnly = createMockDOM({ isAddonActive: true, hasData: true, isAnswerSide: true });
ansHintsOnly.addJsonBlock(
    { hints: ["H"], options: ["O"] },
    { 'data-ai-hints-card-id': 'answer_hints_only', 'data-ai-hints-card-ord': '0' }
);
eval(scriptContent);
const ansHintsOnlyCont = ansHintsOnly.getRendered().find(el => el.className && el.className.includes('ai-hints-container'));
const ansHintsOnlyHints = ansHintsOnlyCont.querySelector('.ai-hints-hint-list').parentNode;
const ansHintsOnlyOpts = ansHintsOnlyCont.querySelector('.ai-hints-list').parentNode;
if (ansHintsOnlyHints.style.display !== 'block') throw new Error("Answer side: hints should be visible when back-side auto_show_hints is on");
if (ansHintsOnlyOpts.style.display !== 'none') throw new Error("Answer side: options should be hidden when back-side auto_show_options is off");

console.log("\n--- TEST 26: GENERATE BUTTON DISABLED WHEN GENERATION TURNED OFF ---");
global.window.aiHintsCurrentCard = { id: 'gen_disabled', ord: 0 };
global.window.aiHintsUiConfig = { is_generating: false, generation_enabled: false, is_answer_side: false };
const genDisabledTest = createMockDOM({ isAddonActive: true, hasData: false, isAnswerSide: false });
eval(scriptContent);
const genDisabledContainer = genDisabledTest.getRendered().find(el => el.className && el.className.includes('ai-hints-container'));
const genDisabledBtn = genDisabledContainer.querySelector('.ai-hints-btn-box').querySelectorAll('button').find(btn => (btn.textContent || '').includes('Generate'));
if (!genDisabledBtn) throw new Error("Generate button should exist");
if (!genDisabledBtn.disabled) throw new Error("Generate button should be disabled when generation is off");
if (genDisabledBtn.classList.contains('ai-hints-btn-generating')) throw new Error("Generate button should not show generating animation when generation is off");

console.log("\n--- TEST 27: RELEARN RESET RESPECTS AUTO-SHOW DEFAULTS ---");
global.window.aiHintsCurrentCard = { id: 'relearn_card', ord: 0 };
// Previous show used review_token 1; now the same card is shown freshly again (relearn).
global.window.aiHintsLastReviewToken = 1;
global.window.aiHintsUiConfig = { is_generating: false, is_answer_side: false, review_token: 2, auto_show_hints: false, auto_show_options: false };
const relearnTest = createMockDOM({ isAddonActive: true, hasData: true, isAnswerSide: false });
// Seed a stale expanded state left over from the previous back-side view,
// including an expanded JSON panel that must be collapsed on the fresh show.
global.sessionStorage.setItem('state_relearn_card_0', JSON.stringify({ hints: true, options: true, seed: 123, cleared: false, showJson: true }));
eval(scriptContent);
const relearnContainer = relearnTest.getRendered().find(el => el.className && el.className.includes('ai-hints-container'));
const relearnHints = relearnContainer.querySelector('.ai-hints-hint-list').parentNode;
const relearnOpts = relearnContainer.querySelector('.ai-hints-list').parentNode;
const relearnJsonView = relearnContainer.querySelector('.ai-hints-json-view');
if (relearnHints.style.display !== 'none') throw new Error("Relearned card front side should respect auto-show defaults (hints collapsed) despite prior expanded back-side state");
if (relearnOpts.style.display !== 'none') throw new Error("Relearned card front side should respect auto-show defaults (options collapsed) despite prior expanded back-side state");
if (relearnJsonView) throw new Error("Relearned card front side should collapse the JSON panel despite it being expanded in a prior review");

console.log("\n--- TEST 28: MOBILE RESPECTS AUTO-SHOW DEFAULTS ---");
global.window.aiHintsCurrentCard = { id: 'mobile_card', ord: 0 };
global.window.aiHintsUiConfig = undefined; // no Python on mobile
global.window.aiHintsMobileConfig = { useEmojis: false, showExtraButtons: true, autoShowHints: false, autoShowOptions: false };
const mobileShowTest = createMockDOM({ isAddonActive: false, hasData: true, isAnswerSide: false });
eval(scriptContent);
const mobileShowContainer = mobileShowTest.getRendered().find(el => el.className && el.className.includes('ai-hints-container'));
const mobileHintsSec = mobileShowContainer.querySelector('.ai-hints-hint-list').parentNode;
const mobileOptsSec = mobileShowContainer.querySelector('.ai-hints-list').parentNode;
if (mobileHintsSec.style.display !== 'none') throw new Error("Mobile: hints should collapse on front side when autoShowHints is off");
if (mobileOptsSec.style.display !== 'none') throw new Error("Mobile: options should collapse on front side when autoShowOptions is off");

console.log("\n--- TEST 29: MOBILE CLOZE WITHOUT CURRENT CARD DATA SHOWS NO CONTROLS ---");
global.window.aiHintsCurrentCard = { id: 'mobile_c2_card', ord: 1 };
global.window.aiHintsMobileConfig = { useEmojis: false, showExtraButtons: true, autoShowHints: true, autoShowOptions: true };
const mobileMissingC2 = createMockDOM({
    isAddonActive: false,
    hasData: true,
    isAnswerSide: false,
    data: { c1: { hints: ["c1 hint"], options: ["c1 option"] } }
});
eval(scriptContent);
const missingC2Controls = mobileMissingC2.getRendered().filter(el => el.className && el.className.includes('ai-hints-container'));
if (missingC2Controls.length !== 0) throw new Error("Mobile c2 card without c2 data should render no AI-Hints container or controls");

console.log("\n--- TEST 29b: STANDALONE NO-DATA CARD AFTER CARD TRANSITION STILL SHOWS 💡, 🎯, 📝 ---");
global.window.aiHintsCurrentCard = { id: 'prev_standalone_card', ord: 0 };
const standaloneAfterTransition = createMockDOM({
    isAddonActive: false,
    hasData: false,
    isAnswerSide: false,
    showExtraButtons: false
});
eval(scriptContent);
const transContainer = standaloneAfterTransition.getRendered().find(el => el.className && el.className.includes('ai-hints-container'));
if (!transContainer) throw new Error("Standalone no-data card should still render default controls when aiHintsCurrentCard is already set");
const transLabels = transContainer.querySelector('.ai-hints-btn-box').querySelectorAll('.ai-hints-btn').map(btn => btn.textContent);
for (const label of ['💡', '🎯', '📝']) {
    if (!transLabels.includes(label)) throw new Error(`Standalone no-data card after transition missing default control ${label}: ${transLabels}`);
}
if (transLabels.includes('Generate AI Hints') || transLabels.includes('Clear') || transLabels.includes('🔄')) {
    throw new Error(`Standalone no-data card rendered unexpected controls: ${transLabels}`);
}

console.log("\n--- TEST 29c: STANDALONE MOBILE CARD WITH DATA RENDERS EMOJI CONTROLS AND TOGGLES ---");
global.window.aiHintsCurrentCard = undefined;
const standaloneWithData = createMockDOM({
    isAddonActive: false,
    hasData: true,
    isAnswerSide: false,
    showExtraButtons: false,
    data: { hints: ["Atomic number 6"], options: ["C", "O"], correct_answer: "C" }
});
eval(scriptContent);
const swdContainer = standaloneWithData.getRendered().find(el => el.className && el.className.includes('ai-hints-container'));
if (!swdContainer) throw new Error("Standalone mobile card with data should render container");
const swdLabels = swdContainer.querySelector('.ai-hints-btn-box').querySelectorAll('.ai-hints-btn').map(btn => btn.textContent);
for (const label of ['💡', '🎯', '📝']) {
    if (!swdLabels.includes(label)) throw new Error(`Standalone mobile card with data missing control ${label}: ${swdLabels}`);
}
const swdHints = swdContainer.querySelector('.ai-hints-hint-list').querySelectorAll('li').map(li => li.innerHTML || li.textContent);
if (!swdHints.includes("Atomic number 6")) throw new Error("Standalone mobile card with data should render its hint content");

console.log("\n--- TEST 30: AUTHORITATIVE NULL IGNORES A STALE RAW C2 BLOCK ---");
global.window.aiHintsCurrentCard = { id: 'stale_c2_card', ord: 1 };
global.window.aiHintsUiConfig = { is_generating: false };
const staleC2Test = createMockDOM({ isAddonActive: true, hasData: false, isAnswerSide: false });
staleC2Test.addJsonBlock({
    c1: { hints: ["Karakoram hint"], options: ["Karakoram"], correct_answer: "Karakoram", _src: "Karakoram" },
    c2: { hints: ["Dementia hint"], options: ["Dementia"], correct_answer: "Dementia", _src: "Dementia" }
}, { 'data-ai-hints-card-id': 'stale_c2_card', 'data-ai-hints-card-ord': '1' });
eval(scriptContent);
const staleBefore = staleC2Test.getRendered().find(el => el.className && el.className.includes('ai-hints-container'));
if (!staleBefore) throw new Error("Stale raw c2 block should render before authoritative setup (test precondition)");
if (!staleBefore.querySelector('.ai-hints-btn-box').querySelectorAll('button').some(b => b.textContent.includes("Regenerate"))) {
    throw new Error("Stale raw c2 block should look generated before authoritative setup (test precondition)");
}

// Python validated the note and reports explicit null for this card: the raw
// block contains a c2 entry from a removed/edited cloze and must be ignored.
window.aiHintsSetup({ id: 'stale_c2_card', ord: 1 }, null, { is_generating: false }, true);
const staleAfter = staleC2Test.getRendered().find(el => el.className && el.className.includes('ai-hints-container'));
if (!staleAfter) throw new Error("Authoritative empty state should render a Generate container");
const staleAfterLabels = staleAfter.querySelector('.ai-hints-btn-box').querySelectorAll('button').map(b => b.textContent);
if (staleAfterLabels.includes("Regenerate")) throw new Error("Stale raw c2 data must not be treated as current data");
if (!staleAfterLabels.includes("Generate AI Hints")) throw new Error("Authoritative null should render the Generate state");
if (staleAfter.querySelector('.ai-hints-hint-list') || staleAfter.querySelector('.ai-hints-list')) {
    throw new Error("Authoritative null must not render hints/options from the stale raw block");
}
if (staleAfter.querySelector('.ai-hints-json-view')) throw new Error("Authoritative null must not expose stale raw JSON");
if (staleAfter.getAttribute('data-ai-hints-authoritative') !== 'empty') {
    throw new Error("Authoritative empty container should carry the empty marker");
}

// Repeated authoritative-null calls for the same card/state are idempotent.
window.aiHintsSetup({ id: 'stale_c2_card', ord: 1 }, null, { is_generating: false }, true);
const staleAfterSecond = staleC2Test.getRendered().find(el => el.className && el.className.includes('ai-hints-container'));
if (staleAfterSecond !== staleAfter) throw new Error("Repeated authoritative-null setup should not rebuild the container");

// Authoritative data must win over the stale raw block too.
window.aiHintsSetup(
    { id: 'stale_c2_card', ord: 1 },
    { hints: ["Ladakh hint"], options: ["Ladakh"], correct_answer: "Ladakh", _src: "Ladakh" },
    { is_generating: false },
    true
);
const staleWithRealData = staleC2Test.getRendered().find(el => el.className && el.className.includes('ai-hints-container'));
const staleWithRealHints = staleWithRealData.querySelector('.ai-hints-hint-list').querySelectorAll('li').map(li => li.innerHTML || li.textContent);
if (!staleWithRealHints.includes("Ladakh hint")) throw new Error("Authoritative data should render for the current card");
if (staleWithRealHints.includes("Dementia hint")) throw new Error("Stale raw c2 data must never render when authoritative data is present");

console.log("\n--- TEST 32: RAPID CARD TRANSITIONS DO NOT BLEED ---");
const rapidTest = createMockDOM({ isAddonActive: true, hasData: false });
eval(scriptContent);
window.aiHintsSetup({ id: 'card_a', ord: 0 }, { hints: ["A hint"], options: ["A opt"], correct_answer: "A opt" }, { is_generating: false }, true);
let rapidA = rapidTest.getRendered().find(el => el.className && el.className.includes('ai-hints-container'));
if (!rapidA || !rapidA.querySelector('.ai-hints-hint-list')) throw new Error("Card A should render its hints");
window.aiHintsSetup({ id: 'card_b', ord: 0 }, { hints: ["B hint"], options: ["B opt"], correct_answer: "B opt" }, { is_generating: false }, true);
const rapidB = rapidTest.getRendered().find(el => el.className && el.className.includes('ai-hints-container'));
if (!rapidB || rapidB === rapidA) throw new Error("Card B should replace card A's container");
const rapidBHints = rapidB.querySelector('.ai-hints-hint-list').querySelectorAll('li').map(li => li.innerHTML || li.textContent);
if (!rapidBHints.includes("B hint") || rapidBHints.includes("A hint")) throw new Error("Card B must show only its own hints");
window.aiHintsSetup({ id: 'card_a', ord: 0 }, null, { is_generating: false }, true);
const rapidA2 = rapidTest.getRendered().find(el => el.className && el.className.includes('ai-hints-container'));
if (!rapidA2) throw new Error("Edited card A should render an empty/generate container");
if (rapidA2.querySelector('.ai-hints-hint-list')) throw new Error("Edited card A must not keep stale hints");
const rapidLabels = rapidA2.querySelector('.ai-hints-btn-box').querySelectorAll('button').map(b => b.textContent);
if (!rapidLabels.includes("Generate AI Hints")) throw new Error("Edited card A with no data should offer Generate");

(async () => {
console.log("\n--- TEST 31: SETUP WHILE EDITING IS DEFERRED, NOT DROPPED ---");
const deferredTest = createMockDOM({ isAddonActive: true, hasData: false });
eval(scriptContent);
const deferredBefore = deferredTest.getRendered().find(el => el.className && el.className.includes('ai-hints-container'));
if (!deferredBefore) throw new Error("Initial container should render before the deferred-setup test (test precondition)");

// A setup arriving while an editable element is focused (inline editor, or
// AnkiDroid returning focus to the reviewer after editing the card) must
// not tear down the visible container and drop the render.
global.document.activeElement = { tagName: 'TEXTAREA', isContentEditable: false };
window.aiHintsSetup(
    { id: 'deferred_card', ord: 0 },
    { hints: ["Deferred hint"], options: ["Deferred option"], correct_answer: "Deferred option" },
    { is_generating: false },
    true
);
const deferredDuring = deferredTest.getRendered().find(el => el.className && el.className.includes('ai-hints-container'));
if (deferredDuring !== deferredBefore) throw new Error("Setup while editing must not tear down the visible container");

// Once focus leaves the editable element, the deferred setup renders.
global.document.activeElement = null;
await new Promise(resolve => setTimeout(resolve, 200));
const deferredAfter = deferredTest.getRendered().find(el => el.className && el.className.includes('ai-hints-container'));
if (!deferredAfter || deferredAfter === deferredBefore) throw new Error("Deferred setup should render a fresh container after blur");
const deferredHints = deferredAfter.querySelector('.ai-hints-hint-list').querySelectorAll('li').map(li => li.innerHTML || li.textContent);
if (!deferredHints.includes("Deferred hint")) throw new Error("Deferred setup must render the pushed hints after blur");

console.log("\n--- TEST 33: ANKI-MATHJAX XSS ATTRIBUTES ARE REJECTED ---");
const xssTest = createMockDOM({
    isAddonActive: true,
    hasData: true,
    isAnswerSide: false,
    data: {
        hints: [
            'Unsafe <anki-mathjax block="true" onmouseover="alert(1)" onclick=evil()>x^2</anki-mathjax>',
            'Safe <anki-mathjax block="true">y^2</anki-mathjax>'
        ],
        options: ['<anki-mathjax onerror="alert(2)">z^2</anki-mathjax>'],
        correct_answer: 'z^2'
    }
});
eval(scriptContent);
const xssContainer = xssTest.getRendered().find(el => el.className && el.className.includes('ai-hints-container'));
if (!xssContainer) throw new Error("XSS test should render container");
const xssItems = xssContainer.querySelector('.ai-hints-hint-list').querySelectorAll('li');
const xssUnsafeHtml = xssItems[0].innerHTML;
const xssSafeHtml = xssItems[1].innerHTML;
if (/<anki-mathjax[^>]*onmouseover/i.test(xssUnsafeHtml) || /<anki-mathjax[^>]*onclick/i.test(xssUnsafeHtml)) {
    throw new Error(`Unsafe attribute survived as live HTML inside anki-mathjax: ${xssUnsafeHtml}`);
}
if (!xssUnsafeHtml.includes('&lt;anki-mathjax')) {
    throw new Error(`Unsafe anki-mathjax opening tag should remain HTML-escaped: ${xssUnsafeHtml}`);
}
if (!xssSafeHtml.includes('<anki-mathjax block="true">y^2</anki-mathjax>')) {
    throw new Error(`Safe anki-mathjax tag with block="true" should remain unescaped: ${xssSafeHtml}`);
}

console.log("\n--- TEST 34: COMPANION ANKIDROID EMOJI BUTTONS, SINGLE-LINE BAR & SWIPE TRANSPARENCY ---");
const companionWithData = createMockDOM({ isAddonActive: true, hasData: true, isAnswerSide: false });
global.window.__AI_HINTS_COMPANION__ = true;
global.window.aiHintsOpenCompanion = async () => true;
eval(scriptContent);
const compContainer = companionWithData.getRendered().find(el => el.className && el.className.includes('ai-hints-container'));
if (!compContainer) throw new Error("Companion container should render");
if (compContainer.getAttribute('contenteditable') !== null) {
    throw new Error("Companion container must NOT set contenteditable so AnkiDroid swipes pass through hints and options");
}
const compBtnBox = compContainer.querySelector('.ai-hints-btn-box');
if (!compBtnBox.className.includes('ai-hints-btn-box-compact')) {
    throw new Error(`Companion button bar should use single-line compact class, got: ${compBtnBox.className}`);
}
const compBtns = compBtnBox.querySelectorAll('.ai-hints-btn');
const compLabels = compBtns.map(b => b.textContent);
for (const expected of ['✨', '💡', '🎯', '🗑️', '🔄', '📝']) {
    if (!compLabels.includes(expected)) {
        throw new Error(`Companion with-data missing emoji button ${expected}, got: ${compLabels.join(', ')}`);
    }
}
if (compBtns.some(btn => btn.tagName === 'BUTTON' || typeof btn.onclick === 'function')) {
    throw new Error("Companion controls must be gesture-transparent <div>s without onclick so AnkiDroid swipes work");
}
// Verify generating / lingering / failed states stay emoji-only in Companion mode
const compCardId = global.window.aiHintsCurrentCard.id;
global.window.aiHintsSetGenerating(true, null, null, compCardId, false);
if (compBtns[0].textContent !== '✨') throw new Error(`Companion generating label must be emoji, got: ${compBtns[0].textContent}`);
global.window.aiHintsSetGenerating(true, 'Lingering', null, compCardId, false);
if (compBtns[0].textContent !== '⏳') throw new Error(`Companion lingering label must be emoji, got: ${compBtns[0].textContent}`);
global.window.aiHintsSetGenerating(false, 'Failed', 'Network error', compCardId, false);
if (compBtns[0].textContent !== '❌') throw new Error(`Companion failed label must be emoji, got: ${compBtns[0].textContent}`);

const companionNoData = createMockDOM({ isAddonActive: true, hasData: false, isAnswerSide: false });
global.window.__AI_HINTS_COMPANION__ = true;
global.window.aiHintsOpenCompanion = async () => true;
eval(scriptContent);
const compNoDataBtns = companionNoData.getRendered()
    .find(el => el.className && el.className.includes('ai-hints-container'))
    .querySelector('.ai-hints-btn-box').querySelectorAll('.ai-hints-btn');
const compNoDataLabels = compNoDataBtns.map(b => b.textContent);
for (const expected of ['✨', '⏭️', '🔄']) {
    if (!compNoDataLabels.includes(expected)) {
        throw new Error(`Companion no-data missing emoji button ${expected}, got: ${compNoDataLabels.join(', ')}`);
    }
}

console.log("\n--- TEST 35: EXTRA BUTTONS SHOW ON ANSWER SIDE (COMPANION & STANDALONE) ---");
const compAnswer = createMockDOM({ isAddonActive: true, hasData: true, isAnswerSide: true });
global.window.__AI_HINTS_COMPANION__ = true;
global.window.aiHintsOpenCompanion = async () => true;
global.window.aiHintsUiConfig = { is_generating: false, is_answer_side: true };
eval(scriptContent);
const compAnswerBox = compAnswer.getRendered()
    .find(el => el.className && el.className.includes('ai-hints-container'))
    .querySelector('.ai-hints-btn-box');
if (!compAnswerBox.className.includes('ai-hints-btn-box-compact')) {
    throw new Error("Companion answer-side button bar must stay single-line compact");
}
const compAnswerLabels = compAnswerBox.querySelectorAll('.ai-hints-btn').map(b => b.textContent);
for (const expected of ['✨', '💡', '🎯', '🗑️', '🔄', '📝']) {
    if (!compAnswerLabels.includes(expected)) {
        throw new Error(`Companion answer side missing button ${expected}, got: ${compAnswerLabels.join(', ')}`);
    }
}

const standaloneAnswer = createMockDOM({ isAddonActive: false, hasData: true, isAnswerSide: true, showExtraButtons: false });
eval(scriptContent);
const standaloneAnswerLabels = standaloneAnswer.getRendered()
    .find(el => el.className && el.className.includes('ai-hints-container'))
    .querySelector('.ai-hints-btn-box').querySelectorAll('.ai-hints-btn').map(b => b.textContent);
if (!standaloneAnswerLabels.includes('🔄')) {
    throw new Error(`Standalone answer side should also show extra button 🔄, got: ${standaloneAnswerLabels.join(', ')}`);
}

console.log("\n--- TEST 36: SWIPE PASSTHROUGH CSS ALLOWS HORIZONTAL AND VERTICAL SWIPES ---");
if (scriptContent.includes('touch-action: pan-y;')) {
    throw new Error("template.js must not restrict touch-action to pan-y, which blocks Android horizontal swipes");
}
if (!scriptContent.includes('touch-action: pan-x pan-y;') || !scriptContent.includes('touch-action: manipulation;')) {
    throw new Error("template.js CSS must allow pan-x pan-y on hints/options and manipulation on buttons");
}

console.log("\n--- TEST 37: BRIDGE.JS SETS COMPANION FLAG, SINGLETON GUARD & PRESERVES AUTHORITATIVE ORD ---");
const bridgePath = path.join(__dirname, '..', 'companion', 'app', 'src', 'main', 'assets', 'ai_hints_bridge.js');
const bridgeSource = fs.readFileSync(bridgePath, 'utf8');
if (!bridgeSource.includes('window.__AI_HINTS_COMPANION__ = true;')) {
    throw new Error("ai_hints_bridge.js must synchronously set window.__AI_HINTS_COMPANION__ = true");
}
if (!bridgeSource.includes('window.__aiHintsBridgeInstance')) {
    throw new Error("ai_hints_bridge.js must guard against duplicate script injections via __aiHintsBridgeInstance");
}
if (!bridgeSource.includes('if (!CARD.ordFromApi)')) {
    throw new Error("ai_hints_bridge.js must preserve authoritative CARD.ord from /card_identity instead of clobbering with detectOrd()");
}
if (!bridgeSource.includes('hasRenderedCurrentCard()')) {
    throw new Error("ai_hints_bridge.js must detect missing/replaced .ai-hints-container-rendered in DOM");
}

console.log("\n--- TEST 38: TAPPABLE CONTROLS & HINT/OPTION ITEMS (TAP LOCAL, SWIPE PASSES) ---");
if (compBtns.some(btn => !btn.className.includes('tappable'))) {
    throw new Error("Companion controls must carry the tappable class so taps trigger the button instead of an AnkiDroid tap gesture");
}
const compItems = compContainer.querySelectorAll('li').filter(el => el.tagName === 'LI');
if (compItems.length === 0 || compItems.some(li => !li.className.includes('tappable'))) {
    throw new Error("Hint/option items must carry the tappable class so taps select them instead of an AnkiDroid tap gesture");
}

console.log("\n--- TEST 39: FOREIGN-CARD DATA/EVENTS NEVER BLEED INTO CURRENT CARD ---");
if (!bridgeSource.includes('String(event.nid) !== String(CARD.nid)')) {
    throw new Error("bridge handleEvent must drop events whose nid is not the current card");
}
if (!bridgeSource.includes('String(payloadNid) !== String(CARD.nid)')) {
    throw new Error("bridge applyState must drop /state payloads for a different card");
}
if (!scriptContent.includes('if (dataCardId && !isCurrentCard)')) {
    throw new Error("aiHintsUpdateData must not render data belonging to a different card");
}

console.log("\n--- TEST 40: SKIPPED CARDS DO NOT SHOW CARD-ID WARNING ---");
if (!bridgeSource.includes("function isSkippedCard()") ||
        !bridgeSource.includes("if (isSkippedCard())")) {
    throw new Error("bridge must suppress the could-not-get-card-ID banner on skipped cards");
}

console.log("\n--- TEST 41: TAP SHIELD BLOCKS STATIONARY TAPS WHILE SWIPES PASS THROUGH ---");
{
    let ansCalled = 0;
    const gestureEnv = createMockDOM({ isAddonActive: true, hasData: true, isAnswerSide: false });
    global.window.__AI_HINTS_COMPANION__ = true;
    global.pycmd = (cmd) => { if (cmd === 'ans') ansCalled++; };
    eval(scriptContent);
    const gContainer = gestureEnv.getRendered().find(el => el.className && el.className.includes('ai-hints-container'));
    const gHintBtn = gContainer.querySelector('.ai-hints-btn-box').querySelectorAll('.ai-hints-btn').find(b => b.textContent === '💡');
    const gHintLi = gContainer.querySelector('.ai-hints-hint-list').querySelectorAll('li')[0];
    const gOptLi = gContainer.querySelector('.ai-hints-list').querySelectorAll('li')[0];
    if (!gHintBtn || !gHintLi || !gOptLi) {
        throw new Error("TEST 41 setup failed: expected button, hint li, and option li");
    }

    const runTouchTap = (el) => {
        const ts = el.dispatchEvent({ type: 'touchstart', touches: [{ clientX: 50, clientY: 50 }] });
        const te = el.dispatchEvent({ type: 'touchend', touches: [], changedTouches: [{ clientX: 51, clientY: 51 }] });
        const ck = el.dispatchEvent({ type: 'click' });
        return { ts, te, ck };
    };
    const runTouchSwipe = (el) => {
        const ts = el.dispatchEvent({ type: 'touchstart', touches: [{ clientX: 50, clientY: 50 }] });
        const tm = el.dispatchEvent({ type: 'touchmove', touches: [{ clientX: 110, clientY: 52 }] });
        const te = el.dispatchEvent({ type: 'touchend', touches: [], changedTouches: [{ clientX: 110, clientY: 52 }] });
        const strayClick = el.dispatchEvent({ type: 'click' });
        return { ts, tm, te, strayClick };
    };

    // 1. Button stationary tap: touchend & click stop propagation, action toggles hints
    const hintSection = gContainer.querySelector('.ai-hints-section');
    const beforeDisplay = hintSection.style.display;
    const btnTap = runTouchTap(gHintBtn);
    if (btnTap.ts._propagationStopped || btnTap.ts.defaultPrevented) {
        throw new Error("Button touchstart must not stopPropagation or preventDefault (needed for swipes)");
    }
    if (!btnTap.te._propagationStopped || btnTap.te.defaultPrevented) {
        throw new Error("Button stationary touchend must stopPropagation without preventDefault");
    }
    if (!btnTap.ck._propagationStopped) {
        throw new Error("Button click must stopPropagation so AnkiDroid tap gestures do not fire");
    }
    if (hintSection.style.display === beforeDisplay) {
        throw new Error("Button stationary tap must still toggle hints section");
    }

    // 2. Button swipe: touchstart/touchmove/touchend pass through, stray post-swipe click suppressed
    const afterTapDisplay = hintSection.style.display;
    const btnSwipe = runTouchSwipe(gHintBtn);
    if (btnSwipe.ts._propagationStopped || btnSwipe.tm._propagationStopped || btnSwipe.te._propagationStopped) {
        throw new Error("Button swipe must not stopPropagation on touchstart/touchmove/touchend");
    }
    if (btnSwipe.ts.defaultPrevented || btnSwipe.tm.defaultPrevented || btnSwipe.te.defaultPrevented) {
        throw new Error("Button swipe must not preventDefault on touchstart/touchmove/touchend");
    }
    if (!btnSwipe.strayClick._immediateStopped || !btnSwipe.strayClick.defaultPrevented) {
        throw new Error("Stray post-swipe click on button must be swallowed");
    }
    if (hintSection.style.display !== afterTapDisplay) {
        throw new Error("Swipe over button must not trigger button toggle");
    }

    // 3. Hint li stationary tap vs swipe
    const hintTap = runTouchTap(gHintLi);
    if (!hintTap.te._propagationStopped || !hintTap.ck._propagationStopped) {
        throw new Error("Hint stationary tap must stopPropagation on touchend and click");
    }
    const hintSwipe = runTouchSwipe(gHintLi);
    if (hintSwipe.ts._propagationStopped || hintSwipe.tm._propagationStopped || hintSwipe.te._propagationStopped) {
        throw new Error("Hint swipe must pass through touchstart/touchmove/touchend to AnkiDroid");
    }

    // 4. Option li swipe does NOT select/reveal; stationary tap DOES select/reveal & stops propagation
    ansCalled = 0;
    const optSwipe = runTouchSwipe(gOptLi);
    if (optSwipe.ts._propagationStopped || optSwipe.tm._propagationStopped || optSwipe.te._propagationStopped) {
        throw new Error("Option swipe must pass through touchstart/touchmove/touchend to AnkiDroid");
    }
    if (ansCalled !== 0) {
        throw new Error("Swipe over option must not select option or reveal answer");
    }
    const optTap = runTouchTap(gOptLi);
    if (!optTap.te._propagationStopped || !optTap.ck._propagationStopped) {
        throw new Error("Option stationary tap must stopPropagation on touchend and click");
    }
    if (ansCalled !== 1) {
        throw new Error("Option stationary tap must still reveal answer (pycmd ans)");
    }

    // 5. Bridge clearPress uses capture phase so stopped touchend still cancels long-press timer
    if (!bridgeSource.includes('document.addEventListener(name, clearPress, { passive: true, capture: true })')) {
        throw new Error("ai_hints_bridge.js must attach clearPress in capture phase so tap-shielded touchend cancels long-press");
    }
}


// =========================================================================
// TEST 42: FOREIGN-CARD aiHintsSetGenerating DOES NOT CLEAR is_lingering
// =========================================================================
{
    console.log("\n--- TEST 42: FOREIGN-CARD aiHintsSetGenerating ISOLATION ---");
    createMockDOM({ isAddonActive: true, hasData: false, isAnswerSide: false });
    eval(scriptContent);
    window.aiHintsCurrentCard = { id: "card-A", ord: 0 };
    window.aiHintsUiConfig = {
        is_generating: true,
        is_lingering: true,
        generation_enabled: true,
        show_on_card: true
    };
    window.aiHintsSetGenerating(false, "card-B", true, "Done", "");
    if (!window.aiHintsUiConfig.is_lingering) {
        throw new Error("Foreign-card aiHintsSetGenerating(false) must not clear active card is_lingering");
    }
    if (!window.aiHintsUiConfig.is_generating) {
        throw new Error("Foreign-card aiHintsSetGenerating(false) must not clear active card is_generating");
    }
}

// =========================================================================
// TEST 43: CURRENCY RANGES PRESERVED & INVALID hints_font_size REJECTED
// =========================================================================
{
    console.log("\n--- TEST 43: CURRENCY RANGES & FONT-SIZE VALIDATION ---");
    const env = createMockDOM({ isAddonActive: true, hasData: false, isAnswerSide: false });
    eval(scriptContent);
    window.aiHintsSetup(
        { id: "card-curr", ord: 0 },
        {
            hints: ["Costs $5 to $10 per item, and energy is $E=mc^2$."],
            options: []
        },
        {
            show_on_card: true,
            auto_show_hints: true,
            hints_font_size: "14px; background: red"
        },
        true
    );
    const rendered = env.getRendered().map(el => {
        const lis = el.querySelectorAll ? el.querySelectorAll('li') : [];
        return lis.map(li => li.innerHTML || li.textContent || "").join("\n") + "\n" + (el.innerHTML || el.textContent || "");
    }).join("\n");
    if (!rendered.includes("$5 to $10")) {
        throw new Error("Currency range '$5 to $10' must not be mangled into math delimiters, got: " + rendered);
    }
    if (!rendered.includes("\\(E=mc^2\\)")) {
        throw new Error("Real inline math '$E=mc^2$' must still convert to \\(...\\), got: " + rendered);
    }
    const styleEl = document.getElementById('ai-hints-unified-styles');
    if (styleEl && String(styleEl.textContent || "").includes("background: red")) {
        throw new Error("Invalid hints_font_size CSS injection must be rejected");
    }
}

// =========================================================================
// TEST 44: ESCAPE IN INLINE EDITOR CANCELS INSTEAD OF SAVING (HIG)
// =========================================================================
{
    console.log("\n--- TEST 44: ESCAPE CANCELS INLINE EDIT ---");
    if (!scriptContent.includes("if (key === 'escape') {\n                e.preventDefault();\n                cancelEdit();")) {
        throw new Error("Escape key handler in inline editor must call cancelEdit() instead of saveEdit()");
    }
}

console.log("\nALL JS TESTS PASSED."); process.exit(0);
})().catch(e => { console.error(e); process.exit(1); });
