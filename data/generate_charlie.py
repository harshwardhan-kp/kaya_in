"""Builds data/charlie: a SYNTHETIC non-electrical example (250 clinical laptops) to show the
specialists are not tied to switchgear. Vendors, products, dates and prices are invented. Seeded.
The spec, bids, submittals and vendor dossiers in data/charlie were written by hand and are static.
Run:  python data/generate_charlie.py
"""
import csv, json, random
from datetime import date, timedelta
from pathlib import Path

C = Path(__file__).parent / "charlie"
rnd = random.Random(20261207)


def w(path, header, rows):
    with open(path, "w", newline="") as f:
        wr = csv.writer(f); wr.writerow(header); wr.writerows(rows)


rows = []
for _ in range(36):
    order = date(2024, 1, 1) + timedelta(days=rnd.randint(0, 1000))
    v, bias = rnd.choice([("Aster", -1), ("Brisa", 0.5), ("Corvid", 1), ("Dunmore", 0)])
    weeks = max(2, 5.5 + 0.7 * ((order - date(2024, 1, 1)).days / 365) + bias + rnd.gauss(0, 0.9))
    rows.append(["laptop", v, order.isoformat(), (order + timedelta(days=round(weeks * 7))).isoformat()])
rows.sort(key=lambda r: r[2])
w(C / "lead_history.csv", ["category", "vendor", "order_date", "delivery_date"], rows)

rows, k = [], 0
for v, (n, mean, sd) in {"Aster": (11, 3, 5), "Brisa": (10, 6, 6), "Corvid": (9, 2, 4), "Dunmore": (8, 4, 5), "Quillon Networks": (7, 9, 8)}.items():
    for _ in range(n):
        k += 1
        p = date(2025, 1, 1) + timedelta(days=rnd.randint(0, 650))
        rows.append([v, f"H-{k:03d}", p.isoformat(), (p + timedelta(days=round(rnd.gauss(mean, sd)))).isoformat()])
w(C / "vendor_history.csv", ["vendor", "po_id", "promised", "actual"], rows)

w(C / "pos.csv", ["po_id", "item", "vendor", "promised_delivery", "status", "transit_days", "last_update"], [
    ["PO-3001", "48-port network switches, 30 units", "Quillon Networks", "2027-02-15", "open", "5", "2026-11-20"],
    ["PO-3002", "Wi-Fi 6E access points, 120 units", "Quillon Networks", "2027-02-26", "open", "5", "2026-12-02"],
    ["PO-3003", "Charging carts, 20 units", "Dunmore", "2027-03-10", "open", "4", "2026-11-01"],
])
w(C / "schedule.csv", ["task_id", "name", "need_on_site", "po_id"], [
    ["W-110", "Install network switches", "2027-02-20", "PO-3001"],
    ["W-120", "Install access points", "2027-03-05", "PO-3002"],
    ["W-130", "Place charging carts on wards", "2027-03-20", "PO-3003"],
])
w(C / "tasks.csv", ["task_id", "name", "duration_days", "predecessors", "po_id", "start_no_earlier"], [
    ["W-100", "Ward cabling survey and fixes", "30", "", "", "2027-01-15"],
    ["W-110", "Install network switches", "10", "W-100", "PO-3001", ""],
    ["W-120", "Install access points", "12", "W-110", "PO-3002", ""],
    ["W-130", "Place charging carts on wards", "5", "W-100", "PO-3003", ""],
    ["W-310", "Image, tag and stage laptops", "15", "", "PO-NEW", ""],
    ["W-320", "Ward-by-ward laptop rollout", "20", "W-310;W-120;W-130", "", ""],
    ["W-500", "Go-live", "0", "W-320", "", ""],
])
cols = ["manufacturer", "model", "Display size", "Memory", "Storage capacity", "Battery life", "Weight", "Processor cores", "Operating system", "Wireless", "Warranty", "Delivery time"]
w(C / "catalog.csv", cols, [
    ["Dunmore", "DM-14R", "14 in", "16 GB", "512 GB", "10 hours", "1.4 kg", "8", "Windows 11 Pro", "Wi-Fi 6E", "36 months", "6 weeks"],
    ["Elmstead", "EL-14", "14 in", "16 GB", "256 GB", "11 hours", "1.3 kg", "8", "Windows 11 Pro", "Wi-Fi 6E", "36 months", "4 weeks"],
    ["Farrow", "FR-15", "15.6 in", "16 GB", "512 GB", "9 hours", "1.9 kg", "8", "Windows 11 Pro", "Wi-Fi 6E", "36 months", "5 weeks"],
    ["Garnet", "GT-14X", "14 in", "32 GB", "1 TB", "13 hours", "1.45 kg", "12", "Windows 11 Pro", "Wi-Fi 6E", "36 months", "9 weeks"],
])
(C / "project.json").write_text(json.dumps({
    "name": "Project Charlie, 250 clinical laptops (synthetic)",
    "goal": "Order 250 clinical laptops by 2026-12-14 within budget, delivered by 2027-03-15",
    "decision_date": "2026-12-07", "as_of": "2026-12-07", "need_by": "2027-03-15", "budget": 400000,
    "category": "laptop", "spec": "spec_laptops.txt",
    "task_for_award": {"task_id": "W-310", "name": "Image, tag and stage laptops", "need_on_site": "2027-03-15", "po_id": "PO-NEW"},
    "scope": [
        {"id": "L1", "description": "Clinical laptops 250 units", "keywords": ["laptop", "250"]},
        {"id": "L2", "description": "Docking stations", "keywords": ["docking"]},
        {"id": "L3", "description": "Imaging and asset tagging", "keywords": ["imaging", "tagging"]},
        {"id": "L4", "description": "Freight to site"},
        {"id": "L5", "description": "On-site warranty service", "keywords": ["warranty", "service"]},
        {"id": "L6", "description": "Spare units", "keywords": ["spare"]},
    ]}, indent=2))
