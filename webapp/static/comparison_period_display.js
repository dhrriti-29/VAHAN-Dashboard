(function (root, factory) {
  const display = factory();
  if (typeof module === 'object' && module.exports) module.exports = display;
  if (root) root.vahanComparisonPeriodDisplay = display;
})(typeof window !== 'undefined' ? window : globalThis, function () {
  'use strict';

  const DAY_MS = 86400000;
  const isoDate = value => /^\d{4}-\d{2}-\d{2}$/.test(String(value || ''));
  const parseIso = value => {
    if (!isoDate(value)) return null;
    const time = Date.parse(`${value}T00:00:00Z`);
    return Number.isFinite(time) ? time : null;
  };
  const addDays = (value, days) => {
    const time = parseIso(value);
    return time === null ? null : new Date(time + days * DAY_MS).toISOString().slice(0, 10);
  };

  function summarize(data) {
    const value = data || {};
    const current = value.current_period;
    if (!value.available || !current || !isoDate(current.start) || !isoDate(current.end)
        || !Array.isArray(value.comparison) || value.comparison.length === 0) {
      return {
        available: false,
        message: value.note || 'Exact 30-calendar-day comparison is unavailable because required snapshot boundaries are missing.'
      };
    }

    let previousPeriod;
    if (value.previous_period && isoDate(value.previous_period.start) && isoDate(value.previous_period.end)) {
      previousPeriod = `${value.previous_period.start} to ${value.previous_period.end} (${Number(value.previous_period.days) || 30} calendar days)`;
    } else {
      const days = Number(current.days) || 30;
      const expectedStart = addDays(current.start, -days);
      previousPeriod = expectedStart
        ? `${expectedStart} to ${current.start} — unavailable; exact boundary snapshot ${expectedStart} is missing`
        : 'Unavailable; exact previous-period boundary snapshots are missing';
    }

    const latestSnapshot = value.latest_snapshot;
    const latestTime = parseIso(latestSnapshot);
    const endTime = parseIso(current.end);
    const daysBehind = latestTime !== null && endTime !== null
      ? Math.floor((latestTime - endTime) / DAY_MS)
      : 0;

    return {
      available: true,
      currentPeriod: `${current.start} to ${current.end} (${Number(current.days) || 30} calendar days)`,
      previousPeriod,
      latestSnapshot: isoDate(latestSnapshot) ? latestSnapshot : null,
      daysBehind,
      freshnessWarning: daysBehind > 0
        ? `Latest valid comparison ends ${current.end}; the latest available snapshot is ${latestSnapshot}. The comparison is ${daysBehind} calendar days older and is not current through the latest snapshot.`
        : ''
    };
  }

  return {summarize};
});
