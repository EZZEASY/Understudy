/**
 * Service worker — state machine + event orchestration.
 * States: IDLE → RECORDING → PROCESSING → READY
 */

/* global apiClient, NOISE_FILTER, ANONYMIZER, chrome */
importScripts("../utils/api_client.js", "../utils/noise_filter.js", "../utils/anonymizer.js");

const State = { IDLE: "IDLE", RECORDING: "RECORDING", PROCESSING: "PROCESSING", READY: "READY" };

let currentState = State.IDLE;
let sessionId = null;
let recordedEvents = [];
let currentWorkflow = null;
let eventBatchBuffer = [];
const BATCH_SIZE = 20;
const BATCH_INTERVAL_MS = 5000;
let batchTimer = null;

// ── State management ───────────────────────────────────────────────

function setState(newState) {
  currentState = newState;
  chrome.storage.local.set({ understudyState: newState });
  // Notify popup
  chrome.runtime.sendMessage({ action: "stateChanged", state: newState }).catch(() => {});
}

// ── Recording ──────────────────────────────────────────────────────

async function startRecording() {
  try {
    const resp = await apiClient.startSession();
    sessionId = resp.session_id;
    recordedEvents = [];
    eventBatchBuffer = [];
    setState(State.RECORDING);

    // Inject content script into active tab
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (tab) {
      await injectRecorder(tab.id);
    }

    // Start batch flush timer
    batchTimer = setInterval(flushBatch, BATCH_INTERVAL_MS);
  } catch (err) {
    console.error("Failed to start recording:", err);
  }
}

async function stopRecording() {
  clearInterval(batchTimer);
  batchTimer = null;
  await flushBatch(); // Send remaining events
  setState(State.PROCESSING);

  try {
    const result = await apiClient.synthesize(sessionId);
    currentWorkflow = result;
    setState(State.READY);
  } catch (err) {
    console.error("Synthesis failed:", err);
    setState(State.IDLE);
  }
}

async function playWorkflow(parameters = {}) {
  if (!currentWorkflow) return;
  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    const startUrl = tab?.url || "about:blank";
    const resp = await apiClient.runWorkflow(currentWorkflow.workflow_id, parameters, startUrl);
    return resp;
  } catch (err) {
    console.error("Execution failed:", err);
  }
}

// ── Content script injection ───────────────────────────────────────

async function injectRecorder(tabId) {
  try {
    await chrome.scripting.executeScript({
      target: { tabId },
      files: ["content/recorder.js"],
    });
  } catch (err) {
    console.warn("Could not inject recorder into tab", tabId, err);
  }
}

// ── Event batching ─────────────────────────────────────────────────

function bufferEvent(event) {
  recordedEvents.push(event);
  eventBatchBuffer.push(event);

  if (eventBatchBuffer.length >= BATCH_SIZE) {
    flushBatch();
  }
}

async function flushBatch() {
  if (!sessionId || eventBatchBuffer.length === 0) return;

  const batch = NOISE_FILTER.filter([...eventBatchBuffer]);
  eventBatchBuffer = [];

  if (batch.length === 0) return;

  try {
    await apiClient.sendEvents(sessionId, batch);
  } catch (err) {
    console.error("Failed to send event batch:", err);
    // Re-buffer on failure
    eventBatchBuffer.push(...batch);
  }
}

// ── Screenshot helper ──────────────────────────────────────────────

async function captureScreenshot() {
  try {
    const dataUrl = await chrome.tabs.captureVisibleTab(null, { format: "png" });
    return dataUrl;
  } catch {
    return null;
  }
}

// ── Tab navigation: re-inject recorder ─────────────────────────────

chrome.tabs.onUpdated.addListener((tabId, changeInfo) => {
  if (currentState === State.RECORDING && changeInfo.status === "complete") {
    injectRecorder(tabId);
    // Record navigation event
    chrome.tabs.get(tabId, (tab) => {
      if (tab?.url) {
        bufferEvent({
          type: "navigate",
          timestamp: new Date().toISOString(),
          url: tab.url,
          selector: "",
          semantic_role: "navigation",
          value: null,
          screenshot_key: null,
        });
      }
    });
  }
});

// ── Message handler ────────────────────────────────────────────────

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  switch (msg.action) {
    case "startRecording":
      startRecording();
      sendResponse({ ok: true });
      break;
    case "stopRecording":
      stopRecording();
      sendResponse({ ok: true });
      break;
    case "playWorkflow":
      playWorkflow(msg.parameters).then((r) => sendResponse(r));
      return true; // async response
    case "recordEvent":
      if (currentState === State.RECORDING) {
        bufferEvent(msg.event);
      }
      break;
    case "getState":
      sendResponse({
        state: currentState,
        eventCount: recordedEvents.length,
        workflow: currentWorkflow,
      });
      break;
    case "recorderReady":
      console.log("Recorder injected in tab", sender.tab?.id);
      break;
  }
});

// ── Passive discovery: daily alarm ─────────────────────────────────

chrome.alarms.create("passiveDiscovery", { periodInMinutes: 1440 }); // 24h

chrome.alarms.onAlarm.addListener(async (alarm) => {
  if (alarm.name !== "passiveDiscovery") return;

  const stored = await chrome.storage.local.get("passiveBuffer");
  const buffer = stored.passiveBuffer || [];
  if (buffer.length === 0) return;

  try {
    const suggestions = await apiClient.analyzePassive(buffer);
    // Notify user of high-confidence suggestions
    for (const s of suggestions) {
      if (s.confidence >= 0.7) {
        chrome.notifications.create({
          type: "basic",
          iconUrl: "icons/icon48.png",
          title: "Understudy: Pattern Detected",
          message: `${s.description} (${s.domain}${s.path_pattern})`,
        });
      }
    }
    // Clear buffer
    await chrome.storage.local.set({ passiveBuffer: [] });
  } catch (err) {
    console.error("Passive analysis failed:", err);
  }
});
