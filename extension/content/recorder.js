/**
 * Content script — injected dynamically via chrome.scripting.executeScript.
 * Captures user interactions and sends them to the service worker.
 */

(() => {
  if (window.__understudyRecorderActive) return;
  window.__understudyRecorderActive = true;

  const EVENTS_TO_CAPTURE = ["click", "input", "change", "submit"];

  /**
   * Build a selector for an element using priority: id > aria-label > name > tag+class.
   */
  function buildSelector(el) {
    if (el.id) return `#${el.id}`;
    const ariaLabel = el.getAttribute("aria-label");
    if (ariaLabel) return `[aria-label="${ariaLabel}"]`;
    const name = el.getAttribute("name");
    if (name) return `[name="${name}"]`;
    // Fallback: tag + classes
    const tag = el.tagName.toLowerCase();
    const classes = [...el.classList].filter(Boolean).join(".");
    return classes ? `${tag}.${classes}` : tag;
  }

  /**
   * Infer semantic role from element.
   */
  function inferRole(el) {
    const role = el.getAttribute("role");
    if (role) return role;
    const tag = el.tagName.toLowerCase();
    const type = (el.getAttribute("type") || "").toLowerCase();
    if (tag === "button" || type === "submit") return "button";
    if (tag === "input") return `input:${type || "text"}`;
    if (tag === "a") return "link";
    if (tag === "select") return "select";
    if (tag === "textarea") return "textarea";
    return null;
  }

  function handleEvent(e) {
    const el = e.target;
    if (!el || !el.tagName) return;

    const event = {
      type: e.type,
      timestamp: new Date().toISOString(),
      url: window.location.href,
      selector: buildSelector(el),
      semantic_role: inferRole(el),
      value: null,
      screenshot_key: null,
    };

    // Capture value for input-like events
    if (e.type === "input" || e.type === "change") {
      const val = el.value || "";
      // Basic sensitive field detection — redact passwords
      const inputType = (el.getAttribute("type") || "").toLowerCase();
      event.value = inputType === "password" ? "***REDACTED***" : val;
    }

    chrome.runtime.sendMessage({ action: "recordEvent", event });
  }

  for (const eventType of EVENTS_TO_CAPTURE) {
    document.addEventListener(eventType, handleEvent, { capture: true, passive: true });
  }

  // Notify service worker that recorder is active
  chrome.runtime.sendMessage({ action: "recorderReady" });
})();
