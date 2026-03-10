/**
 * Noise filter — dedup rapid inputs, remove empty clicks, detect undo.
 */

const NOISE_FILTER = {
  /** Minimum ms between same-selector events to not be considered duplicate */
  DEDUP_INTERVAL_MS: 300,

  /** Filter and deduplicate a batch of recorded events */
  filter(events) {
    let filtered = events;
    filtered = this._removeEmptyClicks(filtered);
    filtered = this._deduplicateInputs(filtered);
    filtered = this._removeUndos(filtered);
    return filtered;
  },

  /** Remove clicks with no meaningful target */
  _removeEmptyClicks(events) {
    return events.filter((e) => {
      if (e.type !== "click") return true;
      // Keep if selector is meaningful
      return e.selector && e.selector !== "body" && e.selector !== "html";
    });
  },

  /** Merge rapid consecutive inputs on the same selector into one */
  _deduplicateInputs(events) {
    const result = [];
    for (let i = 0; i < events.length; i++) {
      const curr = events[i];
      if (curr.type !== "input") {
        result.push(curr);
        continue;
      }
      // Look ahead: skip if next event is also input on same selector within interval
      const next = events[i + 1];
      if (
        next &&
        next.type === "input" &&
        next.selector === curr.selector &&
        new Date(next.timestamp) - new Date(curr.timestamp) < this.DEDUP_INTERVAL_MS
      ) {
        continue; // Skip current, keep the later (more complete) value
      }
      result.push(curr);
    }
    return result;
  },

  /** Detect Ctrl+Z / Cmd+Z undo patterns and remove the undone action */
  _removeUndos(events) {
    const result = [];
    for (let i = 0; i < events.length; i++) {
      const e = events[i];
      // Simple heuristic: if value is empty after a previous input on same selector, treat as undo
      if (
        e.type === "input" &&
        e.value === "" &&
        result.length > 0 &&
        result[result.length - 1].type === "input" &&
        result[result.length - 1].selector === e.selector
      ) {
        result.pop(); // Remove the undone input
        continue;
      }
      result.push(e);
    }
    return result;
  },
};
