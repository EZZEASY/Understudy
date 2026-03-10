/**
 * Workflow detail page logic.
 */

const workflowId = new URLSearchParams(location.search).get("id");

const wfTitle = document.getElementById("wfTitle");
const infoGrid = document.getElementById("infoGrid");
const codeSection = document.getElementById("codeSection");
const codeBlock = document.getElementById("codeBlock");
const paramArea = document.getElementById("paramArea");
const btnDeploy = document.getElementById("btnDeploy");
const btnRun = document.getElementById("btnRun");
const actionStatus = document.getElementById("actionStatus");
const healSection = document.getElementById("healSection");
const healList = document.getElementById("healList");
const runsArea = document.getElementById("runsArea");
const backLink = document.getElementById("backLink");

let workflow = null;

backLink.addEventListener("click", (e) => {
  e.preventDefault();
  window.close();
});

// ── Load workflow ──────────────────────────────────────────────────

async function init() {
  if (!workflowId) {
    wfTitle.textContent = "No workflow ID";
    return;
  }

  try {
    workflow = await apiClient.getWorkflow(workflowId);
  } catch (err) {
    wfTitle.textContent = `Error: ${err.message}`;
    return;
  }

  wfTitle.textContent = workflow.name || workflowId;
  renderInfo();
  renderCode();
  renderParams();
  renderHealHistory();
  loadRuns();

  btnDeploy.disabled = false;
  btnRun.disabled = !workflow.deployment_id;
}

// ── Info section ───────────────────────────────────────────────────

function renderInfo() {
  const fields = [
    ["Workflow ID", workflow.workflow_id],
    ["Version", `v${workflow.version || 1}`],
    ["Target Domain", workflow.target_domain || "—"],
    ["Status", workflow.deployment_id ? "Deployed" : "Draft"],
    ["Deployment ID", workflow.deployment_id || "—"],
    ["Created", workflow.created_at ? new Date(workflow.created_at).toLocaleString() : "—"],
  ];

  infoGrid.innerHTML = fields
    .map(
      ([label, value]) => `
    <div>
      <div class="info-label">${esc(label)}</div>
      <div class="info-value">${esc(String(value))}</div>
    </div>`
    )
    .join("");
}

// ── Code section ───────────────────────────────────────────────────

function renderCode() {
  if (!workflow.code) return;
  codeSection.style.display = "block";
  codeBlock.innerHTML = highlightPython(workflow.code);
}

function highlightPython(code) {
  // Escape HTML first
  let html = esc(code);

  // Comments
  html = html.replace(/(#.*)/g, '<span class="cmt">$1</span>');
  // Strings (double and single quoted, non-greedy)
  html = html.replace(/("""[\s\S]*?"""|'''[\s\S]*?'''|"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')/g, '<span class="str">$1</span>');
  // Keywords
  const kws = "def|class|import|from|return|if|elif|else|for|while|try|except|finally|with|as|async|await|yield|pass|break|continue|raise|not|and|or|in|is|None|True|False";
  html = html.replace(new RegExp(`\\b(${kws})\\b`, "g"), '<span class="kw">$1</span>');
  // Function calls
  html = html.replace(/\b([a-zA-Z_]\w*)\s*(?=\()/g, '<span class="fn">$1</span>');
  // Numbers
  html = html.replace(/\b(\d+\.?\d*)\b/g, '<span class="num">$1</span>');

  return html;
}

// ── Parameters ─────────────────────────────────────────────────────

function renderParams() {
  const params = workflow.parameters || [];
  if (params.length === 0) return;

  paramArea.innerHTML = params
    .map(
      (p) => `
    <div class="param-row">
      <label>${esc(p)}</label>
      <input type="text" data-param="${esc(p)}" placeholder="value">
    </div>`
    )
    .join("");
}

function collectParams() {
  const params = {};
  paramArea.querySelectorAll("input[data-param]").forEach((input) => {
    if (input.value) params[input.dataset.param] = input.value;
  });
  return params;
}

// ── Heal history ───────────────────────────────────────────────────

function renderHealHistory() {
  const history = workflow.heal_history || [];
  if (history.length === 0) return;

  healSection.style.display = "block";
  healList.innerHTML = history
    .map((h) => `<li>v${h.version} — ${esc(h.reason || "auto-heal")} (${new Date(h.timestamp).toLocaleString()})</li>`)
    .join("");
}

// ── Actions ────────────────────────────────────────────────────────

btnDeploy.addEventListener("click", async () => {
  btnDeploy.disabled = true;
  actionStatus.textContent = "Deploying…";
  try {
    const result = await apiClient.deployWorkflow(workflowId);
    actionStatus.textContent = `Deployed: ${result.deployment_id}`;
    workflow.deployment_id = result.deployment_id;
    btnRun.disabled = false;
    renderInfo();
  } catch (err) {
    actionStatus.textContent = `Deploy failed: ${err.message}`;
  } finally {
    btnDeploy.disabled = false;
  }
});

btnRun.addEventListener("click", async () => {
  btnRun.disabled = true;
  actionStatus.textContent = "Starting run…";
  try {
    const resp = await apiClient.runWorkflow(workflowId, collectParams());
    actionStatus.textContent = `Run started: ${resp.run_id} (${resp.status})`;
    // Reload runs after a short delay
    setTimeout(loadRuns, 3000);
  } catch (err) {
    actionStatus.textContent = `Run failed: ${err.message}`;
  } finally {
    btnRun.disabled = false;
  }
});

// ── Run history ────────────────────────────────────────────────────

async function loadRuns() {
  runsArea.innerHTML = '<p class="loading">Loading…</p>';
  try {
    const runs = await apiClient.listRuns(workflowId);
    if (!runs || runs.length === 0) {
      runsArea.innerHTML = '<p class="loading" style="color:#666;">No runs yet</p>';
      return;
    }
    renderRunsTable(runs);
  } catch (err) {
    runsArea.innerHTML = `<p class="loading" style="color:#e94560;">Error: ${esc(err.message)}</p>`;
  }
}

function renderRunsTable(runs) {
  let html = `<table>
    <thead><tr><th>Status</th><th>Started</th><th>Duration</th><th>Error</th></tr></thead>
    <tbody>`;

  for (const run of runs) {
    const time = new Date(run.start_time).toLocaleString();
    const duration = run.end_time
      ? `${Math.round((new Date(run.end_time) - new Date(run.start_time)) / 1000)}s`
      : "—";
    const error = run.error_msg ? `<span class="error-text" title="${esc(run.error_msg)}">${esc(run.error_msg)}</span>` : "—";

    html += `<tr>
      <td><span class="badge ${run.status}">${run.status}</span></td>
      <td>${time}</td>
      <td>${duration}</td>
      <td>${error}</td>
    </tr>`;
  }
  html += "</tbody></table>";
  runsArea.innerHTML = html;
}

// ── Helpers ─────────────────────────────────────────────────────────

function esc(str) {
  const el = document.createElement("span");
  el.textContent = str ?? "";
  return el.innerHTML;
}

// ── Start ──────────────────────────────────────────────────────────

init();
