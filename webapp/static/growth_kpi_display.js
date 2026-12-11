(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.VahanGrowthKpiDisplay = factory();
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  function format(growthPct, growthNote, growthDays, previousDays) {
    const available = growthPct !== null && growthPct !== undefined;
    const value = available
      ? (growthPct >= 0 ? '+' : '−') + Number(Math.abs(growthPct).toFixed(2)).toString().replace(/\.0+$/, '') + '%'
      : '—';
    const label = available
      ? `Daily average · ${growthDays}-day period vs prior ${previousDays}-day period`
      : (typeof growthNote === 'string' ? growthNote.trim() : '');
    return {
      available,
      value,
      className: 'k-value ' + (available ? (growthPct >= 0 ? 'pos' : 'neg') : ''),
      label,
      title: available ? `Average registrations per day, last ${growthDays} days vs prior ${previousDays} days` : ''
    };
  }
  return { format };
});
