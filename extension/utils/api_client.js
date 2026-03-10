/**
 * API client — all backend calls go through here.
 */

const DEFAULT_BASE_URL = "http://localhost:17900";

class ApiClient {
  constructor() {
    this.baseUrl = DEFAULT_BASE_URL;
    this.token = null;
  }

  async init() {
    const stored = await chrome.storage.local.get(["apiBaseUrl", "authToken"]);
    if (stored.apiBaseUrl) this.baseUrl = stored.apiBaseUrl;
    if (stored.authToken) this.token = stored.authToken;
  }

  async _fetch(path, options = {}) {
    await this.init();
    const headers = { "Content-Type": "application/json", ...options.headers };
    if (this.token) {
      headers["Authorization"] = `Bearer ${this.token}`;
    }
    const resp = await fetch(`${this.baseUrl}${path}`, { ...options, headers });
    if (!resp.ok) {
      const body = await resp.text();
      throw new Error(`API ${resp.status}: ${body}`);
    }
    return resp.json();
  }

  // Sessions
  startSession() {
    return this._fetch("/sessions/start", { method: "POST" });
  }

  sendEvents(sessionId, events) {
    return this._fetch(`/sessions/${sessionId}/events`, {
      method: "POST",
      body: JSON.stringify({ session_id: sessionId, events }),
    });
  }

  synthesize(sessionId) {
    return this._fetch(`/sessions/${sessionId}/synthesize`, { method: "POST" });
  }

  // Workflows
  listWorkflows() {
    return this._fetch("/workflows/");
  }

  getWorkflow(id) {
    return this._fetch(`/workflows/${id}`);
  }

  deleteWorkflow(id) {
    return this._fetch(`/workflows/${id}`, { method: "DELETE" });
  }

  // Execution
  runWorkflow(workflowId, parameters = {}, startUrl = "about:blank") {
    return this._fetch(`/workflows/${workflowId}/run`, {
      method: "POST",
      body: JSON.stringify({ parameters, start_url: startUrl }),
    });
  }

  deployWorkflow(workflowId) {
    return this._fetch(`/workflows/${workflowId}/deploy`, { method: "POST" });
  }

  listRuns(workflowId) {
    return this._fetch(`/workflows/${workflowId}/runs`);
  }

  getRun(runId) {
    return this._fetch(`/runs/${runId}`);
  }

  // Passive
  analyzePassive(records) {
    return this._fetch("/passive/analyze", {
      method: "POST",
      body: JSON.stringify({ records }),
    });
  }
}

// Singleton
const apiClient = new ApiClient();
