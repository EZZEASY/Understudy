/**
 * Popup UI logic — communicates with service worker via messages.
 */

const btnRecord = document.getElementById("btnRecord");
const btnStop = document.getElementById("btnStop");
const btnPlay = document.getElementById("btnPlay");
const statusText = document.getElementById("statusText");
const eventInfo = document.getElementById("eventInfo");
const eventCount = document.getElementById("eventCount");
const workflowInfo = document.getElementById("workflowInfo");
const workflowName = document.getElementById("workflowName");
const paramsSection = document.getElementById("paramsSection");
const paramInputs = document.getElementById("paramInputs");
const runStatus = document.getElementById("runStatus");
const runBadge = document.getElementById("runBadge");

// ── Tab navigation ────────────────────────────────────────────────

const tabs = document.querySelectorAll(".tab");
const panels = document.querySelectorAll(".tab-panel");

tabs.forEach((tab) => {
  tab.addEventListener("click", () => {
    tabs.forEach((t) => t.classList.remove("active"));
    panels.forEach((p) => p.classList.remove("active"));
    tab.classList.add("active");
    document.getElementById(`panel-${tab.dataset.tab}`).classList.add("active");

    if (tab.dataset.tab === "workflows") loadWorkflows();
    if (tab.dataset.tab === "history") loadHistory();
  });
});

// ── State sync ─────────────────────────────────────────────────────

function updateUI(state, evtCount, workflow) {
  const labels = {
    IDLE: "Ready",
    RECORDING: "Recording...",
    PROCESSING: "Synthesizing...",
    READY: "Workflow ready",
  };
  statusText.textContent = labels[state] || state;

  btnRecord.disabled = state !== "IDLE";
  btnStop.disabled = state !== "RECORDING";
  btnPlay.disabled = state !== "READY";

  // Event counter
  if (state === "RECORDING") {
    eventInfo.style.display = "block";
    eventCount.textContent = evtCount;
  } else {
    eventInfo.style.display = "none";
  }

  // Workflow info
  if (workflow && state === "READY") {
    workflowInfo.style.display = "block";
    workflowName.textContent = workflow.name;

    if (workflow.parameters && workflow.parameters.length > 0) {
      paramsSection.style.display = "block";
      paramInputs.innerHTML = "";
      for (const p of workflow.parameters) {
        const input = document.createElement("input");
        input.type = "text";
        input.placeholder = p;
        input.dataset.param = p;
        paramInputs.appendChild(input);
      }
    } else {
      paramsSection.style.display = "none";
    }
  } else {
    workflowInfo.style.display = "none";
  }
}

// Initial state
chrome.runtime.sendMessage({ action: "getState" }, (resp) => {
  if (resp) updateUI(resp.state, resp.eventCount, resp.workflow);
});

// Listen for state changes
chrome.runtime.onMessage.addListener((msg) => {
  if (msg.action === "stateChanged") {
    chrome.runtime.sendMessage({ action: "getState" }, (resp) => {
      if (resp) updateUI(resp.state, resp.eventCount, resp.workflow);
    });
  }
});

// ── Button handlers ────────────────────────────────────────────────

btnRecord.addEventListener("click", () => {
  chrome.runtime.sendMessage({ action: "startRecording" });
});

btnStop.addEventListener("click", () => {
  chrome.runtime.sendMessage({ action: "stopRecording" });
});

btnPlay.addEventListener("click", () => {
  const params = {};
  const inputs = paramInputs.querySelectorAll("input");
  for (const input of inputs) {
    if (input.value) params[input.dataset.param] = input.value;
  }

  chrome.runtime.sendMessage({ action: "playWorkflow", parameters: params }, (resp) => {
    if (resp) {
      showRunStatus(resp.run_id, resp.status);
      pollRunStatus(resp.run_id);
    }
  });
});

function showRunStatus(runId, status) {
  runStatus.style.display = "block";
  runBadge.textContent = status;
  runBadge.className = `status-badge ${status}`;
}

async function pollRunStatus(runId) {
  const poll = setInterval(async () => {
    try {
      const result = await apiClient.getRun(runId);
      showRunStatus(runId, result.status);
      if (result.status === "success" || result.status === "failed") {
        clearInterval(poll);
      }
    } catch {
      clearInterval(poll);
    }
  }, 2000);
}

// ── Settings ───────────────────────────────────────────────────────

const apiUrlInput = document.getElementById("apiUrl");
const authTokenInput = document.getElementById("authToken");
const btnSaveSettings = document.getElementById("btnSaveSettings");

chrome.storage.local.get(["apiBaseUrl", "authToken"], (stored) => {
  if (stored.apiBaseUrl) apiUrlInput.value = stored.apiBaseUrl;
  if (stored.authToken) authTokenInput.value = stored.authToken;
});

btnSaveSettings.addEventListener("click", () => {
  chrome.storage.local.set({
    apiBaseUrl: apiUrlInput.value || "http://localhost:17900",
    authToken: authTokenInput.value || "",
  });
  statusText.textContent = "Settings saved";
  setTimeout(() => {
    chrome.runtime.sendMessage({ action: "getState" }, (resp) => {
      if (resp) updateUI(resp.state, resp.eventCount, resp.workflow);
    });
  }, 1000);
});

// ── Workflows tab ──────────────────────────────────────────────────

const workflowListEl = document.getElementById("workflowList");

async function loadWorkflows() {
  workflowListEl.innerHTML = '<p class="empty-msg">Loading…</p>';
  try {
    const workflows = await apiClient.listWorkflows();
    if (!workflows || workflows.length === 0) {
      workflowListEl.innerHTML = '<p class="empty-msg">No workflows yet</p>';
      return;
    }
    workflowListEl.innerHTML = "";
    for (const wf of workflows) {
      const item = document.createElement("div");
      item.className = "list-item";
      item.addEventListener("click", () => openDetail(wf.workflow_id));

      const deployed = wf.deployment_id;
      const domain = wf.target_domain || "—";

      item.innerHTML = `
        <div class="list-item-title">${esc(wf.name)}</div>
        <div class="list-item-meta">
          <span>${esc(domain)}</span>
          <span class="${deployed ? "badge-deployed" : "badge-draft"}">${deployed ? "Deployed" : "Draft"}</span>
          <span>v${wf.version || 1}</span>
        </div>
      `;
      workflowListEl.appendChild(item);
    }
  } catch (err) {
    workflowListEl.innerHTML = `<p class="empty-msg">Error: ${esc(err.message)}</p>`;
  }
}

function openDetail(workflowId) {
  chrome.tabs.create({ url: chrome.runtime.getURL(`detail/detail.html?id=${workflowId}`) });
}

// ── History tab ────────────────────────────────────────────────────

const historyListEl = document.getElementById("historyList");

async function loadHistory() {
  historyListEl.innerHTML = '<p class="empty-msg">Loading…</p>';
  try {
    const workflows = await apiClient.listWorkflows();
    if (!workflows || workflows.length === 0) {
      historyListEl.innerHTML = '<p class="empty-msg">No workflows yet</p>';
      return;
    }

    // Fetch runs for all workflows in parallel
    const allRuns = [];
    const runPromises = workflows.map(async (wf) => {
      try {
        const runs = await apiClient.listRuns(wf.workflow_id);
        for (const r of runs) {
          r._workflowName = wf.name;
        }
        allRuns.push(...runs);
      } catch {
        // skip workflows with no runs
      }
    });
    await Promise.all(runPromises);

    if (allRuns.length === 0) {
      historyListEl.innerHTML = '<p class="empty-msg">No runs yet</p>';
      return;
    }

    // Sort by start_time descending
    allRuns.sort((a, b) => new Date(b.start_time) - new Date(a.start_time));

    historyListEl.innerHTML = "";
    for (const run of allRuns.slice(0, 30)) {
      const item = document.createElement("div");
      item.className = "list-item";
      item.addEventListener("click", () => openDetail(run.workflow_id));

      const time = new Date(run.start_time).toLocaleString();
      const duration = run.end_time
        ? `${Math.round((new Date(run.end_time) - new Date(run.start_time)) / 1000)}s`
        : "—";

      item.innerHTML = `
        <div class="list-item-title">${esc(run._workflowName || run.workflow_id)}</div>
        <div class="list-item-meta">
          <span class="status-badge ${run.status}">${run.status}</span>
          <span>${time}</span>
          <span>${duration}</span>
        </div>
      `;
      historyListEl.appendChild(item);
    }
  } catch (err) {
    historyListEl.innerHTML = `<p class="empty-msg">Error: ${esc(err.message)}</p>`;
  }
}

// ── Helpers ─────────────────────────────────────────────────────────

function esc(str) {
  const el = document.createElement("span");
  el.textContent = str ?? "";
  return el.innerHTML;
}
