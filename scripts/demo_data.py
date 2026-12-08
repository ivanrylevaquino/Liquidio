#!/usr/bin/env python3
"""
Load demonstration data into a running Liquidio through its API (same rules, balances and
activity log as real use). Everything goes under project DEMO-2026-01 with two demo accounts,
demo_encoder (ENCODER) and demo_approver (APPROVER). Vendors are fictional and every receipt
image is stamped "SAMPLE - DEMO DATA".

The encoding and report-preparation start times are back-dated to give the KPI screen numbers
to show. They are SIMULATED: never report them as evaluation results (REQ-406). Filter the
Evaluation screen by your real projects, or remove the demo project before evaluating.

    LIQUIDIO_ADMIN_USER=testadmin LIQUIDIO_ADMIN_PASSWORD=... \\
        .venv/bin/python scripts/demo_data.py --base https://liquidio.onrender.com [--no-receipts]
"""
import argparse
import io
import os
import secrets
import sys
from datetime import datetime, timedelta, timezone

import httpx
from PIL import Image, ImageDraw, ImageFont

PROJECT = {
    "project_code": "DEMO-2026-01",
    "title": "Smart Water Quality Monitoring for Cebu Rivers (Demo)",
    "funding_agency": "DOST",
    "start_date": "2026-01-05",
    "end_date": "2026-12-31",
    "total_dost_budget": "500000.00",
    "total_citu_budget": "150000.00",
}
LINE_ITEMS = [
    ("MOOE-01", "Supplies and Materials", "60000.00", "20000.00"),
    ("MOOE-02", "Travelling Expenses", "40000.00", "15000.00"),
    ("MOOE-03", "Utilities", "0.00", "30000.00"),
    ("MOOE-04", "Professional Services", "80000.00", "10000.00"),
    ("CO-01", "Equipment Outlay", "250000.00", "50000.00"),
]
D, C, P = "DOST_REIMBURSABLE", "CITU_COUNTERPART", "NON_REIMBURSABLE"
SUGBO = ("Sugbo Office Supplies Inc.", "201-345-678-000", "88 Osmena Blvd, Cebu City")
AIR = ("Visayas Air Travel & Tours", "305-221-874-000", "Mango Ave, Cebu City")
POWER = ("Sugbo Power & Light Co.", "000-562-311-000", "Juan Luna Ave, Cebu City")
HARDWARE = ("Mactan Hardware Trading", "412-908-115-000", "ML Quezon Hwy, Lapu-Lapu City")
LAB = ("Cebu Lab Instruments Inc.", "238-660-402-000", "Gov. M. Cuenco Ave, Talamban, Cebu City")
PRINT = ("Talamban Print Shop", "509-117-336-000", "Talamban Rd, Cebu City")
DATA = ("Lapu-Lapu Data Services", "617-002-948-000", "Pusok, Lapu-Lapu City")

# (key, date, vendor, payor, OR no., description, total, splits, minutes spent encoding,
#  scan receipt?, follow-up actions, extra fields)
EXPENSES = [
    ("e1", "2026-02-03", SUGBO, "CIT-U", "OR-10021", "Bond paper and printer ink for field logs", "4520.00",
     [(D, "MOOE-01", "4520.00")], 3.4, True, ["approve"], {}),
    ("e2", "2026-02-11", AIR, "CIT-U", "INV-55810", "Field travel to Bohol: fare, team meals and one personal snack", "8050.00",
     [(D, "MOOE-02", "6800.00"), (C, "MOOE-02", "900.00"), (P, None, "350.00")], 6.1, False, ["approve"],
     {"override_reason": "Team meals are a CIT-U counterpart cost; personal snack excluded from the claim"}),
    ("e3", "2026-03-05", POWER, "CIT-U", "OR-77812", "Electricity for the field laboratory (February)", "5400.00",
     [(C, "MOOE-03", "5400.00")], 2.2, False, ["approve"], {}),
    ("e4", "2026-03-18", HARDWARE, "CIT-U", "SI-3391", "Sampling equipment: water samplers and cooler boxes", "48500.00",
     [(D, "CO-01", "48500.00")], 4.0, True, ["approve"], {}),
    ("e5", "2026-04-02", ("Carbon Market Eatery", "", "Carbon Market, Cebu City"), "Juan Dela Cruz", "OR-5512",
     "Lunch during river sampling day", "1650.00", [(D, "MOOE-01", "1650.00")], 2.8, False,
     ["approve-override"], {}),
    ("e6", "2026-04-20", SUGBO, "CIT-U", "OR-10388", "Laboratory notebooks", "52000.00",
     [(D, "MOOE-01", "52000.00")], 2.5, False, ["return", "edit:5200.00", "approve"], {}),
    ("e7", "2026-05-14", LAB, "CIT-U", "SI-20714", "Water quality sensors (pH, DO, turbidity)", "96000.00",
     [(D, "CO-01", "96000.00")], 5.2, True, ["approve"], {}),
    ("e8", "2026-06-08", PRINT, "", "OR-0457", "Posters for the community orientation", "2300.00",
     [(C, "MOOE-01", "2300.00")], 1.9, False, ["approve"], {}),
    ("e9", "2026-07-15", AIR, "CIT-U", "INV-61902", "Travel to the Manila water research conference", "12400.00",
     [(D, "MOOE-02", "12400.00")], 3.7, True, ["approve"], {}),
    ("e10", "2026-08-20", DATA, "CIT-U", "SI-1188", "Contracted services: laboratory analysis of 40 water samples", "35000.00",
     [(D, "MOOE-04", "35000.00")], 3.1, False, ["approve"], {}),
    ("e11", "2026-09-10", POWER, "CIT-U", "OR-80551", "Electricity for the field laboratory (August)", "6100.00",
     [(C, "MOOE-03", "6100.00")], 1.8, False, [], {}),
    ("e12", "2026-10-02", HARDWARE, "CIT-U", "SI-3620", "Field kit supplies: gloves, sample bottles, labels", "3750.00",
     [(D, "MOOE-01", "3750.00")], 2.6, False, [], {}),
    ("e13", "2026-11-05", DATA, "CIT-U", "SI-1243", "Contracted services: second batch of sample analysis", "32000.00",
     [(D, "MOOE-04", "32000.00")], 2.9, False, [], {}),
    ("e14", "2026-11-18", ("Ayala Gadget Hub", "733-415-260-000", "Cebu Business Park, Cebu City"), "CIT-U",
     "OR-99031", "Laptop sleeve and wireless mouse", "2999.00", [(D, "MOOE-01", "2999.00")], 1.5, False,
     ["reject"], {}),
]
REPORTS = [
    ("2026-02-01", "2026-06-30", 34),  # period start, end, minutes spent preparing (simulated)
    ("2026-07-01", "2026-08-31", 19),
]


def fail(msg):
    sys.exit(f"ERROR: {msg}")


class Api:
    def __init__(self, base):
        self.http = httpx.Client(base_url=base.rstrip("/"), timeout=180)
        self.token = None

    def login(self, username, password):
        r = self.http.post("/api/auth/login", json={"username": username, "password": password})
        if r.status_code != 200:
            fail(f"login as {username} failed: {r.text[:200]}")
        clone = Api.__new__(Api)
        clone.http, clone.token = self.http, r.json()["access_token"]
        return clone

    def call(self, method, path, expect=(200, 201), **kw):
        r = self.http.request(method, path, headers={"Authorization": f"Bearer {self.token}"}, **kw)
        if r.status_code not in expect:
            fail(f"{method} {path} -> {r.status_code}: {r.text[:300]}")
        return r


def receipt_image(vendor, tin, address, orn, date, payor, description, total) -> bytes:
    font_path = next((p for p in ("/usr/share/fonts/noto/NotoSansMono-Regular.ttf",
                                  "/usr/share/fonts/TTF/DejaVuSansMono.ttf",
                                  "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf") if os.path.exists(p)), None)
    font = lambda size: ImageFont.truetype(font_path, size) if font_path else ImageFont.load_default()
    mm, dd, yy = date[5:7], date[8:10], date[0:4]
    amount = f"{float(total):,.2f}"
    lines = [
        (vendor.upper(), 32), (address, 22), (f"VAT REG TIN: {tin}" if tin else "", 22), ("", 10),
        ("OFFICIAL RECEIPT", 28), (f"OR No.: {orn}", 24), (f"Date: {mm}/{dd}/{yy}", 24),
        (f"Sold to: {payor}" if payor else "Sold to: ____________", 24), ("", 10),
        (description[:34], 22), ("", 10), (f"TOTAL AMOUNT DUE   {amount}", 28), ("", 30),
        ("SAMPLE - DEMO DATA - NOT A REAL RECEIPT", 20),
    ]
    img = Image.new("RGB", (760, 820), "white")
    draw = ImageDraw.Draw(img)
    y = 30
    for text, size in lines:
        if text:
            draw.text((30, y), text, fill="black", font=font(size))
        y += size + 16
    buf = io.BytesIO()
    img.rotate(1.5, expand=True, fillcolor="white").save(buf, format="JPEG", quality=88)
    return buf.getvalue()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", required=True, help="e.g. https://liquidio.onrender.com")
    ap.add_argument("--no-receipts", action="store_true", help="skip receipt photos (no OCR, no Drive)")
    args = ap.parse_args()
    admin_user = os.environ.get("LIQUIDIO_ADMIN_USER", "testadmin")
    admin_pw = os.environ.get("LIQUIDIO_ADMIN_PASSWORD") or fail("set LIQUIDIO_ADMIN_PASSWORD")

    root = Api(args.base)
    admin = root.login(admin_user, admin_pw)
    if any(p["project_code"] == PROJECT["project_code"] for p in admin.call("GET", "/api/projects").json()):
        fail(f"{PROJECT['project_code']} already exists; nothing loaded")

    existing = {u["username"] for u in admin.call("GET", "/api/users").json()}
    passwords = {}
    for username, full_name, role in (("demo_encoder", "Demo Encoder", "ENCODER"),
                                      ("demo_approver", "Demo Approver", "APPROVER")):
        if username in existing:
            fail(f"user {username} already exists; nothing loaded")
        passwords[username] = secrets.token_urlsafe(10)
        admin.call("POST", "/api/users", json={"username": username, "full_name": full_name, "role": role,
                                               "password": passwords[username]})
    enc = root.login("demo_encoder", passwords["demo_encoder"])
    appr = root.login("demo_approver", passwords["demo_approver"])

    project = admin.call("POST", "/api/projects", json=PROJECT).json()
    pid = project["id"]
    items = {}
    for code, name, dost, citu in LINE_ITEMS:
        r = admin.call("POST", f"/api/projects/{pid}/line-items", json={
            "item_code": code, "category_name": name, "dost_allotment": dost, "citu_allotment": citu})
        items[code] = r.json()["line_item"]["id"]
    print(f"project {PROJECT['project_code']} (id {pid}) with {len(items)} line items")

    ids = {}
    for key, date, (vendor, tin, address), payor, orn, desc, total, splits, minutes, scan, actions, extra in EXPENSES:
        receipt_id = None
        if scan and not args.no_receipts:
            img = receipt_image(vendor, tin, address, orn, date, payor, desc, total)
            res = enc.call("POST", "/api/receipts/scan", data={"project_id": str(pid)},
                           files={"file": (f"{key}-receipt.jpg", img, "image/jpeg")}).json()
            receipt_id = res["receipt"]["id"]
            found = sum(1 for f in res["fields"].values() if f["value"])
            print(f"  {key}: scanned ({res['ocr_engine']}, {found}/7 fields, storage {res['receipt']['storage_status']})")
        started = datetime.now(timezone.utc) - timedelta(minutes=minutes)
        body = {
            "project_id": pid, "expense_date": date, "vendor_name": vendor, "vendor_tin": tin or None,
            "vendor_address": address, "payor_name": payor, "total_amount": total, "description": desc,
            "or_number": orn, "paper_file_ref": "Demo binder", "receipt_image_id": receipt_id,
            "encoding_started_at": started.isoformat(),
            "splits": [{"funding_source": s, "line_item_id": items.get(li), "amount": a} for s, li, a in splits],
            **extra,
        }
        exp = enc.call("POST", "/api/expenses", json=body).json()["expense"]
        ids[key] = exp["id"]
        for action in actions:
            eid = exp["id"]
            if action == "approve":
                appr.call("POST", f"/api/expenses/{eid}/approve", json={"comment": "Checked against the receipt."})
            elif action == "approve-override":
                appr.call("POST", f"/api/expenses/{eid}/approve", json={
                    "comment": "Official project activity.",
                    "override_reason": "Staff paid during official sampling; reimbursement voucher attached."})
            elif action == "return":
                appr.call("POST", f"/api/expenses/{eid}/return", json={"comment": "Amount looks too high; please check the OR."})
            elif action.startswith("edit:"):
                new_total = action.split(":", 1)[1]
                edit = {k: v for k, v in body.items() if k not in ("project_id", "receipt_image_id", "encoding_started_at")}
                edit.update(total_amount=new_total, splits=[{"funding_source": D, "line_item_id": items["MOOE-01"], "amount": new_total}])
                enc.call("PUT", f"/api/expenses/{eid}", json=edit)
            elif action == "reject":
                appr.call("POST", f"/api/expenses/{eid}/reject", json={"comment": "Not a project expense."})
        print(f"  {key}: {vendor} {total} -> {actions[-1] if actions else 'pending review'}")

    for start, end, minutes in REPORTS:
        eligible = enc.call("GET", f"/api/projects/{pid}/reports/eligible",
                            params={"period_start": start, "period_end": end}).json()["items"]
        chosen = [e["expense_id"] for e in eligible if e["compliant"]]
        began = (datetime.now(timezone.utc) - timedelta(minutes=minutes)).isoformat()
        rep = enc.call("POST", f"/api/projects/{pid}/reports", json={
            "period_start": start, "period_end": end, "expense_ids": chosen, "report_started_at": began}).json()
        for fmt in ("xlsx", "pdf"):
            enc.call("GET", f"/api/reports/{rep['summary']['id']}/export", params={"format": fmt})
        t = rep["totals"]
        print(f"report {rep['summary']['report_number']}: {t['item_count']} DOST items PHP {t['dost_this_report']}, "
              f"CIT-U annex PHP {t['citu_this_report']}, exported xlsx + pdf")

    print("\nDemo accounts (change or deactivate after the demo):")
    for u, pw in passwords.items():
        print(f"  {u}: {pw}")


if __name__ == "__main__":
    main()
