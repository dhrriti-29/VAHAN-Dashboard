(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.VahanMarketPulseReconciliation = factory();
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  const nf = new Intl.NumberFormat('en-IN', {maximumFractionDigits: 0});
  const signed = value => {
    const n = Math.round(Number(value));
    return (n > 0 ? '+' : n < 0 ? '−' : '') + nf.format(Math.abs(n));
  };

  function format(daily, expected) {
    if (!daily || daily.available !== true || !expected) return '';
    const fields = ['positive_manufacturer_changes', 'net_category_change', 'negative_source_adjustment'];
    if (!fields.every(key => daily[key] !== null && daily[key] !== undefined && Number.isFinite(Number(daily[key])))) return '';
    if (typeof daily.period !== 'string' || !daily.period.trim() || daily.period !== expected.period) return '';
    if (daily.days === null || daily.days === undefined || Number(daily.days) !== Number(expected.days)) return '';

    return `${daily.period}: ${signed(daily.positive_manufacturer_changes)} positive manufacturer changes · ` +
      `${signed(daily.net_category_change)} net snapshot movement · ${signed(daily.negative_source_adjustment)} source revisions`;
  }

  return {format};
});
