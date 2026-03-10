/**
 * Anonymizer — strip browsing data to minimal passive-discovery fields.
 * Only keeps: domain, path, timestamp, action count. No page content.
 */

const ANONYMIZER = {
  /**
   * Convert a batch of recorded events into a single PassiveRecord.
   * @param {Array} events - Raw recorded events
   * @returns {Object} { domain, path, timestamp, action_count }
   */
  summarize(events) {
    if (!events.length) return null;

    const first = events[0];
    let url;
    try {
      url = new URL(first.url);
    } catch {
      return null;
    }

    return {
      domain: url.hostname,
      path: url.pathname,
      timestamp: new Date().toISOString(),
      action_count: events.length,
    };
  },

  /**
   * Summarize multiple sessions into passive records.
   * Groups events by domain+path.
   */
  summarizeSessions(sessionsMap) {
    const records = [];
    for (const [, events] of Object.entries(sessionsMap)) {
      const record = this.summarize(events);
      if (record) records.push(record);
    }
    return records;
  },
};
