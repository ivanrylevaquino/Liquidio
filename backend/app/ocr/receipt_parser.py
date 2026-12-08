"""
Regex field extraction for Philippine official receipts and sales invoices (REQ-201).

Input is plain OCR text (one receipt line per text line). Output is a dict of
fields, each with the value found and a confidence label:
  HIGH   value found next to its printed label (e.g. "TIN:", "AMOUNT DUE")
  MEDIUM value found by position or format only (e.g. first line = business name)
  LOW    best guess (e.g. largest amount on the receipt)
  NONE   nothing found
OCR output is always reviewed by staff before saving (SRS UC-2.2), so the
parser prefers leaving a field empty to guessing wildly.
"""
import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Dict, List, Optional, Tuple

HIGH, MEDIUM, LOW, NONE = "HIGH", "MEDIUM", "LOW", "NONE"

FIELDS = ("vendor_name", "vendor_tin", "vendor_address", "expense_date", "payor_name", "total_amount", "or_number")

MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12,
}

# Amounts: 1,234.56 / 1234.56 / ₱ 1,234.56 / PHP1,234.56
AMOUNT_RE = re.compile(r"(?<![\d.])(\d{1,3}(?:,\d{3})+\.\d{2}|\d+\.\d{2})(?![\d])")

TOTAL_TIERS: List[Tuple[re.Pattern, str]] = [
    # OCR often drops the spaces between words ("TOTALAMOUNTDUE"), so spaces are optional
    (re.compile(r"(TOTAL\s*AMOUNT\s*DUE|AMOUNT\s*DUE|AMOUNT\s*PAYABLE|TOTAL\s*DUE|BALANCE\s*DUE)", re.I), HIGH),
    (re.compile(r"GRAND\s*TOTAL", re.I), HIGH),
    (re.compile(r"\bTOTAL\s*(SALES|AMOUNT|PURCHASE)", re.I), HIGH),
    (re.compile(r"\bTOTAL\b", re.I), MEDIUM),
]
TOTAL_EXCLUDE_RE = re.compile(
    r"SUB\s*-?\s*TOTAL|\bITEMS?\b|\bQTY\b|QUANTITY|DISC|VATABLE|VAT\s*AMOUNT|VAT\s*-?\s*EXEMPT|"
    r"ZERO\s*-?\s*RATED|CHANGE|TENDER|\bCASH\b|\bLESS\b|SAVINGS|POINTS",
    re.I,
)
MONEY_NOISE_RE = re.compile(r"CHANGE|TENDER|\bCASH\b|\bCARD\b|POINTS|SAVINGS|\bTIN\b|TEL|PHONE|\bNO\b", re.I)

DATE_LABEL_RE = re.compile(r"\bDATE\b|\bDATED\b|\bDT\b", re.I)
DATE_EXCLUDE_RE = re.compile(
    r"ISSUED|VALID|PERMIT|\bATP\b|ACCRED|\bACCR\b|\bPTU\b|EXPIR|\bBIR\b|SERIES|INCEPTION|BIRTH|PRINTED|PRINTER",
    re.I,
)
NUMERIC_DATE_RE = re.compile(r"(?<!\d)(\d{1,2})\s*[/\-.]\s*(\d{1,2})\s*[/\-.]\s*(\d{4}|\d{2})(?!\d)")
ISO_DATE_RE = re.compile(r"(?<!\d)(\d{4})\s*[/\-.]\s*(\d{1,2})\s*[/\-.]\s*(\d{1,2})(?!\d)")
MONTH_FIRST_RE = re.compile(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sept?|Oct|Nov|Dec)[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})\b", re.I)
DAY_FIRST_RE = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sept?|Oct|Nov|Dec)[a-z]*\.?,?\s+(\d{4})\b", re.I)

TIN_RE = re.compile(r"(?<!\d)(\d{3})\s*[-.\s]?\s*(\d{3})\s*[-.\s]?\s*(\d{3})(?:\s*[-.\s]?\s*(\d{3,5}))?(?!\d)")
TIN_LABEL_RE = re.compile(r"\bTIN\b|\bT\.I\.N\b|TAX\s*ID", re.I)
CUSTOMER_SECTION_RE = re.compile(r"SOLD\s+TO|CUSTOMER|BUYER|BILLED\s+TO|BILL\s+TO|CLIENT", re.I)

OR_LABEL_RE = re.compile(
    r"(?:OFFICIAL\s+RECEIPT|SALES\s+INVOICE|CASH\s+INVOICE|CHARGE\s+INVOICE|INVOICE|RECEIPT|"
    r"\b[O0]\.?\s?R\.?|\bS\.?\s?I\.?|\bINV|\bTRANS(?:ACTION)?|\bTXN|\bREF(?:ERENCE)?)"
    r"\s*(?:NO\.?|NUMBER|NUM\.?|#)\s*[:.]?\s*#?\s*([A-Z0-9][A-Z0-9\-]{2,})",
    re.I,
)
OR_BARE_RE = re.compile(r"^\s*(?:NO\.?|N[O0]\s*\.|#)\s*[:.]?\s*(\d{4,})\b", re.I)
OR_EXCLUDE_RE = re.compile(r"\bTIN\b|\bACCR|\bPTU\b|PERMIT|\bMIN\b|SERIAL|\bS/?N\b|\bATP\b|\bPOS\b|MACHINE|CONTACT|TEL|CEL|PHONE|MOBILE", re.I)

PAYOR_RE = re.compile(
    r"^\s*(?:SOLD\s+TO|CUSTOMER(?:'?S)?\s*(?:NAME)?|NAME\s+OF\s+(?:CUSTOMER|BUYER|PAYOR)|BILLED\s+TO|BILL\s+TO|"
    r"RECEIVED\s+FROM|PAYOR|PAYER|CLIENT(?:\s+NAME)?|BUYER(?:'?S)?\s*(?:NAME)?|REGISTERED\s+NAME|NAME)"
    r"\s*[:.\-]?\s*(.*)$",
    re.I,
)
PAYOR_CUT_RE = re.compile(r"\b(TIN|ADDRESS|ADDR|BUS(?:INESS)?\s+STYLE|DATE|TEL)\b.*$", re.I)

HEADER_WORDS_RE = re.compile(
    r"^(OFFICIAL\s+RECEIPT|SALES\s+INVOICE|CASH\s+INVOICE|CHARGE\s+INVOICE|INVOICE|RECEIPT|"
    r"ACKNOWLEDGEMENT\s+RECEIPT|WELCOME|THANK\s+YOU|DUPLICATE|ORIGINAL|CUSTOMER'?S?\s+COPY|STORE\s+COPY)\b",
    re.I,
)
NOT_VENDOR_RE = re.compile(
    r"\bTIN\b|VAT\s*REG|NON\s*-?\s*VAT|\bTEL\b|\bCEL|PHONE|MOBILE|\bFAX\b|E-?MAIL|@|WWW\.|HTTP|"
    r"OPERATED\s+BY|\bPROP\b|PROPRIETOR|\bMIN\b|\bS/?N\b|SERIAL|\bPTU\b|\bACCR",
    re.I,
)
BUSINESS_CUE_RE = re.compile(
    r"\b(INC|CORP|CORPORATION|COMPANY|CO|ENTERPRISES?|TRADING|STORE|SHOP|MART|HARDWARE|PHARMACY|DRUG|"
    r"RESTAURANT|CAFE|BAKERY|SUPPLY|SUPPLIES|SERVICES?|MERCHANDISE|BOOKSTORE|MARKETING|INDUSTRIES|OPC)\b\.?",
    re.I,
)
ADDRESS_CUE_RE = re.compile(
    r"\b(ST\.?|STREET|AVE\.?|AVENUE|RD\.?|ROAD|BLVD|BRGY\.?|BGY\.?|BARANGAY|CITY|CEBU|MANILA|MANDAUE|LAPU|TALISAY|"
    r"PROVINCE|BLDG\.?|BUILDING|FLOOR|FLR\.?|MALL|PUROK|SITIO|ZONE|HWY|HIGHWAY|MUNICIPALITY|PHILIPPINES|"
    r"VILLAGE|SUBD\.?|SUBDIVISION|COMPOUND|POBLACION|LOT|BLK|BLOCK|UNIT|COR\.?|CORNER|EXT\.?)\b|\b\d{4}\s*$",
    re.I,
)


def _field(value=None, confidence: str = NONE) -> Dict[str, object]:
    if value is None or value == "":
        return {"value": None, "confidence": NONE}
    return {"value": value, "confidence": confidence}


def _clean_lines(text: str) -> List[str]:
    lines = []
    for raw in (text or "").splitlines():
        line = re.sub(r"[ \t]+", " ", raw).strip()
        if line:
            lines.append(line)
    return lines


def _to_decimal(raw: str) -> Optional[Decimal]:
    try:
        value = Decimal(raw.replace(",", ""))
    except (InvalidOperation, ValueError):
        return None
    if value <= 0 or value >= Decimal("10000000000"):
        return None
    return value.quantize(Decimal("0.01"))


def _amounts_in(line: str) -> List[Decimal]:
    found = [_to_decimal(m.group(1)) for m in AMOUNT_RE.finditer(line)]
    return [a for a in found if a is not None]


def _safe_date(y: int, m: int, d: int) -> Optional[date]:
    if y < 100:
        y += 2000
    if not (2000 <= y <= 2099):
        return None
    try:
        return date(y, m, d)
    except ValueError:
        return None


def _dates_in(line: str) -> List[date]:
    found: List[date] = []
    for m in ISO_DATE_RE.finditer(line):
        d = _safe_date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if d:
            found.append(d)
    for m in NUMERIC_DATE_RE.finditer(line):
        a, b, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        # Philippine receipts print MM/DD/YYYY; fall back to DD/MM when the month is impossible
        d = _safe_date(y, a, b) if a <= 12 else _safe_date(y, b, a)
        if d:
            found.append(d)
    for m in MONTH_FIRST_RE.finditer(line):
        d = _safe_date(int(m.group(3)), MONTHS[m.group(1).lower()[:3]], int(m.group(2)))
        if d:
            found.append(d)
    for m in DAY_FIRST_RE.finditer(line):
        d = _safe_date(int(m.group(3)), MONTHS[m.group(2).lower()[:3]], int(m.group(1)))
        if d:
            found.append(d)
    return found


def extract_total(lines: List[str]) -> Dict[str, object]:
    for pattern, confidence in TOTAL_TIERS:
        candidates: List[Decimal] = []
        for i, line in enumerate(lines):
            if not pattern.search(line):
                continue
            if confidence == MEDIUM and TOTAL_EXCLUDE_RE.search(line):
                continue
            amounts = _amounts_in(line[pattern.search(line).end():]) or _amounts_in(line)
            if not amounts and i + 1 < len(lines):
                # OCR often puts the value of a label on the following line
                amounts = _amounts_in(lines[i + 1])
            if amounts:
                candidates.append(amounts[-1])
        if candidates:
            return _field(f"{max(candidates):.2f}", confidence)

    fallback = [a for line in lines if not MONEY_NOISE_RE.search(line) for a in _amounts_in(line)]
    if fallback:
        return _field(f"{max(fallback):.2f}", LOW)
    return _field()


def extract_date(lines: List[str]) -> Dict[str, object]:
    for line in lines:
        if DATE_LABEL_RE.search(line) and not DATE_EXCLUDE_RE.search(line):
            found = _dates_in(line)
            if found:
                return _field(found[0].isoformat(), HIGH)
    for line in lines:
        if DATE_EXCLUDE_RE.search(line):
            continue
        found = _dates_in(line)
        if found:
            return _field(found[0].isoformat(), MEDIUM)
    return _field()


def _format_tin(m: re.Match) -> str:
    parts = [m.group(1), m.group(2), m.group(3)]
    if m.group(4):
        parts.append(m.group(4))
    return "-".join(parts)


def extract_tin(lines: List[str]) -> Dict[str, object]:
    for i, line in enumerate(lines):
        if not TIN_LABEL_RE.search(line) or CUSTOMER_SECTION_RE.search(line):
            continue
        # Skip a TIN printed inside the customer ("Sold to") block
        if i > 0 and CUSTOMER_SECTION_RE.search(lines[i - 1]) and not re.search(r"VAT|REG", line, re.I):
            continue
        tail = line[TIN_LABEL_RE.search(line).end():]
        m = TIN_RE.search(tail) or (TIN_RE.search(lines[i + 1]) if i + 1 < len(lines) else None)
        if m:
            return _field(_format_tin(m), HIGH)
    return _field()


def extract_or_number(lines: List[str]) -> Dict[str, object]:
    for line in lines:
        if OR_EXCLUDE_RE.search(line) and not re.search(r"RECEIPT|INVOICE|\b[O0]\.?\s?R\.?\b", line, re.I):
            continue
        m = OR_LABEL_RE.search(line)
        if m and re.search(r"\d", m.group(1)):
            return _field(m.group(1).upper().strip("-"), HIGH)
    for i, line in enumerate(lines):
        m = OR_BARE_RE.search(line)
        if m:
            context = " ".join(lines[max(0, i - 2): i + 1])
            if re.search(r"RECEIPT|INVOICE", context, re.I):
                return _field(m.group(1), MEDIUM)
    return _field()


def extract_payor(lines: List[str]) -> Dict[str, object]:
    for line in lines:
        m = PAYOR_RE.search(line)
        if not m:
            continue
        value = PAYOR_CUT_RE.sub("", m.group(1))
        value = re.sub(r"[_]+|\.{2,}|-{2,}", " ", value)
        value = re.sub(r"\s+", " ", value).strip(" :.-")
        if re.search(r"[A-Za-z]{2,}", value):
            return _field(value, HIGH)
        # Label printed but left blank: a blank payor is allowed (SRS UC-2.3)
        return {"value": "", "confidence": MEDIUM}
    return _field()


def _letters_ratio(line: str) -> float:
    letters = sum(ch.isalpha() for ch in line)
    return letters / max(len(line.replace(" ", "")), 1)


def extract_vendor_and_address(lines: List[str]) -> Tuple[Dict[str, object], Dict[str, object]]:
    vendor_idx = None
    for idx, line in enumerate(lines[:8]):
        if HEADER_WORDS_RE.search(line) or NOT_VENDOR_RE.search(line):
            continue
        if _dates_in(line) or _amounts_in(line):
            continue
        if ADDRESS_CUE_RE.search(line) and idx > 0 and not BUSINESS_CUE_RE.search(line):
            continue
        if sum(ch.isalpha() for ch in line) < 3 or _letters_ratio(line) < 0.6:
            continue
        vendor_idx = idx
        break

    if vendor_idx is None:
        return _field(), _field()

    vendor = _field(lines[vendor_idx].strip(" .,:;-"), MEDIUM)

    address_parts: List[str] = []
    for line in lines[vendor_idx + 1: vendor_idx + 6]:
        if NOT_VENDOR_RE.search(line) or HEADER_WORDS_RE.search(line):
            if address_parts:
                break
            continue
        if ADDRESS_CUE_RE.search(line) and not _dates_in(line) and not _amounts_in(line):
            address_parts.append(line.strip(" ,"))
            if len(address_parts) == 2:
                break
        elif address_parts:
            break
    address = _field(", ".join(address_parts), MEDIUM) if address_parts else _field()
    return vendor, address


def parse_receipt_text(text: str) -> Dict[str, Dict[str, object]]:
    """Extract receipt fields from OCR text. Every field is always present in the result."""
    lines = _clean_lines(text)
    vendor, address = extract_vendor_and_address(lines)
    return {
        "vendor_name": vendor,
        "vendor_tin": extract_tin(lines),
        "vendor_address": address,
        "expense_date": extract_date(lines),
        "payor_name": extract_payor(lines),
        "total_amount": extract_total(lines),
        "or_number": extract_or_number(lines),
    }


def is_low_confidence(fields: Dict[str, Dict[str, object]]) -> bool:
    """UC-2.1 alt flow 2a: warn when the key fields (total, date, vendor) were not all found."""
    key = ("total_amount", "expense_date", "vendor_name")
    found = sum(1 for k in key if fields.get(k, {}).get("confidence") not in (NONE, None))
    weak_total = fields.get("total_amount", {}).get("confidence") in (LOW, NONE)
    return found < 2 or weak_total
