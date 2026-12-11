(function (root, factory) {
  const accounting = factory();
  if (typeof module === 'object' && module.exports) module.exports = accounting;
  if (root) root.vahanCompanyFuelAccounting = accounting;
})(typeof window !== 'undefined' ? window : globalThis, function () {
  'use strict';
  function dominantIndex(company) {
    const values = Array.isArray(company && company.pct) ? company.pct : [];
    if (!values.length) return -1;
    return values.reduce((best, value, index) => Number(value) > Number(values[best]) ? index : best, 0);
  }
  function buildDisplayRows(companies, buckets, focus, showAll) {
    const source = Array.isArray(companies) ? companies : [];
    const fuelBuckets = Array.isArray(buckets) ? buckets : [];
    const isCollapsed = company => {
      if (company.is_other) return false;
      const index = dominantIndex(company);
      return !showAll && index >= 0 && Number(company.pct[index]) >= 98 && index !== focus;
    };
    const visible = source.filter(company => !isCollapsed(company));
    const collapsed = source.filter(isCollapsed);
    const rows = visible.map(company => ({...company, is_collapsed: false, represented_companies: [company.company]}));
    if (collapsed.length) {
      const groups = new Map();
      collapsed.forEach(company => {
        const index = dominantIndex(company);
        if (!groups.has(index)) groups.set(index, []);
        groups.get(index).push(company);
      });
      for (const [index, members] of groups) {
        const values = fuelBuckets.map((_, bucketIndex) => members.reduce(
          (sum, company) => sum + Number(company.values && company.values[bucketIndex] || 0), 0));
        const total = members.reduce((sum, company) => sum + Number(company.total || 0), 0);
        rows.push({
          company: `${fuelBuckets[index] || 'Unclassified'} · ${members.length} collapsed manufacturer${members.length === 1 ? '' : 's'}`,
          total, values, pct: values.map(value => total ? value / total * 100 : 0),
          is_other: false, is_collapsed: true, represented_companies: members.map(company => company.company)
        });
      }
    }
    return {rows, collapsed};
  }
  return {dominantIndex, buildDisplayRows};
});
