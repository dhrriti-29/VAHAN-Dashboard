import os
import glob
import sys
import pandas as pd
from flask import Flask, render_template, jsonify, request
import perf

app = Flask(__name__)


@app.errorhandler(perf.SnapshotValidationError)
def snapshot_validation_error(error):
    """Expose an unavailable state with the exact snapshot and field problem."""
    return jsonify({
        'available': False,
        'error': 'snapshot_validation',
        'message': str(error),
        'snapshot_date': error.snapshot_date,
        'snapshot_file': error.snapshot_file,
        'missing_columns': error.missing_columns,
        'invalid_values': error.invalid_values,
    }), 503

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT_DIR, 'data')
SNAP_DIR = os.path.join(DATA_DIR, 'vehicle_group_snapshots')
SRC_DIR = os.path.join(ROOT_DIR, 'src')
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)
try:
    import category_ev_manufacturer_performance as ev_class_analysis
except Exception:
    ev_class_analysis = None

FILES = {
    'company_group': os.path.join(DATA_DIR, 'company_vehicle_group_breakdown.csv'),
    'intervals': os.path.join(DATA_DIR, 'vehicle_group_interval_history.csv'),
    'company_master': os.path.join(ROOT_DIR, 'company_master.csv'),
    'company_analysis': os.path.join(ROOT_DIR, 'company_analysis.csv'),
    'company_ev': os.path.join(ROOT_DIR, 'company_ev_leaders.csv'),
    'company_ev_trend': os.path.join(ROOT_DIR, 'company_ev_trend.csv'),
    'ev_category': os.path.join(ROOT_DIR, 'ev_by_category.csv'),
    'ev_category_detail': os.path.join(ROOT_DIR, 'ev_by_category_detail.csv'),
    'fuel_category': os.path.join(ROOT_DIR, 'fuel_breakdown_by_category.csv'),
}

TEN_CATEGORIES = [
    ('TWO WHEELER', '2W'),
    ('THREE WHEELER', '3W'),
    ('FOUR WHEELER', '4W'),
    ('GOODS VEHICLES', 'Goods Vehicles'),
    ('PUBLIC SERVICE VEHICLE', 'Public Service Vehicle'),
    ('TRACTOR', 'Tractor'),
    ('TRAILER', 'Trailer'),
    ('CONSTRUCTION EQUIPMENT VEHICLE', 'Construction Equipment Vehicle'),
    ('AMBULANCE/HEARSES', 'Ambulance / Hearses'),
    ('SPECIAL CATEGORY VEHICLES', 'Special Category Vehicles'),
]
CAT_COLS = [x[0] for x in TEN_CATEGORIES]
CAT_LABELS = {x[0]: x[1] for x in TEN_CATEGORIES}
LABEL_TO_COL = {x[1]: x[0] for x in TEN_CATEGORIES}

# Maker Ã— Fuel reports expose vehicle classes, not all ten dashboard groups.
# Only map categories where the source classes provide a defensible scope.
EV_LEADER_CLASS_SETS = {
    '2w': {'TWO_WHEELER_NT', 'TWO_WHEELER_T', 'TWO_WHEELER_INVALID_CARRIAGE'},
    '3w': {'THREE_WHEELER_NT', 'THREE_WHEELER_T', 'THREE_WHEELER_INVALID_CARRIAGE'},
    '4w': {'LIGHT_MOTOR_VEHICLE', 'FOUR_WHEELER_INVALID_CARRIAGE'},
    'goods vehicles': {'LIGHT_GOODS_VEHICLE', 'MEDIUM_GOODS_VEHICLE', 'HEAVY_GOODS_VEHICLE'},
    'public service vehicle': {'LIGHT_PASSENGER_VEHICLE', 'MEDIUM_PASSENGER_VEHICLE', 'HEAVY_PASSENGER_VEHICLE'},
    'tractor': None,
    'trailer': None,
    'construction equipment vehicle': None,
    'ambulance / hearses': None,
    'special category vehicles': None,
    # Additional source classes remain queryable for compatibility, but are
    # not presented as separate dashboard vehicle groups.
    'passenger vehicles': {'LIGHT_PASSENGER_VEHICLE', 'MEDIUM_PASSENGER_VEHICLE', 'HEAVY_PASSENGER_VEHICLE'},
    'light passenger vehicle': {'LIGHT_PASSENGER_VEHICLE'},
    'medium passenger vehicle': {'MEDIUM_PASSENGER_VEHICLE'},
    'heavy passenger vehicle': {'HEAVY_PASSENGER_VEHICLE'},
    'heavy motor vehicle': {'HEAVY_MOTOR_VEHICLE'},
    'medium motor vehicle': {'MEDIUM_MOTOR_VEHICLE'},
    'others': {'OTHER_THAN_MENTIONED_ABOVE'},
}
EV_LEADER_SCOPE_LABELS = {
    'overall': 'All reported vehicle classes', 'total': 'All reported vehicle classes',
    '2w': 'Two-wheeler NT, T and invalid-carriage classes',
    '3w': 'Three-wheeler NT, T and invalid-carriage classes',
    '4w': 'Light Motor Vehicle and Four Wheeler Invalid Carriage classes',
    'goods vehicles': 'Light, Medium and Heavy Goods Vehicle classes',
    'public service vehicle': 'Light, Medium and Heavy Passenger Vehicle classes',
    'light passenger vehicle': 'Light Passenger Vehicle class',
    'medium passenger vehicle': 'Medium Passenger Vehicle class',
    'heavy passenger vehicle': 'Heavy Passenger Vehicle class',
    'tractor': 'Tractor', 'trailer': 'Trailer',
    'construction equipment vehicle': 'Construction Equipment Vehicle',
    'ambulance / hearses': 'Ambulance / Hearses',
    'special category vehicles': 'Special Category Vehicles',
    'passenger vehicles': 'Light, Medium and Heavy Passenger Vehicle classes',
    'heavy motor vehicle': 'Heavy Motor Vehicle class',
    'medium motor vehicle': 'Medium Motor Vehicle class',
    'others': 'Other Than Mentioned Above class',
}


def read_csv(key):
    path = FILES[key]
    if not os.path.exists(path):
        return pd.DataFrame()
    try:
        return pd.read_csv(path)
    except Exception:
        return pd.DataFrame()


def clean_num(df, cols):
    df = df.copy()
    for c in cols:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors='coerce').fillna(0)
    return df


def group_snapshot():
    path = FILES['company_group']
    if not os.path.isfile(path):
        raise perf.SnapshotValidationError(path, detail='current company snapshot file is missing')
    try:
        df = pd.read_csv(path, keep_default_na=True)
    except Exception as exc:
        raise perf.SnapshotValidationError(path, detail=f'could not read CSV: {exc}') from exc
    snapshot_date = None
    if 'Date' in df.columns:
        dates = pd.to_datetime(df['Date'], errors='coerce').dropna()
        if not dates.empty:
            snapshot_date = dates.max().strftime('%Y-%m-%d')
    return perf.validate_snapshot_frame(
        df, path, required_columns=CAT_COLS + ['Total'], snapshot_date=snapshot_date
    )


def latest_date(df):
    if df.empty or 'Date' not in df.columns:
        return None
    
    dates = pd.to_datetime(df['Date'], errors='coerce')
    if dates.notna().any():
        return dates.max().strftime('%Y-%m-%d')
    return str(df['Date'].iloc[0])


def category_totals():
    df = group_snapshot()
    if df.empty:
        return []
    rows = []
    for col in CAT_COLS:
        value = int(df[col].sum()) if col in df.columns else 0
        rows.append({'key': col, 'label': CAT_LABELS[col], 'value': value})
    return sorted(rows, key=lambda x: x['value'], reverse=True)


def category_total(category='Total'):
    df = group_snapshot()
    if df.empty:
        return 0
    if category == 'Total':
        return int(df['Total'].sum())
    col = LABEL_TO_COL.get(category, category)
    return int(df[col].sum()) if col in df.columns else 0


def current_market(category='Total', top=10):
    df = group_snapshot()
    if df.empty:
        return []
    col = 'Total' if category == 'Total' else LABEL_TO_COL.get(category, category)
    if col not in df.columns:
        return []
    # selected companies (grouped by parent) shown by name; everything else is "Others"
    per = df.groupby('Company')[col].sum().to_frame('v')
    pf = perf.parentize(per)['v']
    total_market = float(pf.sum())
    if total_market <= 0:
        return []
    sel = pf.drop(perf.OTHERS, errors='ignore')
    sel = sel[sel > 0].sort_values(ascending=False)
    if top is not None:
        sel = sel.head(top)
    out = [{'company': c, 'value': int(v), 'share': round(float(v) / total_market * 100, 2)} for c, v in sel.items()]
    rest = total_market - float(sel.sum())
    if rest > 0:
        out.append({'company': 'Others', 'value': int(rest), 'share': round(rest / total_market * 100, 2), 'is_other': True})
    return out


def snapshot_files():
    if not os.path.isdir(SNAP_DIR):
        return []
    # Validate the full dated history before interval logic can consume it.
    # A malformed older date must not be silently bypassed by a newer file.
    perf.snapshots()
    files = []
    for name in os.listdir(SNAP_DIR):
        if name.lower().endswith('.csv'):
            dt = pd.to_datetime(name[:-4], errors='coerce')
            if pd.notna(dt):
                files.append((dt, os.path.join(SNAP_DIR, name)))
    return sorted(files)


def latest_snapshot_files(limit=30):
    """Return the latest available dated snapshots, preserving irregular dates."""
    return snapshot_files()[-limit:]


def load_snapshot(path):
    try:
        df = pd.read_csv(path)
    except Exception as exc:
        snapshot_date = perf._snapshot_date_from_path(path)
        raise perf.SnapshotValidationError(path, snapshot_date, detail=f'could not read CSV: {exc}') from exc
    return perf.validate_snapshot_frame(
        df, path, required_columns=CAT_COLS + ['Total'],
        snapshot_date=perf._snapshot_date_from_path(path)
    )


def _market_snapshot_column(path, col):
    df = load_snapshot(path)
    if df.empty or 'Company' not in df.columns or col not in df.columns:
        return None, None
    df = df.copy()
    df['_display_name'] = df['Company'].fillna('').astype(str).str.strip()
    df['_source_key'] = df['_display_name'].str.upper().replace('', '__MISSING_VAHAN_NAME__')
    values = df.groupby('_source_key')[col].sum()
    labels = {}
    for _, row in df.iterrows():
        labels.setdefault(row['_source_key'], row['_display_name'])
    labels['__MISSING_VAHAN_NAME__'] = 'Unmapped VAHAN company (name unavailable)'
    return values, labels


def _market_interval(start_path, end_path, col, parent_map):
    before, before_labels = _market_snapshot_column(start_path, col)
    after, after_labels = _market_snapshot_column(end_path, col)
    if before is None or after is None:
        return None

    source_keys = before.index.union(after.index)
    raw_delta = after.reindex(source_keys, fill_value=0) - before.reindex(source_keys, fill_value=0)
    negative = raw_delta[raw_delta < 0]
    # Match the established snapshot interval convention: clip negative revisions
    # per raw VAHAN name/category before parent aliases are consolidated.
    clipped = raw_delta.clip(lower=0)
    entities, labels, mapped = {}, {}, {}
    for source_key, registrations in clipped.items():
        parent = parent_map.get(str(source_key).upper())
        entity_key = ('parent', parent) if parent else ('unmapped', source_key)
        entity_name = parent or after_labels.get(source_key) or before_labels.get(source_key) or 'Unmapped VAHAN company'
        entities[entity_key] = entities.get(entity_key, 0.0) + float(registrations)
        labels[entity_key] = entity_name
        mapped[entity_key] = bool(parent)

    return {
        'entities': entities,
        'labels': labels,
        'mapped': mapped,
        'negative_revision_cells': int((raw_delta < 0).sum()),
        'negative_revision_registrations': int(round(float(-negative.sum()))),
        'net_registrations_before_clipping': int(round(float(raw_delta.sum()))),
        'registrations_after_clipping': int(round(float(clipped.sum())))
    }


def _market_boundary(files, target, before):
    eligible = [dt for dt, _ in files if dt < before]
    near = [dt for dt in eligible if abs((dt - target).days) <= 2]
    if near:
        return min(near, key=lambda dt: (abs((dt - target).days), dt))
    earlier = [dt for dt in eligible if dt <= target]
    if earlier:
        return earlier[-1]
    return eligible[0] if eligible else None


def share_movers(category='Total'):
    files = snapshot_files()
    if len(files) < 3:
        return {'available': False, 'gainers': [], 'losers': [], 'note': 'Not enough dated snapshots for two comparable intervals.'}

    file_by_date = {dt: path for dt, path in files}
    current_end = files[-1][0]
    current_start = current_end - pd.Timedelta(days=30)
    previous_start = current_start - pd.Timedelta(days=30)
    comparison_periods = {
        'previous_period': {'start_date': previous_start.strftime('%Y-%m-%d'),
                            'end_date': current_start.strftime('%Y-%m-%d'), 'days': 30},
        'current_period': {'start_date': current_start.strftime('%Y-%m-%d'),
                           'end_date': current_end.strftime('%Y-%m-%d'), 'days': 30}
    }
    missing_dates = [date.strftime('%Y-%m-%d') for date in (previous_start, current_start, current_end)
                     if date not in file_by_date]
    if current_start not in file_by_date:
        return {'available': False, 'gainers': [], 'losers': [], **comparison_periods,
                'missing_snapshot_dates': missing_dates,
                'note': f'Exact 30-day market-share comparison unavailable: snapshot {current_start:%Y-%m-%d} is missing.'}
    if previous_start not in file_by_date:
        return {'available': False, 'gainers': [], 'losers': [], **comparison_periods,
                'missing_snapshot_dates': missing_dates,
                'note': f'Exact previous 30-day market-share comparison unavailable: snapshot {previous_start:%Y-%m-%d} is missing.'}
    previous_end = current_start

    col = 'Total' if category == 'Total' else LABEL_TO_COL.get(category, category)
    parent_map, _ = perf._selected()
    previous = _market_interval(file_by_date[previous_start], file_by_date[previous_end], col, parent_map)
    current = _market_interval(file_by_date[current_start], file_by_date[current_end], col, parent_map)
    if previous is None or current is None:
        return {'available': False, 'gainers': [], 'losers': [], **comparison_periods,
                'missing_snapshot_dates': [], 'note': f'Snapshot data for {category} is unavailable.'}

    previous_days = int((previous_end - previous_start).days)
    current_days = int((current_end - current_start).days)
    previous_total = float(sum(previous['entities'].values()))
    current_total = float(sum(current['entities'].values()))
    if previous_days <= 0 or current_days <= 0 or previous_total <= 0 or current_total <= 0:
        return {'available': False, 'gainers': [], 'losers': [], **comparison_periods,
                'missing_snapshot_dates': [],
                'note': 'Positive category registrations are not available in both comparison intervals.'}

    previous_market_daily = previous_total / previous_days
    current_market_daily = current_total / current_days
    identities = set(previous['entities']) | set(current['entities'])
    rows = []
    for identity in identities:
        prev_regs = float(previous['entities'].get(identity, 0.0))
        cur_regs = float(current['entities'].get(identity, 0.0))
        prev_avg = prev_regs / previous_days
        cur_avg = cur_regs / current_days
        prev_share = prev_avg / previous_market_daily * 100
        cur_share = cur_avg / current_market_daily * 100
        change_pp = cur_share - prev_share
        if abs(change_pp) <= 1e-12:
            continue
        rows.append({
            'company': current['labels'].get(identity) or previous['labels'].get(identity),
            'category': 'All categories' if category == 'Total' else category,
            'is_mapped': current['mapped'].get(identity, previous['mapped'].get(identity, False)),
            'previous_registrations': int(round(prev_regs)),
            'current_registrations': int(round(cur_regs)),
            'previous_avg_per_day': round(prev_avg, 4),
            'current_avg_per_day': round(cur_avg, 4),
            'previous_share': round(prev_share, 6),
            'current_share': round(cur_share, 6),
            'change_pp': change_pp
        })

    gainers = sorted((r for r in rows if r['change_pp'] > 0), key=lambda r: r['change_pp'], reverse=True)
    losers = sorted((r for r in rows if r['change_pp'] < 0), key=lambda r: r['change_pp'])

    def period(start, end, days, result, total, market_daily):
        return {
            'start_date': start.strftime('%Y-%m-%d'),
            'end_date': end.strftime('%Y-%m-%d'),
            'days': days,
            'registrations': int(round(total)),
            'avg_registrations_per_day': round(market_daily, 4),
            'negative_revision_cells_clipped': result['negative_revision_cells'],
            'negative_revision_registrations_clipped': result['negative_revision_registrations'],
            'net_registrations_before_clipping': result['net_registrations_before_clipping']
        }

    previous_period = period(previous_start, previous_end, previous_days, previous, previous_total, previous_market_daily)
    current_period = period(current_start, current_end, current_days, current, current_total, current_market_daily)
    previous_share_sum = sum(v / previous_days / previous_market_daily * 100 for v in previous['entities'].values())
    current_share_sum = sum(v / current_days / current_market_daily * 100 for v in current['entities'].values())
    unmapped_count = sum(1 for identity in identities if identity[0] == 'unmapped')
    return {
        'available': True,
        'category': 'All categories' if category == 'Total' else category,
        'previous_date': previous_end.strftime('%d %b'),
        'latest_date': current_end.strftime('%d %b'),
        'window_days': current_days,
        'previous_period': previous_period,
        'current_period': current_period,
        'unmapped_company_count': unmapped_count,
        'previous_share_sum_pct': round(previous_share_sum, 8),
        'current_share_sum_pct': round(current_share_sum, 8),
        'revision_note': 'Negative snapshot revisions are clipped to zero per raw company/category before parent mapping; clipped registrations are included in the period denominator.',
        'gainers': gainers,
        'losers': losers
    }

def market_trend_30():
    # Each value is the actual registration total between two observed snapshots.
    # Preserve source interval length and never normalize or fill missing dates.
    df = read_csv('intervals')
    if df.empty:
        return []
    df['From_dt'] = pd.to_datetime(df['From'], errors='coerce')
    df['To_dt'] = pd.to_datetime(df['To'], errors='coerce')
    df['Days'] = pd.to_numeric(df.get('Days', 1), errors='coerce').fillna(1).clip(lower=1)
    numeric = [c for c in CAT_COLS + ['Total'] if c in df.columns]
    df = clean_num(df, numeric)
    window = latest_snapshot_files(30)
    snapshot_dates = [dt for dt, _ in window]
    selected_dates = {dt.normalize() for dt in snapshot_dates}
    grouped = df.groupby(['From_dt', 'To_dt', 'Days'], as_index=False)[numeric].sum().sort_values('To_dt')
    grouped = grouped[grouped['To_dt'].dt.normalize().isin(selected_dates) & grouped['From_dt'].dt.normalize().isin(selected_dates)]
    out = []
    for _, r in grouped.iterrows():
        days = int(r['Days'])
        row = {
            'label': f"{r['From_dt']:%d %b} - {r['To_dt']:%d %b}",
            'days': days,
            'from': r['From_dt'].strftime('%Y-%m-%d'),
            'to': r['To_dt'].strftime('%Y-%m-%d'),
            'snapshot_count': len(snapshot_dates),
            'snapshot_start': snapshot_dates[0].strftime('%Y-%m-%d') if snapshot_dates else None,
            'snapshot_end': snapshot_dates[-1].strftime('%Y-%m-%d') if snapshot_dates else None
        }
        row['Total'] = int(r.get('Total', 0))
        for col in CAT_COLS:
            row[CAT_LABELS[col]] = int(r.get(col, 0))
        out.append(row)
    return out


def company_trend(company):
    df = read_csv('intervals')
    if df.empty or not company:
        return []
    df = df[df['Company'].astype(str).str.casefold() == company.casefold()].copy()
    if df.empty:
        return []
    df['To_dt'] = pd.to_datetime(df['To'], errors='coerce')
    selected_dates = {dt.normalize() for dt, _ in latest_snapshot_files(30)}
    df['From_dt'] = pd.to_datetime(df['From'], errors='coerce')
    df = df[df['To_dt'].dt.normalize().isin(selected_dates) & df['From_dt'].dt.normalize().isin(selected_dates)]
    numeric = [c for c in CAT_COLS + ['Total'] if c in df.columns]
    df = clean_num(df, numeric).sort_values('To_dt')
    out = []
    for _, r in df.tail(30).iterrows():
        row = {'label': f"{pd.to_datetime(r['To']):%d %b}", 'Total': int(r.get('Total', 0))}
        for col in CAT_COLS:
            row[CAT_LABELS[col]] = int(r.get(col, 0))
        out.append(row)
    return out


def ev_category():
    df = read_csv('ev_category')
    if df.empty or 'Category' not in df.columns:
        return []
    df = clean_num(df, ['EV_Units', 'Total', 'EV_Pct'])
    allowed = [
        'Two Wheeler', 'Three Wheeler', 'Four Wheeler', 'Goods Vehicles',
        'Passenger Vehicles', 'Heavy Motor Vehicle', 'Medium Motor Vehicle', 'Others'
    ]
    df['Category'] = df['Category'].astype(str).str.strip()
    df = df[df['Category'].isin(allowed)]
    return [
        {
            'category': str(r['Category']).strip(),
            'ev_pct': float(r['EV_Pct']),
            'ev_units': int(r['EV_Units']),
            'total': int(r['Total'])
        }
        for _, r in df.iterrows()
    ]


def ev_category_detail():
    """Return only verified, non-overlapping detailed EV chart scopes."""
    path = FILES['ev_category_detail']
    if not os.path.isfile(path):
        return []
    try:
        df = pd.read_csv(path, dtype=str, keep_default_na=False)
        required = {'Category', 'EV_Units', 'Total', 'Source_Categories', 'SourceFile'}
        if not required.issubset(df.columns):
            return []
        allowed = [
            '2-Wheelers', '3-Wheelers', '4-Wheelers',
            'Light Passenger Vehicle', 'Medium Passenger Vehicle', 'Heavy Passenger Vehicle'
        ]
        df = df[df['Category'].astype(str).str.strip().isin(allowed)].copy()
        for col in ('EV_Units', 'Total'):
            df[col] = pd.to_numeric(df[col], errors='coerce')
        df = df[df['EV_Units'].notna() & df['Total'].notna() & (df['Total'] > 0)]
        if df['Category'].duplicated().any():
            return []
        return [
            {
                'category': str(r['Category']).strip(),
                'ev_pct': round(float(r['EV_Units']) / float(r['Total']) * 100, 2),
                'ev_units': int(r['EV_Units']),
                'total': int(r['Total']),
                'source_categories': str(r['Source_Categories']),
                'source_file': str(r['SourceFile']),
            }
            for _, r in df.iterrows()
        ]
    except Exception:
        app.logger.exception('Could not read detailed EV category source')
        return []


def _latest_2w_fuel_file():
    """Find the newest fresh Maker x Fuel 2W CSV."""
    candidates = glob.glob(os.path.join(ROOT_DIR, 'fuel_breakdown_vahan_maker_fuel_2w_*.csv'))
    if not candidates:
        return None
    return max(candidates, key=os.path.getmtime)


def _fuel_ev_leaders_from_df(df, top=10):
    if df.empty or 'Maker' not in df.columns:
        return []

    work = df.copy()

    for c in ['EV_Units', 'TOTAL', 'EV_Pct']:
        if c in work.columns:
            work[c] = pd.to_numeric(
                work[c].astype(str).str.replace(',', '', regex=False),
                errors='coerce'
            ).fillna(0)

    if 'EV_Units' not in work.columns or 'TOTAL' not in work.columns:
        return []

    work = work[work['EV_Units'] > 0].copy()
    work = work.sort_values('EV_Units', ascending=False).head(top)

    return [{
        'company': str(r['Maker']),
        'ev_units': int(r['EV_Units']),
        'ev_pct': round(float(r['EV_Pct']), 2),
        'total': int(r['TOTAL'])
    } for _, r in work.iterrows()]


_EV_CLASS_CACHE = {'path': None, 'mtime': None, 'data': None}


def _ev_class_source():
    """Read the daily validated Maker Ã— Fuel by class file once per refresh."""
    path = os.path.join(ROOT_DIR, 'raw', 'maker_fuel_vehicle_classes', 'clean_output',
                        'maker_fuel_by_vehicle_class_long.csv')
    if not os.path.exists(path):
        return None
    mtime = os.path.getmtime(path)
    if _EV_CLASS_CACHE['path'] == path and _EV_CLASS_CACHE['mtime'] == mtime:
        return _EV_CLASS_CACHE['data']
    try:
        data = pd.read_csv(path, encoding='utf-8-sig')
        required = {'Vehicle_Class', 'Maker', 'Fuel_Type', 'Registrations', 'Source_File'}
        if not required.issubset(data.columns):
            return None
        _EV_CLASS_CACHE.update(path=path, mtime=mtime, data=data)
        return data
    except Exception:
        app.logger.exception('Could not read validated Maker Ã— Fuel by vehicle-class dataset')
        return None


def ev_leaders(top=10):
    return ev_category_leaders('2W', top)


def ev_category_leaders(category='2W', top=10):
    """Return verified maker EV leaders from the validated class x fuel source."""
    key = str(category).strip().casefold()
    try:
        df = _ev_class_source()
        if df is None:
            return []
        if key in ('overall', 'total'):
            work = df
        elif key in EV_LEADER_CLASS_SETS and EV_LEADER_CLASS_SETS[key] is not None:
            work = df[df['Vehicle_Class'].astype(str).str.upper().isin(EV_LEADER_CLASS_SETS[key])]
        else:
            return []
        work = work.copy()
        work['Registrations'] = pd.to_numeric(work['Registrations'], errors='coerce').fillna(0)
        work['Maker'] = work['Maker'].astype(str).str.strip()
        work = work[work['Maker'].ne('')]
        by_fuel = work.pivot_table(index='Maker', columns='Fuel_Type', values='Registrations', aggfunc='sum', fill_value=0)
        ev_cols = [c for c in ('PURE EV', 'ELECTRIC(BOV)') if c in by_fuel.columns]
        if not ev_cols:
            return []
        by_maker = pd.DataFrame({'ev_units': by_fuel[ev_cols].sum(axis=1), 'total': by_fuel.sum(axis=1)})
        by_maker = by_maker[(by_maker.ev_units > 0) & (by_maker.total > 0)].sort_values(['ev_units', 'total'], ascending=False).head(top)
        return [{'company': str(maker), 'ev_units': int(row.ev_units), 'ev_pct': round(float(row.ev_units / row.total * 100), 2),
                 'total': int(row.total)} for maker, row in by_maker.iterrows()]
    except Exception:
        app.logger.exception('Could not build verified EV manufacturer leaders for %s', category)
        return []


def ev_leader_source_info(category='2W'):
    try:
        source = _ev_class_source()
        if source is None:
            return {'available': False, 'supported': None, 'note': 'Validated Maker Ã— Fuel by vehicle-class source is unavailable.'}
        df = source[['Vehicle_Class', 'Source_File']]
        all_stamps = df.Source_File.astype(str).str.extract(r'(\d{8})_\d{6}')[0].dropna()
        all_dates = sorted(set(all_stamps.tolist()))
        key = str(category).strip().casefold()
        supported = key in ('overall', 'total') or (key in EV_LEADER_CLASS_SETS and EV_LEADER_CLASS_SETS[key] is not None)
        if key in ('overall', 'total'):
            pass
        elif supported:
            df = df[df.Vehicle_Class.astype(str).str.upper().isin(EV_LEADER_CLASS_SETS[key])]
        else:
            df = df.iloc[0:0]
        stamps = df.Source_File.astype(str).str.extract(r'(\d{8})_\d{6}')[0].dropna()
        dates = sorted(set(stamps.tolist()))
        scope = EV_LEADER_SCOPE_LABELS.get(key, category)
        latest_date = dates[-1] if dates else (all_dates[-1] if all_dates else None)
        return {'available': bool(dates), 'supported': supported,
                'source_date': pd.to_datetime(latest_date, format='%Y%m%d').strftime('%d %b %Y') if latest_date else None,
                'source_dates': [pd.to_datetime(d, format='%Y%m%d').strftime('%d %b %Y') for d in dates],
                'class_count': int(df.Vehicle_Class.nunique()), 'scope': scope,
                'note': 'EV registrations use PURE EV and ELECTRIC(BOV); penetration uses the same makers and classes across all reported fuels.'}
    except Exception:
        app.logger.exception('Could not read EV manufacturer source metadata')
        return {'available': False, 'note': 'EV manufacturer source metadata could not be read.'}


_EV_PERFORMANCE_CACHE = {'signature': None, 'long': None, 'wide': None, 'metadata': None, 'error': None}


def _load_ev_class_analysis():
    """Reuse the standalone Dec 10 validator and calculations for dashboard responses."""
    if ev_class_analysis is None:
        return None, 'The validated EV analysis module is unavailable.'
    paths = (ev_class_analysis.LONG_DATA_PATH, ev_class_analysis.WIDE_DATA_PATH,
             ev_class_analysis.MANIFEST_PATH)
    try:
        signature = tuple((str(path), os.path.getmtime(path), os.path.getsize(path)) for path in paths)
        if _EV_PERFORMANCE_CACHE['signature'] != signature:
            long_data, wide, metadata = ev_class_analysis.load_and_validate()
            _EV_PERFORMANCE_CACHE.update(signature=signature, long=long_data, wide=wide,
                                          metadata=metadata, error=None)
        return (_EV_PERFORMANCE_CACHE['long'], _EV_PERFORMANCE_CACHE['wide'],
                _EV_PERFORMANCE_CACHE['metadata']), None
    except Exception as exc:
        app.logger.exception('Validated December 10 EV class source could not be loaded')
        _EV_PERFORMANCE_CACHE.update(signature=None, long=None, wide=None, metadata=None,
                                     error=str(exc))
        return None, 'Validated December 10 EV class data failed source reconciliation.'


def ev_source_classes():
    loaded, error = _load_ev_class_analysis()
    if error:
        return {'available': False, 'classes': [], 'error': error}
    _, _, metadata = loaded
    return {'available': True, 'classes': list(ev_class_analysis.NATIVE_CLASSES),
            'capture_date': metadata['capture_date'], 'ev_fuel_labels': metadata['ev_fuel_labels'],
            'scope_warning': metadata['scope_warning'],
            'latest_snapshot_date': latest_date(group_snapshot())}


def ev_source_class_analysis(vehicle_class):
    loaded, error = _load_ev_class_analysis()
    if error:
        return {'available': False, 'error': error}
    long_data, wide, metadata = loaded
    try:
        result = ev_class_analysis.analyze_class(long_data, wide, vehicle_class)
        rows = []
        for rank, row in enumerate(result['rows'].itertuples(index=False), start=1):
            if int(row.EV_Registrations) <= 0:
                continue
            rows.append({
                'rank': len(rows) + 1,
                'manufacturer': str(row.Maker),
                'total_registrations': int(row.Total_Registrations),
                'pure_ev_registrations': int(row.PURE_EV_Registrations),
                'electric_bov_registrations': int(row.ELECTRIC_BOV_Registrations),
                'ev_registrations': int(row.EV_Registrations),
                'ev_market_share_pct': None if pd.isna(row.EV_Market_Share_Pct) else float(row.EV_Market_Share_Pct),
                'manufacturer_ev_penetration_pct': None if pd.isna(row.Manufacturer_EV_Penetration_Pct) else float(row.Manufacturer_EV_Penetration_Pct),
            })
        return {
            'available': True,
            'vehicle_class': result['vehicle_class'],
            'source_file': result['source_file'],
            'capture_date': metadata['capture_date'],
            'category_total_registrations': result['category_total_registrations'],
            'pure_ev_registrations': result['pure_ev_registrations'],
            'electric_bov_registrations': result['electric_bov_registrations'],
            'ev_registrations': result['ev_registrations'],
            'category_ev_penetration_pct': result['category_ev_penetration_pct'],
            'manufacturer_count': result['manufacturer_count'],
            'manufacturers_with_ev': result['manufacturers_with_ev'],
            'ev_fuel_labels': metadata['ev_fuel_labels'],
            'scope_warning': metadata['scope_warning'],
            'rows': rows,
        }
    except Exception as exc:
        return {'available': False, 'error': str(exc)}


def ev_trend(company=None):
    all_df = read_csv('company_ev_trend')
    if all_df.empty:
        return []
    all_df = clean_num(all_df, ['EV_Units', 'Total', 'EV_Pct'])
    all_df['Month_dt'] = pd.to_datetime(all_df['Month'], format='%b %Y', errors='coerce')
    if company:
        selected = all_df[all_df.Company.astype(str).str.casefold() == company.casefold()]
        if selected.empty:
            return []
        by_month = {row['Month_dt']: row for row in selected.sort_values('Month_dt').to_dict('records')}
        rows = []
        for month_dt in sorted(all_df['Month_dt'].dropna().unique()):
            month_dt = pd.Timestamp(month_dt)
            row = by_month.get(month_dt)
            if row is None:
                month_source = all_df[all_df['Month_dt'] == month_dt].iloc[0]
                row = {
                    'Month_dt': month_dt,
                    'Month': month_source['Month'],
                    'EV_Units': None,
                    'Total': None,
                    'EV_Pct': None,
                    'SourceFile': month_source.get('SourceFile', ''),
                    'CategorySourceFile': month_source.get('CategorySourceFile', ''),
                    'CaptureDate': month_source.get('CaptureDate', ''),
                    'PeriodStatus': 'Unavailable: manufacturer absent from monthly report; not zero',
                    'Scope': month_source.get('Scope', ''),
                    'EVDefinition': month_source.get('EVDefinition', 'PURE EV only'),
                    'ReportTitle': month_source.get('ReportTitle', ''),
                    'ReportSelection': month_source.get('ReportSelection', ''),
                    'ReportingPeriodStart': month_source.get('ReportingPeriodStart', ''),
                    'ReportingPeriodEnd': month_source.get('ReportingPeriodEnd', ''),
                }
            rows.append(row)
    else:
        grouped = all_df.groupby('Month_dt', as_index=False).agg(
            Month=('Month', 'first'), EV_Units=('EV_Units', 'sum'), Total=('Total', 'sum'),
            SourceFile=('SourceFile', 'first'), CategorySourceFile=('CategorySourceFile', 'first'),
            CaptureDate=('CaptureDate', 'first'), PeriodStatus=('PeriodStatus', 'first'),
            Scope=('Scope', 'first'), EVDefinition=('EVDefinition', 'first'),
            ReportTitle=('ReportTitle', 'first'), ReportSelection=('ReportSelection', 'first'),
            ReportingPeriodStart=('ReportingPeriodStart', 'first'), ReportingPeriodEnd=('ReportingPeriodEnd', 'first'))
        grouped['EV_Pct'] = grouped.apply(
            lambda r: round(float(r.EV_Units / r.Total * 100), 2) if r.Total else float('nan'), axis=1)
        rows = grouped.sort_values('Month_dt').to_dict('records')

    series = []
    for row in rows:
        month_dt = row.get('Month_dt')
        if pd.isna(month_dt):
            continue
        status = str(row.get('PeriodStatus', ''))
        partial = 'partial' in status.casefold() or 'unverified' in status.casefold()
        ev_pct = row.get('EV_Pct')
        series.append({
            'label': month_dt.strftime('%b') + ('*' if partial else ''),
            'month': str(row.get('Month', month_dt.strftime('%b %Y'))),
            'ev_pct': None if pd.isna(ev_pct) else round(float(ev_pct), 2),
            'ev_units': int(row.get('EV_Units') or 0),
            'total': int(row.get('Total') or 0),
            'source_file': str(row.get('SourceFile', '')),
            'category_source_file': str(row.get('CategorySourceFile', '')),
            'capture_date': str(row.get('CaptureDate', '')),
            'period_status': status,
            'scope': str(row.get('Scope', 'All vehicle categories (validated)')),
            'ev_definition': str(row.get('EVDefinition', 'PURE EV only')),
            'observed': not (row.get('EV_Units') is None or pd.isna(row.get('EV_Units'))),
            'report_title': str(row.get('ReportTitle', '')),
            'report_selection': str(row.get('ReportSelection', '')),
            'reporting_period_start': str(row.get('ReportingPeriodStart', '')),
            'reporting_period_end': str(row.get('ReportingPeriodEnd', '')),
        })
    return series


def ev_trend_metadata():
    path = os.path.join(ROOT_DIR, 'company_ev_trend_sources.csv')
    if not os.path.isfile(path):
        return {'latest_complete_month': None, 'excluded_mtd': []}
    try:
        sources = pd.read_csv(path, dtype=str, keep_default_na=False)
        if sources.empty or 'PeriodStatus' not in sources:
            return {'latest_complete_month': None, 'excluded_mtd': []}
        sources['Month_dt'] = pd.to_datetime(sources['Month'], format='%b %Y', errors='coerce')
        complete = sources[sources['PeriodStatus'].str.casefold().str.startswith('complete')].sort_values('Month_dt')
        mtd = sources[sources['PeriodStatus'].str.casefold().str.startswith('mtd')]
        excluded = [{
            'month': row.get('Month'),
            'period_status': row.get('PeriodStatus'),
            'capture_date': row.get('CaptureDate'),
            'reporting_period_end': row.get('ReportingPeriodEnd'),
        } for row in mtd.to_dict('records')]
        return {
            'latest_complete_month': complete.iloc[-1]['Month'] if not complete.empty else None,
            'excluded_mtd': excluded,
        }
    except Exception:
        app.logger.exception('Could not read monthly EV source ledger')
        return {'latest_complete_month': None, 'excluded_mtd': [], 'error': 'Source ledger unavailable'}


def ev_trend_companies():
    """Manufacturers with at least one observed PURE EV registration in the trend."""
    df = read_csv('company_ev_trend')
    if df.empty:
        return []
    df = clean_num(df, ['EV_Units'])
    df['Company'] = df.Company.astype(str).str.strip()
    grouped = df[df['Company'].ne('')].groupby('Company', as_index=False).agg(EV_Units=('EV_Units', 'sum'))
    grouped = grouped[grouped.EV_Units > 0].sort_values(['EV_Units', 'Company'], ascending=[False, True])
    return grouped.Company.tolist()




def listed_mapping():
    master = read_csv('company_master')
    if master.empty:
        return {}
    m = master[master.indian_listed.astype(str).str.upper().eq('YES')]
    out = {str(r.vahan_name): str(r.standard_name) for _, r in m.iterrows()}
    n2p, _ = perf._selected()
    for vname, std in list(out.items()):
        par = n2p.get(vname.strip().upper())
        if par and par not in out:
            out[par] = std
    return out


def listed_companies(limit=12):
    master = read_csv('company_master')
    snap = group_snapshot()
    if master.empty or snap.empty:
        return []
    cols = [c for c in CAT_COLS + ['Total'] if c in snap.columns]
    merged = snap.merge(master[['vahan_name','listed_entity','nse_ticker','indian_listed','standard_name']],
                        left_on='Company', right_on='vahan_name', how='left')
    merged = merged[merged['indian_listed'].astype(str).str.upper().eq('YES')]
    _n2p, _ = perf._selected()
    merged = merged[merged['Company'].astype(str).str.strip().str.upper().isin(_n2p.keys())]
    merged = clean_num(merged, cols)
    agg = merged.groupby(['listed_entity','nse_ticker'], dropna=False)[cols].sum().reset_index()
    agg['Total'] = agg[[c for c in CAT_COLS if c in agg.columns]].sum(axis=1)
    # Use the most recognisable mapped name from the master.
    names = merged.groupby(['listed_entity','nse_ticker'])['standard_name'].first().reset_index()
    agg = agg.merge(names, on=['listed_entity','nse_ticker'], how='left')
    agg = agg[agg.Total > 0].sort_values('Total', ascending=False).head(limit)
    return [{'name': r['standard_name'], 'listed_entity': r['listed_entity'], 'ticker': r['nse_ticker'],
             'total': int(r['Total'])} for _, r in agg.iterrows()]


def listed_profile(name):
    master = read_csv('company_master'); snap = group_snapshot()
    if master.empty or snap.empty or not name:
        return None
    m = master[['vahan_name','listed_entity','nse_ticker','indian_listed','standard_name']].copy()
    m = m[m.indian_listed.astype(str).str.upper().eq('YES')]
    # Resolve standard/listed entity to all matching VAHAN entities.
    match = m[(m.standard_name.astype(str).str.casefold() == name.casefold()) |
              (m.listed_entity.astype(str).str.casefold() == name.casefold())]
    if match.empty:
        return None
    entities = set(match.vahan_name)
    rows = snap[snap.Company.isin(entities)].copy()
    if rows.empty:
        return None
    rows = clean_num(rows, CAT_COLS + ['Total'])
    cats = []
    for c in CAT_COLS:
        v = int(rows[c].sum())
        if v > 0: cats.append({'name': CAT_LABELS[c], 'value': v})
    total = int(rows['Total'].sum())
    ticker = str(match.iloc[0]['nse_ticker'])
    return {'company': str(match.iloc[0]['standard_name']), 'ticker': ticker, 'total': total, 'categories': cats}


def listed_trend(name):
    master = read_csv('company_master'); intervals = read_csv('intervals')
    if master.empty or intervals.empty or not name:
        return []
    m = master[(master.indian_listed.astype(str).str.upper()=='YES') &
               ((master.standard_name.astype(str).str.casefold()==name.casefold()) |
                (master.listed_entity.astype(str).str.casefold()==name.casefold()))]
    if m.empty: return []
    entities=set(m.vahan_name)
    df=intervals[intervals.Company.isin(entities)].copy()
    if df.empty: return []
    df['From_dt']=pd.to_datetime(df['From'], errors='coerce')
    df['To_dt']=pd.to_datetime(df['To'], errors='coerce')
    selected_dates={dt.normalize() for dt,_ in latest_snapshot_files(30)}
    df=df[df['To_dt'].dt.normalize().isin(selected_dates) & df['From_dt'].dt.normalize().isin(selected_dates)]
    df['Days']=pd.to_numeric(df.get('Days', 1), errors='coerce').fillna(1).clip(lower=1)
    numeric=[c for c in CAT_COLS+['Total'] if c in df.columns]
    df=clean_num(df,numeric)
    g=df.groupby(['From_dt','To_dt','Days'],as_index=False)[numeric].sum().sort_values('To_dt')
    out=[]
    for _,r in g.tail(30).iterrows():
        days=int(r['Days'])
        out.append({'label': f"{pd.to_datetime(r['To_dt']):%d %b}",
                    'Total': int(r.get('Total',0)/days),
                    'days': days})
    return out


def listed_ev_trend(name):
    master=read_csv('company_master'); ev=read_csv('company_ev_trend')
    if master.empty or ev.empty or not name: return []
    m=master[(master.indian_listed.astype(str).str.upper()=='YES') &
             ((master.standard_name.astype(str).str.casefold()==name.casefold()) |
              (master.listed_entity.astype(str).str.casefold()==name.casefold()))]
    if m.empty: return []
    entities=set(m.vahan_name)
    df=ev[ev.Company.isin(entities)].copy()
    if df.empty: return []
    df=clean_num(df,['EV_Units','Total','EV_Pct']); df['Month_dt']=pd.to_datetime(df.Month,format='%b %Y',errors='coerce')
    g=df.groupby('Month_dt',as_index=False).agg(EV_Units=('EV_Units','sum'),Total=('Total','sum')).sort_values('Month_dt')
    g['EV_Pct']=g.EV_Units/g.Total*100
    return [{'label':r['Month_dt'].strftime('%b'),'ev_pct':round(float(r['EV_Pct']),2)} for _,r in g.iterrows()]


@app.route('/')
def dashboard():
    return render_template('index.html')

@app.route('/api/dashboard')
def dashboard_api():
    snap=group_snapshot()
    return jsonify({'as_of':latest_date(snap),'total':category_total('Total'),'category_totals':category_totals(),
                    'market':current_market('Total',10),'market_trend':market_trend_30(),'ev_category':ev_category(),'ev_category_detail':ev_category_detail(),
                    'ev_leaders':ev_leaders(10),'listed_companies':listed_companies(12),'listed_map':listed_mapping(),
                    'ev_trend_companies':ev_trend_companies(),'ev_trend_meta':ev_trend_metadata()})


@app.route('/api/ev/category/<path:category>')
def ev_category_api(category):
    if category.lower() in ('overall', 'total'):
        category = 'Overall'
    return jsonify({
        'category': category,
        'leaders': ev_category_leaders(category, 10),
        'source': ev_leader_source_info(category)
    })


@app.route('/api/ev/source-classes')
def ev_source_classes_api():
    result = ev_source_classes()
    return jsonify(result), (200 if result.get('available') else 503)


@app.route('/api/ev/source-class/<path:vehicle_class>')
def ev_source_class_api(vehicle_class):
    result = ev_source_class_analysis(vehicle_class)
    status = 200 if result.get('available') else (404 if 'Unsupported native source class' in result.get('error', '') else 503)
    return jsonify(result), status

@app.route('/api/category/<path:category>')
def category_api(category):
    if category not in ['Total']+[x[1] for x in TEN_CATEGORIES]: category='Total'
    # Include every recognised parent plus grouped Others. This lets the UI show
    # a configurable subset without changing the market denominator.
    return jsonify({'category':category,'as_of':latest_date(group_snapshot()),'market':current_market(category,None),'share_movers':share_movers(category),'total':category_total(category)})



@app.route('/api/company/<path:name>')
def company_api(name):
    return jsonify({'profile':listed_profile(name),'trend':listed_trend(name),'ev_trend':listed_ev_trend(name)})


@app.route('/api/ev/trend/<path:name>')
def manufacturer_ev_trend_api(name):
    return jsonify({'company': name, 'ev_trend': ev_trend(name), 'meta': ev_trend_metadata()})


# ---- Company performance, monthly trend, comparison and donut charts -------------------------
@app.route('/api/perf/kpis')
def perf_kpis():
    return jsonify(perf.kpis())

@app.route('/api/perf/tables')
def perf_tables():
    cat = request.args.get('category', 'All')
    return jsonify({'daily': perf.company_daily(cat), 'leaders': perf.leaders(cat),
                    'growth': perf.fastest_growing(cat if cat != 'All' else '2W'),
                    'growth_category_forced': cat == 'All'})

@app.route('/api/perf/monthly-options')
def perf_monthly_options():
    return jsonify(perf.monthly_options(request.args.get('category', 'Total')))

@app.route('/api/perf/monthly')
def perf_monthly():
    comps = [c for c in request.args.getlist('company') if c][:8]
    if not comps:
        comps = perf.monthly_options().get('default', [])
    return jsonify(perf.monthly_trend(comps, request.args.get('category', 'Total')))

@app.route('/api/perf/rolling-options')
def perf_rolling_options():
    return jsonify(perf.rolling_options(request.args.get('category', 'Total')))

@app.route('/api/perf/snapshot-options')
def perf_snapshot_options():
    return jsonify(perf.snapshot_trend_options(request.args.get('category', 'Total')))

@app.route('/api/perf/snapshot-trend')
def perf_snapshot_trend():
    companies = request.args.getlist('company')
    return jsonify(perf.snapshot_trend(companies, request.args.get('category', 'Total')))

@app.route('/api/perf/rolling')
def perf_rolling():
    comps = [c for c in request.args.getlist('company') if c][:8]
    if not comps:
        comps = perf.rolling_options(request.args.get('category', 'Total')).get('default', [])
    return jsonify(perf.rolling_trend(comps, request.args.get('category', 'Total')))

@app.route('/api/perf/comparison')
def perf_comparison():
    return jsonify(perf.comparison(request.args.get('category', '4W')))

@app.route('/api/perf/company-fuel')
def perf_company_fuel():
    return jsonify(perf.company_fuel())

@app.route('/api/perf/donuts')
def perf_donuts():
    return jsonify(perf.donuts())

if __name__=='__main__':
    app.run(host='127.0.0.1',port=5001,debug=False)


