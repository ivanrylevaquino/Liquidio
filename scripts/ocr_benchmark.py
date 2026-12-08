#!/usr/bin/env python3
"""
OCR field-accuracy benchmark for REQ-406 / KPI K13 (SDD Table 4.2).

Compares, on the same labelled set of receipt photos:
  * liquidio   - the system's pipeline (configured OCR engine, preprocessing and PH receipt parser)
  * tesseract  - plain Tesseract on the unprocessed photo, read by the same parser (baseline)
  * expensify  - values the team copied from Expensify SmartScan for the same receipts (optional CSV)

Usage:
  .venv/bin/python scripts/ocr_benchmark.py --images receipts/ --labels labels.csv \
      [--expensify expensify.csv] [--out results.csv] [--engines liquidio,tesseract]

labels.csv (one row per image, ground truth typed by a person):
  file,vendor_name,expense_date,total_amount,vendor_tin,or_number
  r001.jpg,Jollibee Foods Corporation,2026-03-15,303.00,000-388-474-00123,0045678
expensify.csv uses the same columns with what Expensify extracted (blank = not extracted).
Empty ground-truth cells are skipped for that field. Dates are YYYY-MM-DD.

Scoring per field: vendor = case/punctuation-insensitive, similarity >= 0.85;
date and OR number = exact; total = exact to the centavo; TIN = first 9 digits.
Accuracy = correct / receipts with a ground-truth value (not / fields extracted),
so a missing value counts as wrong.
"""
import argparse
import csv
import difflib
import os
import re
import sys
import time
from decimal import Decimal, InvalidOperation

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

FIELDS = ["vendor_name", "expense_date", "total_amount", "vendor_tin", "or_number"]


def _alnum(text) -> str:
    return re.sub(r"[^a-z0-9]", "", str(text or "").lower())


def field_correct(field: str, truth: str, value) -> bool:
    if value in (None, ""):
        return False
    if field == "vendor_name":
        a, b = _alnum(truth), _alnum(value)
        return bool(a and b) and (a == b or difflib.SequenceMatcher(None, a, b).ratio() >= 0.85)
    if field == "total_amount":
        try:
            return Decimal(str(truth).replace(",", "")) == Decimal(str(value).replace(",", ""))
        except InvalidOperation:
            return False
    if field == "vendor_tin":
        return re.sub(r"\D", "", truth)[:9] == re.sub(r"\D", "", str(value))[:9]
    if field == "or_number":
        return _alnum(truth).lstrip("0") == _alnum(value).lstrip("0")
    return str(truth).strip() == str(value).strip()


def run_liquidio(path: str):
    from backend.app.ocr.engines import get_ocr_engine, load_image
    from backend.app.ocr.receipt_parser import parse_receipt_text
    engine = get_ocr_engine()
    if not engine.available():
        raise SystemExit("No OCR engine available for the liquidio pipeline (pip install -r backend/requirements-ocr.txt).")
    with open(path, "rb") as f:
        result = engine.extract_text(load_image(f.read()))
    fields = parse_receipt_text(result.text)
    return {k: v["value"] for k, v in fields.items()}, result.elapsed_ms, engine.name


def run_tesseract(path: str):
    import pytesseract
    from PIL import Image
    from backend.app.ocr.engines import TesseractOcrEngine
    from backend.app.ocr.receipt_parser import parse_receipt_text
    engine = TesseractOcrEngine()
    if not engine.available():
        raise SystemExit("Tesseract is not installed (see backend/requirements-ocr.txt).")
    pytesseract.pytesseract.tesseract_cmd = engine._cmd()
    start = time.perf_counter()
    text = pytesseract.image_to_string(Image.open(path))  # no preprocessing: plain baseline
    elapsed = int((time.perf_counter() - start) * 1000)
    return {k: v["value"] for k, v in parse_receipt_text(text).items()}, elapsed, "tesseract"


def load_csv(path: str):
    with open(path, newline="", encoding="utf-8-sig") as f:
        return {row["file"].strip(): row for row in csv.DictReader(f)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--images", required=True)
    ap.add_argument("--labels", required=True)
    ap.add_argument("--expensify")
    ap.add_argument("--out", default="ocr_benchmark_results.csv")
    ap.add_argument("--engines", default="liquidio,tesseract")
    args = ap.parse_args()

    labels = load_csv(args.labels)
    expensify = load_csv(args.expensify) if args.expensify else {}
    runners = {"liquidio": run_liquidio, "tesseract": run_tesseract}
    engines = [e.strip() for e in args.engines.split(",") if e.strip()]
    sources = engines + (["expensify"] if expensify else [])

    totals = {s: {f: [0, 0] for f in FIELDS} for s in sources}
    times = {s: [] for s in engines}
    rows = []
    for name, truth in sorted(labels.items()):
        path = os.path.join(args.images, name)
        if not os.path.exists(path):
            print(f"skip {name}: image not found", file=sys.stderr)
            continue
        for source in sources:
            if source == "expensify":
                got = expensify.get(name, {})
                elapsed = None
            else:
                try:
                    got, elapsed, _ = runners[source](path)
                except SystemExit:
                    raise
                except Exception as exc:  # one unreadable image should not stop the run
                    print(f"{source} failed on {name}: {exc}", file=sys.stderr)
                    got, elapsed = {}, None
                if elapsed is not None:
                    times[source].append(elapsed)
            row = {"file": name, "source": source, "elapsed_ms": elapsed}
            for f in FIELDS:
                t = (truth.get(f) or "").strip()
                if not t:
                    continue
                ok = field_correct(f, t, got.get(f))
                totals[source][f][0] += int(ok)
                totals[source][f][1] += 1
                row[f] = got.get(f)
                row[f"{f}_ok"] = int(ok)
            rows.append(row)

    with open(args.out, "w", newline="", encoding="utf-8") as f:
        cols = ["file", "source", "elapsed_ms"] + [c for fld in FIELDS for c in (fld, f"{fld}_ok")]
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)

    n = len({r["file"] for r in rows})
    print(f"\nOCR field accuracy on {n} receipt(s)  (correct / receipts with a ground-truth value)\n")
    print("| Field | " + " | ".join(sources) + " |")
    print("|---|" + "---|" * len(sources))
    for fld in FIELDS:
        cells = []
        for s in sources:
            ok, tot = totals[s][fld]
            cells.append(f"{ok / tot * 100:.1f}% ({ok}/{tot})" if tot else "-")
        print(f"| {fld} | " + " | ".join(cells) + " |")
    for s in engines:
        if times[s]:
            print(f"\n{s}: mean {sum(times[s]) / len(times[s]):.0f} ms per receipt")
    if n < 100:
        print(f"\nNote: REQ-406 asks for at least 100 Philippine receipts; this run has {n}.")
    print(f"Per-receipt results written to {args.out}")


if __name__ == "__main__":
    main()
