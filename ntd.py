"""BFT-only NTD acquisition and metric calculations."""
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import math
import pandas as pd

NTD_ID = "00018"
BASE = "https://data.transportation.gov/resource/"
DATASETS = {
    "metrics": ("ekg5-frzt", "ntd_id", "Annual Metrics (2022–2025)"),
    "profile": ("jm7a-9hsy", "ntd_id", "Reporter Agency Information (2025)"),
    "service": ("4fir-qbim", "_5_digit_ntd_id", "Service by Mode"),
    "expenses": ("dkxx-zjd6", "ntd_id", "Operating Expenses by Function"),
    "maintenance": ("isnd-pat7", "ntd_id", "Vehicle Maintenance (2025)"),
}
SNAPSHOT = Path(__file__).parent / "data" / "bft_snapshot.json"
KEY = ["report_year", "mode", "type_of_service"]
RAW = {
    "unlinked_passenger_trips": "Boardings",
    "vehicle_revenue_hours": "Revenue hours",
    "vehicle_revenue_miles": "Revenue miles",
    "passenger_miles": "Passenger miles",
    "total_operating_expenses": "Operating expenses ($)",
    "fare_revenues_earned": "Fare revenue ($)",
    "mode_voms": "Peak vehicles (mode VOMS)",
}
FLAGS = {
    "unlinked_passenger_trips": "unlinked_passenger_trips_1",
    "vehicle_revenue_hours": "vehicle_revenue_hours_1",
    "vehicle_revenue_miles": "vehicle_revenue_miles_1",
    "passenger_miles": "passenger_miles_questionable",
    "total_operating_expenses": "total_operating_expenses_1",
    "fare_revenues_earned": "fare_revenues_earned_1",
}
RATIOS = {
    "Boardings / revenue hour": ("Boardings", "Revenue hours", 1),
    "Boardings / revenue mile": ("Boardings", "Revenue miles", 1),
    "Passenger miles / revenue mile": ("Passenger miles", "Revenue miles", 1),
    "Cost / boarding ($)": ("Operating expenses ($)", "Boardings", 1),
    "Cost / revenue hour ($)": ("Operating expenses ($)", "Revenue hours", 1),
    "Cost / revenue mile ($)": ("Operating expenses ($)", "Revenue miles", 1),
    "Cost / passenger mile ($)": ("Operating expenses ($)", "Passenger miles", 1),
    "Fare / boarding ($)": ("Fare revenue ($)", "Boardings", 1),
    "Farebox recovery (%)": ("Fare revenue ($)", "Operating expenses ($)", 100),
    "Average trip length (mi)": ("Passenger miles", "Boardings", 1),
    "Revenue speed (mph)": ("Revenue miles", "Revenue hours", 1),
    "Revenue hours / peak vehicle": ("Revenue hours", "Peak vehicles (mode VOMS)", 1),
}
MODE_NAMES = {"MB": "Bus", "DR": "Demand response", "VP": "Vanpool"}
TOS_NAMES = {"DO": "Directly operated", "PT": "Purchased transportation"}

def fetch(key):
    dataset, id_field, _ = DATASETS[key]
    rows = []
    while True:
        query = urlencode({"$where": f"{id_field}='{NTD_ID}'", "$limit": 1000,
                           "$offset": len(rows), "$order": ":id"})
        url = f"{BASE}{dataset}.json?{query}"
        with urlopen(Request(url, headers={"User-Agent": "BFT-NTD-Benchmarking/1.0"}), timeout=20) as response:
            batch = json.load(response)
        if not isinstance(batch, list) or any(str(r.get(id_field, "")).zfill(5) != NTD_ID for r in batch):
            raise ValueError("Unexpected API response or non-BFT record")
        rows.extend(batch)
        if len(batch) < 1000:
            break
        if len(rows) >= 100000:
            raise ValueError("Unexpectedly large BFT response")
    if not rows:
        raise ValueError("No BFT records returned")
    return {"retrieved_at": datetime.now(timezone.utc).isoformat(), "rows": rows}

def read_snapshot():
    return json.loads(SNAPSHOT.read_text(encoding="utf-8")) if SNAPSHOT.exists() else {}

def questionable(value):
    return str(value).strip().lower() not in {"", "none", "nan", "<na>", "false", "0", "n", "no"}

def prepare_metrics(rows, exclude_flags=False):
    frame = pd.DataFrame(rows)
    required = ["ntd_id", *KEY, *RAW]
    missing = set(required) - set(frame)
    if missing:
        raise ValueError(f"Missing Annual Metrics fields: {sorted(missing)}")
    if not frame["ntd_id"].astype(str).str.zfill(5).eq(NTD_ID).all():
        raise ValueError("Non-BFT annual record")
    frame["report_year"] = pd.to_numeric(frame["report_year"], errors="raise").astype(int)
    if frame[KEY].isna().any().any() or frame.duplicated(KEY).any():
        raise ValueError("Missing or duplicate annual grain: year / mode / service type")
    for raw, label in RAW.items():
        frame[label] = pd.to_numeric(frame[raw], errors="coerce")
        flag = FLAGS.get(raw)
        if exclude_flags and flag in frame:
            frame.loc[frame[flag].map(questionable), label] = float("nan")
    frame["Service"] = frame["mode"].map(lambda x: MODE_NAMES.get(x, x)) + " · " + frame["type_of_service"].map(lambda x: TOS_NAMES.get(x, x))
    return frame.sort_values(KEY).reset_index(drop=True)

def calculate_ratios(frame):
    result = frame.copy()
    for label, (num, den, scale) in RATIOS.items():
        result[label] = result[num].div(result[den].where(result[den] > 0)) * scale
    return result

def summarize(frame, group):
    # Strict completeness: missing component never silently becomes zero or a partial total.
    raw_labels = list(RAW.values())
    result = frame.groupby(group, dropna=False)[raw_labels].agg(lambda s: s.sum(min_count=len(s))).reset_index()
    return calculate_ratios(result)

def quality_table(frame):
    rows = []
    for raw, label in RAW.items():
        flag = FLAGS.get(raw)
        rows.append({"Measure":label, "Missing / invalid": int(frame[label].isna().sum()),
                     "Questionable records": int(frame[flag].map(questionable).sum()) if flag in frame else 0,
                     "Flag field": flag or "Not supplied for this measure"})
    return pd.DataFrame(rows)
