
let DATA = null;
const formatPercent = value => Number(value).toFixed(2).replace(/\.?0+$/, '');
const charts = {};
let companyEvMarketChart = null;
let evLeaderRequestId = 0;
let evGroupRequestId = 0;

function fetchDashboardJson(url) {
  return fetch(url).then(async response => {
    const body = await response.json().catch(() => ({}));
    if (!response.ok) {
      const error = new Error(body.message || `Request failed (${response.status})`);
      error.snapshotValidation = body.error === 'snapshot_validation';
      throw error;
    }
    return body;
  });
}

function formatCount(value) {
  return value == null ? 'N/A' : Number(value).toLocaleString('en-IN');
}

function formatEvPercent(value) {
  if (value == null || !Number.isFinite(Number(value))) return 'N/A';
  const rendered = Number(value).toFixed(4).replace(/0+$/, '').replace(/\.$/, '');
  const [whole, fraction = ''] = rendered.split('.');
  return `${whole}.${fraction.padEnd(2, '0')}%`;
}

function renderEvClassAnalysis(data) {
  const host = document.getElementById('evLeaderTable');
  const summary = document.getElementById('evClassSummary');
  const context = document.getElementById('evLeaderContext');
  const warning = document.getElementById('evProvenanceWarning');
  const sub = document.getElementById('evLeaderSub');
  if (!host || !summary) return;

  if (!data.available) {
    summary.innerHTML = '';
    host.innerHTML = `<p class="load-error">${escapeHtml(data.error || 'Validated EV class data is unavailable.')}</p>`;
    if (context) context.textContent = 'Source date unavailable. No category values are shown because the validated source could not be reconciled.';
    if (warning) warning.textContent = '';
    return;
  }

  if (sub) sub.textContent = 'EV registrations include PURE EV and ELECTRIC(BOV). Manufacturer totals use the VAHAN TOTAL column once.';
  if (context) {
    context.textContent = `${data.vehicle_class} · Source ${data.source_file} · ${window.VahanSourceFreshness.format(data.capture_date, data.latest_snapshot_date)}`;
    const sourceDate = window.VahanSourceFreshness.isoDate(data.capture_date);
    const snapshotDate = window.VahanSourceFreshness.isoDate(data.latest_snapshot_date);
    context.classList.toggle('source-freshness-stale', Boolean(sourceDate && snapshotDate && sourceDate < snapshotDate));
  }
  summary.innerHTML = [
    ['Class registrations', data.category_total_registrations],
    ['PURE EV', data.pure_ev_registrations],
    ['ELECTRIC(BOV)', data.electric_bov_registrations],
    ['Combined EV', data.ev_registrations],
    ['Class EV penetration', formatEvPercent(data.category_ev_penetration_pct)],
    ['Manufacturers with EVs', data.manufacturers_with_ev]
  ].map(([label, value]) => `<div class="ev-class-kpi"><span>${escapeHtml(label)}</span><strong>${typeof value === 'number' ? formatCount(value) : escapeHtml(value)}</strong></div>`).join('');

  const rows = data.rows || [];
  if (!rows.length) {
    host.innerHTML = '<p class="trend-note">No manufacturers have positive EV registrations in this source class. Class totals remain available above.</p>';
  } else {
    host.innerHTML = `<div class="table-wrap" tabindex="0"><table class="perf ev-performance-table"><thead><tr><th class="l">Rank</th><th class="l">Manufacturer</th><th>Total registrations</th><th>PURE EV</th><th>ELECTRIC(BOV)</th><th>Combined EV</th><th>Share of class EVs</th><th>Manufacturer EV penetration</th></tr></thead><tbody>${rows.map(r => `<tr><td class="l">${formatCount(r.rank)}</td><td class="l co">${escapeHtml(r.manufacturer)}</td><td>${formatCount(r.total_registrations)}</td><td>${formatCount(r.pure_ev_registrations)}</td><td>${formatCount(r.electric_bov_registrations)}</td><td>${formatCount(r.ev_registrations)}</td><td>${formatEvPercent(r.ev_market_share_pct)}</td><td>${formatEvPercent(r.manufacturer_ev_penetration_pct)}</td></tr>`).join('')}</tbody></table></div>`;
  }
  if (warning) warning.textContent = `EV definition: ${data.ev_fuel_labels.join(' + ')}. Denominator: each manufacturer's source TOTAL. ${data.scope_warning}`;
}

function loadEvLeaderTable(vehicleClass) {
  const requestId = ++evLeaderRequestId;
  const host = document.getElementById('evLeaderTable');
  if (!host || !vehicleClass) return;
  host.innerHTML = '<p class="trend-note">Loading validated manufacturer data…</p>';
  fetch('/api/ev/source-class/' + encodeURIComponent(vehicleClass))
    .then(response => response.json().then(data => ({ok: response.ok, data})))
    .then(({ok, data}) => {
      if (requestId !== evLeaderRequestId) return;
      if (!ok && !data.error) data.error = 'Validated EV class data could not be loaded.';
      renderEvClassAnalysis(data);
    })
    .catch(error => {
      if (requestId !== evLeaderRequestId) return;
      renderEvClassAnalysis({available: false, error: 'Validated EV manufacturer data could not be loaded.'});
      console.error(error);
    });
}

function initializeEvClassAnalysis() {
  const select = document.getElementById('evSourceClass');
  if (!select) return;
  fetch('/api/ev/source-classes')
    .then(response => response.json().then(data => ({ok: response.ok, data})))
    .then(({ok, data}) => {
      if (!ok || !data.available || !data.classes?.length) {
        select.innerHTML = '<option value="">Source classes unavailable</option>';
        renderEvClassAnalysis({available: false, error: data.error || 'Validated December 10 class data is unavailable.'});
        return;
      }
      select.innerHTML = data.classes.map(name => `<option value="${escapeHtml(name)}">${escapeHtml(name)}</option>`).join('');
      select.value = data.classes.includes('TWO_WHEELER_NT') ? 'TWO_WHEELER_NT' : data.classes[0];
      select.addEventListener('change', () => loadEvLeaderTable(select.value));
      loadEvLeaderTable(select.value);
    })
    .catch(error => {
      select.innerHTML = '<option value="">Source classes unavailable</option>';
      renderEvClassAnalysis({available: false, error: 'Validated EV source classes could not be loaded.'});
      console.error(error);
    });
}

function renderEvGroupStatuses(groups) {
  const host = document.getElementById('evGroupStatuses');
  if (!host) return;
  host.innerHTML = groups.filter(item => item.available).map(item => `<div class="ev-group-status is-available"><b>${escapeHtml(item.group)}</b><span>Available</span></div>`).join('');
}

function renderEvGroupAnalysis(data) {
  const summaryHost = document.getElementById('evGroupSummary');
  const topHost = document.getElementById('evGroupTop5');
  const tableHost = document.getElementById('evGroupManufacturerTable');
  const context = document.getElementById('evGroupContext');
  const provenance = document.getElementById('evGroupProvenance');
  if (!summaryHost || !tableHost) return;
  if (!data.available) {
    summaryHost.innerHTML = '';
    if (topHost) topHost.innerHTML = '';
    tableHost.innerHTML = `<p class="load-error">${escapeHtml(data.reason || data.error || 'This group is unavailable in the validated source.')}</p>`;
    if (context) context.textContent = `${data.group || 'Selected group'} · ${data.status || 'Unavailable'}${data.reason ? ` · ${data.reason}` : ''}`;
    if (provenance) provenance.textContent = '';
    return;
  }
  const s = data.summary;
  summaryHost.innerHTML = [
    ['Group registrations', formatCount(s.total_registrations)],
    ['PURE EV', formatCount(s.pure_ev_registrations)],
    ['ELECTRIC(BOV)', formatCount(s.electric_bov_registrations)],
    ['Combined EV', formatCount(s.ev_registrations)],
    ['Category EV penetration', formatEvPercent(s.category_ev_penetration_pct)],
    ['Source classes', (s.source_classes || []).length]
  ].map(([label, value]) => `<div class="ev-class-kpi"><span>${escapeHtml(label)}</span><strong>${typeof value === 'number' ? formatCount(value) : escapeHtml(value)}</strong></div>`).join('');
  const top = data.top_manufacturers || [];
  if (topHost) topHost.innerHTML = `<h3>Top five manufacturers by EV registrations</h3>${top.length ? `<ol>${top.map(r => `<li><span>${formatCount(r.rank)} · ${escapeHtml(r.manufacturer)}</span><b>${formatCount(r.ev_registrations)}</b></li>`).join('')}</ol>` : '<p class="trend-note">No manufacturers have positive EV registrations in this group.</p>'}`;
  const rows = data.manufacturers || [];
  tableHost.innerHTML = rows.length ? `<div class="table-wrap" tabindex="0"><table class="perf ev-performance-table"><thead><tr><th class="l">Rank</th><th class="l">Manufacturer</th><th>Total registrations</th><th>PURE EV</th><th>ELECTRIC(BOV)</th><th>Combined EV</th><th>Manufacturer share of group EVs</th><th>Manufacturer EV penetration</th></tr></thead><tbody>${rows.map(r => `<tr><td class="l">${formatCount(r.rank)}</td><td class="l co">${escapeHtml(r.manufacturer)}</td><td>${formatCount(r.total_registrations)}</td><td>${formatCount(r.pure_ev_registrations)}</td><td>${formatCount(r.electric_bov_registrations)}</td><td>${formatCount(r.ev_registrations)}</td><td>${formatEvPercent(r.ev_market_share_pct)}</td><td>${formatEvPercent(r.manufacturer_ev_penetration_pct)}</td></tr>`).join('')}</tbody></table></div>` : '<p class="trend-note">No manufacturer rows are available for this group.</p>';
  if (context) {
    const meta = data.metadata || {};
    const title = Array.isArray(meta.report_title) ? meta.report_title.join('; ') : meta.report_title;
    context.textContent = `${data.group} · Captured ${meta.capture_date || 'date unavailable'} · ${title || 'VAHAN Maker × Fuel'} · ${meta.reporting_period || 'reporting period unavailable'}`;
    context.classList.remove('source-freshness-stale');
  }
  if (provenance) {
    const meta = data.metadata || {};
    provenance.textContent = `EV definition: ${meta.ev_definition || 'PURE EV + ELECTRIC(BOV)'}. Category EV penetration = group EV / group total. Manufacturer EV market share = manufacturer EV / group EV. Manufacturer EV penetration = manufacturer EV / that manufacturer's total in the group. Source run ${meta.source_run_id || 'unavailable'} · Scope evidence: ${meta.scope_evidence || 'unavailable'}. ${meta.scope_warning || ''}`;
  }
}

function loadEvDashboardGroup(group) {
  const requestId = ++evGroupRequestId;
  const host = document.getElementById('evGroupManufacturerTable');
  if (host) host.innerHTML = '<p class="trend-note">Loading manufacturer detail for the selected group…</p>';
  fetchDashboardJson('/api/ev/dashboard-group/' + encodeURIComponent(group))
    .then(data => { if (requestId === evGroupRequestId) renderEvGroupAnalysis(data); })
    .catch(error => {
      if (requestId !== evGroupRequestId) return;
      renderEvGroupAnalysis({available: false, group, error: 'EV group detail could not be loaded.'});
      console.error(error);
    });
}

function initializeEvDashboardGroups() {
  const select = document.getElementById('evDashboardGroup');
  if (!select) return;
  fetchDashboardJson('/api/ev/dashboard-groups')
    .then(data => {
      if (!data.available || !Array.isArray(data.groups)) throw new Error(data.error || 'Validated EV group summary is unavailable.');
      renderEvGroupStatuses(data.groups);
      select.innerHTML = data.groups.filter(item => item.available).map(item => `<option value="${escapeHtml(item.group)}">${escapeHtml(item.group)}</option>`).join('');
      select.addEventListener('change', () => loadEvDashboardGroup(select.value));
      const firstAvailable = data.groups.find(item => item.available);
      if (firstAvailable) {
        select.value = firstAvailable.group;
        loadEvDashboardGroup(select.value);
      } else {
        renderEvGroupAnalysis({available: false, error: 'No dashboard group is available in this source.'});
      }
    })
    .catch(error => {
      select.innerHTML = '<option value="">Group data unavailable</option>';
      renderEvGroupAnalysis({available: false, error: 'Validated 10-group EV analysis could not be loaded.'});
      console.error(error);
    });
}

function escapeHtml(value) { return String(value ?? '').replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch])); }

function loadCompanyEvTrend() {
  const name = document.getElementById('evTrendCompany')?.value || DATA?.ev_trend_companies?.[0];
  if (!name) return;
  fetch('/api/ev/trend/' + encodeURIComponent(name)).then(r => { if (!r.ok) throw new Error('EV trend request failed'); return r.json(); })
    .then(result => {
      const series = result.ev_trend || [];
      const note = document.getElementById('evTrendNote');
      if (!series.length) { window.VahanSourceFreshness.render(note, null, DATA?.as_of); return; }
      if (note) {
        const latestObserved = [...series].reverse().find(point => point.observed && point.capture_date);
        const sourceDate = latestObserved?.capture_date;
        const sourceFreshness = window.VahanSourceFreshness.format(sourceDate, DATA?.as_of);
        const latestMonth = latestObserved?.month || result.meta?.latest_complete_month;
        note.textContent = `${sourceFreshness}${latestMonth ? ` · Latest plotted month: ${latestMonth}.` : ''}`;
        note.classList.toggle('source-freshness-stale', sourceFreshness.startsWith('Stale data'));
      }
      const canvas = document.getElementById('companyEVMarketTrend');
      if (!canvas) return;
      if (!chartCanvasIsMeasurable(canvas)) { setTimeout(loadCompanyEvTrend, 250); return; }
      if (companyEvMarketChart) companyEvMarketChart.destroy();
      companyEvMarketChart = new Chart(canvas, {
        type: 'line',
        data: {labels: series.map(x => x.label), datasets: [{
          label: 'PURE EV / manufacturer TOTAL', data: series.map(x => x.ev_pct),
          borderColor: '#22e3b5', backgroundColor: '#22e3b522',
          pointBackgroundColor: series.map(x => x.observed ? '#22e3b5' : 'transparent'),
          pointStyle: series.map(x => x.observed ? 'circle' : 'cross'),
          tension: 0.2, spanGaps: false
        }]},
        options: {responsive: true, maintainAspectRatio: false, interaction: {mode: 'nearest', intersect: true}, plugins: {
          legend: {display: false},
          tooltip: {callbacks: {
            title: items => series[items[0].dataIndex].month,
            label: c => { const x = series[c.dataIndex]; return [
              `EV penetration: ${formatPercent(c.parsed.y)}%`,
              `PURE EV: ${Number(x.ev_units).toLocaleString('en-IN')}`,
              `Manufacturer TOTAL: ${Number(x.total).toLocaleString('en-IN')}`,
              `Status: ${x.period_status}`,
              `Captured: ${x.capture_date}`,
              `Source: ${x.source_file}`
            ]; }
          }}
        }, scales: {
          x: {ticks: {color: '#a8b8ca'}, grid: {color: 'rgba(130,160,195,.12)'}},
          y: {beginAtZero: true, ticks: {color: '#a8b8ca', callback: v => `${v}%`}, grid: {color: 'rgba(130,160,195,.12)'}}
        }}
      });
    }).catch(error => { window.VahanSourceFreshness.render(document.getElementById('evTrendNote'), null, DATA?.as_of); console.error(error); });
}

function loadBusinessInsights(data) {
  const host = document.getElementById('businessInsights');
  if (!host) return;
  const total = Number(data.total) || 0;
  const categories = [...(data.category_totals || [])].sort((a,b)=>b.value-a.value);
  const companies = [...(data.market || [])].filter(x=>!x.is_other).sort((a,b)=>b.value-a.value);
  const ev = [...(data.ev_category || [])].sort((a,b)=>Number(b.ev_pct)-Number(a.ev_pct));
  const cards = [];
  if (companies[0] && total) cards.push({label:'Market leader',title:companies[0].company,body:`${formatPercent(companies[0].share)}% of the latest registration snapshot · ${Number(companies[0].value).toLocaleString('en-IN')} registrations. Snapshot ${data.as_of}.`});
  if (categories[0] && total) cards.push({label:'Category concentration',title:`${categories[0].label} leads`,body:`${formatPercent(categories[0].value/total*100)}% of the ${total.toLocaleString('en-IN')} registrations in snapshot ${data.as_of}.`});
  if (ev[0]) cards.push({label:'EV adoption',title:`${ev[0].category} · ${formatPercent(ev[0].ev_pct)}%`,body:`Highest penetration among categories in the national Category × Fuel report. The report uses its own denominator and date.`});
  host.innerHTML = cards.map(x=>`<article class="insight-card"><span class="eyebrow">${escapeHtml(x.label)}</span><h3>${escapeHtml(x.title)}</h3><p>${escapeHtml(x.body)}</p></article>`).join('') || '<article class="insight-card"><p>No verified observations are available.</p></article>';
  fetch('/api/category/Total').then(r => { if (!r.ok) throw new Error('Share movement request failed'); return r.json(); }).then(result => {
    const movement = result.share_movers;
    if (!movement?.available) return;
    const best = movement.gainers?.[0], weakest = movement.losers?.[0];
    const period = movement.current_period;
    const date = `${period.start_date} to ${period.end_date}`;
    if (best) cards.push({label:'Share gainer',title:best.company,body:`Gained ${formatPercent(best.change_pp)} percentage points over ${date}; shares compare observed intervals against the full national market denominator.`});
    if (weakest) cards.push({label:'Share decliner',title:weakest.company,body:`Lost ${formatPercent(Math.abs(Number(weakest.change_pp)))} percentage points over ${date}; shares compare observed intervals against the full national market denominator.`});
    host.innerHTML = cards.map(x=>`<article class="insight-card"><span class="eyebrow">${escapeHtml(x.label)}</span><h3>${escapeHtml(x.title)}</h3><p>${escapeHtml(x.body)}</p></article>`).join('');
  }).catch(error => console.error('Business share insights could not be loaded:', error));
}

const fmt = n => new Intl.NumberFormat('en-IN', {
  notation: 'compact',
  maximumFractionDigits: 1
}).format(n || 0);

const CAT_KEYS = [
  '2W', '3W', '4W', 'Goods Vehicles',
  'Public Service Vehicle', 'Tractor', 'Trailer',
  'Construction Equipment Vehicle', 'Ambulance / Hearses',
  'Special Category Vehicles'
];

const CAT_COLORS = {
  '2W': '#38bdf8',
  '3W': '#22e3b5',
  '4W': '#8b7cff',
  'Goods Vehicles': '#ff5d7d',
  'Public Service Vehicle': '#f6b73c',
  'Tractor': '#a3e635',
  'Trailer': '#f472b6',
  'Construction Equipment Vehicle': '#fb923c',
  'Ambulance / Hearses': '#60a5fa',
  'Special Category Vehicles': '#c084fc',
  'Commercial': '#f6b73c',
  'Total': '#53c8ff'
};

const grid = 'rgba(130,160,195,.12)';
const tick = '#a8b8ca';
const text = '#f4f8ff';

Chart.defaults.color = text;
Chart.defaults.font.family = 'Inter, Arial, sans-serif';
Chart.defaults.devicePixelRatio = window.devicePixelRatio || 1;

const deferredChartRenders = new Map();
const observedChartParents = new WeakSet();

function chartCanvas(id) {
  return typeof id === 'string' ? document.getElementById(id) : id;
}

function chartCanvasIsMeasurable(canvas) {
  if (!canvas || !canvas.isConnected || canvas.closest('[hidden]')) return false;
  const parent = canvas.parentElement;
  if (!parent) return false;
  const rect = parent.getBoundingClientRect();
  return rect.width > 1 && rect.height > 1;
}

function canvasIsWithin(root, canvas) {
  return root === document || root === canvas || root.contains(canvas);
}

function resizeChartForCurrentDisplay(chart) {
  if (!chart || !chartCanvasIsMeasurable(chart.canvas)) return;
  chart.options.devicePixelRatio = window.devicePixelRatio || 1;
  chart.resize();
}

function refreshChartsIn(root = document) {
  requestAnimationFrame(() => {
    for (const [id, render] of deferredChartRenders) {
      const canvas = chartCanvas(id);
      if (!canvasIsWithin(root, canvas) || !chartCanvasIsMeasurable(canvas)) continue;
      deferredChartRenders.delete(id);
      render();
    }

    requestAnimationFrame(() => {
      Object.values(Chart.instances || {}).forEach(chart => {
        if (canvasIsWithin(root, chart.canvas)) resizeChartForCurrentDisplay(chart);
      });
    });
  });
}

function deferChartUntilVisible(id, render) {
  const canvas = chartCanvas(id);
  if (chartCanvasIsMeasurable(canvas)) {
    deferredChartRenders.delete(id);
    return false;
  }

  deferredChartRenders.set(id, render);
  const parent = canvas && canvas.parentElement;
  if (parent && !observedChartParents.has(parent) && typeof ResizeObserver !== 'undefined') {
    observedChartParents.add(parent);
    new ResizeObserver(() => {
      if (!chartCanvasIsMeasurable(canvas)) return;
      const pending = deferredChartRenders.get(id);
      if (pending) refreshChartsIn(canvas);
      else resizeChartForCurrentDisplay(Chart.getChart(canvas));
    }).observe(parent);
  }
  return true;
}

function createChart(id, config) {
  const canvas = chartCanvas(id);
  const existing = canvas && Chart.getChart(canvas);
  if (existing) existing.destroy();
  const options = config.options || {};
  return new Chart(canvas, {
    ...config,
    options: { ...options, devicePixelRatio: window.devicePixelRatio || 1 }
  });
}

window.addEventListener('resize', () => refreshChartsIn(document));


// ---- shared display helpers (added) ----
function fmtAxis(v) {
  const a = Math.abs(v);
  const clean = x => String(Number(x.toFixed(1)));   // 20.0 -> "20", 1.25 -> "1.3"
  if (a >= 1e7) return clean(v / 1e7) + 'Cr';
  if (a >= 1e5) return clean(v / 1e5) + 'L';
  if (a >= 1e3) return clean(v / 1e3) + 'K';
  return String(v);
}
function shortName(s) {
  return String(s).replace(/\s*\((P|PVT\.?|UNIT OF [^)]*)\)/ig, '').replace(/\s+(PVT\.?\s*)?(LTD\.?|LIMITED)\.?$/i, '').replace(/\s+PVT\.?$/i, '').trim();
}

function destroy(id) {
  const canvas = chartCanvas(id);
  const active = canvas && Chart.getChart(canvas);
  if (charts[id] && charts[id] !== active) charts[id].destroy();
  if (active) active.destroy();
  delete charts[id];
}

function base() {
  return {
    responsive: true,
    maintainAspectRatio: false,
    plugins: {
      legend: {
        labels: {
          color: text,
          font: { size: 10 },
          usePointStyle: true,
          boxWidth: 8
        }
      },
      tooltip: {
        backgroundColor: '#0c1421',
        borderColor: '#3c5876',
        borderWidth: 1,
        titleColor: '#fff',
        bodyColor: '#e7eef6'
      }
    },
    scales: {
      x: {
        ticks: { color: tick, font: { size: 10 } },
        grid: { color: grid }
      },
      y: {
        ticks: { color: tick, font: { size: 10 } },
        grid: { color: grid }
      }
    }
  };
}

function line(id, labels, data, label, color, fill = false) {
  if (deferChartUntilVisible(id, () => line(id, labels, data, label, color, fill))) return;
  destroy(id);

  charts[id] = createChart(id, {
    type: 'line',
    data: {
      labels,
      datasets: [{
        label,
        data,
        borderColor: color,
        backgroundColor: fill ? color + '18' : 'transparent',
        borderWidth: 2.6,
        pointRadius: 3,
        pointHoverRadius: 6,
        pointBackgroundColor: color,
        pointBorderColor: '#05080f',
        pointBorderWidth: 2,
        tension: 0.18,
        fill
      }]
    },
    options: {
      ...base(),
      plugins: {
        ...base().plugins,
        legend: {
          display: true,
          labels: {
            color: text,
            font: { size: 10 },
            usePointStyle: true
          }
        },
        tooltip: {
          ...base().plugins.tooltip,
          callbacks: {
            label: ctx =>
              `${ctx.dataset.label}: ${fmt(ctx.parsed.y)} registrations · ${pointRows[ctx.dataIndex]?.days || '—'}-day interval`
          }
        }
      },
      ...(id === 'companyTrend' ? {
        scales: {
          ...base().scales,
          x: { ...base().scales.x, ticks: { autoSkip: false, maxRotation: 60, minRotation: 45, color: tick, font: { size: 10 } } }
        }
      } : {})
    }
  });
}

function normalizePct(v) {
  // Backend already sends percentages (0.74 means 0.74%). Do NOT multiply values <= 1 by 100.
  return Number(v) || 0;
}

function percentLine(id, labels, data, label, color) {
  if (deferChartUntilVisible(id, () => percentLine(id, labels, data, label, color))) return;
  destroy(id);
  const vals = data.map(normalizePct);

  charts[id] = createChart(id, {
    type: 'line',
    data: {
      labels,
      datasets: [{
        label,
        data: vals,
        borderColor: color,
        backgroundColor: 'transparent',
        borderWidth: 2.6,
        pointRadius: 3,
        pointHoverRadius: 6,
        pointBackgroundColor: color,
        pointBorderColor: '#05080f',
        pointBorderWidth: 2,
        tension: 0.18,
        fill: false
      }]
    },
    options: {
      ...base(),
      scales: {
        x: {
          ticks: { color: tick, font: { size: 10 } },
          grid: { color: grid }
        },
        y: {
          ticks: {
            color: tick,
            font: { size: 10 },
            callback: v => `${Number(formatPercent(v))}%`
          },
          grid: { color: grid }
        }
      },
      plugins: {
        ...base().plugins,
        legend: {
          display: true,
          labels: {
            color: text,
            font: { size: 10 },
            usePointStyle: true
          }
        },
        tooltip: {
          ...base().plugins.tooltip,
          callbacks: {
            label: ctx =>
              `${ctx.dataset.label}: ${formatPercent(normalizePct(ctx.parsed.y))}%`
          }
        }
      }
    }
  });
}

function bar(id, labels, data, label, horizontal = false,
             color = '#38bdf8', onClick = null) {
  if (deferChartUntilVisible(id, () => bar(id, labels, data, label, horizontal, color, onClick))) return;
  destroy(id);

  charts[id] = createChart(id, {
    type: 'bar',
    data: {
      labels,
      datasets: [{
        label,
        data,
        backgroundColor: color,
        borderRadius: 4,
        borderSkipped: false
      }]
    },
    options: {
      ...base(),
      indexAxis: horizontal ? 'y' : 'x',
      onClick: (evt, elements) => {
        if (!onClick || !elements.length) return;
        onClick(labels[elements[0].index]);
      },
      onHover: (evt, elements) => {
        evt.native.target.style.cursor =
          (onClick && elements.length) ? 'pointer' : 'default';
      },
      plugins: {
        ...base().plugins,
        legend: { display: false }
      },
      scales: {
        x: {
          ticks: { color: tick, font: { size: 10 },
                   callback: function (v) { return horizontal ? fmtAxis(v) : shortName(this.getLabelForValue(v)); } },
          grid: { display: horizontal ? true : false }
        },
        y: {
          ticks: { color: tick, font: { size: 10 },
                   callback: function (v) { return horizontal ? shortName(this.getLabelForValue(v)) : fmtAxis(v); } },
          grid: { display: horizontal ? false : true }
        }
      }
    }
  });
}

function renderCategoryMixLegend(labels, data) {
  const legend = document.getElementById('categoryMixLegend');
  if (!legend) return;

  const total = data.reduce(
    (sum, value) => sum + Number(value || 0), 0
  );

  legend.innerHTML = labels.map((label, i) => {
    const color = CAT_COLORS[label] || '#53c8ff';

    const share = total ? Number(data[i] || 0) / total * 100 : 0;
    return `
      <button type="button"
        class="category-mix-legend-item"
        data-category-index="${i}"
        title="${Number(data[i] || 0).toLocaleString('en-IN')} registrations"
        style="cursor:pointer;background:transparent;border:0;color:inherit;text-align:left;width:100%;padding:3px">
        <span class="category-mix-legend-swatch"
          style="background:${color}"></span>
        <span class="category-mix-legend-name">${label}</span><b>${formatPercent(share)}%</b>
      </button>`;
  }).join('');

  legend.querySelectorAll('button[data-category-index]')
    .forEach(button => {
      button.addEventListener('click', () => {
        const i = Number(button.dataset.categoryIndex);
        const chart = charts.categoryMix;
        if (!chart) return;

        const value = Number(data[i] || 0);
        const share = total ? value / total * 100 : 0;

        chart.setActiveElements([{ datasetIndex: 0, index: i }]);
        chart.tooltip.setActiveElements(
          [{ datasetIndex: 0, index: i }],
          {
            x: chart.chartArea.left + chart.chartArea.width / 2,
            y: chart.chartArea.top + chart.chartArea.height / 2
          }
        );
        chart.update();

        let detail = document.getElementById('categoryMixDetail');
        if (!detail) {
          detail = document.createElement('div');
          detail.id = 'categoryMixDetail';
          detail.style.cssText =
            'margin-top:10px;font-size:12px;line-height:1.7;color:var(--muted)';
          legend.after(detail);
        }

        detail.textContent =
          `${labels[i]} — ${value.toLocaleString('en-IN')} registrations (${formatPercent(share)}%)`;
      });
    });
}

function renderCompanyExposureLegend(labels, data = []) {
  const legend = document.getElementById('companyExposureLegend');
  if (!legend) return;

  const staleDetail = document.getElementById('companyExposureDetail');
  if (staleDetail) staleDetail.remove();

  const total = data.reduce(
    (sum, value) => sum + Number(value || 0), 0
  );

  legend.innerHTML = labels.map((label, i) => {
    const color = CAT_COLORS[label] || '#53c8ff';

    return `
      <button type="button"
        class="company-exposure-legend-item"
        data-category-index="${i}"
        style="cursor:pointer;background:transparent;border:0;color:inherit;text-align:left;width:100%;padding:3px">
        <span class="company-exposure-legend-swatch"
          style="background:${color}"></span>
        <span>${label}</span>
      </button>`;
  }).join('');

  legend.querySelectorAll('button[data-category-index]')
    .forEach(button => {
      button.addEventListener('click', () => {
        const i = Number(button.dataset.categoryIndex);
        const value = Number(data[i] || 0);
        const share = total ? value / total * 100 : 0;

        const chart = charts.companyExposure;
        if (chart) {
          chart.setActiveElements([{ datasetIndex: 0, index: i }]);
          chart.tooltip.setActiveElements(
            [{ datasetIndex: 0, index: i }],
            {
              x: chart.chartArea.left + chart.chartArea.width / 2,
              y: chart.chartArea.top + chart.chartArea.height / 2
            }
          );
          chart.update();
        }

        let detail = document.getElementById('companyExposureDetail');
        if (!detail) {
          detail = document.createElement('div');
          detail.id = 'companyExposureDetail';
          detail.style.cssText =
            'margin-top:10px;font-size:12px;line-height:1.7;color:var(--muted)';
          legend.after(detail);
        }

        detail.textContent =
          `${labels[i]} — ${value.toLocaleString('en-IN')} registrations (${formatPercent(share)}%)`;
      });
    });
}

function doughnut(id, labels, data) {
  if (deferChartUntilVisible(id, () => doughnut(id, labels, data))) return;
  destroy(id);
  const total = data.reduce((a, b) => a + b, 0);

  if (id === 'categoryMix') renderCategoryMixLegend(labels, data);
  if (id === 'companyExposure') renderCompanyExposureLegend(labels, data);

  charts[id] = createChart(id, {
    type: id === 'companyExposure' ? 'pie' : 'doughnut',
    data: {
      labels,
      datasets: [{
        data,
        backgroundColor: labels.map(x => CAT_COLORS[x] || '#53c8ff'),
        borderColor: '#0a101b',
        borderWidth: 3,
        hoverOffset: 6
      }]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      cutout: id === 'companyExposure' ? 0 : '60%',
      plugins: {
        legend: {
          display: id !== 'categoryMix' && id !== 'companyExposure',
          position: 'right',
          labels: {
            color: '#eef4fb',
            font: { size: 10, weight: '600' },
            boxWidth: 10,
            boxHeight: 10,
            padding: 8,
            generateLabels(chart) {
              const ds = chart.data.datasets[0];
              return chart.data.labels.map((label, i) => {
                const pct = total ? ds.data[i] / total * 100 : 0;
                return {
                  text: label,
                  fillStyle: ds.backgroundColor[i],
                  strokeStyle: ds.borderColor[i],
                  lineWidth: 1,
                  hidden: false,
                  index: i
                };
              });
            }
          }
        },
        tooltip: {
          backgroundColor: '#0c1421',
          borderColor: '#3c5876',
          borderWidth: 1,
          titleColor: '#fff',
          bodyColor: '#e7eef6',
          callbacks: {
            label: ctx => {
              const pct = total ? ctx.parsed / total * 100 : 0;
              return `${ctx.label}: ${fmt(ctx.parsed)} (${formatPercent(pct)}%)`;
            }
          }
        }
      }
    }
  });
}

// Recent Market Movement only: show fewer X-axis labels,
// while preserving every observation and data point.
function renderTrend(key = 'Total') {
  if (deferChartUntilVisible('marketTrend', () => renderTrend(key))) return;
  const rows = (DATA.market_trend || []).filter(x => x.to);
  const MS = 86400000;
  const fmtD = d => d.toLocaleDateString('en-GB', {day: '2-digit', month: 'short', timeZone: 'UTC'});
  let labels = [], series = [], pointRows = [];
  if (rows.length) {
    const byDate = {}; rows.forEach(r => { byDate[r.to] = r; });
    const start = new Date((rows[0].snapshot_start || rows[0].to) + 'T00:00:00Z'), end = new Date((rows[rows.length - 1].snapshot_end || rows[rows.length - 1].to) + 'T00:00:00Z');
    for (let t = start.getTime(); t <= end.getTime(); t += MS) {
      const d = new Date(t), iso = d.toISOString().slice(0, 10), r = byDate[iso];
      labels.push(fmtD(d));
      const value = r ? r[key] : null;
      series.push(value === null || value === undefined || !Number.isFinite(Number(value)) ? null : Number(value));
      pointRows.push(r || null);
    }
  }
  const color = CAT_COLORS[key] || '#53c8ff';

  destroy('marketTrend');

  charts.marketTrend = createChart('marketTrend', {
      type: 'line',
      data: {
        labels,
        datasets: [{
          label: key === 'Total' ? 'Total' : key,
          data: series, spanGaps: false,
          segment: { borderDash: ctx => (ctx.p1DataIndex - ctx.p0DataIndex > 1) ? [5, 5] : undefined },
          borderColor: color,
          backgroundColor: color + '18',
          borderWidth: 2.6,
          pointRadius: 3,
          pointHoverRadius: 6,
          pointBackgroundColor: color,
          pointBorderColor: '#05080f',
          pointBorderWidth: 2,
          tension: 0.18,
          fill: true
        }]
      },
      options: {
        ...base(),
        scales: {
          x: {
            ticks: {
              color: tick,
              font: { size: 10 },
              autoSkip: true,
              maxTicksLimit: 14,
              maxRotation: 60,
              minRotation: 60
            },
            grid: { color: grid }
          },
          y: {
            ticks: { color: tick, font: { size: 10 }, callback: v => fmtAxis(v) },
            grid: { color: grid }
          }
        },
        plugins: {
          ...base().plugins,
          legend: {
            display: true,
            labels: {
              color: text,
              font: { size: 10 },
              usePointStyle: true
            }
          },
          tooltip: {
            ...base().plugins.tooltip,
            callbacks: {
              label: ctx =>
                `${ctx.dataset.label}: ${fmt(ctx.parsed.y)} registrations · ${pointRows[ctx.dataIndex]?.days || '—'}-day interval`
            }
          }
        }
      }
  });

  document.getElementById('trendNote').textContent =
    `Actual registrations within each observed interval • ${rows.length} captured intervals • gaps are left blank; no daily values are estimated`;
}

function tabs(id, items, attr, callback) {
  const el = document.getElementById(id);
  if (!el) return;
  el.innerHTML = items.map((x, i) =>
    `<button type="button" class="${i === 0 ? 'active' : ''}" data-${attr}="${x}" aria-pressed="${i === 0}">${x}</button>`
  ).join('');
  el.querySelectorAll('button').forEach(b => {
    b.onclick = () => {
      el.querySelectorAll('button').forEach(x => {
        const active = x === b;
        x.classList.toggle('active', active);
        x.setAttribute('aria-pressed', String(active));
      });
      callback(b.dataset[attr]);
    };
  });
}

function sharePeriodLabel(period) {
  if (!period) return 'Period unavailable';
  const dateLabel = value => {
    if (!value) return 'date unavailable';
    const date = new Date(`${value}T00:00:00Z`);
    return Number.isNaN(date.getTime()) ? value : new Intl.DateTimeFormat('en-GB', {
      day: '2-digit', month: 'short', year: 'numeric', timeZone: 'UTC'
    }).format(date);
  };
  const days = Number(period.days);
  return `${dateLabel(period.start_date)} → ${dateLabel(period.end_date)} (${Number.isFinite(days) ? days : '—'} days)`;
}

function renderMoverChart(m) {
  const periods = document.getElementById('moverPeriods');
  const notice = document.getElementById('moverUnavailable');
  const canvas = document.getElementById('moverChart');
  // Some already-running Flask workers can keep serving the pre-id wrapper markup.
  // Fall back to the wrapper class/parent so a successful API response still renders.
  const chartWrap = document.getElementById('moverChartWrap') ||
    canvas?.closest('.share-mover-chart-wrap, .mover-chart-wrap') || canvas?.parentElement;
  if (!periods || !notice || !canvas || !chartWrap) {
    if (periods) periods.textContent = '';
    if (notice) {
      notice.textContent = 'Market-share chart could not initialize. Reload the dashboard to refresh its chart markup.';
      notice.hidden = false;
    }
    console.error('Market-share chart markup is incomplete', {periods: !!periods, notice: !!notice, canvas: !!canvas, chartWrap: !!chartWrap});
    return;
  }
  destroy('moverChart');
  chartWrap.hidden = false;
  notice.hidden = true;
  notice.textContent = '';

  const periodMarkup = (label, period) => `<div class="share-mover-period"><span>${label}</span><b>${escapeHtml(sharePeriodLabel(period))}</b></div>`;
  const previous = m?.previous_period;
  const current = m?.current_period;
  periods.innerHTML = periodMarkup('Previous period', previous) + periodMarkup('Current period', current);

  if (!m || !m.available) {
    canvas.hidden = true;
    chartWrap.hidden = true;
    const missing = Array.isArray(m?.missing_snapshot_dates) ? m.missing_snapshot_dates : [];
    const missingCopy = missing.length
      ? `Required snapshot missing: ${missing.join(', ')}. Exact 30-calendar-day comparison unavailable; no estimates or substitute values are shown.`
      : (m?.note || 'Exact comparison unavailable. No estimates or substitute values are shown.');
    notice.textContent = missingCopy;
    notice.hidden = false;
    return;
  }

  const rows = [
    ...(m.gainers || []).slice(0, 5).map(row => ({...row, change: Number(row.change_pp)})),
    ...(m.losers || []).slice(0, 5).map(row => ({...row, change: Number(row.change_pp)}))
  ].filter(row => Number.isFinite(row.change)).sort((a, b) => a.change - b.change);
  if (!rows.length) {
    canvas.hidden = true;
    chartWrap.hidden = true;
    notice.textContent = `No non-zero market-share changes were observed for ${m.category || 'this category'} in these exact periods.`;
    notice.hidden = false;
    return;
  }
  chartWrap.hidden = false;
  canvas.hidden = false;
  if (deferChartUntilVisible('moverChart', () => renderMoverChart(m))) return;

  const magnitude = Math.max(...rows.map(row => Math.abs(row.change)));
  const bound = magnitude > 0 ? magnitude * 1.24 : 1;
  const pp = value => `${value > 0 ? '+' : ''}${new Intl.NumberFormat('en-IN', {maximumFractionDigits: 2}).format(value)} pp`;
  const pct = value => `${new Intl.NumberFormat('en-IN', {maximumFractionDigits: 2}).format(Number(value))}%`;
  const labels = rows.map(row => `${row.company}${row.is_mapped ? '' : ' · Unmapped'}`);
  const valueLabels = {
    id: 'shareMovementValues',
    afterDatasetsDraw(chart) {
      const {ctx, chartArea} = chart;
      const meta = chart.getDatasetMeta(0);
      ctx.save();
      ctx.font = '600 10px Inter, sans-serif';
      ctx.textBaseline = 'middle';
      meta.data.forEach((bar, index) => {
        const value = rows[index].change;
        const text = pp(value);
        const width = ctx.measureText(text).width;
        const positive = value >= 0;
        let x = bar.x + (positive ? 7 : -7);
        let align = positive ? 'left' : 'right';
        if (positive && x + width > chartArea.right) { x = chartArea.right - 3; align = 'right'; }
        if (!positive && x - width < chartArea.left) { x = chartArea.left + 3; align = 'left'; }
        ctx.textAlign = align;
        ctx.fillStyle = value >= 0 ? '#76ebca' : '#ff99a9';
        ctx.fillText(text, x, bar.y);
      });
      ctx.restore();
    }
  };
  charts.moverChart = createChart('moverChart', {
    type: 'bar',
    data: {labels, datasets: [{
      data: rows.map(row => row.change),
      backgroundColor: rows.map(row => row.change >= 0 ? '#29d3a7' : '#f0647d'),
      borderRadius: 5,
      barThickness: 18,
      minBarLength: 2
    }]},
    plugins: [valueLabels],
    options: {
      ...base(),
      indexAxis: 'y',
      layout: {padding: {left: 4, right: 44, top: 8, bottom: 2}},
      plugins: {
        ...base().plugins,
        legend: {display: false},
        tooltip: {
          ...base().plugins.tooltip,
          callbacks: {
            title: items => rows[items[0]?.dataIndex]?.company || '',
            label: context => `Share change: ${pp(rows[context.dataIndex].change)}`,
            afterLabel: context => {
              const row = rows[context.dataIndex];
              return [`Previous share: ${pct(row.previous_share)}`, `Current share: ${pct(row.current_share)}`];
            }
          }
        }
      },
      scales: {
        x: {
          min: -bound,
          max: bound,
          title: {display: true, text: 'Change in market share (percentage points)', color: '#9aacc1', font: {size: 10}},
          ticks: {color: tick, font: {size: 10}, callback: value => `${new Intl.NumberFormat('en-IN', {maximumFractionDigits: 2}).format(value)} pp`},
          grid: {color: context => context.tick.value === 0 ? 'rgba(211,225,240,.58)' : grid, lineWidth: context => context.tick.value === 0 ? 1.3 : 1}
        },
        y: {ticks: {color: '#edf4fc', font: {size: 10}}, grid: {display: false}}
      }
    }
  });
}
let categoryMarketView = 'selected';
let categoryMarketCategory = 'Total';

function renderCategoryLeaders(category = '2W') {
  fetchDashboardJson('/api/category/' + encodeURIComponent(category))
    .then(data => {
      const rows = (data.market || []).filter(row => !row.is_other).sort((a,b)=>b.value-a.value).slice(0,6);
      const context = document.getElementById('categoryLeaderContext');
      if (context) context.textContent = '';
      const host = document.getElementById('categoryLeaders');
      if (host) host.innerHTML = rows.map((row,index)=>`<article class="category-leader"><span>${index+1}</span><div><b>${escapeHtml(row.company)}</b><small>${formatPercent(row.share)}% market share</small></div><strong>${Number(row.value).toLocaleString('en-IN')}</strong></article>`).join('') || '<p class="trend-note">No company leaders are available for this category.</p>';
      const canvas = document.getElementById('categoryLeaderChart');
      if (!canvas || !chartCanvasIsMeasurable(canvas)) return;
      const existing = Chart.getChart(canvas); if(existing) existing.destroy();
      new Chart(canvas,{type:'bar',data:{labels:rows.map(r=>r.company),datasets:[{label:`${category} registrations`,data:rows.map(r=>r.value),backgroundColor:'#38bdf8',borderRadius:5}]},options:{indexAxis:'y',responsive:true,maintainAspectRatio:false,plugins:{legend:{display:false},tooltip:{callbacks:{label:c=>`${Number(c.parsed.x).toLocaleString('en-IN')} registrations · ${formatPercent(rows[c.dataIndex].share)}% of category`}}},scales:{x:{ticks:{color:'#a8b8ca',callback:v=>fmtAxis(v)},grid:{color:'rgba(130,160,195,.12)'}},y:{ticks:{color:'#f4f8ff'},grid:{display:false}}}}});
    }).catch(error=>{const host=document.getElementById('categoryLeaders');if(host)host.textContent=error.snapshotValidation ? error.message : 'Category leaders could not be loaded.';console.error(error);});
}

let marketRequestId = 0;
function renderCategory(category) {
  categoryMarketCategory = category;
  const requestId = ++marketRequestId;
  const categoryContext = document.getElementById('categoryContext');
  if (categoryContext) categoryContext.textContent = '';
  destroy('shareChart');
  const moverPeriods = document.getElementById('moverPeriods');
  const moverNotice = document.getElementById('moverUnavailable');
  const rankingNote = document.getElementById('shareRankingNote');
  const rankingWrap = document.getElementById('shareRankingWrap');
  if (rankingNote) rankingNote.textContent = '';
  if (rankingWrap) rankingWrap.innerHTML = '<p class="na">Loading manufacturer rankings…</p>';
  if (moverPeriods) moverPeriods.innerHTML = '<div class="share-mover-period"><span>Comparison periods</span><b>Loading exact snapshot intervals…</b></div>';
  if (moverNotice) { moverNotice.hidden = true; moverNotice.textContent = ''; }
  fetchDashboardJson('/api/category/' + encodeURIComponent(category))
    .then(d => {
      if (requestId !== marketRequestId || d.category !== categoryMarketCategory) return;
      const market = Array.isArray(d.market) ? d.market : [];
      const chartMarket = categoryMarketView === 'selected' ? market.filter(row => !row.is_other).slice(0, 6) : market;
      if (categoryContext) categoryContext.textContent = '';
      if (!market.length) bar('shareChart', ['No company data'], [0], 'Market share', true, '#35506d');
      else bar('shareChart', chartMarket.map(x => x.company), chartMarket.map(x => x.share), 'Market share', true, CAT_COLORS[category] || '#53c8ff');
      if (rankingNote) rankingNote.textContent = '';
      if (rankingWrap) rankingWrap.innerHTML = chartMarket.length ? `<table class="perf market-ranking-table"><thead><tr><th>Rank</th><th class="l">Manufacturer</th><th>YTD registrations</th><th>YTD share</th></tr></thead><tbody>${chartMarket.map((row, index) => `<tr><td>${index + 1}</td><td class="l co">${escapeHtml(row.company)}</td><td>${fmt(row.value)}</td><td>${formatPercent(row.share)}%</td></tr>`).join('')}</tbody></table>` : '<p class="na">No manufacturer rankings are available for this category.</p>';
      renderMoverChart(d.share_movers);
    })
    .catch(error => {
      if (requestId !== marketRequestId) return;
      if (categoryContext) categoryContext.textContent = '';
      bar('shareChart', ['Data unavailable'], [0], 'Market share', true, '#35506d');
      if (moverPeriods) moverPeriods.textContent = '';
      if (moverNotice) { moverNotice.textContent = error.snapshotValidation ? error.message : 'Market-share comparison could not be loaded. Check the API connection and reload.'; moverNotice.hidden = false; }
      const moverCanvas = document.getElementById('moverChart');
      const moverChartWrap = document.getElementById('moverChartWrap');
      if (moverCanvas) { destroy('moverChart'); moverCanvas.hidden = true; }
      if (moverChartWrap) moverChartWrap.hidden = true;
      if (rankingNote) rankingNote.textContent = '';
      if (rankingWrap) rankingWrap.innerHTML = '<p class="na">Year-to-date rankings are unavailable.</p>';
      console.error('Market share category failed to load', error);
    });
}

function initMarketViewTabs() {
  const el = document.getElementById('marketViewTabs');
  if (!el) return;
  const modes = [
    ['selected', 'Top six'],
    ['all', 'All manufacturers']
  ];
  el.innerHTML = `<span class="market-view-label">Chart view</span>` + modes.map(([value, label]) =>
    `<button type="button" class="${value === categoryMarketView ? 'active' : ''}" data-market-view="${value}" aria-pressed="${value === categoryMarketView}">${label}</button>`
  ).join('');
  el.querySelectorAll('button[data-market-view]').forEach(button => {
    button.addEventListener('click', () => {
      categoryMarketView = button.dataset.marketView;
      el.querySelectorAll('button[data-market-view]').forEach(item => {
        const active = item.dataset.marketView === categoryMarketView;
        item.classList.toggle('active', active);
        item.setAttribute('aria-pressed', String(active));
      });
      renderCategory(categoryMarketCategory);
    });
  });
}

function initSectionNavigation() {
  const links = [...document.querySelectorAll('.section-nav a[href^="#"]')];
  const targets = links.map(link => document.querySelector(link.getAttribute('href'))).filter(Boolean);
  links.forEach(link => link.addEventListener('click', event => {
    const target = document.querySelector(link.getAttribute('href'));
    if (!target) return;
    event.preventDefault();
    history.replaceState(null, '', link.getAttribute('href'));
    target.scrollIntoView({behavior: 'smooth', block: 'start'});
  }));
  if ('IntersectionObserver' in window) {
    const observer = new IntersectionObserver(entries => {
      const visible = entries.filter(entry => entry.isIntersecting).sort((a, b) => b.intersectionRatio - a.intersectionRatio)[0];
      if (!visible) return;
      const active = links.find(link => link.getAttribute('href') === `#${visible.target.id}`);
      links.forEach(link => {
        if (link === active) link.setAttribute('aria-current', 'location');
        else link.removeAttribute('aria-current');
      });
    }, {rootMargin: '-18% 0px -68% 0px', threshold: [0, .15, .4]});
    targets.forEach(target => observer.observe(target));
  }
}

function init() {
  initSectionNavigation();
  tabs('marketTabs', ['Total', ...CAT_KEYS], 'cat', renderCategory);
  initMarketViewTabs();
  renderCategory('Total');
  initializeEvDashboardGroups();
  const nativeDetails = document.querySelector('.ev-native-details');
  if (nativeDetails) {
    let nativeLoaded = false;
    nativeDetails.addEventListener('toggle', () => {
      if (nativeDetails.open && !nativeLoaded) {
        nativeLoaded = true;
        initializeEvClassAnalysis();
      }
    });
  }
  document.body.dataset.loading = 'true';
  fetchDashboardJson('/api/dashboard')
    .then(data => {
      document.body.dataset.loading = 'false';
      DATA = data;

      document.getElementById('asOf').textContent = data.as_of || '—';
      const asOfBadge = document.querySelector('.asof');
      if (asOfBadge && data.as_of) asOfBadge.title = `Latest captured snapshot: ${data.as_of}`;
      if (document.getElementById('totalValue')) {
      document.getElementById('totalValue').textContent = fmt(data.total);

      const two = data.category_totals.find(x => x.label === '2W');
      document.getElementById('twoWShare').textContent =
        data.total && two
          ? formatPercent((two.value / data.total) * 100) + '%'
          : '—';

      const ev3 = (data.ev_category || []).find(
        x => String(x.category).trim() === 'Three Wheeler'
      );

      document.getElementById('threeWEV').textContent =
        ev3 ? formatPercent(normalizePct(ev3.ev_pct)) + '%' : '—';

      document.getElementById('topCompany').textContent =
        data.listed_companies[0]?.name || '—';

      document.getElementById('topCompanySub').textContent =
        data.listed_companies[0]
          ? fmt(data.listed_companies[0].total) + ' registrations'
          : '—';

      }

      document.querySelectorAll('#categoryLeaderTabs button').forEach(button => button.addEventListener('click', () => {
        document.querySelectorAll('#categoryLeaderTabs button').forEach(item => item.classList.toggle('active', item === button));
        renderCategoryLeaders(button.dataset.cat);
      }));
      const total = Number(data.total) || 0;
      const cats = data.category_totals || [];
      const topCo = (data.market || []).find(x => !x.is_other);
      const pulseTop = document.getElementById('pulseTopCompany');
      const pulseCategory = document.getElementById('pulseCategory');
      const pulseObservation = document.getElementById('pulseObservation');
      if (pulseTop) pulseTop.textContent = topCo ? `Leading manufacturer · ${topCo.company} · ${formatPercent(topCo.share)}% market share` : 'Manufacturer leader unavailable';
      const largest = cats.slice().sort((a,b)=>b.value-a.value)[0];
      if (pulseCategory) pulseCategory.textContent = largest && total ? `Largest group · ${largest.label} · ${formatPercent(largest.value/total*100)}% of registrations` : 'Category mix unavailable';
      if (pulseObservation) pulseObservation.textContent = `${cats.length} vehicle groups · snapshot ${data.as_of || 'date unavailable'}`;


      const evChartRows = data.ev_category_detail || [];
      const evCats = evChartRows
        .filter(x => Number(x.total) > 0 && Number.isFinite(Number(x.ev_pct)))
        .sort((a, b) => normalizePct(b.ev_pct) - normalizePct(a.ev_pct));

      const evCategoryLabels = evCats.map(x => String(x.category).trim());
      const evSupported = (data.ev_category || []).filter(x =>
        String(x.category).trim().toLowerCase() !== 'overall'
      );
      const evUnitsTotal = evSupported.reduce((sum, x) => sum + (Number(x.ev_units) || 0), 0);
      const evRegistrationsTotal = evSupported.reduce((sum, x) => sum + (Number(x.total) || 0), 0);
      const highestEVCategory = evCats[0];
      const evKpiTotal = document.getElementById('evKpiTotal');
      if (evKpiTotal) evKpiTotal.textContent = evUnitsTotal.toLocaleString('en-IN');
      const evKpiShare = document.getElementById('evKpiShare');
      if (evKpiShare) evKpiShare.textContent = evRegistrationsTotal
        ? `${formatPercent(evUnitsTotal / evRegistrationsTotal * 100)}%` : '—';
      const evKpiHighest = document.getElementById('evKpiHighest');
      if (evKpiHighest) evKpiHighest.textContent = highestEVCategory
        ? `${shortName(highestEVCategory.category)} · ${formatPercent(normalizePct(highestEVCategory.ev_pct))}%` : '—';

      function renderEVCategoryComparison(category = 'Two Wheeler') {
        window.selectedEvCategory = category;
        const selected = evChartRows.find(
          x => String(x.category).trim() === String(category).trim()
        ) || (data.ev_category || []).find(
          x => String(x.category).trim() === String(category).trim()
        );

        if (!selected) return;

        const ev = Number(selected.ev_units) || 0;
        const total = Number(selected.total) || 0;
        const nonEv = Math.max(total - ev, 0);
        const title = 'EV vs Non-EV registrations — ' + category;
        const evShare = total ? ev / total * 100 : 0;
        const nonEvShare = total ? nonEv / total * 100 : 0;
        const reportDate = document.getElementById('evKpiDate')?.textContent || 'Date unavailable';
        const selectionContext = document.getElementById('evSelectionContext');
        if (selectionContext) selectionContext.textContent =
          `Selected category: ${category} · EV report date: ${reportDate}`;
        const comparisonSummary = document.getElementById('evComparisonSummary');
        if (comparisonSummary) comparisonSummary.textContent =
          `EV: ${ev.toLocaleString('en-IN')} (${formatPercent(evShare)}%) · Non-EV: ${nonEv.toLocaleString('en-IN')} (${formatPercent(nonEvShare)}%) · Total: ${total.toLocaleString('en-IN')}`;

        document.querySelector('#evLeaders')
          ?.closest('.panel')
          ?.querySelector('h2')
          ?.replaceChildren(document.createTextNode(title));

        bar(
          'evLeaders',
          ['EV registrations', 'Non-EV registrations'],
          [ev, nonEv],
          'Registrations',
          true,
          '#53c8ff'
        );
        if (charts.evLeaders) {
          charts.evLeaders.options.plugins.tooltip.callbacks.label = ctx => {
            const isEv = ctx.dataIndex === 0;
            const count = isEv ? ev : nonEv;
            const share = isEv ? evShare : nonEvShare;
            return `${isEv ? 'EV' : 'Non-EV'}: ${count.toLocaleString('en-IN')} registrations (${formatPercent(share)}%)`;
          };
          charts.evLeaders.update('none');
        }
      }

      window.addEventListener('vahan-kpis-ready', () => renderEVCategoryComparison(window.selectedEvCategory || '2-Wheelers'));

      bar(
        'evCategory',
        evCategoryLabels,
        evCats.map(x => normalizePct(x.ev_pct)),
        'EV share',
        true,
        '#22e3b5',
        category => renderEVCategoryComparison(category)
      );
      if (charts.evCategory) {
        const c = charts.evCategory;
        c.options.scales.x.ticks.callback = v => `${Number(v)}%`;
        c.options.plugins.tooltip.callbacks = {
          label: ctx => {
            const row = evCats.find(x => String(x.category).trim() === String(ctx.label).trim());
            return row
              ? `${ctx.label}: ${formatPercent(row.ev_pct)}% · ${Number(row.ev_units).toLocaleString('en-IN')} EV / ${Number(row.total).toLocaleString('en-IN')} registrations`
              : `${ctx.label}: ${formatPercent(ctx.parsed.x)}% EV share`;
          }
        };
        c.update();
      }

      renderEVCategoryComparison('2-Wheelers');
      renderCategoryLeaders('2W');
      loadBusinessInsights(data);
      const evCompanySelect = document.getElementById('evTrendCompany');
      if (evCompanySelect) {
        evCompanySelect.innerHTML = (data.ev_trend_companies || []).map(name => `<option value="${escapeHtml(name)}">${escapeHtml(name)}</option>`).join('');
        evCompanySelect.addEventListener('change', loadCompanyEvTrend);
        if (data.ev_trend_companies?.length) evCompanySelect.value = data.ev_trend_companies[0];
      }
      loadCompanyEvTrend();
    })
    .catch(e => {
      document.body.dataset.loading = 'false';
      document.body.dataset.error = 'true';
      console.error(e);
      document.getElementById('asOf').textContent = 'Data error';
      document.querySelectorAll('.dashboard-section .panel').forEach(panel => {
        const message = document.createElement('p');
        message.className = 'load-error';
        message.setAttribute('role', 'status');
        message.textContent = e.snapshotValidation
          ? e.message
          : 'Dashboard data could not be loaded. Check the Flask service and configured data files.';
        panel.prepend(message);
      });
    });
}

init();
