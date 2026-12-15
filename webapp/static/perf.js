/* Aresa FRD additions: KPI cards, company performance tables, monthly trend, comparison bars, donuts.
   Added as a separate file so the existing dashboard.js stays intact. */
(function () {
  const pc = {};
  const nf = new Intl.NumberFormat('en-IN');
  const num = n => (n === null || n === undefined) ? '—' : nf.format(Math.round(n));
  const cmp = n => { n = n || 0; const a = Math.abs(n);
    if (a >= 1e7) return (n / 1e7).toFixed(2) + 'Cr'; if (a >= 1e5) return (n / 1e5).toFixed(1) + 'L';
    if (a >= 1e3) return (n / 1e3).toFixed(0) + 'K'; return String(Math.round(n)); };
  const axis = v => (typeof fmtAxis === 'function') ? fmtAxis(v) : cmp(v);
  const PALETTE = ['#38bdf8', '#22e3b5', '#f6b73c', '#ff5d7d', '#a78bfa', '#a3e635', '#fb923c', '#f472b6'];
  const CATS = ['2W', '3W', '4W', 'Goods Vehicles', 'Public Service Vehicle', 'Tractor', 'Trailer',
    'Construction Equipment Vehicle', 'Ambulance / Hearses', 'Special Category Vehicles'];
  const $ = id => document.getElementById(id);
  const esc = s => String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
  const short = s => String(s).replace(/\s+(PVT\.?|PRIVATE)?\s*(LTD\.?|LIMITED)\.?$/i, '').replace(/\(P\)/i, '').trim();

  // +2.42% / −1.70% ; null (zero or missing base) -> n/a
  const percent = v => Number(v).toFixed(2).replace(/\.?0+$/, '');
  function pct(v) {
    if (v === null || v === undefined) return '<span class="na">n/a</span>';
    const s = (v >= 0 ? '+' : '−') + percent(Math.abs(v)) + '%';
    return `<span class="${v >= 0 ? 'pos' : 'neg'}">${s}</span>`;
  }
  const pctText = v => v === null || v === undefined ? 'n/a' : (v >= 0 ? '+' : '−') + percent(Math.abs(v)) + '%';

  function kill(id) {
    const canvasId = ({mt: 'monthlyCompanyTrend', individualTrend: 'individualCompanyTrend', cf: 'companyFuel'})[id] || id;
    const canvas = $(canvasId);
    const active = canvas && Chart.getChart(canvas);
    if (pc[id] && pc[id] !== active) pc[id].destroy();
    if (active) active.destroy();
    delete pc[id];
  }
  const gridc = 'rgba(130,160,195,.12)', tickc = '#a8b8ca';
  const get = u => fetch(u).then(async r => {
    const body = await r.json().catch(() => ({}));
    if (!r.ok) {
      const error = new Error(body.message || `Request failed (${r.status})`);
      error.snapshotValidation = body.error === 'snapshot_validation';
      error.details = body;
      throw error;
    }
    return body;
  });

  // ---------------------------------------------------------------- KPIs
  const big = n => { n = n || 0; const a = Math.abs(n);
    if (a >= 1e7) return (n / 1e7).toFixed(2) + ' Cr'; if (a >= 1e5) return (n / 1e5).toFixed(2) + ' L';
    return nf.format(Math.round(n)); };
  const pill = (v, tail) => v === null || v === undefined
    ? '<i>n/a</i>' + (tail ? `<em>${tail}</em>` : '')
    : `<i class="${v >= 0 ? 'pos' : 'neg'}">${pctText(v)}</i>` + (tail ? `<em>${tail}</em>` : '');
  const countPill = (v, tail) => v === null || v === undefined
    ? '<i>n/a</i>' + (tail ? `<em>${tail}</em>` : '')
    : `<i class="${v >= 0 ? 'pos' : 'neg'}">${v > 0 ? '+' : v < 0 ? '−' : ''}${nf.format(Math.abs(Math.round(v)))}</i>` + (tail ? `<em>${tail}</em>` : '');
  const plain = (txt, tail) => `<i>${txt}</i>` + (tail ? `<em>${tail}</em>` : '');
  function kpis() {
    get('/api/perf/kpis').then(k => {
      if (!k.total_ytd) return;
      const tip = (id, t) => { $(id).closest('.card').title = t; };
      const dfmt = iso => new Date(iso + 'T00:00:00').toLocaleDateString('en-GB', {day: '2-digit', month: 'short'});
      $('kpiTotal').textContent = big(k.total_ytd);
      $('kpiTotalDelta').innerHTML = plain('Year to date', k.as_of ? 'as of ' + dfmt(k.as_of) : '');
      tip('kpiTotal', `${nf.format(k.total_ytd)} registrations across the ten validated vehicle groups, calendar year to ${k.as_of}`);

      // label carries the date so nobody has to ask "which day is this?"
      const lbl = $('kpiLatest').closest('.card').querySelector('.k-label');
      lbl.textContent = k.latest_days === 1 ? `Latest day · ${dfmt(k.as_of)}` : `Latest ${k.latest_days} days · ${k.latest_period_label}`;
      $('kpiLatest').textContent = big(k.latest_period);
      const hasDailyChange = k.latest_days === 1 && k.latest_prev_days === 1 && k.latest_change !== null && k.latest_change !== undefined;
      $('kpiLatestDelta').innerHTML = countPill(hasDailyChange ? k.latest_change : null, 'registrations day over day');
      tip('kpiLatest', `${nf.format(k.latest_period)} registrations, ${k.latest_period_label} (${k.latest_days} day${k.latest_days > 1 ? 's' : ''}). The absolute day-over-day registration change is shown only when both adjacent source intervals cover exactly one day.`);
      get('/api/perf/tables?category=All').then(tables => {
        const reconciliation = window.VahanMarketPulseReconciliation.format(tables.daily, {
          period: k.latest_period_label, days: k.latest_days
        });
        if (reconciliation) {
          $('kpiLatestDelta').classList.add('has-reconciliation');
          $('kpiLatestDelta').insertAdjacentHTML('beforeend', `<span class="pulse-reconciliation">${esc(reconciliation)}</span>`);
        }
      }).catch(error => console.error('Market Pulse reconciliation could not be loaded.', error));

      $('kpiEV').textContent = k.ev_share === null ? '—' : percent(k.ev_share) + '%';
      $('kpiEVDelta').innerHTML = plain(big(k.ev_units) + ' EVs', 'VAHAN EV report');
      const evSourceDate = k.ev_as_of || 'date unavailable';
      const evSnapshotTotal = k.total_ytd;
      tip('kpiEV', `${nf.format(k.ev_units)} EV registrations / ${nf.format(k.ev_total)} registrations (${k.ev_share === null ? '-' : k.ev_share}%); National Vehicle Category × Fuel report, source date ${evSourceDate}. Snapshot date: ${k.as_of}.`);
      const evDelta = $('kpiEVDelta');
      evDelta.innerHTML = plain(big(k.ev_units) + ' EVs');
      evDelta.title = `Report denominator: ${nf.format(k.ev_total)}. Registration snapshot total: ${nf.format(evSnapshotTotal)} as of ${k.as_of}.`;
      const evSourceDateLabel = $('evKpiSourceDate');
      if (evSourceDateLabel) evSourceDateLabel.textContent = evSourceDate;
      const evDenominatorLabel = $('evKpiDenominator');
      if (evDenominatorLabel) evDenominatorLabel.textContent = nf.format(k.ev_total);
      const evScopeNote = document.querySelector('.ev-kpi-note');
      if (evScopeNote) evScopeNote.textContent = '';

      const evDateLabel = $('evKpiDate');
      if (evDateLabel) {
        const evDate = /^\d{4}-\d{2}-\d{2}$/.test(k.ev_as_of) ? dfmt(k.ev_as_of) : k.ev_as_of;
        evDateLabel.textContent = k.ev_as_of ? evDate : 'Date unavailable';
        evDateLabel.title = k.ev_as_of ? `Source report date: ${k.ev_as_of}` : 'Source report date unavailable';
      }
      window.dispatchEvent(new CustomEvent('vahan-kpis-ready'));

      const evSub = document.getElementById('evMonitorSub');
      if (evSub) evSub.textContent = '';

      const g = k.growth_pct;
      const growthDisplay = window.VahanGrowthKpiDisplay.format(g, k.growth_note, k.growth_days, k.growth_prev_days);
      $('kpiGrowth').textContent = g === null ? '—' : pctText(g);
      $('kpiGrowth').className = 'k-value ' + (g === null ? '' : (g >= 0 ? 'pos' : 'neg'));
      $('kpiGrowthDelta').innerHTML = growthDisplay.available
        ? plain(growthDisplay.label)
        : (growthDisplay.label ? `<em class="kpi-growth-note">${esc(growthDisplay.label)}</em>` : '');
      tip('kpiGrowth', g === null ? '' : `Average registrations per day, last ${k.growth_days} days vs prior ${k.growth_prev_days} days`);
      $('kpiNote').textContent = '';
    }).catch(error => {
      $('kpiNote').textContent = error.snapshotValidation ? error.message : 'Market Pulse data could not be loaded.';
      console.error('Market Pulse KPI request failed.', error);
    });
  }

  // ---------------------------------------------------------------- tables
  let tableData = null, activeTable = 'leaders', tableRequestId = 0;
  const CAT = ['Vehicle Category', r => `<span class="badge">${esc(r.category)}</span>`, 'l', 'cat'];
  const NAME = ['Company Name', r => esc(short(r.company)), 'l co'];
  const prevN = v => (v === null || v === undefined) ? '<span class="na">n/a</span>' : num(v);
  const signedNum = v => `${v > 0 ? '+' : v < 0 ? '−' : ''}${num(Math.abs(v))}`;
  const hasComparableDailyPeriods = d => d.days === 1 && d.prev_days === 1;
  function previousIntervalValue(r, d) {
    if (r.previous_interval !== null && r.previous_interval !== undefined) return Number(r.previous_interval);
    // Compatibility with the established API response: `previous` is avg/day,
    // and is an exact interval count only when the previous interval is one day.
    if (d.prev_days === 1 && r.previous !== null && r.previous !== undefined) return Number(r.previous);
    return null;
  }
  function dailyAbsoluteChange(r, d) {
    if (!hasComparableDailyPeriods(d)) return '<span class="na" title="The compared intervals have different lengths">n/a</span><small class="dod-meta">Intervals differ</small>';
    const base = previousIntervalValue(r, d);
    if (base === null) return '<span class="na" title="No comparable previous company row">n/a</span>';
    const delta = Number(r.latest) - base;
    return `<strong class="abs-change ${delta >= 0 ? 'pos' : 'neg'}">${signedNum(delta)}</strong>`;
  }
  function dailyReconciliation(d) {
    if (d.net_category_change === null || d.net_category_change === undefined) return '';
    const negative = Number(d.negative_source_adjustment || 0);
    const adjustments = (d.negative_adjustments || []).map(x => `${short(x.company)}: ${signedNum(x.change)}`).join(', ');
    let adjustmentLabel = 'Source revision adjustments ' + signedNum(negative);
    if (negative < 0) {
      adjustmentLabel = 'Source revision adjustment ' + signedNum(negative);
      if (adjustments) adjustmentLabel += ' (' + adjustments + ')';
    }
    return ' Net category movement ' + signedNum(d.net_category_change) +
      ' · Positive manufacturer changes ' + signedNum(d.positive_manufacturer_changes || 0) +
      ' · ' + adjustmentLabel + '.';
  }
  const COLS = {
    daily: [NAME, CAT,
      [d => `Previous interval registrations (${d.prev_days || '—'}d)`, (r, d) => prevN(previousIntervalValue(r, d)), '', 'prev'],
      [d => `Latest interval registrations (${d.days || '—'}d)`, r => `<strong class="count-primary">${num(r.latest)}</strong>`],
      ['Absolute change (registrations)', dailyAbsoluteChange, '', 'absolute'],
      ['DoD % Change', r => pct(r.pct_change)],
      [d => `Avg Daily Registrations (${d.avg_days || 30}-day)`, r => num(r.avg_daily)], ['Period / Data Date', (r, d) => `${d.period} (${d.days}d)`, 'l']],
    leaders: [['Rank', r => (r.rank == null ? '—' : r.rank), 'l'], NAME, CAT,
      ['Registrations (latest window)', r => num(r.registrations)], ['Avg Daily Registrations', r => num(r.avg_daily)],
      [d => `Previous Period Avg Daily (${d.prev_days || ''}d)`, r => prevN(r.previous), '', 'prev'],
      ['% Change vs Previous Period', r => pct(r.pct_change)]],
    growth: [['Rank', r => (r.rank == null ? '—' : r.rank), 'l'], NAME, CAT,
      ['Current-Period Registrations', r => num(r.current)], ['Previous-Period Registrations', r => num(r.previous)],
      ['Growth / Decline %', r => pct(r.growth)]]
  };

  function renderTable() {
    const d = tableData && tableData[activeTable];
    const wrap = $('perfTableWrap');
    const categorySelect = $('perfCategory');
    categorySelect.setAttribute('aria-describedby', 'perfCategoryHelp');
    $('perfCategoryHelp').textContent = activeTable === 'growth'
      ? `Growth is ranked within ${tableData && tableData.growth && tableData.growth.category || categorySelect.value}; choose a category to compare its companies.`
      : 'Filter the table by vehicle category.';
    if (!d || !d.available || !d.rows.length) {
      wrap.innerHTML = `<div class="trend-note" style="padding:18px">${esc((d && d.note) || 'No data available for this selection yet.')}</div>`;
      $('perfNote').textContent = ''; return;
    }
    const oneCat = $('perfCategory').value !== 'All' || activeTable === 'growth';
    const cols = COLS[activeTable].filter(c => !(oneCat && c[3] === 'cat'));
    let html = '<table class="perf"><thead><tr>' + cols.map(c => `<th class="${(c[2] || '').includes('l') ? 'l' : ''}">${typeof c[0] === 'function' ? c[0](d) : c[0]}</th>`).join('') + '</tr></thead><tbody>';
    d.rows.forEach(r => { html += '<tr' + (r.is_other ? ' class="other-row"' : '') + '>' + cols.map(c => `<td class="${c[2] || ''}">${c[1](r, d)}</td>`).join('') + '</tr>'; });
    wrap.innerHTML = html + '</tbody></table>';
    const headCells = [...wrap.querySelectorAll('thead th')];
    const sortState = {column: -1, direction: 1};
    headCells.forEach((th, column) => {
      if (activeTable === 'daily') return;
      th.tabIndex = 0;
      th.setAttribute('role', 'button');
      th.setAttribute('aria-label', `${th.textContent.trim()}, sort table`);
      th.title = 'Select to sort';
      const sort = () => {
        sortState.direction = sortState.column === column ? -sortState.direction : 1;
        sortState.column = column;
        const body = wrap.querySelector('tbody');
        const rows = [...body.rows];
        const value = row => row.cells[column]?.textContent.trim() || '';
        const numeric = text => {
          const clean = text.replace(/[,%+−]/g, '').replace(/\s*pp$/i, '').trim();
          const parsed = Number(clean.replace(/,/g, ''));
          return clean && Number.isFinite(parsed) ? parsed : null;
        };
        rows.sort((a, b) => {
          const av = value(a), bv = value(b), an = numeric(av), bn = numeric(bv);
          const result = an !== null && bn !== null ? an - bn : av.localeCompare(bv, undefined, {numeric: true, sensitivity: 'base'});
          return result * sortState.direction;
        });
        rows.forEach(row => body.appendChild(row));
        headCells.forEach((cell, index) => cell.setAttribute('aria-sort', index === column ? (sortState.direction === 1 ? 'ascending' : 'descending') : 'none'));
      };
      th.addEventListener('click', sort);
      th.addEventListener('keydown', event => { if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); sort(); } });
    });
    let note = d.note || '';
    if (activeTable !== 'daily') note = `Current: ${d.period}` + (d.prev_period ? ` · Previous: ${d.prev_period}. ` : '. ') + note;
    if (activeTable === 'growth' && d.category) note = `Category: ${d.category}. ` + note;
    $('perfNote').textContent = activeTable === 'daily' ? '' : note;
  }

  function loadTables() {
    const cat = $('perfCategory').value;
    const requestId = ++tableRequestId;
    get('/api/perf/tables?category=' + encodeURIComponent(cat)).then(d => {
      if (requestId !== tableRequestId) return;
      tableData = d; renderTable();
    }).catch(error => {
      if (requestId !== tableRequestId) return;
      $('perfTableWrap').innerHTML = `<div class="load-error" role="status">${esc(error.snapshotValidation ? error.message : 'Company performance data could not be loaded.')}</div>`;
      $('perfNote').textContent = '';
      console.error(error);
    });
  }

  // ---------------------------------------------------------------- monthly trend
  let mtSel = [], mtAll = [];
  function mtChips() {
    const row = $('mtChips');
    row.innerHTML = mtSel.map((c, i) => `<span class="chip"><i style="background:${PALETTE[i % 8]}"></i>${esc(short(c))}<b data-c="${esc(c)}">×</b></span>`).join('');
    if (mtSel.length < 6) {
      const sel = document.createElement('select');
      sel.innerHTML = '<option value="">+ Add company…</option>' + mtAll.filter(c => !mtSel.includes(c)).map(c => `<option value="${esc(c)}">${esc(short(c))}</option>`).join('');
      sel.onchange = () => { if (sel.value) { mtSel.push(sel.value); mtDraw(); } };
      row.appendChild(sel);
    }
    row.querySelectorAll('b').forEach(b => b.onclick = () => { mtSel = mtSel.filter(c => c !== b.dataset.c); mtDraw(); });
  }
  // ---- real-date helpers: labels may be 'YYYY-MM-DD' or 'dd Mon' (year taken from d.first)
  const MON = {jan:0,feb:1,mar:2,apr:3,may:4,jun:5,jul:6,aug:7,sep:8,oct:9,nov:10,dec:11};
  function mtParseDates(labels, first) {
    const ym = String(first || '').match(/(\d{4})/);
    let year = ym ? +ym[1] : new Date().getFullYear(), prev = null;
    return labels.map(l => {
      l = String(l).trim();
      let m = l.match(/^(\d{4})-(\d{2})-(\d{2})/);
      if (m) return Date.UTC(+m[1], +m[2] - 1, +m[3]);
      m = l.match(/^(\d{1,2})\s+([A-Za-z]{3})[a-z]*\.?(?:\s+(\d{4}))?/);
      if (!m) return null;
      if (m[3]) year = +m[3];
      let t = Date.UTC(year, MON[m[2].toLowerCase()], +m[1]);
      if (prev !== null && t < prev) { year += 1; t = Date.UTC(year, MON[m[2].toLowerCase()], +m[1]); }
      prev = t; return t;
    });
  }
  const mtFmtDate = ms => new Date(ms).toLocaleDateString('en-GB', {day: '2-digit', month: 'short', timeZone: 'UTC'});
  function mtCalendarDates(startIso, endIso) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(startIso || '') || !/^\d{4}-\d{2}-\d{2}$/.test(endIso || '')) return [];
    const start = Date.parse(startIso + 'T00:00:00Z'), end = Date.parse(endIso + 'T00:00:00Z'), dates = [];
    for (let t = start; t <= end; t += 86400000) dates.push(new Date(t).toISOString().slice(0, 10));
    return dates;
  }
  const mtK = v => {
    const a = Math.abs(v), t = x => String(+x.toFixed(1));
    if (a >= 1e6) return t(v / 1e6) + 'M';
    if (a >= 10000) return Math.round(v / 1000) + 'K';
    if (a >= 1000) return t(v / 1000) + 'K';
    return String(Math.round(v));
  };

  let mtData = null, mtSnapshotData = null, mtRequestId = 0, individualCompany = '', individualRequestId = 0;
  function mtComparableRows(d) {
    const current = d.current_period || {};
    const previous = d.previous_period || null;
    return (d.comparison || []).map(r => ({company:r.company, value:r.registrations,
      currentDays:current.days || 30, avgDaily:r.avg_daily, previousAvg:r.previous_avg_daily,
      previousDays:previous?.days || null, change:r.pct_change, estimated:false,
      date:current.end || null, startDate:current.start || null,
      previousDate:previous?.end || null, status:r.status || 'Actual'}));
  }
  function mtRenderComparison(d) {
    d = d || {};
    const wrap = $('mtComparisonWrap'), note = $('mtComparisonNote');
    const periodDisplay = window.vahanComparisonPeriodDisplay?.summarize(d);
    if (!periodDisplay || !periodDisplay.available) {
      note.textContent = '';
      wrap.innerHTML = `<div class="trend-note comparison-unavailable" role="status">${esc(periodDisplay?.message || 'Exact 30-calendar-day comparison is unavailable; required snapshot boundaries are missing.')}</div>`;
      return;
    }
    const rows = mtComparableRows(d);
    note.textContent = '';
    const freshness = periodDisplay.freshnessWarning
      ? `<div class="comparison-stale-warning" role="note">${esc(periodDisplay.freshnessWarning)}</div>` : '';
    wrap.innerHTML = `<table class="perf"><caption class="comparison-period-caption"><div><strong>Current period</strong> ${esc(periodDisplay.currentPeriod)}</div><div><strong>Previous period</strong> ${esc(periodDisplay.previousPeriod)}</div>${freshness}</caption><thead><tr><th class="l">Manufacturer</th><th>30-day registrations</th><th>Average / day</th><th>Previous period avg / day</th><th>Change</th><th>Status</th></tr></thead><tbody>${rows.map(r => `<tr><td class="l co">${esc(short(r.company))}</td><td>${num(r.value)}</td><td>${num(r.avgDaily)}</td><td>${num(r.previousAvg)}</td><td>${pct(r.change)}</td><td>${esc(r.status)}</td></tr>`).join('')}</tbody></table>`;
  }
  function mtIndividualSelect() {
    const sel = $('mtIndividualCompany'); if (!sel) return;
    const choices = mtAll.length ? mtAll : (mtSnapshotData?.series?.map(s => s.company) || mtSel);
    if (!choices.includes(individualCompany)) individualCompany = choices[0] || '';
    sel.innerHTML = choices.map(c => `<option value="${esc(c)}"${c === individualCompany ? ' selected' : ''}>${esc(short(c))}</option>`).join('');
    sel.onchange = () => { individualCompany = sel.value; mtLoadIndividual(); };
  }
  function mtLoadIndividual() {
    const requestId = ++individualRequestId, company = individualCompany, category = $('mtCategory').value;
    if (!company) { mtRenderIndividual(null, null); return; }
    $('mtIndividualNote').textContent = `Loading available snapshots for ${short(company)}…`;
    const rolling = get('/api/perf/rolling?company=' + encodeURIComponent(company) + '&category=' + encodeURIComponent(category));
    const historical = get('/api/perf/snapshot-trend?company=' + encodeURIComponent(company) + '&category=' + encodeURIComponent(category));
    Promise.all([rolling, historical]).then(([d, history]) => {
      if (requestId !== individualRequestId || company !== individualCompany) return;
      mtRenderIndividual(d.available ? d : null, history.available ? history : null);
    }).catch(error => {
      if (requestId !== individualRequestId) return;
      $('mtIndividualKpis').innerHTML = ''; $('mtIndividualNote').textContent = error.snapshotValidation ? error.message : 'Individual company data could not be loaded.';
      kill('individualTrend'); console.error(error);
    });
  }
  function mtRenderIndividual(d, history) {
    const canvas = $('individualCompanyTrend');
    if (!canvas || !individualCompany) { kill('individualTrend'); $('mtIndividualKpis').innerHTML = ''; $('mtIndividualNote').textContent = 'Select a manufacturer to review its snapshot history.'; return; }
    const row = d ? mtComparableRows({...d, comparison:(d.comparison || []).filter(r => r.company === individualCompany)})[0] : null;
    const historySeries = history?.series?.find(x => x.company === individualCompany);
    const available = historySeries?.available_count || 0;
    $('mtIndividualNote').textContent = history
      ? `${individualCompany} · ${history.category} cumulative snapshot registrations · ${available}/${history.snapshot_count} available values from ${history.first} to ${history.last}. Missing values and dates remain gaps.`
      : 'Historical snapshot observations are unavailable for this manufacturer and category.';
    $('mtIndividualKpis').innerHTML = `<div><span>Latest exact 30-day registrations</span><b>${num(row?.value)}</b><small>${row ? `${row.startDate} to ${row.date} · Actual` : 'Insufficient exact snapshots'}</small></div><div><span>Average daily registrations</span><b>${num(row?.avgDaily)}</b><small>${row ? 'Exact 30-day registrations ÷ 30' : 'Unavailable'}</small></div><div><span>Previous comparable avg/day</span><b>${num(row?.previousAvg)}</b><small>${row && d?.previous_period ? 'Exact previous period' : 'Unavailable'}</small></div><div><span>Change in daily pace</span><b>${pctText(row?.change)}</b><small>${row && d?.previous_period ? 'Actual comparison' : 'Unavailable'}</small></div>`;
    if (!history || !historySeries) { kill('individualTrend'); return; }
    const sourceDates = history.dates || [];
    const valueByDate = new Map(sourceDates.map((date, i) => [date, historySeries.data?.[i]]));
    const axisDates = mtCalendarDates(history.first, history.last), axisLabels = axisDates.map(date => mtFmtDate(Date.parse(date + 'T00:00:00Z')));
    const axisValues = axisDates.map(date => valueByDate.has(date) && valueByDate.get(date) != null ? Number(valueByDate.get(date)) : null);
    kill('individualTrend');
    try { pc.individualTrend = createChart('individualCompanyTrend', {type:'line', data:{labels:axisLabels,datasets:[{label:short(individualCompany),data:axisValues,borderColor:PALETTE[0],backgroundColor:PALETTE[0],borderWidth:2.5,pointRadius:axisValues.map(v=>v == null ? 0 : 3),pointHoverRadius:6,pointStyle:'circle',pointBackgroundColor:PALETTE[0],pointBorderColor:PALETTE[0],tension:0,spanGaps:false}]},options:{responsive:true,maintainAspectRatio:false,interaction:{mode:'nearest',intersect:true},plugins:{legend:{display:false},tooltip:{callbacks:{title:items=>{const date=axisDates[items?.[0]?.dataIndex];return date && sourceDates.includes(date) ? `Snapshot date: ${date}` : 'No snapshot observation';},label:c=>c.parsed.y == null ? 'Unavailable' : `${short(individualCompany)} · ${history.category} · ${num(c.parsed.y)} cumulative registrations`}}},scales:{x:{type:'category',ticks:{color:tickc,autoSkip:true,maxTicksLimit:10,maxRotation:40},grid:{color:gridc},title:{display:true,text:'Snapshot date',color:tickc}},y:{ticks:{color:tickc,callback:v=>mtK(v)},grid:{color:gridc},title:{display:true,text:'Cumulative registrations at snapshot',color:tickc}}}}}); }
    catch (error) { $('mtIndividualNote').textContent = 'Individual manufacturer trend could not be drawn.'; console.error(error); }
  }
  function mtRenderSnapshotTrend() {
    if (deferChartUntilVisible('monthlyCompanyTrend', mtRenderSnapshotTrend)) return;
    const d = mtSnapshotData;
    if (!d) return;
    const series = Array.isArray(d.series) ? d.series : [];
    if (!Array.isArray(d.dates) || !series.length) {
      $('mtNote').textContent = d.note || 'Historical company observations are not available for the selected companies.';
      kill('mt');
      return;
    }
    const startDate = d.first, endDate = d.last;
    const axisDates = mtCalendarDates(startDate, endDate), axisLabels = axisDates.map(date => mtFmtDate(Date.parse(date + 'T00:00:00Z')));
    const sourceDateSet = new Set(d.dates);
    const counts = series.map(s => `${short(s.company)} ${s.available_count}/${d.snapshot_count}`);
    $('mtNote').textContent = `Latest ${d.snapshot_count} available snapshots · ${startDate} to ${endDate}. Values are actual cumulative registrations recorded in each snapshot. Available observations: ${counts.join(' · ')}. Missing calendar dates and unavailable source values remain gaps.`;
    kill('mt');
    try {
      pc.mt = createChart('monthlyCompanyTrend', {
        type: 'line',
        data: {labels: axisLabels, datasets: series.map((s, i) => {
          const valueByDate = new Map(d.dates.map((date, index) => [date, s.data?.[index]]));
          const vals = axisDates.map(date => sourceDateSet.has(date) && valueByDate.has(date) ? valueByDate.get(date) : null);
          const color = PALETTE[i % 8];
          return {label: short(s.company), borderColor: color, backgroundColor: color,
            borderWidth: 2.5, pointRadius: vals.map(v => v == null ? 0 : 3), pointHoverRadius: 7, pointHitRadius: 10, tension: 0, spanGaps: false,
            pointBackgroundColor: color, pointBorderColor: color,
            data: vals.map(v => v === null || v === undefined ? null : Number(v))};
        })},
        options: {responsive: true, maintainAspectRatio: false, interaction: {mode: 'nearest', intersect: true},
          plugins: {legend: {labels: {color: '#f4f8ff', usePointStyle: true, font: {size: 10}}},
            tooltip: {callbacks: {title: items => {
              const date = axisDates[items?.[0]?.dataIndex]; return date && sourceDateSet.has(date) ? `Snapshot date: ${date}` : 'No snapshot observation';
            }, label: c => c.parsed.y == null ? 'Unavailable' : `${c.dataset.label} · ${d.category} · ${num(c.parsed.y)} cumulative registrations`}}},
          scales: {x: {type: 'category', ticks: {color: tickc, autoSkip: true, maxTicksLimit: 12, minRotation: 0, maxRotation: 45, font: {size: 10}}, grid: {color: gridc}, title: {display: true, text: 'Snapshot date', color: tickc}},
            y: {ticks: {color: tickc, precision: 0, callback: v => mtK(v)}, grid: {color: gridc},
              title: {display: true, text: 'Cumulative registrations at snapshot', color: tickc}}}}
      });
    } catch (error) {
      $('mtNote').textContent = 'Historical snapshot trend could not be drawn. Chart rendering failed; reload the page or check the browser console.';
      console.error('Company snapshot trend chart rendering failed', error);
    }
    mtIndividualSelect(); mtLoadIndividual();
  }
  function mtDraw() {
    mtChips();
    const requestId = ++mtRequestId;
    if (!mtSel.length) { $('mtNote').textContent = 'Select at least one manufacturer to display historical snapshot observations.'; $('mtComparisonWrap').innerHTML = '<div class="trend-note" style="padding:16px">Choose a manufacturer above to compare exact rolling registrations.</div>'; $('mtComparisonNote').textContent = ''; mtData=null; mtSnapshotData=null; individualRequestId++; mtRenderIndividual(null, null); kill('mt'); return; }
    const category = $('mtCategory').value;
    const query = mtSel.map(c => 'company=' + encodeURIComponent(c)).join('&') + '&category=' + encodeURIComponent(category);
    const rollingRequest = get('/api/perf/rolling?' + query);
    const snapshotRequest = get('/api/perf/snapshot-trend?' + query);
    Promise.all([rollingRequest, snapshotRequest]).then(([d, history]) => {
      if (requestId !== mtRequestId) return;
      mtData = d.available ? d : null;
      mtSnapshotData = history.available ? history : null;
      mtRenderComparison(d);
      if (!mtSnapshotData) { $('mtNote').textContent = history.note || 'Historical snapshot observations could not be loaded.'; kill('mt'); return; }
      mtRenderSnapshotTrend();
    }).catch(error => { if (requestId !== mtRequestId) return; const message = error.snapshotValidation ? error.message : 'Historical company trend could not be loaded from the snapshot API.'; $('mtNote').textContent = message; $('mtComparisonWrap').innerHTML = `<div class="load-error" role="status">${esc(error.snapshotValidation ? error.message : 'Company comparison data could not be loaded.')}</div>`; $('mtComparisonNote').textContent = ''; $('mtIndividualKpis').innerHTML = ''; $('mtIndividualNote').textContent = message; kill('mt'); mtData = null; individualRequestId++; kill('individualTrend'); console.error(error); });
  }

  // ---------------------------------------------------------------- donuts
  function donut(id, labels, values, colors, pctOnly) {
    if (deferChartUntilVisible(id, () => donut(id, labels, values, colors, pctOnly))) return;
    kill(id);
    const tot = values.reduce((a, b) => a + b, 0);
    pc[id] = createChart(id, {
      type: 'doughnut',
      data: {labels, datasets: [{data: values, backgroundColor: colors || PALETTE.concat(['#64748b', '#e879f9']), borderColor: '#0d1420', borderWidth: 2}]},
      options: {responsive: true, maintainAspectRatio: false, cutout: '58%',
        plugins: {legend: {position: 'right', labels: {color: '#f4f8ff', font: {size: 10}, usePointStyle: true, boxWidth: 8,
            generateLabels: ch => ch.data.labels.map((l, i) => ({text: `${l} · ${(values[i] / tot * 100).toFixed(2).replace(/\.?0+$/, '')}%`, fillStyle: ch.data.datasets[0].backgroundColor[i],
              strokeStyle: ch.data.datasets[0].backgroundColor[i], fontColor: '#f4f8ff', pointStyle: 'circle', index: i}))}},
          tooltip: {callbacks: {label: c => pctOnly ? `${c.label}: ${(c.parsed / tot * 100).toFixed(2).replace(/\.?0+$/, '')}%` : `${c.label}: ${num(c.parsed)} (${(c.parsed / tot * 100).toFixed(2).replace(/\.?0+$/, '')}%)`}}}}
    });
  }
  function donuts() {
    get('/api/perf/donuts').then(d => {
      if (d.fuel) {
        donut('donutFuel', d.fuel.labels, d.fuel.values, undefined, true);
        window.VahanSourceFreshness.render($('fuelSub'), d.fuel.as_of, d.categories?.as_of);
      }
      else window.VahanSourceFreshness.render($('fuelSub'), null, d.categories?.as_of);
      if (d.ev && document.getElementById('donutEV')) {
        const map = {'Overall': d.ev.overall, 'Two Wheeler': null, 'Three Wheeler': null, 'Four Wheeler': null};
        d.ev.rows.forEach(r => { if (map[r.category] === null) map[r.category] = r; });
        const keys = Object.keys(map).filter(k => map[k]);
        const draw = k => {
          document.querySelectorAll('#evDonutTabs button').forEach(b => b.classList.toggle('active', b.dataset.k === k));
          const r = map[k]; donut('donutEV', ['EV', 'Non-EV'], [r.ev, Math.max(r.total - r.ev, 0)], ['#22e3b5', '#475569'], true);
        };
        const tabs = $('evDonutTabs'); tabs.innerHTML = '';
        keys.forEach(k => { const b = document.createElement('button'); b.textContent = k.replace(' Wheeler', 'W').replace('Two', '2').replace('Three', '3').replace('Four', '4'); b.dataset.k = k; b.onclick = () => draw(k); tabs.appendChild(b); });
        draw('Overall');
      }
    }).catch(error => { window.VahanSourceFreshness.render($('fuelSub'), null, null); console.error(error); });
  }

  // ---------------------------------------------------------------- fuel mix by selected company
  const FUEL_COL = {'Petrol': '#38bdf8', 'Diesel': '#22e3b5', 'CNG / LPG / LNG': '#f6b73c', 'Petrol + CNG/LPG (bi-fuel)': '#ff5d7d',
    'Hybrid (incl. strong/plug-in)': '#a78bfa', 'Electric (BEV)': '#a3e635', 'Other / not applicable': '#64748b'};
  function companyFuel() {
    get('/api/perf/company-fuel').then(d => {
      if (!d.available || !d.companies.length) { window.VahanSourceFreshness.render($('cfSub'), null, d.latest_snapshot_date); $('cfNote').textContent = 'Company fuel data not available yet.'; return; }
      const B = d.buckets;
      const oi = B.indexOf('Other / not applicable');
      const companies = d.companies;
      window.VahanSourceFreshness.render($('cfSub'), d.as_of, d.latest_snapshot_date);
      $('cfNote').textContent = '';

      const SHORTF = {'Petrol': 'Petrol', 'Diesel': 'Diesel', 'CNG / LPG / LNG': 'CNG/LPG', 'Petrol + CNG/LPG (bi-fuel)': 'Bi-fuel',
        'Hybrid (incl. strong/plug-in)': 'Hybrid', 'Electric (BEV)': 'EV', 'Other / not applicable': 'Other'};
      const baseCol = B.map(b => FUEL_COL[b] || '#64748b');
      const dom = c => { let m = 0; c.pct.forEach((v, i) => { if (v > c.pct[m]) m = i; }); return m; };
      const evIdx = B.indexOf('Electric (BEV)');
      let focus = evIdx >= 0 ? evIdx : null;   // fuel the rows are ranked by (null = rank by size)
      let showAll = false;                      // false = single-fuel companies collapse into the strip below
      const accounting = window.vahanCompanyFuelAccounting;

      // controls + single-fuel strip are created here, so index.html needs no change
      let ctl = $('cfCtl');
      if (!ctl) {
        ctl = document.createElement('div'); ctl.id = 'cfCtl';
        ctl.style.cssText = 'display:flex;flex-wrap:wrap;gap:12px;align-items:center;margin:12px 0 6px';
        $('cfWrap').parentNode.insertBefore(ctl, $('cfWrap'));
      }
      let strip = $('cfSingle');
      if (!strip) {
        strip = document.createElement('div'); strip.id = 'cfSingle';
        strip.style.cssText = 'margin:10px 0 4px;font-size:12px;line-height:1.5;color:#a8b8ca';
        $('cfNote').parentNode.insertBefore(strip, $('cfNote'));
      }
      ctl.innerHTML = '<span style="font-size:12px;color:#a8b8ca">Rank by</span><div class="category-strip" id="cfTabs"></div>'
        + '<div class="category-strip"><button data-k="all">Show single-fuel companies</button></div>';
      const tabs = $('cfTabs');
      const mk = (label, k) => { const b = document.createElement('button'); b.textContent = label; b.dataset.k = k; tabs.appendChild(b); };
      mk('Size', 'size');
      B.forEach((b, k) => { if (k !== oi) mk(SHORTF[b] || b, k); });
      ctl.querySelectorAll('button').forEach(b => b.onclick = () => {
        const k = b.dataset.k;
        if (k === 'all') showAll = !showAll; else focus = (k === 'size') ? null : +k;
        render();
      });

      function render() {
        if (deferChartUntilVisible('companyFuel', render)) return;
        ctl.querySelectorAll('button').forEach(b => { const k = b.dataset.k;
          b.classList.toggle('active', k === 'all' ? showAll : (k === 'size' ? focus === null : +k === focus)); });
        const view = accounting
          ? accounting.buildDisplayRows(companies, B, focus, showAll)
          : {rows: companies.map(c => ({...c, is_collapsed: false, represented_companies: [c.company]})), collapsed: []};
        let rows = view.rows;
        const hidden = view.collapsed;
        const showButton = ctl.querySelector('button[data-k="all"]');
        if (showButton) showButton.textContent = showAll ? 'Collapse single-fuel companies' : 'Show single-fuel companies';
        if (focus !== null) {
          const oth = rows.filter(c => c.is_other);
          const collapsedRows = rows.filter(c => c.is_collapsed);
          rows = rows.filter(c => !c.is_other && !c.is_collapsed)
            .sort((a, b) => (b.pct[focus] - a.pct[focus]) || (b.total - a.total))
            .concat(collapsedRows, oth);
        }
        // selected fuel is drawn first, so every row's bar starts from the same baseline (reads like a ranked bar)
        const order = B.map((_, k) => k);
        if (focus !== null) { order.splice(order.indexOf(focus), 1); order.unshift(focus); }

        // collapsed single-fuel companies, grouped by fuel
        const g = {}; hidden.forEach(c => { const k = dom(c); (g[k] = g[k] || []).push(c); });
        strip.innerHTML = hidden.length
          ? '<div style="margin-bottom:2px">Collapsed single-fuel companies (≥ 98% one fuel), summarized in the chart above:</div>' + Object.keys(g).map(k =>
              `<span style="display:inline-flex;align-items:baseline;gap:6px;margin:2px 18px 2px 0"><span style="width:9px;height:9px;border-radius:50%;background:${baseCol[k]};display:inline-block"></span><b style="color:#f4f8ff;font-weight:600">${SHORTF[B[k]] || B[k]}</b>${g[k].map(c => esc(short(c.company))).join(', ')}</span>`).join('')
          : '';

        $('cfWrap').style.height = (rows.length * 26 + 90) + 'px';
        kill('cf');
        let hovered = null, pinned = null;
        const col = (bi, r) => { const act = hovered !== null ? hovered : pinned;
          if (act !== null && act !== r) return baseCol[bi] + '33';
          return (focus !== null && bi !== focus) ? baseCol[bi] + '88' : baseCol[bi]; };
        const cfHL = () => { const ch = pc.cf; if (!ch) return; ch.data.datasets.forEach(ds => { ds.backgroundColor = rows.map((c, r) => col(ds.bi, r)); }); ch.update('none'); };
        // draws the % inside segments wide enough to hold it (>= 8%), only on the highlighted/undimmed rows
        const segLabels = {id: 'segLabels', afterDatasetsDraw(ch) {
          const gx = ch.ctx, act = hovered !== null ? hovered : pinned;
          gx.save(); gx.font = '600 10px Inter, Arial, sans-serif'; gx.textAlign = 'center'; gx.textBaseline = 'middle'; gx.fillStyle = '#06101c';
          ch.data.datasets.forEach((ds, k) => ch.getDatasetMeta(k).data.forEach((bar, r) => {
            if (act !== null && act !== r) return;
            const v = ds.data[r]; if (!(v >= 8)) return;
            gx.fillText(Math.round(v) + '%', bar.x - bar.width / 2, bar.y);
          }));
          gx.restore(); }};
        pc.cf = createChart('companyFuel', {
          type: 'bar',
          plugins: [segLabels],
          data: {labels: rows.map(c => `${short(c.company)} · ${cmp(c.total)}`),
            datasets: order.map(bi => ({label: B[bi], bi: bi, data: rows.map(c => c.pct[bi]),
              backgroundColor: rows.map((c, r) => col(bi, r)), borderWidth: 0}))},
          options: {indexAxis: 'y', responsive: true, maintainAspectRatio: false,
            interaction: {mode: 'index', axis: 'y', intersect: false},
            onHover: (e, els) => { const r = els.length ? els[0].index : null; if (r !== hovered) { hovered = r; cfHL(); } e.native.target.style.cursor = els.length ? 'pointer' : 'default'; },
            onClick: (e, els) => { if (els.length) { pinned = (pinned === els[0].index) ? null : els[0].index; cfHL(); } },
            plugins: {legend: {position: 'top', labels: {color: '#f4f8ff', usePointStyle: true, boxWidth: 8, font: {size: 10}}},
              tooltip: {filter: i => i.parsed.x > 0,
                callbacks: {title: i => rows[i[0].dataIndex].company + ' · ' + num(rows[i[0].dataIndex].total) + ' registrations',
                label: c => `${c.dataset.label}: ${c.parsed.x.toFixed(2).replace(/\.?0+$/, '')}% (${num(rows[c.dataIndex].values[c.dataset.bi])})`}}},
            scales: {x: {stacked: true, max: 100, ticks: {color: tickc, callback: v => v + '%'}, grid: {color: gridc}},
              y: {stacked: true, ticks: {color: tickc, font: {size: 11}}, grid: {display: false}}}}
        });
      }
      render();
    }).catch(error => { window.VahanSourceFreshness.render($('cfSub'), null, null); $('cfNote').textContent = 'Company fuel data could not be loaded.'; console.error(error); });
  }

  // ---------------------------------------------------------------- init
  function init() {
    kpis(); donuts(); companyFuel();
    const ps = $('perfCategory'); if (ps) { ps.innerHTML = '<option value="All">All categories</option>' + CATS.map(c => `<option>${c}</option>`).join('');
    const help = document.createElement('span'); help.id = 'perfCategoryHelp'; help.className = 'sr-only'; ps.parentElement.appendChild(help);
    ps.onchange = loadTables; }
    document.querySelectorAll('#perfTableTabs button').forEach(b => {
      b.classList.toggle('active', b.dataset.t === activeTable);
      b.onclick = () => {
      activeTable = b.dataset.t;
      document.querySelectorAll('#perfTableTabs button').forEach(x => x.classList.toggle('active', x === b));
      if (activeTable === 'growth' && ps?.value === 'All') ps.value = '2W';
      if (activeTable === 'growth') loadTables(); else renderTable();
      };
    });
    loadTables();
    const ms = $('mtCategory'); if (ms) ms.onchange = () => get('/api/perf/snapshot-options?category=' + encodeURIComponent(ms.value)).then(o => { if (o.available) { mtAll = o.companies; mtSel = o.default.slice(0, 6); individualCompany=''; } mtDraw(); }).catch(error => { $('mtNote').textContent = error.snapshotValidation ? error.message : 'Company trend options could not be loaded.'; console.error(error); });
    if (ms) get('/api/perf/snapshot-options').then(o => { if (!o.available) { $('mtNote').textContent = o.note || 'Historical snapshot observations are unavailable.'; return; }
      ms.innerHTML = o.categories.map(c => `<option value="${c}">${c === 'Total' ? 'Total (all categories)' : c}</option>`).join('');
      mtAll = o.companies; mtSel = o.default.slice(0, 6); mtDraw(); }).catch(error => { $('mtNote').textContent = error.snapshotValidation ? error.message : 'Company trend data could not be loaded.'; console.error(error); });
  }
  init();
})();
