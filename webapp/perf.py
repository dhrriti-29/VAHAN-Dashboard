"""Company performance analytics for the VAHAN dashboard.

All figures are derived from real data already produced by the pipeline:
  * data/vehicle_group_snapshots/*.csv  (cumulative calendar-year-to-date, per company x 10 groups)
  * company_category_trend.csv          (monthly company totals, 2W/3W/4W/Commercial)
  * ev_by_category.csv                  (national EV share by vehicle category)
  * fuel_breakdown_by_category.csv      (national maker x fuel, all categories combined)

Snapshots are cumulative, so registrations in a period = later snapshot - earlier snapshot.
Snapshot dates are irregular, so every comparison is made on an AVERAGE-PER-DAY basis
and the actual day counts are always returned so the UI can show them.
"""
import os
import re
import json
from datetime import timedelta

import numpy as np
import pandas as pd

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT_DIR, 'data')
SNAP_DIR = os.path.join(DATA_DIR, 'vehicle_group_snapshots')

GROUPS = [
    ('TWO WHEELER', '2W'), ('THREE WHEELER', '3W'), ('FOUR WHEELER', '4W'),
    ('GOODS VEHICLES', 'Goods Vehicles'), ('PUBLIC SERVICE VEHICLE', 'Public Service Vehicle'),
    ('TRACTOR', 'Tractor'), ('TRAILER', 'Trailer'),
    ('CONSTRUCTION EQUIPMENT VEHICLE', 'Construction Equipment Vehicle'),
    ('AMBULANCE/HEARSES', 'Ambulance / Hearses'), ('SPECIAL CATEGORY VEHICLES', 'Special Category Vehicles'),
]
G_COLS = [g[0] for g in GROUPS]
G_LABEL = dict(GROUPS)
WINDOW_DAYS = 30
OTHERS = '__others__'      # every company that is not in selected_companies.csv is grouped here
MIN_PREV_DAYS = 7          # previous period must span at least this many days
MIN_VOLUME = 500           # min registrations in BOTH periods to rank growth (avoids tiny-base noise)
MAX_PARTNER_DAYS = 40      # rolling trend: estimated point allowed only if its earlier snapshot is <= this many days back
VEHICLE_CLASS_ROW_NAMES = {
    'ADAPTED VEHICLE', 'LUXURY CAB', 'MOTOR CAB', 'MOTOR CAR',
    'OMNI BUS (PRIVATE USE)', 'PRIVATE SERVICE VEHICLE (INDIVIDUAL USE)',
    'QUADRICYCLE (PRIVATE)', 'MOTOR CYCLE', 'MOPED', 'SCOOTER',
    'E-RICKSHAW', 'E-CART', 'GOODS CARRIER', 'PASSENGER BUS', 'AMBULANCE',
}
STRICT_FROM = None         # optional hard switch, e.g. '2026-11-23': from this date on, only exact-30-day points are kept


# ----------------------------------------------------------------- helpers
class SnapshotValidationError(ValueError):
    """A snapshot cannot safely supply all required registration measures."""

    def __init__(self, source_path, snapshot_date=None, *, missing_columns=None,
                 invalid_values=None, detail=None):
        self.source_path = str(source_path)
        self.snapshot_file = os.path.basename(self.source_path)
        self.snapshot_date = snapshot_date
        self.missing_columns = list(missing_columns or [])
        self.invalid_values = list(invalid_values or [])
        self.detail = detail
        parts = []
        if self.missing_columns:
            parts.append('missing required columns: ' + ', '.join(self.missing_columns))
        if self.invalid_values:
            bad = ', '.join(
                f"{item['column']} (rows {', '.join(map(str, item.get('rows', [])))})"
                for item in self.invalid_values
            )
            parts.append('invalid or missing registration values: ' + bad)
        if detail:
            parts.append(str(detail))
        stamp = f"snapshot {snapshot_date}" if snapshot_date else f"snapshot file {self.snapshot_file}"
        message = f"{stamp} ({self.snapshot_file}) is unavailable"
        if parts:
            message += ': ' + '; '.join(parts)
        super().__init__(message)


def validate_snapshot_frame(df, source_path, *, required_columns=None, snapshot_date=None):
    """Validate snapshot schema and values without converting missing data to zero."""
    frame = df.copy()
    if 'AMBULANCE HEARSES' in frame.columns and 'AMBULANCE/HEARSES' not in frame.columns:
        frame = frame.rename(columns={'AMBULANCE HEARSES': 'AMBULANCE/HEARSES'})
    required = list(required_columns if required_columns is not None else G_COLS)
    if 'Company' not in required:
        required.append('Company')
    missing = [col for col in required if col not in frame.columns]
    if missing:
        raise SnapshotValidationError(source_path, snapshot_date, missing_columns=missing)
    if frame.empty:
        raise SnapshotValidationError(source_path, snapshot_date, detail='snapshot has no data rows')

    invalid = []
    for col in required:
        if col == 'Company':
            raw = frame[col]
            bad = raw.isna() | raw.astype(str).str.strip().eq('')
            if bad.any():
                invalid.append({'column': col, 'count': int(bad.sum()),
                                'rows': [int(i) + 2 for i in np.flatnonzero(bad.to_numpy())[:5]]})
            continue
        raw = frame[col]
        text = raw.astype(str).str.replace(',', '', regex=False).str.strip()
        numeric = pd.to_numeric(text, errors='coerce')
        values = numeric.to_numpy(dtype='float64', na_value=np.nan)
        bad = numeric.isna().to_numpy() | ~np.isfinite(values) | (values < 0) | (values % 1 != 0)
        if bad.any():
            invalid.append({'column': col, 'count': int(bad.sum()),
                            'rows': [int(i) + 2 for i in np.flatnonzero(bad)[:5]]})
        else:
            frame[col] = numeric.astype('int64')
    if invalid:
        raise SnapshotValidationError(source_path, snapshot_date, invalid_values=invalid)
    return frame


def _snapshot_date_from_path(path):
    match = re.match(r'^(\d{4}-\d{2}-\d{2})\.csv$', os.path.basename(str(path)))
    return match.group(1) if match else None


def pct_change(cur, prev):
    """(cur-prev)/prev*100. None when the denominator is zero/missing."""
    if prev is None or cur is None or pd.isna(prev) or pd.isna(cur) or prev <= 0:
        return None
    return round((cur - prev) / prev * 100, 2)


def _norm(df, source_path='<in-memory snapshot>', snapshot_date=None):
    frame = validate_snapshot_frame(df, source_path, snapshot_date=snapshot_date)
    frame['Company'] = frame['Company'].astype(str).str.strip()
    return frame.groupby('Company', as_index=False)[G_COLS].sum().set_index('Company')


_cache = {}


# ----------------------------------------------------------------- selected companies
# One row per VAHAN name, grouped under a parent. Edit the project-root selected_companies.csv file to change the list;
# every table, chart and fuel view shows these companies by name and groups the rest as "Others".
DEFAULT_SELECTED = [
    ('Hero MotoCorp', ['HERO MOTOCORP LTD']),
    ('Honda', ['HONDA MOTORCYCLE AND SCOOTER INDIA (P) LTD']),
    ('TVS Motor', ['TVS MOTOR COMPANY LTD']),
    ('Bajaj Auto', ['BAJAJ AUTO LTD']),
    ('Suzuki Motorcycle', ['SUZUKI MOTORCYCLE INDIA PVT LTD']),
    ('Maruti Suzuki', ['MARUTI SUZUKI INDIA LTD']),
    ('Hyundai', ['HYUNDAI MOTOR INDIA LTD']),
    ('Toyota Kirloskar', ['TOYOTA KIRLOSKAR MOTOR PVT LTD']),
    ('Tata', ['TATA MOTORS LTD', 'TATA MOTORS PASSENGER VEHICLES LTD', 'TATA PASSENGER ELECTRIC MOBILITY LTD']),
    ('Mahindra', ['MAHINDRA & MAHINDRA LIMITED', 'MAHINDRA & MAHINDRA LIMITED (SWARAJ DIVISION)',
                  'MAHINDRA & MAHINDRA LIMITED (TRACTOR)', 'MAHINDRA LAST MILE MOBILITY LTD',
                  'MAHINDRA ELECTRIC AUTOMOBILE LTD', 'SML MAHINDRA LTD']),
    ('Escorts Kubota', ['ESCORTS KUBOTA LIMITED (AGRI MACHINERY GROUP)', 'ESCORTS KUBOTA LIMITED (CONSTRUCTION EQUIPMENT)']),
    ('Ashok Leyland', ['ASHOK LEYLAND LTD']),
    ('VE Commercial Vehicles', ['VE COMMERCIAL VEHICLES LTD']),
    ('Force Motors', ['FORCE MOTORS LIMITED']),
    ('Atul Auto', ['ATUL AUTO LTD']),
    ('Piaggio', ['PIAGGIO VEHICLES PVT LTD']),
    ('International Tractors (Sonalika)', ['INTERNATIONAL TRACTORS LIMITED']),
    ('TAFE', ['TAFE LIMITED']),
    ('JCB India', ['JCB INDIA LIMITED']),
    ('Ajax Engineering', ['AJAX ENGINEERING LTD']),
    ('Action Construction Equipment', ['ACTION CONSTRUCTION EQUIPMENT LTD.']),
    ('Awachat Industries', ['AWACHAT INDUSTRIES LTD']),
    ('Kartar Agro', ['KARTAR AGRO INDUSTRIES PVT LTD']),
    ('Manku Agro Tech', ['MANKU AGRO TECH PVT LTD']),
    ('Kinetic Motor', ['KINETIC MOTOR COMPANY LIMITED']),
    ('Mahavir Tractor', ['MAHAVIR TRACTOR AND IMPLEMENTS']),
    ('Ather Energy', ['ATHER ENERGY LTD']),
    ('Ola Electric', ['OLA ELECTRIC TECHNOLOGIES PVT LTD']),
]


def _selected_path():
    return os.path.join(ROOT_DIR, 'selected_companies.csv')


def _selected():
    """(dict UPPER VAHAN name -> parent, ordered list of parents). Reads selected_companies.csv, else defaults."""
    path = _selected_path()
    key = ('sel', os.path.getmtime(path) if os.path.exists(path) else None)
    if _cache.get('selkey') == key:
        return _cache['selval']
    n2p, parents = {}, []
    rows = None
    if os.path.exists(path):
        try:
            df = pd.read_csv(path, encoding='utf-8-sig')
            rows = [(str(r['Parent']).strip(), str(r['VAHAN_Name']).strip()) for _, r in df.iterrows()
                    if str(r['Parent']).strip() and str(r['VAHAN_Name']).strip() and str(r['Parent']) != 'nan']
        except Exception:
            rows = None
    if not rows:
        rows = [(p_, n) for p_, names in DEFAULT_SELECTED for n in names]
    for parent, name in rows:
        n2p[name.upper()] = parent
        if parent not in parents:
            parents.append(parent)
    _cache['selkey'], _cache['selval'] = key, (n2p, parents)
    return n2p, parents


def selected_parents():
    return _selected()[1]


def parentize(df):
    """Company-indexed frame -> frame indexed by selected parent (summed) plus one OTHERS row for everything else."""
    n2p, _ = _selected()
    parent = pd.Series([n2p.get(str(n).strip().upper()) for n in df.index], index=df.index)
    sel = df[parent.notna()].groupby(parent[parent.notna()]).sum()
    oth = df[parent.isna()].sum().to_frame().T
    oth.index = [OTHERS]
    return pd.concat([sel, oth])


def snapshots():
    """{date: DataFrame(company x 10 groups)} sorted by date."""
    if not os.path.isdir(SNAP_DIR):
        return {}
    files = sorted(f for f in os.listdir(SNAP_DIR) if re.match(r'\d{4}-\d{2}-\d{2}\.csv$', f))
    key = tuple((f, os.path.getmtime(os.path.join(SNAP_DIR, f)), os.path.getsize(os.path.join(SNAP_DIR, f))) for f in files)
    if _cache.get('key') == key:
        return _cache['val']
    out = {}
    for f in files:
        path = os.path.join(SNAP_DIR, f)
        snapshot_date = f[:-4]
        try:
            source = pd.read_csv(path, keep_default_na=True)
        except Exception as exc:
            raise SnapshotValidationError(path, snapshot_date, detail=f'could not read CSV: {exc}') from exc
        out[pd.Timestamp(snapshot_date)] = _norm(source, path, snapshot_date)
    _cache['key'], _cache['val'] = key, out
    return out


def latest_snapshot_dates(limit=30):
    """Sorted dates for the latest available snapshot files, irrespective of calendar gaps."""
    return sorted(snapshots())[-limit:]


def interval(snaps, d0, d1):
    """Registrations between two snapshots. Negative cells (data revisions) are clipped to 0."""
    a, b = snaps[d0], snaps[d1]
    diff = b.sub(a.reindex(b.index).fillna(0))
    return diff.clip(lower=0)


def _nearest_on_or_before(dates, target):
    c = [d for d in dates if d <= target]
    return c[-1] if c else None


def _rows(frame, group_cols):
    """Long format: one row per company x category with value>0."""
    out = []
    for g in group_cols:
        s = frame[g]
        for comp, v in s[s > 0].items():
            if comp == OTHERS:
                continue
            out.append((comp, g, float(v)))
    return out


def _periods(snaps):
    """Return observed daily boundaries and exact 30-day comparison boundaries only."""
    dates = sorted(snaps)
    if len(dates) < 2:
        return None
    last, prev = dates[-1], dates[-2]
    p = {'last': last, 'prev': prev, 'dates': dates}
    p['prev2'] = dates[-3] if len(dates) >= 3 else None
    # Never substitute a nearby snapshot: exact period starts must exist in source data.
    start = last - timedelta(days=WINDOW_DAYS)
    p['w_start'] = start if start in snaps else None
    previous_start = start - timedelta(days=WINDOW_DAYS)
    p['pw_start'] = previous_start if p['w_start'] is not None and previous_start in snaps else None
    return p


def _file_date(name):
    path = os.path.join(ROOT_DIR, name)
    if os.path.exists(path):
        from datetime import datetime
        return datetime.fromtimestamp(os.path.getmtime(path)).strftime('%d %b %Y')
    return None


def _fmt_d(d):
    return d.strftime('%d %b')


# ----------------------------------------------------------------- tables
def _cat_cols(category):
    if category in (None, '', 'All'):
        return G_COLS
    for col, lab in GROUPS:
        if category in (col, lab):
            return [col]
    return G_COLS


def _others_val(frame, cols):
    return float(frame.loc[OTHERS, cols].sum()) if (frame is not None and OTHERS in frame.index) else 0.0


def _invalid_company_dimension(frame, cols):
    """Return vehicle-class rows with values in requested manufacturer columns."""
    if frame is None or not cols:
        return []
    mask = frame.index.astype(str).str.strip().str.upper().isin(VEHICLE_CLASS_ROW_NAMES)
    if not mask.any():
        return []
    bad = frame.loc[mask, cols]
    return bad.index[bad.gt(0).any(axis=1)].astype(str).tolist()


def _scope_error(d0, d1, cols):
    """Require matching, validated report scope for the two interval boundaries."""
    paths = [os.path.join(SNAP_DIR, f"{d.strftime('%Y-%m-%d')}.meta.json") for d in (d0, d1)]
    if not all(os.path.exists(path) for path in paths):
        missing = [d.strftime('%Y-%m-%d') for d, path in zip((d0, d1), paths) if not os.path.exists(path)]
        return f"validated source-scope metadata is missing for {', '.join(missing)}"
    try:
        with open(paths[0], encoding='utf-8') as f:
            a = json.load(f)
        with open(paths[1], encoding='utf-8') as f:
            b = json.load(f)
    except Exception as exc:
        return f"source-scope metadata could not be read: {exc}"
    expected_dates = [d.strftime('%Y-%m-%d') for d in (d0, d1)]
    if [a.get('capture_date'), b.get('capture_date')] != expected_dates:
        return 'source-scope metadata capture dates do not match snapshot dates'
    for col in cols:
        key = col.replace('AMBULANCE HEARSES', 'AMBULANCE/HEARSES')
        left, right = a.get('groups', {}).get(key), b.get('groups', {}).get(key)
        if not left or not right:
            return f"source-scope metadata is missing {key}"
        fields = ('actual_group', 'report_year', 'row_dimension', 'columns')
        if any(left.get(field) != right.get(field) for field in fields):
            return f"source scope differs for {key}"
        if left.get('actual_group') != key or right.get('actual_group') != key:
            return f"selected source group does not match {key}"
        if left.get('row_dimension') != 'Maker' or right.get('row_dimension') != 'Maker':
            return f"source row dimension is not Maker for {key}"
    return None


def _windows(snaps, p):
    cur = parentize(interval(snaps, p['w_start'], p['last'])) if p.get('w_start') is not None else None
    cur_days = WINDOW_DAYS if cur is not None else None
    prv = prv_days = None
    if cur is not None and p.get('pw_start') is not None:
        prv = parentize(interval(snaps, p['pw_start'], p['w_start']))
        prv_days = WINDOW_DAYS
    return cur, cur_days, prv, prv_days


def _others_row(label_cat, cur, prv, cols, cd, pdays, extra):
    o_cur = _others_val(cur, cols)
    o_prev = _others_val(prv, cols) if prv is not None else None
    row = {'company': 'Others (all other companies)', 'category': label_cat, 'avg_daily': round(o_cur / cd, 1),
           'pct_change': pct_change(o_cur / cd, (o_prev / pdays) if o_prev is not None else None), 'is_other': True}
    row.update(extra(o_cur))
    return row


def company_daily(category='All', limit=80):
    snaps = snapshots(); p = _periods(snaps)
    if not p:
        return {'available': False, 'rows': []}
    cols = _cat_cols(category)
    scope_error = _scope_error(p['prev'], p['last'], cols)
    if scope_error:
        return {'available': False, 'rows': [], 'avg_days': None,
                'data_date': p['last'].strftime('%Y-%m-%d'),
                'period': f"{_fmt_d(p['prev'])} â†’ {_fmt_d(p['last'])}",
                'days': max((p['last'] - p['prev']).days, 1),
                'note': f"Interval unavailable: {scope_error}. No company totals or DoD are calculated."}
    invalid = _invalid_company_dimension(snaps[p['last']], cols) + _invalid_company_dimension(snaps[p['prev']], cols)
    if invalid:
        return {'available': False, 'rows': [], 'avg_days': None,
                'data_date': p['last'].strftime('%Y-%m-%d'),
                'period': f"{_fmt_d(p['prev'])} â†’ {_fmt_d(p['last'])}",
                'days': max((p['last'] - p['prev']).days, 1),
                'prev_days': max((p['prev'] - p['prev2']).days, 1) if p['prev2'] is not None else None,
                'note': 'Interval unavailable: source snapshot contains vehicle-class labels in manufacturer rows '
                        f"for {', '.join(sorted(set(invalid))[:5])}. No company totals or DoD are calculated."}
    cur = parentize(interval(snaps, p['prev'], p['last']))
    cur_days = max((p['last'] - p['prev']).days, 1)
    previous_snapshot = snaps[p['prev']]
    current_snapshot = snaps[p['last']]
    net_category_change = int(round(float(current_snapshot[cols].sum().sum() - previous_snapshot[cols].sum().sum())))
    positive_company_changes = int(round(float(cur[cols].sum().sum())))
    negative_source_adjustment = net_category_change - positive_company_changes
    raw_delta = current_snapshot[cols].reindex(
        current_snapshot.index.union(previous_snapshot.index), fill_value=0
    ).sub(previous_snapshot[cols].reindex(
        current_snapshot.index.union(previous_snapshot.index), fill_value=0
    ))
    negative_adjustments = [
        {'company': str(company), 'category': G_LABEL[col], 'change': int(value)}
        for company, row in raw_delta.iterrows()
        for col, value in row.items() if value < 0
    ]
    prv = prv_days = None
    if p['prev2'] is not None:
        prv = parentize(interval(snaps, p['prev2'], p['prev'])); prv_days = max((p['prev'] - p['prev2']).days, 1)
    # Average per day is measured over the latest 30-day window (not the 1-2 day interval), so it is a stable level.
    w30, w30_days, _prv30, _pd30 = _windows(snaps, p)
    rows = []
    for comp, g, v in _rows(cur, cols):
        pv = float(prv.loc[comp, g]) if (prv is not None and comp in prv.index) else None
        avg30 = float(w30.loc[comp, g]) / w30_days if w30 is not None and comp in w30.index else None
        rows.append({'company': comp, 'category': G_LABEL[g], 'latest': int(v), 'avg_daily': round(avg30, 1) if avg30 is not None else None,
                     'previous': round(pv / prv_days, 1) if pv is not None else None,
                     'previous_interval': int(pv) if pv is not None else None,
                     'pct_change': pct_change(v, pv) if (cur_days == 1 and prv_days == 1 and pv is not None) else None})
    rows.sort(key=lambda r: r['latest'], reverse=True)
    rows = rows[:limit]
    o_cur = _others_val(cur, cols); o_prev = _others_val(prv, cols) if prv is not None else None
    rows.append({'company': 'Others (all other companies)', 'category': 'All' if len(cols) > 1 else G_LABEL[cols[0]],
                 'latest': int(o_cur), 'avg_daily': round(_others_val(w30, cols) / w30_days, 1) if w30 is not None else None,
                 'previous': round(o_prev / prv_days, 1) if o_prev is not None else None,
                 'previous_interval': int(o_prev) if o_prev is not None else None,
                 'pct_change': pct_change(o_cur, o_prev) if (cur_days == 1 and prv_days == 1 and o_prev is not None) else None,
                 'is_other': True})
    exact = cur_days == 1
    return {
        'available': True, 'rows': rows,
        'period': f"{_fmt_d(p['prev'])} â†’ {_fmt_d(p['last'])}", 'data_date': p['last'].strftime('%Y-%m-%d'),
        'days': cur_days, 'prev_days': prv_days, 'avg_days': w30_days,
        'net_category_change': net_category_change,
        'positive_manufacturer_changes': positive_company_changes,
        'negative_source_adjustment': negative_source_adjustment,
        'negative_adjustments': negative_adjustments,
        'note': (f'Latest = {_fmt_d(p["prev"])} â†’ {_fmt_d(p["last"])} ({cur_days} day{"s" if cur_days > 1 else ""}). '
                 f'DoD % is shown only when both the latest and preceding intervals are one day. '
                 + (f'Avg daily = exact trailing {w30_days} days. ' if w30_days else 'Exact trailing 30-day average unavailable because the required snapshot date is missing. ') + 'Selected companies only; all other companies are grouped as Others.'),
    }


def leaders(category='All', limit=40):
    snaps = snapshots(); p = _periods(snaps)
    if not p:
        return {'available': False, 'rows': []}
    cur, cd, prv, pd_ = _windows(snaps, p)
    if cur is None:
        return {'available': False, 'rows': [], 'note': 'No exact 30-day snapshot pair is available.'}
    cols = _cat_cols(category)
    rows = []
    for comp, g, v in _rows(cur, cols):
        pv = float(prv.loc[comp, g]) if (prv is not None and comp in prv.index) else None
        avg = v / cd
        if v < 10:      # ignore single-digit noise rows
            continue
        rows.append({'company': comp, 'category': G_LABEL[g], 'registrations': int(v), 'avg_daily': round(avg, 1),
                     'previous': round(pv / pd_, 1) if pv is not None else None,
                     'pct_change': pct_change(avg, (pv / pd_) if pv is not None else None)})
    rows.sort(key=lambda r: r['registrations'], reverse=True)
    rows = rows[:limit]
    for i, r in enumerate(rows, 1):
        r['rank'] = i
    o = _others_row('All' if len(cols) > 1 else G_LABEL[cols[0]], cur, prv, cols, cd, pd_,
                    lambda v: {'registrations': int(v), 'rank': None,
                               'previous': round(_others_val(prv, cols) / pd_, 1) if prv is not None else None})
    rows.append(o)
    return {
        'available': True, 'rows': rows, 'days': cd, 'prev_days': pd_,
        'period': f"{_fmt_d(p['w_start'])} â†’ {_fmt_d(p['last'])}" if p['w_start'] else None,
        'prev_period': (f"{_fmt_d(p['pw_start'])} â†’ {_fmt_d(p['w_start'])}" if prv is not None else None),
        'note': (f'Latest available {cd}-day window. % change compares average registrations per day with the '
                 f'previous period ({pd_} days). ' if prv is not None else 'No comparable previous period is available yet. ')
                + '"Others" = every company outside the selected list.',
    }


def fastest_growing(category='2W', limit=10):
    """Ranked within ONE category among the selected companies (never mixes 2W makers with truck makers)."""
    snaps = snapshots(); p = _periods(snaps)
    if not p:
        return {'available': False, 'rows': []}
    cur, cd, prv, pd_ = _windows(snaps, p)
    if cur is None or prv is None:
        return {'available': False, 'rows': [], 'note': 'Exact current and previous 30-day snapshot periods are required; those dates are not available.'}
    g = _cat_cols(category if category not in (None, '', 'All') else '2W')[0]
    rows = []
    for comp in cur.index:
        if comp == OTHERS:
            continue
        c = float(cur.loc[comp, g]); pv = float(prv.loc[comp, g]) if comp in prv.index else 0.0
        if c < MIN_VOLUME or pv < MIN_VOLUME:
            continue
        rows.append({'company': comp, 'category': G_LABEL[g], 'current': int(c), 'previous': int(pv),
                     'growth': pct_change(c / cd, pv / pd_)})
    rows.sort(key=lambda r: r['growth'], reverse=True)
    for i, r in enumerate(rows[:limit], 1):
        r['rank'] = i
    return {
        'available': True, 'rows': rows[:limit], 'category': G_LABEL[g], 'days': cd, 'prev_days': pd_,
        'period': f"{_fmt_d(p['w_start'])} â†’ {_fmt_d(p['last'])}" if p['w_start'] else None,
        'prev_period': f"{_fmt_d(p['pw_start'])} â†’ {_fmt_d(p['w_start'])}" if p['pw_start'] else None,
        'note': (f'Growth compares average registrations per day ({cd}-day window vs {pd_}-day previous period). '
                 f'Selected companies with â‰¥{MIN_VOLUME} registrations in both periods are ranked.'),
    }


# ----------------------------------------------------------------- KPIs

def _ev_category_source_date():
    """Date stamped in the actual national Vehicle Category Ã— Fuel source filename."""
    folder = os.path.join(ROOT_DIR, 'raw', 'category_fuel_national_raw')
    if os.path.isdir(folder):
        stamps = []
        for name in os.listdir(folder):
            match = re.search(r'category_fuel_national_(\d{8})', name, re.I)
            if match:
                stamps.append(match.group(1))
        if stamps:
            return pd.to_datetime(max(stamps), format='%Y%m%d').strftime('%d %b %Y')
    return None

def kpis():
    snaps = snapshots(); p = _periods(snaps)
    out = {'as_of': None}
    if not p:
        return out
    last_df = snaps[p['last']]
    total = float(last_df[G_COLS].sum().sum())
    cur, cd, prv, pd_ = _windows(snaps, p)
    cur_tot = float(cur[G_COLS].sum().sum()) if cur is not None else None
    d_cur = interval(snaps, p['prev'], p['last'])
    dd = max((p['last'] - p['prev']).days, 1)
    d_tot = float(d_cur[G_COLS].sum().sum())
    d_pct = None; d_prev_avg = None; d_change = None; previous_days = None
    if p['prev2'] is not None:
        d_prev = interval(snaps, p['prev2'], p['prev'])
        previous_days = (p['prev'] - p['prev2']).days
        if dd == 1 and previous_days == 1:
            d_prev_avg = float(d_prev[G_COLS].sum().sum())
            d_pct = pct_change(d_tot, d_prev_avg)
            d_change = int(round(d_tot - d_prev_avg))
    g_pct = None
    if cur is not None and prv is not None:
        g_pct = pct_change(cur_tot / cd, float(prv[G_COLS].sum().sum()) / pd_)
    growth_note = None
    if p['w_start'] is None:
        growth_note = f"Exact comparison unavailable: snapshot {(p['last'] - timedelta(days=WINDOW_DAYS)).strftime('%Y-%m-%d')} is missing."
    elif p['pw_start'] is None:
        growth_note = f"Exact comparison unavailable: snapshot {(p['w_start'] - timedelta(days=WINDOW_DAYS)).strftime('%Y-%m-%d')} is missing."
    # latest interval vs the ~7 days before it (stable: a Sunday/holiday no longer makes the % swing wildly)
    vs7_pct, vs7_days = None, None
    dates = p['dates']
    start7 = _nearest_on_or_before(dates, p['prev'] - timedelta(days=7))
    if start7 is None and (p['prev'] - dates[0]).days >= 5:
        start7 = dates[0]
    if start7 is not None and start7 < p['prev'] and (p['prev'] - start7).days >= 5:
        base = interval(snaps, start7, p['prev'])
        vs7_days = (p['prev'] - start7).days
        vs7_pct = pct_change(d_tot / dd, float(base[G_COLS].sum().sum()) / vs7_days)
    # EV share (national, all categories) from ev_by_category.csv
    ev_share, ev_units, ev_total = None, None, None
    path = os.path.join(ROOT_DIR, 'ev_by_category.csv')
    if os.path.exists(path):
        e = pd.read_csv(path)
        for c in ('EV_Units', 'Total'):
            e[c] = pd.to_numeric(e[c], errors='coerce').fillna(0)
        base = e[e['Category'].isin(['Two Wheeler', 'Three Wheeler', 'Four Wheeler', 'Goods Vehicles',
                                     'Passenger Vehicles', 'Heavy Motor Vehicle', 'Medium Motor Vehicle', 'Others'])]
        ev_units, ev_total = int(base.EV_Units.sum()), int(base.Total.sum())
        ev_share = round(ev_units / ev_total * 100, 2) if ev_total else None
    return {
        'as_of': p['last'].strftime('%Y-%m-%d'),
        'total_ytd': int(total),
        'latest_period': int(d_tot), 'latest_days': dd, 'latest_avg_daily': round(d_tot / dd),
        'latest_pct': d_pct, 'latest_change': d_change, 'latest_prev_days': previous_days,
        'latest_vs7_pct': vs7_pct, 'latest_vs7_days': vs7_days,
        'latest_period_label': f"{_fmt_d(p['prev'])} â†’ {_fmt_d(p['last'])}",
        'growth_pct': g_pct, 'growth_days': cd, 'growth_prev_days': pd_,
        'growth_current_period': ([p['w_start'].strftime('%Y-%m-%d'), p['last'].strftime('%Y-%m-%d')] if p['w_start'] else None),
        'growth_previous_period': ([p['pw_start'].strftime('%Y-%m-%d'), p['w_start'].strftime('%Y-%m-%d')] if p['pw_start'] else None),
        'growth_note': growth_note,
        'ev_share': ev_share, 'ev_units': ev_units, 'ev_total': ev_total, 'ev_as_of': _ev_category_source_date(),
    }


# ----------------------------------------------------------------- monthly trend
CLASS_TREND_CATS = ['Total', '2W', '3W', '4W', 'Goods', 'Passenger', 'Other']
OLD_TREND_CATS = ['Total', '2W', '3W', '4W', 'Commercial']
CAT_LABELS = {'Total': 'Total (all categories)', '2W': '2W', '3W': '3W', '4W': '4W (Light Motor Vehicle)',
              'Goods': 'Goods Vehicles', 'Passenger': 'Passenger (cabs + buses)',
              'Other': 'Other (heavy/medium motor, misc.)', 'Commercial': 'Commercial (goods + buses + other)'}


def _trend_cats(df=None):
    if df is not None and 'Goods' in df.columns:
        return CLASS_TREND_CATS
    return OLD_TREND_CATS


def _monthly_df():
    new = os.path.join(ROOT_DIR, 'company_category_trend_classes.csv')
    old = os.path.join(ROOT_DIR, 'company_category_trend.csv')
    path = new if os.path.exists(new) else old
    if not os.path.exists(path):
        return pd.DataFrame()
    df = pd.read_csv(path)
    for c in [x for x in ['2W', '3W', '4W', 'Commercial', 'Goods', 'Passenger', 'Other', 'Total'] if x in df.columns]:
        df[c] = pd.to_numeric(df[c], errors='coerce').fillna(0)
    df['dt'] = pd.to_datetime(df['Month'], format='%b %Y', errors='coerce')
    n2p, _ = _selected()
    df['Parent'] = df['Company'].astype(str).str.strip().str.upper().map(n2p)
    return df.dropna(subset=['dt', 'Parent'])


def monthly_options(category='Total'):
    """Company choices and the default six for the chosen category (so 2W shows 2W makers, 4W shows 4W makers)."""
    df = _monthly_df()
    if df.empty:
        return {'available': False}
    cats = _trend_cats(df)
    col = category if category in cats else 'Total'
    complete = df[df.dt < df.dt.max()]
    base = complete if not complete.empty else df
    top = base.groupby('Parent')[col].sum().sort_values(ascending=False)
    top = top[top > 0]
    # default picks: top 6, but skip tiny names (<8% of the leader) that only appear because of VAHAN's coarse 4-bucket split
    lead = float(top.iloc[0]) if len(top) else 0.0
    default = [c for c in top.index[:6] if lead and float(top[c]) >= 0.08 * lead]
    return {'available': True, 'companies': list(top.index), 'default': default,
            'categories': cats, 'labels': {c: CAT_LABELS.get(c, c) for c in cats}, 'category': col}


def _monthly_total_fallback():
    """Validated all-category Maker Ã— Fuel totals for gaps in the category trend.

    The legacy company_registration_trend.csv contains Registrations_2W only and
    must never be used as a Total series. Maker Ã— Fuel rows are accepted only
    when the source ledger confirms complete all-category scope and totals that
    reconcile to the matching Maker Ã— Category report.
    """
    empty = pd.DataFrame(columns=['dt', 'Parent', 'Total'])
    path = os.path.join(ROOT_DIR, 'company_ev_trend.csv')
    ledger_path = os.path.join(ROOT_DIR, 'company_ev_trend_sources.csv')
    if not os.path.exists(path) or not os.path.exists(ledger_path):
        return empty

    source = pd.read_csv(path, dtype=str, keep_default_na=False)
    ledger = pd.read_csv(ledger_path, dtype=str, keep_default_na=False)
    source_required = {
        'Month', 'Company', 'Total', 'SourceFile', 'CategorySourceFile', 'Scope',
        'PeriodStatus', 'ReportTitle', 'ReportSelection', 'ReportingPeriodStart',
        'ReportingPeriodEnd',
    }
    ledger_required = {
        'Month', 'SourceFile', 'CategorySourceFile', 'Scope', 'PeriodStatus',
        'MakerRows', 'Total', 'CategoryTotal', 'ValidatedMakerRows', 'Validation',
        'ReportTitle', 'ReportSelection', 'ReportingPeriodStart', 'ReportingPeriodEnd',
    }
    if not source_required.issubset(source.columns) or not ledger_required.issubset(ledger.columns):
        return empty

    source['dt'] = pd.to_datetime(source['Month'].str.title(), format='%b %Y', errors='coerce')
    source['Total'] = pd.to_numeric(source['Total'], errors='coerce')
    ledger['dt'] = pd.to_datetime(ledger['Month'].str.title(), format='%b %Y', errors='coerce')
    for col in ('MakerRows', 'Total', 'CategoryTotal', 'ValidatedMakerRows'):
        ledger[col] = pd.to_numeric(ledger[col], errors='coerce')

    valid_months = []
    for month, rows in source.dropna(subset=['dt']).groupby('dt'):
        matches = ledger[ledger['dt'].eq(month)]
        if len(matches) != 1 or rows.empty:
            continue
        meta = matches.iloc[0]
        selection = meta['ReportSelection'].casefold()
        scope = meta['Scope'].casefold()
        period = month.to_period('M')
        expected_start = period.start_time.strftime('%Y-%m-%d')
        expected_end = period.end_time.strftime('%Y-%m-%d')
        all_rows_valid = (
            rows['Total'].notna().all()
            and (rows['Total'] >= 0).all()
            and rows['Company'].str.strip().ne('').all()
            and not rows['Company'].str.strip().str.upper().duplicated().any()
            and rows['Scope'].str.contains('all vehicle categories', case=False, regex=False).all()
            and rows['PeriodStatus'].str.startswith('Complete', na=False).all()
            and rows['ReportingPeriodStart'].eq(expected_start).all()
            and rows['ReportingPeriodEnd'].eq(expected_end).all()
            and rows['SourceFile'].str.strip().ne('').all()
            and rows['CategorySourceFile'].str.strip().ne('').all()
            and rows['ReportTitle'].str.contains('Maker Wise Fuel Data', case=False, regex=False).all()
            and rows['ReportSelection'].str.contains('all vehicle-category filters clear', case=False, regex=False).all()
        )
        valid_ledger = (
            'all vehicle categories' in scope
            and str(meta['PeriodStatus']).startswith('Complete')
            and 'all vehicle-category filters clear' in selection
            and 'category type=all report' in selection
            and str(meta['Validation']).startswith('PASS:')
            and pd.notna(meta['MakerRows'])
            and meta['MakerRows'] == meta['ValidatedMakerRows'] == len(rows)
            and pd.notna(meta['Total']) and pd.notna(meta['CategoryTotal'])
            and meta['Total'] == meta['CategoryTotal'] == rows['Total'].sum()
            and meta['ReportingPeriodStart'] == expected_start
            and meta['ReportingPeriodEnd'] == expected_end
            and bool(str(meta['SourceFile']).strip())
            and bool(str(meta['CategorySourceFile']).strip())
            and 'Maker Wise Fuel Data' in str(meta['ReportTitle'])
        )
        if all_rows_valid and valid_ledger:
            valid_months.append(rows)

    if not valid_months:
        return empty
    df = pd.concat(valid_months, ignore_index=True)
    n2p, _ = _selected()
    df['Parent'] = df['Company'].astype(str).str.strip().str.upper().map(n2p)
    return df.dropna(subset=['dt', 'Parent'])[['dt', 'Parent', 'Total']]


def _legacy_months_without_total_source():
    """Month labels only: legacy 2W data may identify gaps, never provide Total values."""
    path = os.path.join(ROOT_DIR, 'company_registration_trend.csv')
    if not os.path.exists(path):
        return set()
    try:
        months = pd.read_csv(path, usecols=['Month'], dtype=str)['Month']
    except (ValueError, OSError, pd.errors.ParserError):
        return set()
    dates = pd.to_datetime(months.str.title(), format='%b %Y', errors='coerce').dropna()
    return set(dates)


def monthly_trend(companies, category='Total'):
    df = _monthly_df()
    if df.empty:
        return {'available': False}
    category = category if category in _trend_cats(df) else 'Total'
    fb = _monthly_total_fallback() if category == 'Total' else pd.DataFrame(columns=['dt', 'Parent', 'Total'])
    have = set(df.dt.unique())
    last_main_month = max(have)
    fb_months = {m for m in fb.dt.unique() if m not in have and m < last_main_month} if not fb.empty else set()
    legacy_missing_months = {
        m for m in _legacy_months_without_total_source()
        if m not in have and m not in fb_months and m < last_main_month
    } if category == 'Total' else set()
    months = sorted(have | fb_months | legacy_missing_months)
    snaps = snapshots(); last = max(snaps) if snaps else None
    latest_m = pd.Timestamp(max(have))
    partial = None
    if last is not None and last.year == latest_m.year and last.month == latest_m.month:
        import calendar
        dim = calendar.monthrange(last.year, last.month)[1]
        if last.day < dim:
            partial = {'month': latest_m.strftime('%b %Y'), 'days_covered': last.day, 'days_in_month': dim}
    labels = [pd.Timestamp(m).strftime('%b %Y') for m in months]
    series = []
    for c in companies:
        s = df[df.Parent == c].groupby('dt')[category].sum()
        sf = fb[fb.Parent == c].groupby('dt')['Total'].sum() if not fb.empty else None
        data = []
        for m in months:
            m = pd.Timestamp(m)
            if m in have:
                data.append(int(s.get(m, 0)))
            elif sf is not None and m in fb_months:
                data.append(int(sf[m]) if m in sf.index else None)
            else:
                data.append(None)
        series.append({'company': c, 'data': data})
    unavailable_months = [
        {'month': pd.Timestamp(m).strftime('%b %Y'), 'status': 'unavailable',
         'reason': 'No validated all-category monthly source is available; legacy Registrations_2W values are not used.'}
        for m in sorted(legacy_missing_months)
    ]
    return {'available': True, 'labels': labels, 'series': series, 'category': category, 'partial': partial,
            'fallback_months': sorted(pd.Timestamp(m).strftime('%b %Y') for m in fb_months),
            'unavailable_months': unavailable_months}


# ----------------------------------------------------------------- rolling 30-day trend (10 categories)
def _parent_snaps():
    snaps = snapshots()
    key = _cache.get('key')
    if _cache.get('pkey') == key and 'pval' in _cache:
        return _cache['pval']
    out = {d: parentize(df) for d, df in snaps.items()}
    _cache['pkey'], _cache['pval'] = key, out
    return out


def _rolling_points(category):
    """Exact trailing-30-calendar-day observations at the latest 30 snapshot dates.

    A point exists only when a real snapshot exists exactly 30 days before its end date.
    Snapshot gaps are preserved; there is no scaling, interpolation or estimated value.
    """
    snaps = _parent_snaps(); dates = latest_snapshot_dates(30)
    if not dates:
        return []
    cols = G_COLS if category in (None, '', 'Total', 'All') else _cat_cols(category)
    pts = []
    for end in dates:
        start = end - timedelta(days=WINDOW_DAYS)
        if start not in snaps:
            continue
        current = snaps[end][cols].sum(axis=1)
        previous = snaps[start][cols].sum(axis=1).reindex(current.index).fillna(0)
        pts.append((end, WINDOW_DAYS, (current - previous).clip(lower=0)))
    return pts


def rolling_options(category='Total'):
    pts = _rolling_points(category)
    if not pts:
        return {'available': False}
    last = pts[-1][2].drop(OTHERS, errors='ignore')
    last = last[last > 0].sort_values(ascending=False)
    lead = float(last.iloc[0]) if len(last) else 0.0
    default = [c for c in last.index[:6] if lead and float(last[c]) >= 0.08 * lead]
    cats = ['Total'] + [lab for _, lab in GROUPS]
    return {'available': True, 'companies': list(last.index), 'default': default, 'categories': cats,
            'category': category if category in cats else 'Total'}


def rolling_trend(companies, category='Total'):
    snaps = _parent_snaps()
    cols = G_COLS if category in (None, '', 'Total', 'All') else _cat_cols(category)
    pts = _rolling_points(category)
    if not pts:
        return {'available': False, 'note': 'Not enough snapshot history yet (needs 30 days).'}
    series = [{'company': c, 'data': [int(round(float(v.get(c, 0)))) for _, _, v in pts]} for c in companies]
    latest_end, _, latest_values = pts[-1]
    current_start = latest_end - timedelta(days=WINDOW_DAYS)
    previous_start = current_start - timedelta(days=WINDOW_DAYS)
    has_previous = previous_start in snaps
    prior_values = None
    if has_previous:
        prior_values = (snaps[current_start][cols].sum(axis=1) - snaps[previous_start][cols].sum(axis=1)).clip(lower=0)
    comparison = []
    for company in companies:
        value = float(latest_values.get(company, 0))
        prior = float(prior_values.get(company, 0)) if prior_values is not None else None
        comparison.append({'company': company, 'registrations': int(round(value)), 'avg_daily': round(value / WINDOW_DAYS, 2),
                           'previous_registrations': int(round(prior)) if prior is not None else None,
                           'previous_avg_daily': round(prior / WINDOW_DAYS, 2) if prior is not None else None,
                           'pct_change': pct_change(value / WINDOW_DAYS, prior / WINDOW_DAYS) if prior is not None else None,
                           'status': 'Actual'})
    return {'available': True, 'category': category if category else 'Total',
            'labels': [e.strftime('%d %b') for e, _, _ in pts], 'iso': [e.strftime('%Y-%m-%d') for e, _, _ in pts],
            'days': [d for _, d, _ in pts], 'estimated': [False for _ in pts], 'n_estimated': 0, 'series': series,
            'current_period': {'start': current_start.strftime('%Y-%m-%d'), 'end': latest_end.strftime('%Y-%m-%d'), 'days': WINDOW_DAYS, 'status': 'Actual'},
            'previous_period': ({'start': previous_start.strftime('%Y-%m-%d'), 'end': current_start.strftime('%Y-%m-%d'), 'days': WINDOW_DAYS, 'status': 'Actual'} if has_previous else None),
            'comparison': comparison, 'latest_snapshot': max(snaps).strftime('%Y-%m-%d'),
            'snapshot_dates': [d.strftime('%Y-%m-%d') for d in latest_snapshot_dates(30)],
            'snapshot_count': len(latest_snapshot_dates(30)),
            'first': latest_snapshot_dates(30)[0].strftime('%Y-%m-%d'),
            'last': latest_snapshot_dates(30)[-1].strftime('%Y-%m-%d')}


def _snapshot_metric_column(category):
    if category in (None, '', 'Total', 'All'):
        return 'Total'
    return _cat_cols(category)[0]


def _raw_snapshot_company_values(path, category='Total'):
    """Read actual cumulative snapshot values without converting missing cells to zero."""
    try:
        frame = pd.read_csv(path)
    except Exception:
        return {}, 'Snapshot CSV could not be read.'
    if frame.empty or 'Company' not in frame.columns:
        return {}, 'Snapshot contains no company rows.'
    if 'AMBULANCE HEARSES' in frame.columns and 'AMBULANCE/HEARSES' not in frame.columns:
        frame = frame.rename(columns={'AMBULANCE HEARSES': 'AMBULANCE/HEARSES'})
    n2p, _ = _selected()
    frame['_parent'] = frame['Company'].fillna('').astype(str).str.strip().str.upper().map(n2p)
    frame = frame[frame['_parent'].notna()].copy()
    if frame.empty:
        return {}, 'Snapshot contains no recognized manufacturer rows.'
    col = _snapshot_metric_column(category)
    if col == 'Total' and col not in frame.columns:
        missing_cols = [c for c in G_COLS if c not in frame.columns]
        if missing_cols:
            return {}, f"Snapshot is missing required category fields: {', '.join(missing_cols)}."
        for c in G_COLS:
            frame[c] = pd.to_numeric(frame[c], errors='coerce')
        frame['_metric'] = frame[G_COLS].sum(axis=1, min_count=len(G_COLS))
    elif col not in frame.columns:
        return {}, f'Snapshot is missing the {G_LABEL.get(col, col)} field.'
    else:
        frame['_metric'] = pd.to_numeric(frame[col], errors='coerce')
    values = {}
    for parent, rows in frame.groupby('_parent', sort=False):
        values[parent] = None if rows['_metric'].isna().any() else float(rows['_metric'].sum())
    return values, None


def snapshot_trend_options(category='Total'):
    """Manufacturers ranked by the latest real cumulative snapshot value for a category."""
    dates = latest_snapshot_dates(30)
    if not dates:
        return {'available': False, 'note': 'No dated snapshot files are available.'}
    files = {pd.Timestamp(name[:-4]): os.path.join(SNAP_DIR, name)
             for name in os.listdir(SNAP_DIR) if re.match(r'^\d{4}-\d{2}-\d{2}\.csv$', name)}
    values, error = _raw_snapshot_company_values(files.get(dates[-1], ''), category)
    if error:
        return {'available': False, 'note': error}
    valid = {name: value for name, value in values.items() if value is not None}
    positive = {name: value for name, value in valid.items() if value > 0}
    ranked = sorted(positive, key=lambda name: positive[name], reverse=True)
    return {'available': True, 'companies': sorted(valid, key=lambda name: valid[name], reverse=True),
            'default': ranked[:6], 'categories': ['Total'] + [lab for _, lab in GROUPS],
            'category': category if category else 'Total', 'snapshot_date': dates[-1].strftime('%Y-%m-%d')}


def snapshot_trend(companies, category='Total'):
    """Actual cumulative values from each of the latest 30 available dated snapshots."""
    files = ({pd.Timestamp(name[:-4]): os.path.join(SNAP_DIR, name)
              for name in os.listdir(SNAP_DIR) if re.match(r'^\d{4}-\d{2}-\d{2}\.csv$', name)}
             if os.path.isdir(SNAP_DIR) else {})
    dates = latest_snapshot_dates(30)
    if not dates:
        return {'available': False, 'note': 'No dated snapshot files are available.'}
    wanted = list(dict.fromkeys(str(c).strip() for c in companies if str(c).strip()))
    observations = {company: [] for company in wanted}
    missing = {company: [] for company in wanted}
    for date in dates:
        values, file_error = _raw_snapshot_company_values(files.get(date, ''), category)
        for company in wanted:
            value = values.get(company)
            if value is None:
                observations[company].append(None)
                missing[company].append({'date': date.strftime('%Y-%m-%d'),
                                         'reason': file_error or 'No valid source row/value for this manufacturer and category.'})
            else:
                observations[company].append(int(round(value)))
    series = [{'company': company, 'data': observations[company],
               'available_count': sum(value is not None for value in observations[company]),
               'missing_dates': missing[company]} for company in wanted]
    return {'available': True, 'category': category if category else 'Total',
            'metric': 'cumulative_snapshot_registrations',
            'dates': [date.strftime('%Y-%m-%d') for date in dates],
            'snapshot_count': len(dates), 'first': dates[0].strftime('%Y-%m-%d'),
            'last': dates[-1].strftime('%Y-%m-%d'), 'latest_snapshot': dates[-1].strftime('%Y-%m-%d'),
            'series': series}


# ----------------------------------------------------------------- bar chart (company comparison)
def comparison(category='4W', top=12):
    snaps = snapshots(); p = _periods(snaps)
    if not p:
        return {'available': False}
    g = _cat_cols(category)[0]
    ytd = parentize(snaps[p['last']])[g]
    cur, cd, prv, pd_ = _windows(snaps, p)
    if cur is None:
        return {'available': False, 'category': G_LABEL[g], 'rows': [], 'note': 'No exact 30-day snapshot pair is available.'}
    sel = cur[g].drop(OTHERS, errors='ignore')
    top_c = sel[sel > 0].sort_values(ascending=False).head(top).index.tolist()
    rows = []
    for c in top_c:
        v = float(cur.loc[c, g]); pv = float(prv.loc[c, g]) if (prv is not None and c in prv.index) else None
        rows.append({'company': c, 'recent': int(v), 'ytd': int(ytd.get(c, 0)),
                     'pct_change': pct_change(v / cd, pv / pd_) if pv is not None else None})
    o_prev = float(prv.loc[OTHERS, g]) if (prv is not None and OTHERS in prv.index) else None
    o_recent = float(cur.loc[OTHERS, g])
    rows.append({'company': 'Others', 'recent': int(o_recent), 'ytd': int(ytd.get(OTHERS, 0)), 'is_other': True,
                 'pct_change': pct_change(o_recent / cd, (o_prev / pd_) if o_prev is not None else None)})
    return {'available': True, 'category': G_LABEL[g], 'rows': rows, 'days': cd,
            'period': f"{_fmt_d(p['w_start'])} â†’ {_fmt_d(p['last'])}" if p['w_start'] else None, 'ytd_date': p['last'].strftime('%d %b %Y')}


# ----------------------------------------------------------------- donuts
FUEL_BUCKETS = [
    ('Petrol', ['PETROL', 'PETROL(E20)', 'PETROL/METHANOL', 'FLEX-FUEL(ETHANOL)', 'ETHANOL(E100)', 'METHANOL']),
    ('Diesel', ['DIESEL', 'BIO-DIESEL(B100)', 'FLEX-FUEL(BIO-DIESEL)', 'DI-METHYL ETHER']),
    ('CNG / LPG / LNG', ['CNG ONLY', 'LPG ONLY', 'LNG', 'BIO-CNG/BIO-GAS', 'BIO-METHANE', 'HCNG']),
    ('Petrol + CNG/LPG (bi-fuel)', ['PETROL/CNG', 'PETROL(E20)/CNG', 'PETROL/LPG', 'PETROL(E20)/LPG',
                                    'DUAL DIESEL/CNG', 'DUAL DIESEL/LNG', 'DUAL DIESEL/BIO CNG']),
    ('Hybrid (incl. strong/plug-in)', ['STRONG HYBRID EV', 'PLUG-IN HYBRID EV', 'PETROL/HYBRID', 'PETROL(E20)/HYBRID',
                                       'PETROL/HYBRID/CNG', 'PETROL(E20)/HYBRID/CNG', 'DIESEL/HYBRID']),
    ('Electric (BEV)', ['PURE EV', 'ELECTRIC(BOV)']),
    ('Other / not applicable', ['SOLAR', 'FUEL CELL HYDROGEN', 'HYDROGEN(ICE)', 'NOT APPLICABLE']),
]


def _clean_fuel_totals():
    """National fuel totals from the validated Maker x Fuel by vehicle-class dataset (refreshed by the daily
    orchestrator). Returns (Series fuel->registrations, as_of text) or (None, None)."""
    path = os.path.join(ROOT_DIR, 'raw', 'maker_fuel_vehicle_classes', 'clean_output',
                        'maker_fuel_by_vehicle_class_long.csv')
    if not os.path.exists(path):
        return None, None
    try:
        d = pd.read_csv(path, encoding='utf-8-sig')
        d['Registrations'] = pd.to_numeric(d['Registrations'], errors='coerce').fillna(0)
        sums = d.groupby('Fuel_Type')['Registrations'].sum()
        stamps = d['Source_File'].astype(str).str.extract(r'(\d{8})_\d{6}')[0].dropna()
        as_of = pd.to_datetime(stamps.max(), format='%Y%m%d').strftime('%d %b %Y') if len(stamps) else _file_date(
            os.path.join('raw', 'maker_fuel_vehicle_classes', 'clean_output', 'maker_fuel_by_vehicle_class_long.csv'))
        return sums, as_of
    except Exception:
        return None, None


def donuts():
    out = {}
    snaps = snapshots()
    if snaps:
        last = snaps[max(snaps)]
        vals = last[G_COLS].sum()
        out['categories'] = {'labels': [G_LABEL[c] for c in G_COLS if vals[c] > 0],
                             'values': [int(vals[c]) for c in G_COLS if vals[c] > 0],
                             'as_of': max(snaps).strftime('%d %b %Y')}
    # fuel distribution: file is the unfiltered Maker x Fuel report (all categories combined)
    sums, fuel_as_of = _clean_fuel_totals()
    if sums is None:   # fallback: legacy all-category Maker x Fuel file
        fp = os.path.join(ROOT_DIR, 'fuel_breakdown_by_category.csv')
        if os.path.exists(fp):
            f = pd.read_csv(fp)
            fcols = [c for c in f.columns if c not in ('Category', 'Name')]
            sums = f[fcols].apply(pd.to_numeric, errors='coerce').fillna(0).sum()
            fuel_as_of = _file_date('fuel_breakdown_by_category.csv')
    if sums is not None:
        labs, vs, used = [], [], set()
        for name, members in FUEL_BUCKETS:
            v = int(sum(sums.get(m, 0) for m in members)); used.update(members)
            if v > 0:
                labs.append(name); vs.append(v)
        rest = int(sum(v for k, v in sums.items() if k not in used))
        if rest > 0:
            if 'Other / not applicable' in labs:
                vs[labs.index('Other / not applicable')] += rest
            else:
                labs.append('Other / not applicable'); vs.append(rest)
        out['fuel'] = {'labels': labs, 'values': vs, 'total': int(sums.sum()), 'as_of': fuel_as_of}
    ep = os.path.join(ROOT_DIR, 'ev_by_category.csv')
    if os.path.exists(ep):
        e = pd.read_csv(ep)
        for c in ('EV_Units', 'Total'):
            e[c] = pd.to_numeric(e[c], errors='coerce').fillna(0)
        rows = []
        for _, r in e.iterrows():
            rows.append({'category': str(r['Category']).strip(), 'ev': int(r['EV_Units']), 'total': int(r['Total']),
                         'ev_pct': round(float(r['EV_Pct']), 2)})
        base = [r for r in rows if r['category'] in ('Two Wheeler', 'Three Wheeler', 'Four Wheeler', 'Goods Vehicles',
                                                    'Passenger Vehicles', 'Heavy Motor Vehicle',
                                                    'Medium Motor Vehicle', 'Others')]
        out['ev'] = {'rows': rows, 'overall': {'ev': sum(r['ev'] for r in base),
                                               'total': sum(r['total'] for r in base)}}
    return out


def company_fuel():
    """Fuel mix of each selected company (all vehicle classes combined) from the validated Maker x Fuel by
    vehicle-class dataset that the daily orchestrator refreshes. Everything outside the list is 'Others'."""
    path = os.path.join(ROOT_DIR, 'raw', 'maker_fuel_vehicle_classes', 'clean_output',
                        'maker_fuel_by_vehicle_class_long.csv')
    if not os.path.exists(path):
        return {'available': False}
    d = pd.read_csv(path, encoding='utf-8-sig')
    d['Registrations'] = pd.to_numeric(d['Registrations'], errors='coerce').fillna(0)
    bucket_of = {m: name for name, members in FUEL_BUCKETS for m in members}
    d['Bucket'] = d['Fuel_Type'].map(bucket_of).fillna('Other / not applicable')
    n2p, parents = _selected()
    d['Parent'] = d['Maker'].astype(str).str.strip().str.upper().map(n2p).fillna(OTHERS)
    pt = d.pivot_table(index='Parent', columns='Bucket', values='Registrations', aggfunc='sum', fill_value=0)
    buckets = [b for b, _ in FUEL_BUCKETS if b in pt.columns]
    pt = pt[buckets]
    totals = pt.sum(axis=1)
    order = [x for x in totals.drop(OTHERS, errors='ignore').sort_values(ascending=False).index if totals[x] > 0]
    if OTHERS in pt.index:
        order.append(OTHERS)
    companies = []
    for c in order:
        t = float(totals[c])
        companies.append({'company': 'Others (all other companies)' if c == OTHERS else c, 'total': int(t),
                          'is_other': c == OTHERS,
                          'values': [int(pt.loc[c, b]) for b in buckets],
                          'pct': [round(float(pt.loc[c, b]) / t * 100, 2) if t else 0 for b in buckets]})
    _, as_of = _clean_fuel_totals()
    dated_snapshots = snapshots()
    latest_snapshot_date = max(dated_snapshots).strftime('%Y-%m-%d') if dated_snapshots else None
    return {'available': True, 'buckets': buckets, 'companies': companies, 'as_of': as_of,
            'latest_snapshot_date': latest_snapshot_date}
