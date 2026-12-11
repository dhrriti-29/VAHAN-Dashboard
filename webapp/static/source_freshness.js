(function (root, factory) {
  const freshness = factory();
  if (typeof module === 'object' && module.exports) module.exports = freshness;
  if (root) root.VahanSourceFreshness = freshness;
})(typeof window !== 'undefined' ? window : globalThis, function () {
  'use strict';
  function isoDate(value) {
    const text = String(value || '').trim();
    const iso = text.match(/^(\d{4}-\d{2}-\d{2})/);
    if (iso) return iso[1];
    const named = text.match(/^(\d{1,2})\s+([A-Za-z]{3,})[.,]?\s+(\d{4})$/);
    if (named) {
      const months = {jan:'01',feb:'02',mar:'03',apr:'04',may:'05',jun:'06',jul:'07',aug:'08',sep:'09',oct:'10',nov:'11',dec:'12'};
      const month = months[named[2].slice(0, 3).toLowerCase()];
      if (month) return `${named[3]}-${month}-${named[1].padStart(2, '0')}`;
    }
    const parsed = new Date(text);
    return Number.isFinite(parsed.getTime()) ? parsed.toISOString().slice(0, 10) : null;
  }
  function displayDate(value) {
    const iso = isoDate(value);
    return iso ? new Date(`${iso}T00:00:00Z`).toLocaleDateString('en-GB', {
      day: '2-digit', month: 'short', year: 'numeric', timeZone: 'UTC'
    }) : null;
  }
  function format(sourceDate, snapshotDate) {
    const sourceIso = isoDate(sourceDate);
    if (!sourceIso) return 'Source date unavailable.';
    const sourceLabel = displayDate(sourceIso);
    const snapshotIso = isoDate(snapshotDate);
    if (!snapshotIso) return `Source date: ${sourceLabel}. Latest dashboard snapshot date unavailable.`;
    const snapshotLabel = displayDate(snapshotIso);
    return sourceIso < snapshotIso
      ? `Stale data · retained source date ${sourceLabel}; latest dashboard snapshot ${snapshotLabel}.`
      : `Source date: ${sourceLabel}.`;
  }
  function render(element, sourceDate, snapshotDate) {
    if (!element) return '';
    const message = format(sourceDate, snapshotDate);
    element.textContent = message;
    element.classList.toggle('source-freshness-stale', message.startsWith('Stale data'));
    return message;
  }
  return {isoDate, displayDate, format, render};
});
