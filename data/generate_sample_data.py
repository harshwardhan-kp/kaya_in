"""Builds the SYNTHETIC CSV/JSON sample data used by the demo.

Everything here is invented for testing: vendors, products, dates and numbers are
fictional and are NOT real market data. Randomness is seeded so the files are
reproducible. Run:  python data/generate_sample_data.py
Real deployments replace these files with the buyer's own purchase history,
schedule and vendor records; the specialists contain no built-in answers.
"""
import csv, json, random
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).parent
rnd = random.Random(20261206)


def w_csv(path, header, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(header)
        wr.writerows(rows)


def lead_history(path, specs):
    """specs: category -> (vendors, base_weeks, trend_weeks_per_year, noise_weeks)"""
    rows = []
    for cat, (vendors, base, trend, noise) in specs.items():
        for _ in range(36):
            order = date(2024, 1, 1) + timedelta(days=rnd.randint(0, 1000))
            years_in = (order - date(2024, 1, 1)).days / 365
            v, vbias = rnd.choice(vendors)
            weeks = max(6, base + trend * years_in + vbias + rnd.gauss(0, noise))
            rows.append([cat, v, order.isoformat(), (order + timedelta(days=round(weeks * 7))).isoformat()])
    rows.sort(key=lambda r: r[2])
    w_csv(path, ["category", "vendor", "order_date", "delivery_date"], rows)


def vendor_history(path, vendors):
    """vendors: name -> (n, mean_slip_days, sd)"""
    rows = []
    k = 0
    for v, (n, mean, sd) in vendors.items():
        for _ in range(n):
            k += 1
            promised = date(2025, 1, 1) + timedelta(days=rnd.randint(0, 650))
            slip = round(rnd.gauss(mean, sd))
            rows.append([v, f"H-{k:03d}", promised.isoformat(), (promised + timedelta(days=slip)).isoformat()])
    w_csv(path, ["vendor", "po_id", "promised", "actual"], rows)


# ---------------- alpha: 480 V switchboard package for a data center
A = ROOT / "alpha"
lead_history(A / "lead_history.csv", {
    "switchboard": ([("Voltara", 2), ("Northgrid", -3), ("Calder", -5), ("Helio", 0)], 33, 4.0, 3.5),
    "transformer": ([("Helio", 3), ("Ironwood", -2)], 48, 6.0, 5),
})
vendor_history(A / "vendor_history.csv", {
    "Voltara": (12, 18, 14), "Northgrid": (9, 4, 7), "Calder": (10, 2, 6),
    "Helio Transformers": (14, 24, 16), "Ironwood Generators": (11, 9, 10),
    "Polar Chill": (8, 6, 9), "Sentinel UPS": (3, 5, 4),
})
w_csv(A / "pos.csv", ["po_id", "item", "vendor", "promised_delivery", "status", "transit_days", "last_update"], [
    ["PO-1001", "2500 kVA padmount transformer T1", "Helio Transformers", "2027-06-10", "open", "9", "2026-09-18"],
    ["PO-1002", "2500 kVA padmount transformer T2", "Helio Transformers", "2027-07-01", "open", "9", "2026-11-28"],
    ["PO-1003", "2 MW diesel generator G1", "Ironwood Generators", "2027-05-20", "open", "6", "2026-10-30"],
    ["PO-1004", "1200 kW UPS module set", "Sentinel UPS", "2027-07-15", "shipped", "4", "2026-12-01"],
    ["PO-1005", "Air-cooled chiller CH-1", "Polar Chill", "2027-06-25", "open", "5", "2026-11-12"],
])
w_csv(A / "schedule.csv", ["task_id", "name", "need_on_site", "po_id"], [
    ["T-210", "Set transformer T1", "2027-06-01", "PO-1001"],
    ["T-215", "Set transformer T2", "2027-06-20", "PO-1002"],
    ["T-230", "Set generator G1", "2027-06-15", "PO-1003"],
    ["T-250", "Install UPS room equipment", "2027-07-30", "PO-1004"],
    ["T-270", "Set chiller CH-1", "2027-07-10", "PO-1005"],
])
w_csv(A / "catalog.csv", [
    "manufacturer", "model", "System voltage", "Main bus ampacity", "Short-circuit withstand rating", "Frequency",
    "Enclosure type", "Bus material", "Listing", "Revenue metering", "Communications", "Delivery time", "Warranty"], [
    ["Arcwell", "AW-3000T", "480 V", "3000 A", "65 kA", "60 Hz", "NEMA 3R", "tin-plated copper", "UL 891", "ANSI C12.20 Class 0.2", "Modbus TCP", "30 weeks", "24 months"],
    ["Brightline", "BL-S32", "480 V", "3200 A", "100 kA", "60 Hz", "NEMA 3R", "tin-plated copper", "UL 891", "ANSI C12.20 Class 0.2", "Modbus TCP", "36 weeks", "36 months"],
    ["Cobalt Gear", "CG-3000", "480 V", "3000 A", "65 kA", "60 Hz", "NEMA 1", "tin-plated copper", "UL 891", "ANSI C12.20 Class 0.2", "Modbus TCP", "28 weeks", "24 months"],
    ["Delmar", "DM-2500", "480 V", "2500 A", "65 kA", "60 Hz", "NEMA 3R", "tin-plated copper", "UL 891", "ANSI C12.20 Class 0.2", "Modbus TCP", "26 weeks", "24 months"],
    ["Everfield", "EF-3000S", "480 V", "3000 A", "65 kA", "60 Hz", "NEMA 3R", "silver-plated copper", "UL 891", "ANSI C12.20 Class 0.2", "Modbus TCP", "52 weeks", "24 months"],
    ["Fenwick", "FW-3000", "480 V", "3000 A", "65 kA", "60 Hz", "NEMA 3R", "tin-plated copper", "UL 891", "", "Modbus TCP", "32 weeks", "24 months"],
])
for name, d in {
    "Voltara": {"vendor": "Voltara",
        "license": {"value": {"number": "EC-48812", "expiry": "2027-08-31"}, "source": {"doc": "state_license_lookup.pdf", "locator": "page 1", "quote": "EC-48812 Active, expires 08/31/2027"}},
        "emr": {"value": 1.05, "year": 2025, "source": {"doc": "insurer_letter_2025.pdf", "locator": "page 1", "quote": "Experience modification rate 1.05"}},
        "insurance": {"value": {"general_liability_usd": 5000000}, "source": {"doc": "coi_voltara.pdf", "locator": "page 1", "quote": "General liability each occurrence 5,000,000"}},
        "years_in_business": {"value": 21, "source": {"doc": "company_profile.pdf", "locator": "page 2", "quote": "Founded 2005"}},
        "litigation": {"value": [], "source": {"doc": "court_search_2026-11-18.txt", "locator": "line 1", "quote": "No cases found"}}},
    "Northgrid": {"vendor": "Northgrid",
        "license": {"value": {"number": "EC-30291", "expiry": "2027-03-15"}, "source": {"doc": "state_license_lookup.pdf", "locator": "page 1", "quote": "EC-30291 Active, expires 03/15/2027"}},
        "emr": {"value": 0.88, "year": 2025, "source": {"doc": "insurer_letter_2025.pdf", "locator": "page 1", "quote": "EMR 0.88"}},
        "insurance": {"value": {"general_liability_usd": 3000000}, "source": {"doc": "coi_northgrid.pdf", "locator": "page 1", "quote": "GL 3,000,000"}},
        "years_in_business": {"value": 9, "source": {"doc": "company_profile.pdf", "locator": "page 1", "quote": "Since 2017"}},
        "current_ratio": {"value": 1.4, "source": {"doc": "financials_2025.pdf", "locator": "page 3", "quote": "Current ratio 1.4"}},
        "litigation": {"value": [{"case": "Supplier payment dispute 2026", "status": "open"}], "source": {"doc": "court_search_2026-11-18.txt", "locator": "line 4", "quote": "Open: supplier payment dispute"}}},
    "Calder": {"vendor": "Calder",
        "license": {"value": {"number": "EC-77120", "expiry": "2028-01-31"}, "source": {"doc": "state_license_lookup.pdf", "locator": "page 1", "quote": "EC-77120 Active, expires 01/31/2028"}},
        "emr": {"value": 0.79, "year": 2025, "source": {"doc": "insurer_letter_2025.pdf", "locator": "page 1", "quote": "EMR 0.79"}},
        "insurance": {"value": {"general_liability_usd": 10000000}, "source": {"doc": "coi_calder.pdf", "locator": "page 1", "quote": "GL 10,000,000"}},
        "years_in_business": {"value": 34, "source": {"doc": "company_profile.pdf", "locator": "page 1", "quote": "Established 1992"}},
        "current_ratio": {"value": 2.1, "source": {"doc": "financials_2025.pdf", "locator": "page 2", "quote": "Current ratio 2.1"}},
        "litigation": {"value": [], "source": {"doc": "court_search_2026-11-18.txt", "locator": "line 1", "quote": "No cases found"}}},
}.items():
    (A / "vendors" / f"{name}.json").write_text(json.dumps(d, indent=2))
(A / "project.json").write_text(json.dumps({
    "name": "Project Alpha, 480 V switchboard package (synthetic)",
    "goal": "Get the 480 V switchgear package for Project Alpha ordered by 2026-12-14 within budget, delivered by 2027-09-15",
    "decision_date": "2026-12-07", "as_of": "2026-12-07", "need_by": "2027-09-15", "budget": 560000,
    "category": "switchboard", "spec": "spec_26_13_00.txt",
    "task_for_award": {"task_id": "T-310", "name": "Set main switchboard", "need_on_site": "2027-09-15", "po_id": "PO-NEW"},
    "scope": [
        {"id": "S1", "description": "Main switchboard assembly", "keywords": ["main", "switchboard", "assembly"]},
        {"id": "S2", "description": "Metering and monitoring package"},
        {"id": "S3", "description": "Factory witness testing"},
        {"id": "S4", "description": "Freight to site"},
        {"id": "S5", "description": "Site commissioning"},
        {"id": "S6", "description": "Spare parts kit"},
        {"id": "S7", "description": "Operator training"},
    ],
}, indent=2))

# ---------------- bravo: a different package (generator set) to show nothing is hard-coded
B = ROOT / "bravo"
lead_history(B / "lead_history.csv", {"generator": ([("Ironwood", 4), ("Meridian", -3), ("Sable", 0)], 37, 1.5, 3)})
vendor_history(B / "vendor_history.csv", {"Ironwood": (11, 21, 13), "Meridian": (10, 3, 6), "Sable": (6, 8, 9)})
w_csv(B / "pos.csv", ["po_id", "item", "vendor", "promised_delivery", "status", "transit_days", "last_update"], [
    ["PO-2001", "Fuel polishing skid", "Sable", "2027-05-01", "open", "5", "2026-11-20"],
    ["PO-2002", "Paralleling switchgear", "Ironwood", "2027-06-05", "open", "7", "2026-10-02"],
])
w_csv(B / "schedule.csv", ["task_id", "name", "need_on_site", "po_id"], [
    ["G-10", "Set fuel polishing skid", "2027-05-20", "PO-2001"],
    ["G-20", "Set paralleling gear", "2027-06-10", "PO-2002"],
])
w_csv(B / "catalog.csv", ["manufacturer", "model", "Prime power rating", "Voltage", "Fuel tank runtime", "Emissions", "Sound level", "Delivery time", "Warranty"], [
    ["Meridian", "M-500P", "500 kW", "480 V", "24 hours", "EPA Tier 4 Final", "70 dBA", "38 weeks", "36 months"],
    ["Sable", "S-480", "480 kW", "480 V", "24 hours", "EPA Tier 4 Final", "74 dBA", "30 weeks", "24 months"],
    ["Ironwood", "IW-520", "520 kW", "480 V", "18 hours", "EPA Tier 2", "78 dBA", "40 weeks", "24 months"],
])
for name, d in {
    "Meridian": {"vendor": "Meridian",
        "license": {"value": {"number": "GC-5521", "expiry": "2026-12-31"}, "source": {"doc": "license_lookup.pdf", "locator": "page 1", "quote": "GC-5521 expires 12/31/2026"}},
        "emr": {"value": 0.95, "year": 2025, "source": {"doc": "insurer_letter.pdf", "locator": "page 1", "quote": "EMR 0.95"}},
        "insurance": {"value": {"general_liability_usd": 4000000}, "source": {"doc": "coi.pdf", "locator": "page 1", "quote": "GL 4,000,000"}},
        "years_in_business": {"value": 12, "source": {"doc": "profile.pdf", "locator": "page 1", "quote": "Since 2014"}},
        "current_ratio": {"value": 1.8, "source": {"doc": "fin.pdf", "locator": "page 1", "quote": "1.8"}},
        "litigation": {"value": [], "source": {"doc": "court.txt", "locator": "line 1", "quote": "none"}}},
    "Sable": {"vendor": "Sable",
        "license": {"value": {"number": "GC-9012", "expiry": "2027-10-31"}, "source": {"doc": "license_lookup.pdf", "locator": "page 2", "quote": "GC-9012 expires 10/31/2027"}},
        "emr": {"value": 1.4, "year": 2025, "source": {"doc": "insurer_letter.pdf", "locator": "page 2", "quote": "EMR 1.40"}},
        "insurance": {"value": {"general_liability_usd": 2000000}, "source": {"doc": "coi.pdf", "locator": "page 2", "quote": "GL 2,000,000"}},
        "years_in_business": {"value": 7, "source": {"doc": "profile.pdf", "locator": "page 2", "quote": "Since 2019"}},
        "current_ratio": {"value": 1.3, "source": {"doc": "fin.pdf", "locator": "page 2", "quote": "1.3"}},
        "litigation": {"value": [], "source": {"doc": "court.txt", "locator": "line 2", "quote": "none"}}},
}.items():
    (B / "vendors" / f"{name}.json").write_text(json.dumps(d, indent=2))
(B / "project.json").write_text(json.dumps({
    "name": "Project Bravo, 500 kW generator set (synthetic)",
    "goal": "Award the 500 kW standby generator set before 2026-12-12, delivered by 2027-10-01",
    "decision_date": "2026-12-07", "as_of": "2026-12-07", "need_by": "2027-10-01", "budget": 400000,
    "category": "generator", "spec": "spec_generator.txt",
    "task_for_award": {"task_id": "G-30", "name": "Set generator", "need_on_site": "2027-10-01", "po_id": "PO-NEW"},
    "scope": [
        {"id": "G1", "description": "Generator set 500 kW", "keywords": ["generator", "500"]},
        {"id": "G2", "description": "Sound attenuated enclosure"},
        {"id": "G3", "description": "Fuel tank 24 hour"},
        {"id": "G4", "description": "Freight to site"},
        {"id": "G5", "description": "Startup and commissioning"},
    ],
}, indent=2))
print("sample data written")
