import json
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Dict, List, Tuple

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.app.models.expense import Expense
from backend.app.models.line_item_budget import LineItemBudget
from backend.app.models.project import Project
from backend.app.models.receipt_image import ReceiptImage
from backend.app.models.split_allocation import SplitAllocation
from backend.app.models.user import User
from backend.app.repositories.activity_log_repository import ActivityLogRepository
from backend.app.repositories.classification_rule_repository import ClassificationRuleRepository
from backend.app.repositories.expense_repository import ExpenseRepository
from backend.app.repositories.line_item_budget_repository import LineItemBudgetRepository
from backend.app.repositories.project_repository import ProjectRepository
from backend.app.repositories.receipt_image_repository import ReceiptImageRepository
from backend.app.schemas.classification import SuggestionResponse
from backend.app.schemas.expense import (
    ExpenseCreate,
    ExpenseFields,
    ExpenseRead,
    ExpenseUpdate,
    ExpenseValidationResult,
    ManualExpenseCreate,
    ManualExpenseResponse,
    ProjectExpensesListResponse,
    SplitAllocationIn,
    SplitAllocationRead,
)
from backend.app.services.classification_service import ClassificationService
from backend.app.services.expense_validation_service import (
    ExpenseValidationService,
    SplitPortion,
    infer_payor_type,
)
from backend.app.services.receipt_service import ReceiptService, receipt_to_read

DOST = "DOST_REIMBURSABLE"
CITU = "CITU_COUNTERPART"
PERSONAL_PORTION = "NON_REIMBURSABLE"
CLAIMABLE = (DOST, CITU)
EDITABLE_STATUSES = ("PENDING_REVIEW", "RETURNED")
OCR_FIELD_NAMES = ("vendor_name", "vendor_tin", "vendor_address", "expense_date", "payor_name", "total_amount", "or_number")


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


def serialize_expense(expense: Expense) -> ExpenseRead:
    data = ExpenseRead.model_validate(expense)
    splits = []
    for s in expense.splits:
        splits.append(SplitAllocationRead(
            id=s.id,
            line_item_id=s.line_item_id,
            line_item_code=s.line_item.item_code if s.line_item else None,
            line_item_name=s.line_item.category_name if s.line_item else None,
            funding_source=s.funding_source,
            allocated_amount=s.allocated_amount,
            is_overridden=s.is_overridden,
            override_reason=s.override_reason,
        ))
    data.splits = splits
    claimable = [s for s in expense.splits if s.funding_source in CLAIMABLE]
    sources = {s.funding_source for s in claimable}
    data.funding_source = claimable[0].funding_source if len(sources) == 1 else ("SPLIT" if sources else None)
    if len(expense.splits) == 1:
        data.funding_source = expense.splits[0].funding_source
    data.receipts = [receipt_to_read(r) for r in expense.receipt_images]
    data.encoded_by_name = expense.encoded_by.full_name if expense.encoded_by else None
    data.approved_by_name = expense.approved_by.full_name if expense.approved_by else None
    if expense.validation_json:
        try:
            data.validation = ExpenseValidationResult(**json.loads(expense.validation_json))
        except (ValueError, TypeError):
            data.validation = None
    return data


def _normalize(field: str, value) -> str | None:
    if value is None:
        return None
    if field == "total_amount":
        try:
            return f"{Decimal(str(value).replace(',', '')):.2f}"
        except (InvalidOperation, ValueError):
            return str(value)
    if field == "expense_date":
        return value.isoformat() if hasattr(value, "isoformat") else str(value)
    text = " ".join(str(value).split()).casefold()
    return text or None


class ExpenseService:
    """
    Expense encoding (UC-1.2 manual, UC-2.2 OCR-confirmed), receipt splitting and
    classification override (UC-3.2). Expense row, split rows, balance changes and
    audit entries are written in one database transaction.
    """

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _get_project(db: Session, project_id: int) -> Project:
        project = ProjectRepository.get_by_id(db, project_id)
        if not project:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Project with ID {project_id} does not exist."
            )
        return project

    @staticmethod
    def _resolve_line_item(db: Session, project_id: int, line_item_id: int) -> LineItemBudget:
        line_item = LineItemBudgetRepository.get_by_project_and_id(db, project_id, line_item_id)
        if line_item:
            return line_item
        if LineItemBudgetRepository.get_by_id(db, line_item_id) is not None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Line item does not belong to the specified project."
            )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Line item with ID {line_item_id} does not exist."
        )

    @staticmethod
    def _resolve_splits(
        db: Session, project: Project, splits_in: List[SplitAllocationIn], total: Decimal
    ) -> List[SplitPortion]:
        portions: List[SplitPortion] = []
        for s in splits_in:
            line_item = None
            if s.line_item_id is not None:
                line_item = ExpenseService._resolve_line_item(db, project.id, s.line_item_id)
            elif s.funding_source in CLAIMABLE:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Every DOST or CIT-U portion must be charged to a line item."
                )
            portions.append(SplitPortion(s.funding_source, line_item, s.amount))

        allocated = sum((p.amount for p in portions), Decimal("0.00"))
        if allocated != total:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Portions must sum exactly to Total Amount (PHP {total:,.2f}); "
                    f"allocated PHP {allocated:,.2f}, unallocated PHP {total - allocated:,.2f}."
                ),
            )
        return portions

    @staticmethod
    def _suggest(db: Session, portions: List[SplitPortion], vendor: str, description: str | None, total: Decimal) -> SuggestionResponse:
        primary = next((p.line_item for p in portions if p.funding_source in CLAIMABLE and p.line_item), None)
        rules = ClassificationRuleRepository.get_all(db, include_inactive=False)
        return ClassificationService.suggest_for(rules, primary, vendor, description, total)

    @staticmethod
    def _overridden(portions: List[SplitPortion], suggestion: SuggestionResponse) -> List[int]:
        """Indexes of portions that go against a rule-based suggestion (UC-3.2 step 5)."""
        if suggestion.is_default:
            return []
        claimable = [p for p in portions if p.funding_source in CLAIMABLE]
        if suggestion.suggested_split:
            # Taking the system's own budget-based split is not an override
            wanted = sorted((s.funding_source, s.line_item_id, s.amount) for s in suggestion.suggested_split)
            got = sorted((p.funding_source, p.line_item.id if p.line_item else None, p.amount) for p in claimable)
            if wanted == got:
                return []
        return [i for i, p in enumerate(portions) if p.funding_source in CLAIMABLE and p.funding_source != suggestion.funding_source]

    @staticmethod
    def _apply_balance(portions, sign: int) -> None:
        """sign=-1 deducts the portions from line-item balances, +1 restores them."""
        for p in portions:
            line_item = p.line_item
            amount = Decimal(str(p.amount if hasattr(p, "amount") else p.allocated_amount))
            if line_item is None:
                continue
            if p.funding_source == DOST:
                line_item.remaining_dost = Decimal(str(line_item.remaining_dost)) + sign * amount
            elif p.funding_source == CITU:
                line_item.remaining_citu = Decimal(str(line_item.remaining_citu)) + sign * amount

    @staticmethod
    def _validate(db: Session, project: Project, fields: ExpenseFields, payor_type: str,
                  portions: List[SplitPortion], exclude_id: int | None = None) -> ExpenseValidationResult:
        duplicates = []
        if _clean(fields.or_number) and _clean(fields.vendor_name):
            duplicates = ExpenseRepository.find_duplicates(
                db, project.id, fields.or_number, fields.vendor_name, exclude_id=exclude_id
            )
        primary = next((p for p in portions if p.funding_source in CLAIMABLE), portions[0])
        return ExpenseValidationService.validate(
            project=project,
            line_item=primary.line_item,
            funding_source=primary.funding_source,
            expense_date=fields.expense_date,
            vendor_name=fields.vendor_name,
            vendor_tin=fields.vendor_tin,
            vendor_address=fields.vendor_address,
            payor_type=payor_type,
            total_amount=fields.total_amount,
            payor_name=fields.payor_name,
            splits=portions,
            duplicate_of=duplicates,
        )

    @staticmethod
    def _split_rows(expense_id: int, portions: List[SplitPortion], overridden: List[int], reason: str | None) -> List[SplitAllocation]:
        rows = []
        for i, p in enumerate(portions):
            rows.append(SplitAllocation(
                expense_id=expense_id,
                line_item_id=p.line_item.id if p.line_item else None,
                funding_source=p.funding_source,
                allocated_amount=p.amount,
                is_overridden=i in overridden,
                override_reason=reason if i in overridden else None,
            ))
        return rows

    @staticmethod
    def _require_override_reason(overridden: List[int], suggestion: SuggestionResponse, reason: str | None) -> str | None:
        reason = _clean(reason)
        if overridden and (not reason or len(reason) < 5):
            label = "DOST Reimbursable" if suggestion.funding_source == DOST else "CIT-U Counterpart"
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Justification is required when overriding the suggested funding source "
                    f"({label}, {suggestion.reason})."
                ),
            )
        return reason

    @staticmethod
    def _ocr_corrections(receipt: ReceiptImage, expense: Expense) -> List[Dict[str, str | None]]:
        if not receipt.ocr_fields_json:
            return []
        try:
            extracted = json.loads(receipt.ocr_fields_json)
        except ValueError:
            return []
        confirmed = {
            "vendor_name": expense.vendor_name,
            "vendor_tin": expense.vendor_tin,
            "vendor_address": expense.vendor_address,
            "expense_date": expense.expense_date,
            "payor_name": expense.payor_name,
            "total_amount": expense.total_amount,
            "or_number": expense.or_number,
        }
        changes = []
        for field in OCR_FIELD_NAMES:
            ocr_value = (extracted.get(field) or {}).get("value")
            before = _normalize(field, ocr_value)
            after = _normalize(field, confirmed[field])
            if before == after:
                continue
            if before is None:
                kind = "filled_in"
            elif after is None:
                kind = "cleared"
            else:
                kind = "corrected"
            changes.append({"field": field, "kind": kind, "extracted": ocr_value,
                            "confirmed": str(confirmed[field]) if confirmed[field] is not None else None})
        return changes

    @staticmethod
    def _encoding_seconds(started: datetime | None) -> int | None:
        if started is None:
            return None
        if started.tzinfo is None:
            started = started.replace(tzinfo=timezone.utc)
        seconds = int((datetime.now(timezone.utc) - started).total_seconds())
        return seconds if 0 <= seconds <= 24 * 3600 else None

    @staticmethod
    def _split_summary(portions: List[SplitPortion]) -> List[Dict[str, str | int | None]]:
        return [
            {
                "funding_source": p.funding_source,
                "line_item_id": p.line_item.id if p.line_item else None,
                "line_item_code": p.line_item.item_code if p.line_item else None,
                "amount": str(p.amount),
            }
            for p in portions
        ]

    # ------------------------------------------------------------------ create
    @staticmethod
    def create_expense(
        db: Session,
        expense_in: ExpenseCreate,
        acting_user: User,
        client_ip: str | None = None,
    ) -> ManualExpenseResponse:
        project = ExpenseService._get_project(db, expense_in.project_id)
        portions = ExpenseService._resolve_splits(db, project, expense_in.splits, expense_in.total_amount)
        payor_type = infer_payor_type(expense_in.payor_name, expense_in.payor_type)

        receipt = None
        if expense_in.receipt_image_id is not None:
            receipt = ReceiptImageRepository.get_by_id(db, expense_in.receipt_image_id)
            if not receipt or receipt.project_id != project.id:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Scanned receipt not found in this project.")
            if receipt.expense_id is not None:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This receipt is already linked to an expense.")

        suggestion = ExpenseService._suggest(db, portions, expense_in.vendor_name, expense_in.description, expense_in.total_amount)
        overridden = ExpenseService._overridden(portions, suggestion)
        reason = ExpenseService._require_override_reason(overridden, suggestion, expense_in.override_reason)

        # Validation runs on balances before this expense is deducted
        validation = ExpenseService._validate(db, project, expense_in, payor_type, portions)
        primary_item = next((p.line_item for p in portions if p.funding_source in CLAIMABLE and p.line_item), None)
        encoding_seconds = ExpenseService._encoding_seconds(expense_in.encoding_started_at)

        try:
            new_expense = Expense(
                project_id=project.id,
                encoded_by_id=acting_user.id,
                line_item_id=primary_item.id if primary_item else None,
                expense_date=expense_in.expense_date,
                vendor_name=expense_in.vendor_name.strip(),
                vendor_tin=_clean(expense_in.vendor_tin),
                vendor_address=_clean(expense_in.vendor_address),
                payor_name=expense_in.payor_name.strip(),
                payor_type=payor_type,
                total_amount=expense_in.total_amount,
                description=_clean(expense_in.description),
                or_number=_clean(expense_in.or_number),
                paper_file_ref=_clean(expense_in.paper_file_ref),
                suggested_funding_source=suggestion.funding_source,
                classification_rule_id=suggestion.rule_id,
                validation_json=validation.model_dump_json(),
                is_valid_receipt=validation.is_valid_receipt,
                status="PENDING_REVIEW",
            )
            db.add(new_expense)
            db.flush()

            split_rows = ExpenseService._split_rows(new_expense.id, portions, overridden, reason)
            db.add_all(split_rows)
            ExpenseService._apply_balance(portions, sign=-1)
            db.flush()

            corrections: List[Dict] = []
            if receipt is not None:
                receipt.expense_id = new_expense.id
                corrections = ExpenseService._ocr_corrections(receipt, new_expense)

            ActivityLogRepository.insert(
                db=db,
                action_type="EXPENSE_CREATED",
                entity_name="expenses",
                entity_id=new_expense.id,
                user_id=acting_user.id,
                details={
                    "project_id": project.id,
                    "line_item_id": new_expense.line_item_id,
                    "funding_source": split_rows[0].funding_source if len(split_rows) == 1 else "SPLIT",
                    "total_amount": str(expense_in.total_amount),
                    "vendor_name": new_expense.vendor_name,
                    "or_number": new_expense.or_number,
                    "payor_type": new_expense.payor_type,
                    "splits": ExpenseService._split_summary(portions),
                    "suggested_funding_source": suggestion.funding_source,
                    "suggestion_rule_id": suggestion.rule_id,
                    "overridden": bool(overridden),
                    "is_valid_receipt": validation.is_valid_receipt,
                    "validation_errors": validation.errors,
                    "validation_warnings": validation.warnings,
                    "receipt_image_id": receipt.id if receipt else None,
                    "entry_mode": "OCR" if receipt is not None and receipt.ocr_raw_text else ("UPLOAD" if receipt else "MANUAL"),
                    "ocr_corrections": len([c for c in corrections if c["kind"] != "filled_in"]),
                    "encoding_started_at": expense_in.encoding_started_at.isoformat() if expense_in.encoding_started_at else None,
                    "encoding_seconds": encoding_seconds,
                },
                ip_address=client_ip,
                commit=False,
            )
            if len(split_rows) > 1:
                ActivityLogRepository.insert(
                    db=db,
                    action_type="EXPENSE_SPLIT",
                    entity_name="expenses",
                    entity_id=new_expense.id,
                    user_id=acting_user.id,
                    details={"total_amount": str(expense_in.total_amount), "splits": ExpenseService._split_summary(portions)},
                    ip_address=client_ip,
                    commit=False,
                )
            for i in overridden:
                ActivityLogRepository.insert(
                    db=db,
                    action_type="CLASSIFICATION_OVERRIDDEN",
                    entity_name="split_allocations",
                    entity_id=split_rows[i].id,
                    user_id=acting_user.id,
                    details={
                        "expense_id": new_expense.id,
                        "suggested": suggestion.funding_source,
                        "rule_id": suggestion.rule_id,
                        "chosen": split_rows[i].funding_source,
                        "amount": str(split_rows[i].allocated_amount),
                        "reason": reason,
                    },
                    ip_address=client_ip,
                    commit=False,
                )
            for change in corrections:
                ActivityLogRepository.insert(
                    db=db,
                    action_type="OCR_FIELD_CORRECTED",
                    entity_name="receipt_images",
                    entity_id=receipt.id,
                    user_id=acting_user.id,
                    details={"expense_id": new_expense.id, **change},
                    ip_address=client_ip,
                    commit=False,
                )

            db.commit()
        except Exception:
            db.rollback()
            raise

        notices: List[str] = []
        if receipt is not None:
            notice = ReceiptService.archive(db, receipt, project.project_code, acting_user.id)
            if notice:
                notices.append(notice)
            if receipt.storage_status == "DRIVE":
                ReceiptService.sync_pending(db, acting_user, limit=3)

        saved = ExpenseRepository.get_by_id(db, new_expense.id)
        return ManualExpenseResponse(expense=serialize_expense(saved), validation=validation, notices=notices)

    @staticmethod
    def create_manual_expense(
        db: Session,
        expense_in: ManualExpenseCreate,
        acting_user: User,
        client_ip: str | None = None
    ) -> ManualExpenseResponse:
        """UC-1.2 legacy endpoint: one line item, one funding source, 100% of the amount."""
        if expense_in.total_amount <= Decimal("0"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Expense total_amount must be greater than zero."
            )
        payload = ExpenseCreate(
            project_id=expense_in.project_id,
            expense_date=expense_in.expense_date,
            vendor_name=expense_in.vendor_name,
            vendor_tin=expense_in.vendor_tin,
            vendor_address=expense_in.vendor_address,
            payor_name=expense_in.payor_name,
            payor_type=expense_in.payor_type,
            total_amount=expense_in.total_amount,
            description=expense_in.description,
            or_number=expense_in.or_number,
            paper_file_ref=expense_in.paper_file_ref,
            override_reason=expense_in.override_reason,
            splits=[SplitAllocationIn(
                funding_source=expense_in.funding_source,
                line_item_id=expense_in.line_item_id,
                amount=expense_in.total_amount,
            )],
        )
        return ExpenseService.create_expense(db, payload, acting_user, client_ip)

    # ------------------------------------------------------------------ update
    @staticmethod
    def update_expense(
        db: Session,
        expense_id: int,
        expense_in: ExpenseUpdate,
        acting_user: User,
        client_ip: str | None = None,
    ) -> ManualExpenseResponse:
        expense = ExpenseRepository.get_by_id(db, expense_id)
        if not expense:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Expense with ID {expense_id} not found.")
        if expense.status not in EDITABLE_STATUSES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Only pending or returned expenses can be edited (this one is {expense.status})."
            )
        if acting_user.role != "ADMIN" and expense.encoded_by_id != acting_user.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the encoder or an administrator can edit this expense.")

        project = ExpenseService._get_project(db, expense.project_id)
        before = serialize_expense(expense).model_dump(mode="json", include={
            "expense_date", "vendor_name", "vendor_tin", "vendor_address", "payor_name", "payor_type",
            "total_amount", "description", "or_number", "paper_file_ref", "splits",
        })

        try:
            # Give back the old portions first so validation and balances see the edit as a replacement
            old_rows = list(expense.splits)
            ExpenseService._apply_balance(old_rows, sign=+1)
            db.flush()

            portions = ExpenseService._resolve_splits(db, project, expense_in.splits, expense_in.total_amount)
            payor_type = infer_payor_type(expense_in.payor_name, expense_in.payor_type)
            suggestion = ExpenseService._suggest(db, portions, expense_in.vendor_name, expense_in.description, expense_in.total_amount)
            overridden = ExpenseService._overridden(portions, suggestion)
            reason = ExpenseService._require_override_reason(overridden, suggestion, expense_in.override_reason)
            validation = ExpenseService._validate(db, project, expense_in, payor_type, portions, exclude_id=expense.id)

            expense.splits.clear()  # delete-orphan cascade removes the old split rows
            db.flush()

            primary_item = next((p.line_item for p in portions if p.funding_source in CLAIMABLE and p.line_item), None)
            previous_status = expense.status
            expense.line_item_id = primary_item.id if primary_item else None
            expense.expense_date = expense_in.expense_date
            expense.vendor_name = expense_in.vendor_name.strip()
            expense.vendor_tin = _clean(expense_in.vendor_tin)
            expense.vendor_address = _clean(expense_in.vendor_address)
            expense.payor_name = expense_in.payor_name.strip()
            expense.payor_type = payor_type
            expense.total_amount = expense_in.total_amount
            expense.description = _clean(expense_in.description)
            expense.or_number = _clean(expense_in.or_number)
            expense.paper_file_ref = _clean(expense_in.paper_file_ref)
            expense.suggested_funding_source = suggestion.funding_source
            expense.classification_rule_id = suggestion.rule_id
            expense.validation_json = validation.model_dump_json()
            expense.is_valid_receipt = validation.is_valid_receipt
            expense.status = "PENDING_REVIEW"
            expense.invalid_override_by_id = None
            expense.invalid_override_reason = None
            expense.updated_at = datetime.now(timezone.utc)

            split_rows = ExpenseService._split_rows(expense.id, portions, overridden, reason)
            db.add_all(split_rows)
            ExpenseService._apply_balance(portions, sign=-1)
            db.flush()

            ActivityLogRepository.insert(
                db=db,
                action_type="EXPENSE_UPDATED",
                entity_name="expenses",
                entity_id=expense.id,
                user_id=acting_user.id,
                details={
                    "previous_status": previous_status,
                    "before": before,
                    "after": {
                        "expense_date": expense.expense_date.isoformat(),
                        "vendor_name": expense.vendor_name,
                        "vendor_tin": expense.vendor_tin,
                        "vendor_address": expense.vendor_address,
                        "payor_name": expense.payor_name,
                        "payor_type": expense.payor_type,
                        "total_amount": str(expense.total_amount),
                        "description": expense.description,
                        "or_number": expense.or_number,
                        "paper_file_ref": expense.paper_file_ref,
                        "splits": ExpenseService._split_summary(portions),
                    },
                    "is_valid_receipt": validation.is_valid_receipt,
                    "validation_errors": validation.errors,
                },
                ip_address=client_ip,
                commit=False,
            )
            for i in overridden:
                ActivityLogRepository.insert(
                    db=db,
                    action_type="CLASSIFICATION_OVERRIDDEN",
                    entity_name="split_allocations",
                    entity_id=split_rows[i].id,
                    user_id=acting_user.id,
                    details={
                        "expense_id": expense.id,
                        "suggested": suggestion.funding_source,
                        "rule_id": suggestion.rule_id,
                        "chosen": split_rows[i].funding_source,
                        "amount": str(split_rows[i].allocated_amount),
                        "reason": reason,
                    },
                    ip_address=client_ip,
                    commit=False,
                )
            db.commit()
        except Exception:
            db.rollback()
            raise

        db.expire_all()
        saved = ExpenseRepository.get_by_id(db, expense.id)
        return ManualExpenseResponse(expense=serialize_expense(saved), validation=validation)

    # ------------------------------------------------------- attach receipt photo
    @staticmethod
    def attach_receipt(
        db: Session,
        expense_id: int,
        data: bytes,
        filename: str,
        acting_user: User,
        client_ip: str | None = None,
    ) -> ManualExpenseResponse:
        """Attach a receipt photo to an expense encoded manually (MVP #2, REQ-204)."""
        expense = ExpenseRepository.get_by_id(db, expense_id)
        if not expense:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Expense with ID {expense_id} not found.")
        if expense.status not in EDITABLE_STATUSES:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Cannot attach a receipt to a {expense.status} expense.")
        if expense.encoded_by_id != acting_user.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the encoder of this expense can attach its receipt.")
        scan = ReceiptService.scan(db, expense.project_id, data, filename, acting_user, client_ip)
        receipt = ReceiptImageRepository.get_by_id(db, scan.receipt.id)
        receipt.expense_id = expense.id
        ActivityLogRepository.insert(
            db=db,
            action_type="RECEIPT_ATTACHED",
            entity_name="expenses",
            entity_id=expense.id,
            user_id=acting_user.id,
            details={"receipt_image_id": receipt.id, "file_name": receipt.file_name},
            ip_address=client_ip,
            commit=False,
        )
        db.commit()
        project = ProjectRepository.get_by_id(db, expense.project_id)
        notices = []
        notice = ReceiptService.archive(db, receipt, project.project_code, acting_user.id)
        if notice:
            notices.append(notice)
        db.expire_all()
        saved = ExpenseRepository.get_by_id(db, expense.id)
        result = serialize_expense(saved)
        return ManualExpenseResponse(
            expense=result,
            validation=result.validation or ExpenseValidationResult(is_valid_receipt=saved.is_valid_receipt),
            notices=notices,
        )

    # -------------------------------------------------------------------- reads
    @staticmethod
    def list_expenses_by_project(
        db: Session,
        project_id: int,
        skip: int = 0,
        limit: int = 100,
        status_filter: str | None = None,
    ) -> ProjectExpensesListResponse:
        ExpenseService._get_project(db, project_id)
        items = ExpenseRepository.get_all_by_project(db, project_id, skip=skip, limit=limit, status=status_filter)
        return ProjectExpensesListResponse(
            project_id=project_id,
            items=[serialize_expense(e) for e in items],
            total_count=ExpenseRepository.count_by_project(db, project_id, status=status_filter),
        )

    @staticmethod
    def get_expense(
        db: Session,
        project_id: int,
        expense_id: int
    ) -> ExpenseRead:
        expense = ExpenseRepository.get_by_project_and_id(db, project_id, expense_id)
        if not expense:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Expense with ID {expense_id} not found in project {project_id}."
            )
        return serialize_expense(expense)

    @staticmethod
    def get_expense_by_id(db: Session, expense_id: int) -> ExpenseRead:
        expense = ExpenseRepository.get_by_id(db, expense_id)
        if not expense:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Expense with ID {expense_id} not found.")
        return serialize_expense(expense)
