"""Standalone manufacturer EV analysis for the validated 2026-12-10 VAHAN Maker × Fuel class exports.

Run from the project root:
    python src/category_ev_manufacturer_performance.py
    python src/category_ev_manufacturer_performance.py --class TWO_WHEELER_NT
    python src/category_ev_manufacturer_performance.py --class THREE_WHEELER_T --top 0

Class labels are kept exactly as recorded in the selected-export manifest. Class identity
is assigned from collection logs, filenames and manifests; it is not independently
embedded in the raw VAHAN workbook. This script reads source data only.
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "raw" / "maker_fuel_vehicle_classes" / "clean_output"
LONG_DATA_PATH = DATA_DIR / "maker_fuel_by_vehicle_class_long.csv"
WIDE_DATA_PATH = DATA_DIR / "maker_fuel_by_vehicle_class_wide.csv"
MANIFEST_PATH = DATA_DIR / "selected_export_manifest.csv"
EXPECTED_CAPTURE_DATE = "20261210"

# Exact native VAHAN class values found in the Dec 10 selected-export manifest.
NATIVE_CLASSES = (
    "FOUR_WHEELER_INVALID_CARRIAGE",
    "HEAVY_GOODS_VEHICLE",
    "HEAVY_MOTOR_VEHICLE",
    "HEAVY_PASSENGER_VEHICLE",
    "LIGHT_GOODS_VEHICLE",
    "LIGHT_MOTOR_VEHICLE",
    "LIGHT_PASSENGER_VEHICLE",
    "MEDIUM_GOODS_VEHICLE",
    "MEDIUM_MOTOR_VEHICLE",
    "MEDIUM_PASSENGER_VEHICLE",
    "OTHER_THAN_MENTIONED_ABOVE",
    "THREE_WHEELER_INVALID_CARRIAGE",
    "THREE_WHEELER_NT",
    "THREE_WHEELER_T",
    "TWO_WHEELER_INVALID_CARRIAGE",
    "TWO_WHEELER_NT",
    "TWO_WHEELER_T",
)
EV_FUEL_LABELS = ("PURE EV", "ELECTRIC(BOV)")
REQUIRED_LONG_COLUMNS = {
    "Vehicle_Class", "Maker", "Fuel_Type", "Registrations", "Source_File"
}
REQUIRED_WIDE_COLUMNS = {"Vehicle_Class", "Maker", "TOTAL", "Source_File"}
REQUIRED_MANIFEST_COLUMNS = {
    "vehicle_class", "source_file", "maker_rows", "reported_registrations_sum",
    "fuel_columns", "row_totals_validated",
}


def _text(series: pd.Series) -> pd.Series:
    return series.astype(str).str.strip()


def _capture_date(filename: str) -> str | None:
    match = re.search(r"(20\d{6})_\d{6}", filename)
    return match.group(1) if match else None


def load_and_validate(
    long_path: Path = LONG_DATA_PATH,
    wide_path: Path = WIDE_DATA_PATH,
    manifest_path: Path = MANIFEST_PATH,
) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Read Dec 10 class reports and reconcile every maker/fuel value to source TOTALs."""
    for path in (long_path, wide_path, manifest_path):
        if not path.is_file():
            raise FileNotFoundError(f"Required validated source file not found: {path}")

    long_data = pd.read_csv(long_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    wide = pd.read_csv(wide_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    manifest = pd.read_csv(manifest_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")

    for label, frame, required in (
        ("Long dataset", long_data, REQUIRED_LONG_COLUMNS),
        ("Wide dataset", wide, REQUIRED_WIDE_COLUMNS),
        ("Selected-export manifest", manifest, REQUIRED_MANIFEST_COLUMNS),
    ):
        missing = required - set(frame.columns)
        if missing:
            raise ValueError(f"{label} is missing required columns: {sorted(missing)}")
        if frame.empty:
            raise ValueError(f"{label} is empty")

    for frame in (long_data, wide):
        frame["Vehicle_Class"] = _text(frame["Vehicle_Class"]).str.upper()
        frame["Maker"] = _text(frame["Maker"])
        frame["Source_File"] = _text(frame["Source_File"])
    long_data["Fuel_Type"] = _text(long_data["Fuel_Type"]).str.upper()
    long_data["Registrations"] = pd.to_numeric(long_data["Registrations"], errors="coerce")
    wide["TOTAL"] = pd.to_numeric(wide["TOTAL"], errors="coerce")
    manifest["vehicle_class"] = _text(manifest["vehicle_class"]).str.upper()
    manifest["source_file"] = _text(manifest["source_file"])
    for col in ("maker_rows", "reported_registrations_sum", "fuel_columns"):
        manifest[col] = pd.to_numeric(manifest[col], errors="coerce")

    if long_data["Registrations"].isna().any() or (long_data["Registrations"] < 0).any():
        raise ValueError("Long dataset contains blank, invalid, or negative registrations")
    if wide["TOTAL"].isna().any() or (wide["TOTAL"] < 0).any():
        raise ValueError("Wide dataset TOTAL contains blank, invalid, or negative values")
    if long_data[["Vehicle_Class", "Maker", "Fuel_Type", "Source_File"]].eq("").any().any():
        raise ValueError("Long dataset contains a blank class, maker, fuel label, or source file")
    if wide[["Vehicle_Class", "Maker", "Source_File"]].eq("").any().any():
        raise ValueError("Wide dataset contains a blank class, maker, or source file")
    if long_data.duplicated(["Vehicle_Class", "Maker", "Fuel_Type"]).any():
        raise ValueError("Duplicate Vehicle_Class + Maker + Fuel_Type rows found")
    if wide.duplicated(["Vehicle_Class", "Maker"]).any():
        raise ValueError("Duplicate Vehicle_Class + Maker rows found")

    actual_classes = set(wide["Vehicle_Class"])
    if actual_classes != set(NATIVE_CLASSES):
        raise ValueError(
            f"Expected the 17 Dec 10 native classes; missing={sorted(set(NATIVE_CLASSES)-actual_classes)}, "
            f"unexpected={sorted(actual_classes-set(NATIVE_CLASSES))}"
        )
    if set(long_data["Vehicle_Class"]) != actual_classes:
        raise ValueError("Long and wide datasets contain different vehicle classes")
    if set(manifest["vehicle_class"]) != actual_classes or len(manifest) != len(NATIVE_CLASSES):
        raise ValueError("Manifest does not contain exactly one selected export for each of the 17 classes")
    if manifest["vehicle_class"].duplicated().any() or manifest["source_file"].duplicated().any():
        raise ValueError("Manifest must contain one unique selected export per native class")

    valid_flags = manifest["row_totals_validated"].astype(str).str.strip().str.casefold().isin(
        {"true", "1", "yes"}
    )
    if not valid_flags.all():
        raise ValueError("Manifest contains a class without validated row totals")

    manifest_by_class = manifest.set_index("vehicle_class")
    wide_source_by_class = wide.groupby("Vehicle_Class")["Source_File"].agg(lambda x: set(x))
    long_source_by_class = long_data.groupby("Vehicle_Class")["Source_File"].agg(lambda x: set(x))
    fuel_columns = [c for c in wide.columns if c not in {"Vehicle_Class", "Maker", "TOTAL", "Source_File"}]
    if len(fuel_columns) != 37:
        raise ValueError(f"Expected 37 source fuel columns; found {len(fuel_columns)}")
    for col in fuel_columns:
        wide[col] = pd.to_numeric(wide[col], errors="coerce")
    if wide[fuel_columns].isna().any().any() or (wide[fuel_columns] < 0).any().any():
        raise ValueError("Wide dataset fuel values contain invalid or negative registrations")
    if not wide[fuel_columns].sum(axis=1).equals(wide["TOTAL"]):
        # Use explicit value comparison to avoid pandas index/dtype representation quirks.
        if not (wide[fuel_columns].sum(axis=1).astype("int64") == wide["TOTAL"].astype("int64")).all():
            raise ValueError("At least one maker row's fuel sum does not match its source TOTAL")

    # Independently reconcile every long-format class/maker/fuel value to the wide source.
    wide_long = wide.melt(
        id_vars=["Vehicle_Class", "Maker", "Source_File"],
        value_vars=fuel_columns,
        var_name="Fuel_Type",
        value_name="Wide_Registrations",
    )
    wide_long["Fuel_Type"] = wide_long["Fuel_Type"].str.upper()
    long_data["Registrations"] = long_data["Registrations"].astype("int64")
    wide_long["Wide_Registrations"] = wide_long["Wide_Registrations"].astype("int64")
    compare = long_data.merge(
        wide_long,
        on=["Vehicle_Class", "Maker", "Fuel_Type", "Source_File"],
        how="outer",
        indicator=True,
        validate="one_to_one",
    )
    if not compare["_merge"].eq("both").all():
        raise ValueError("Long and wide datasets do not contain the same maker/fuel source rows")
    if not (compare["Registrations"] == compare["Wide_Registrations"]).all():
        raise ValueError("Long and wide datasets disagree on one or more maker/fuel registrations")

    for row in manifest.itertuples(index=False):
        vehicle_class = row.vehicle_class
        source_name = row.source_file
        if _capture_date(source_name) != EXPECTED_CAPTURE_DATE:
            raise ValueError(f"{vehicle_class} manifest source is not a Dec 10 capture: {source_name}")
        if wide_source_by_class[vehicle_class] != {source_name} or long_source_by_class[vehicle_class] != {source_name}:
            raise ValueError(f"Dataset source filename does not match manifest for {vehicle_class}")
        class_wide = wide[wide["Vehicle_Class"] == vehicle_class]
        if len(class_wide) != int(row.maker_rows):
            raise ValueError(f"Maker row count does not match manifest for {vehicle_class}")
        if int(class_wide["TOTAL"].sum()) != int(row.reported_registrations_sum):
            raise ValueError(f"Source TOTAL does not match manifest for {vehicle_class}")
        if len(fuel_columns) != int(row.fuel_columns):
            raise ValueError(f"Fuel column count does not match manifest for {vehicle_class}")

    missing_ev = set(EV_FUEL_LABELS) - set(long_data["Fuel_Type"])
    if missing_ev:
        raise ValueError(f"Required EV labels are missing: {sorted(missing_ev)}")

    metadata = {
        "capture_date": "2026-12-10",
        "long_dataset": str(long_path.relative_to(ROOT)),
        "wide_dataset": str(wide_path.relative_to(ROOT)),
        "manifest": str(manifest_path.relative_to(ROOT)),
        "classes": len(actual_classes),
        "fuel_columns": len(fuel_columns),
        "manifest_reconciliations": len(manifest),
        "ev_fuel_labels": list(EV_FUEL_LABELS),
        "scope_warning": (
            "Class identity comes from collection logs, filenames and manifests; "
            "it is not independently embedded in the raw VAHAN workbook."
        ),
    }
    return long_data, wide, metadata


def analyze_class(long_data: pd.DataFrame, wide: pd.DataFrame, vehicle_class: str) -> dict:
    """Analyze one exact native source class using each maker's source TOTAL denominator."""
    key = str(vehicle_class).strip().upper()
    if key not in NATIVE_CLASSES:
        raise ValueError(f"Unsupported native source class: {vehicle_class!r}")

    class_wide = wide[wide["Vehicle_Class"] == key][["Maker", "TOTAL"]].copy()
    class_long = long_data[long_data["Vehicle_Class"] == key]
    if class_wide.empty or class_long.empty:
        raise ValueError(f"Data unavailable for native source class {key}")

    class_wide["TOTAL"] = class_wide["TOTAL"].astype("int64")
    ev_rows = class_long[class_long["Fuel_Type"].isin(EV_FUEL_LABELS)]
    fuel_by_maker = ev_rows.pivot_table(
        index="Maker", columns="Fuel_Type", values="Registrations",
        aggfunc="sum", fill_value=0,
    )
    manufacturers = class_wide.set_index("Maker").join(fuel_by_maker, how="left").fillna(0)
    for label in EV_FUEL_LABELS:
        if label not in manufacturers.columns:
            manufacturers[label] = 0
        manufacturers[label] = manufacturers[label].astype("int64")
    manufacturers = manufacturers.rename(columns={
        "TOTAL": "Total_Registrations",
        "PURE EV": "PURE_EV_Registrations",
        "ELECTRIC(BOV)": "ELECTRIC_BOV_Registrations",
    })
    manufacturers["EV_Registrations"] = (
        manufacturers["PURE_EV_Registrations"] + manufacturers["ELECTRIC_BOV_Registrations"]
    )
    if (manufacturers["EV_Registrations"] > manufacturers["Total_Registrations"]).any():
        raise ValueError(f"EV registrations exceed source TOTAL for {key}")

    total_regs = int(manufacturers["Total_Registrations"].sum())
    pure_total = int(manufacturers["PURE_EV_Registrations"].sum())
    bov_total = int(manufacturers["ELECTRIC_BOV_Registrations"].sum())
    ev_total = pure_total + bov_total
    manufacturers["EV_Market_Share_Pct"] = (
        manufacturers["EV_Registrations"].div(ev_total).mul(100) if ev_total else pd.NA
    )
    manufacturers["Manufacturer_EV_Penetration_Pct"] = (
        manufacturers["EV_Registrations"]
        .div(manufacturers["Total_Registrations"].where(manufacturers["Total_Registrations"] != 0))
        .mul(100)
    )
    manufacturers = manufacturers.reset_index().sort_values(
        ["EV_Registrations", "Maker"], ascending=[False, True], kind="stable"
    ).reset_index(drop=True)

    if int(manufacturers["Total_Registrations"].sum()) != total_regs:
        raise AssertionError(f"Manufacturer source TOTALs do not reconcile for {key}")
    if int(manufacturers["PURE_EV_Registrations"].sum()) != pure_total:
        raise AssertionError(f"PURE EV total does not reconcile for {key}")
    if int(manufacturers["ELECTRIC_BOV_Registrations"].sum()) != bov_total:
        raise AssertionError(f"ELECTRIC(BOV) total does not reconcile for {key}")
    if ev_total and abs(float(manufacturers["EV_Market_Share_Pct"].sum()) - 100.0) > 0.01:
        raise AssertionError(f"Manufacturer EV market shares do not sum to 100% for {key}")

    class_source = wide.loc[wide["Vehicle_Class"] == key, "Source_File"].iloc[0]
    return {
        "vehicle_class": key,
        "source_file": class_source,
        "category_total_registrations": total_regs,
        "pure_ev_registrations": pure_total,
        "electric_bov_registrations": bov_total,
        "ev_registrations": ev_total,
        "category_ev_penetration_pct": (ev_total / total_regs * 100) if total_regs else None,
        "manufacturer_count": int(len(manufacturers)),
        "manufacturers_with_ev": int((manufacturers["EV_Registrations"] > 0).sum()),
        "ev_market_shares_sum_pct": (
            float(manufacturers["EV_Market_Share_Pct"].fillna(0).sum()) if ev_total else None
        ),
        "rankings_available": ev_total > 0,
        "rows": manufacturers,
    }


def _pct(value) -> str:
    return "N/A" if pd.isna(value) else f"{float(value):.2f}%"


def _manufacturer_penetration_pct(value) -> str:
    """Keep near-100% values distinguishable while avoiding unnecessary zeroes."""
    if pd.isna(value):
        return "N/A"
    rendered = f"{float(value):.4f}".rstrip("0").rstrip(".")
    whole, _, fraction = rendered.partition(".")
    fraction = fraction.ljust(2, "0")
    return f"{whole}.{fraction}%"


def print_result(result: dict, top: int) -> None:
    print(f"\n{result['vehicle_class']}")
    print(f"Source file: {result['source_file']}")
    print(
        f"Total registrations: {result['category_total_registrations']:,} | "
        f"PURE EV: {result['pure_ev_registrations']:,} | "
        f"ELECTRIC(BOV): {result['electric_bov_registrations']:,} | "
        f"Combined EV: {result['ev_registrations']:,} | "
        f"EV penetration: {_pct(result['category_ev_penetration_pct'])}"
    )
    print(
        f"Manufacturers: {result['manufacturer_count']:,} | "
        f"with EV registrations: {result['manufacturers_with_ev']:,}"
    )
    if not result["rankings_available"]:
        print("No EV registrations in this source class; EV rankings and EV market shares are unavailable.")
        return

    print(
        "Rank | Manufacturer | Total registrations | PURE EV | ELECTRIC(BOV) | "
        "Combined EV | Share of class EVs | Manufacturer EV penetration"
    )
    ranked = result["rows"][result["rows"]["EV_Registrations"] > 0]
    rows = ranked if top == 0 else ranked.head(top)
    for rank, row in enumerate(rows.itertuples(index=False), start=1):
        print(
            f"{rank:>4} | {row.Maker} | {int(row.Total_Registrations):,} | "
            f"{int(row.PURE_EV_Registrations):,} | {int(row.ELECTRIC_BOV_Registrations):,} | "
            f"{int(row.EV_Registrations):,} | {_pct(row.EV_Market_Share_Pct)} | "
            f"{_manufacturer_penetration_pct(row.Manufacturer_EV_Penetration_Pct)}"
        )
    if len(ranked) < 5:
        print(f"Only {len(ranked)} manufacturers have EV registrations; showing all qualifying manufacturers.")
    elif top and len(ranked) > top:
        print(f"Showing top {top} of {len(ranked):,} manufacturers with EV registrations; use --top 0 to display all.")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Analyze manufacturer EV registrations by exact Dec 10 VAHAN source class"
    )
    parser.add_argument(
        "--class", dest="vehicle_class", choices=NATIVE_CLASSES,
        help="Analyze one exact native VAHAN source class; default analyzes all 17",
    )
    parser.add_argument(
        "--top", type=int, default=10,
        help="Ranked EV manufacturers to print per class (0 prints all qualifying makers; default 10)",
    )
    args = parser.parse_args()
    if args.top < 0:
        parser.error("--top must be zero or greater")

    long_data, wide, metadata = load_and_validate()
    print("Source validation: PASS")
    print(
        f"Capture date: {metadata['capture_date']} | classes: {metadata['classes']} | "
        f"fuel columns per class: {metadata['fuel_columns']} | "
        f"manifest reconciliations: {metadata['manifest_reconciliations']}/17"
    )
    print("EV definition: PURE EV + ELECTRIC(BOV); all other fuel labels excluded from EV count.")
    print("Denominator: each manufacturer's VAHAN TOTAL column, used once.")
    print("DATA SCOPE / PROVENANCE WARNING: " + metadata["scope_warning"])

    classes = [args.vehicle_class] if args.vehicle_class else NATIVE_CLASSES
    for vehicle_class in classes:
        print_result(analyze_class(long_data, wide, vehicle_class), args.top)


if __name__ == "__main__":
    main()

