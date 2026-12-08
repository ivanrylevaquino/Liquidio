import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import List, Sequence

from backend.app.models.line_item_budget import LineItemBudget
from backend.app.models.project import Project
from backend.app.schemas.expense import ExpenseValidationResult

# SRS UC-2.3 step 3: payor is valid when blank or issued to CIT-U
INSTITUTION_PAYOR_RE = re.compile(
    r"\bCIT\s*-?\s*U\b|\bCIT\s+UNIVERSITY\b|CEBU\s+INSTITUTE\s+OF\s+TECHNOLOGY",
    re.I,
)


def infer_payor_type(payor_name: str | None, declared: str | None = None) -> str:
    """
    Decide the payor type from the name printed on the receipt (REQ-203).
    - declared PERSONAL always stays PERSONAL;
    - a name mentioning CIT-U / Cebu Institute of Technology is INSTITUTION;
    - any other name (an individual or another company) is PERSONAL;
    - no name: keep the declared type, defaulting to BLANK.
    """
    if declared == "PERSONAL":
        return "PERSONAL"
    name = (payor_name or "").strip()
    if name:
        return "INSTITUTION" if INSTITUTION_PAYOR_RE.search(name) else "PERSONAL"
    return declared or "BLANK"


@dataclass
class SplitPortion:
    funding_source: str
    line_item: LineItemBudget | None
    amount: Decimal


class ExpenseValidationService:
    """
    Validates expense entries against DOST/CIT-U compliance rules (REQ-203, UC-2.3).
    Produces error and warning message lists without rejecting the expense save;
    errors mark the receipt invalid so it needs an approver override before it
    can go into a liquidation report.
    """
    @staticmethod
    def validate(
        project: Project,
        line_item: LineItemBudget | None,
        funding_source: str | None,
        expense_date: date,
        vendor_name: str,
        vendor_tin: str | None,
        vendor_address: str | None,
        payor_type: str,
        total_amount: Decimal,
        payor_name: str | None = None,
        splits: Sequence[SplitPortion] | None = None,
        duplicate_of: List[int] | None = None,
    ) -> ExpenseValidationResult:
        errors: List[str] = []
        warnings: List[str] = []
        checks = {"timeline": True, "vendor": True, "tin": True, "payor": True}

        # 1. Project timeline check
        if expense_date < project.start_date or expense_date > project.end_date:
            checks["timeline"] = False
            errors.append(
                f"Expense date ({expense_date.isoformat()}) is outside the project timeline "
                f"({project.start_date.isoformat()} to {project.end_date.isoformat()})."
            )

        # 2. Blank vendor check
        if not vendor_name or not vendor_name.strip():
            checks["vendor"] = False
            errors.append("Vendor name is blank.")

        # 3. Payor check (INSTITUTION / BLANK / PERSONAL)
        if payor_type == "PERSONAL":
            checks["payor"] = False
            who = f"'{payor_name.strip()}'" if payor_name and payor_name.strip() else "a person"
            errors.append(
                f"Ineligible for DOST reimbursement: receipt is issued to {who}, not to CIT-U (payor type is PERSONAL)."
            )
        elif payor_type == "BLANK":
            warnings.append("Payor type is BLANK; please verify payor details before liquidation.")

        # 4. TIN and address warnings
        if not vendor_tin or not vendor_tin.strip():
            checks["tin"] = False
            warnings.append("Vendor TIN is missing.")
        elif not re.fullmatch(r"\d{3}-?\d{3}-?\d{3}(-?\d{3,5})?", vendor_tin.strip().replace(" ", "-")):
            warnings.append(f"Vendor TIN '{vendor_tin.strip()}' does not look like a Philippine TIN (000-000-000-000).")
        if not vendor_address or not vendor_address.strip():
            warnings.append("Vendor address is missing.")

        # 5. Over-budget warning per split portion against remaining line-item balance
        portions = list(splits) if splits is not None else [SplitPortion(funding_source, line_item, total_amount)]
        for portion in portions:
            if portion.line_item is None or portion.funding_source == "NON_REIMBURSABLE":
                continue
            if portion.funding_source == "DOST_REIMBURSABLE":
                remaining = Decimal(str(portion.line_item.remaining_dost))
                source_label = "DOST Reimbursable"
            else:
                remaining = Decimal(str(portion.line_item.remaining_citu))
                source_label = "CIT-U Counterpart"
            if portion.amount > remaining:
                warnings.append(
                    f"Over-budget warning: amount (PHP {portion.amount:,.2f}) exceeds remaining "
                    f"{source_label} balance (PHP {remaining:,.2f}) for line item '{portion.line_item.item_code}'."
                )

        # 6. Possible duplicate receipt (same OR number and vendor already recorded)
        if duplicate_of:
            ids = ", ".join(f"#{i}" for i in duplicate_of)
            warnings.append(f"Possible duplicate receipt: the same OR/invoice number and vendor are already recorded ({ids}).")

        return ExpenseValidationResult(
            is_valid_receipt=(len(errors) == 0),
            errors=errors,
            warnings=warnings,
            checks=checks,
        )
