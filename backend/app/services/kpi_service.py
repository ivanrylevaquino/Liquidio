import json
import statistics
from datetime import datetime, timezone
from decimal import Decimal
from typing import Iterable, List

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models.evaluation_baseline import EvaluationBaseline
from backend.app.models.expense import Expense
from backend.app.models.sus_response import SusResponse
from backend.app.models.user import User
from backend.app.repositories.activity_log_repository import ActivityLogRepository
from backend.app.repositories.evaluation_baseline_repository import EvaluationBaselineRepository
from backend.app.repositories.expense_repository import ExpenseRepository
from backend.app.repositories.project_repository import ProjectRepository
from backend.app.repositories.user_repository import UserRepository
from backend.app.schemas.kpi import (
    BaselineRow,
    BaselinesResponse,
    BaselinesUpdate,
    DurationStats,
    KpiEventResponse,
    KpiSummary,
    OcrFieldStat,
    ReportTiming,
    SusResult,
    SusSummary,
)


def _stats(values: Iterable[float]) -> DurationStats:
    vals = [float(v) for v in values if v is not None]
    if not vals:
        return DurationStats(count=0, mean=None, median=None, max=None)
    return DurationStats(
        count=len(vals),
        mean=round(statistics.mean(vals), 1),
        median=round(statistics.median(vals), 1),
        max=round(max(vals), 1),
    )


def _details(log) -> dict:
    try:
        return json.loads(log.details_json) or {}
    except (TypeError, ValueError):
        return {}


OCR_FIELD_LABELS = {
    "vendor_name": "Vendor name",
    "vendor_tin": "Vendor TIN",
    "vendor_address": "Vendor address",
    "expense_date": "Receipt date",
    "payor_name": "Payor",
    "total_amount": "Total amount",
    "or_number": "OR / invoice no.",
}

# SDD Table 4.3 phases and the As-Is baselines for K1 / K2 (REQ-406)
BASELINE_ROWS = [
    ("phase1", "1 · Collection & Encoding", "phase"),
    ("phase2", "2 · Capture, Validation & Storage", "phase"),
    ("phase3", "3 · Classification & Budget", "phase"),
    ("phase4", "4 · Approval & Reporting", "phase"),
    ("k1", "K1 · Report preparation (minutes per report)", "kpi"),
    ("k2", "K2 · Encoding (minutes per receipt)", "kpi"),
]


def sus_band(score: float | None) -> str | None:
    """Adjective rating from the mean SUS of each adjective in Bangor, Kortum & Miller (2009)."""
    if score is None:
        return None
    if score >= 85.5:
        return "Excellent"
    if score >= 71.4:
        return "Good"
    if score >= 50.9:
        return "OK"
    return "Poor"


def sus_score(answers: List[int]) -> float:
    """Standard SUS scoring: odd items (score-1), even items (5-score), sum x 2.5 -> 0..100."""
    total = 0
    for i, a in enumerate(answers, start=1):
        total += (a - 1) if i % 2 == 1 else (5 - a)
    return total * 2.5


class KpiService:
    """
    REQ-405: time stamps for encoding and report preparation, and the KPI read-out
    of SDD Table 4.2 that can be computed from the activity log. These are
    measurements of real use; they say nothing until the timed simulation is run.
    """

    @staticmethod
    def record_event(db: Session, event_type: str, project_id: int | None, acting_user: User, client_ip: str | None) -> KpiEventResponse:
        if project_id is not None and not ProjectRepository.get_by_id(db, project_id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project with ID {project_id} not found.")
        log = ActivityLogRepository.insert(
            db=db,
            action_type=event_type,
            entity_name="projects",
            entity_id=project_id,
            user_id=acting_user.id,
            details={"project_id": project_id},
            ip_address=client_ip,
        )
        started = log.timestamp
        if started.tzinfo is None:
            started = started.replace(tzinfo=timezone.utc)
        return KpiEventResponse(event_type=event_type, started_at=started)

    @staticmethod
    def summary(db: Session, project_id: int | None) -> KpiSummary:
        if project_id is not None:
            if not ProjectRepository.get_by_id(db, project_id):
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project with ID {project_id} not found.")
            expenses = ExpenseRepository.get_all_for_project_summary(db, project_id)
        else:
            expenses = list(db.execute(select(Expense)).scalars().all())
        expense_ids = {e.id for e in expenses}

        logs = ActivityLogRepository.get_by_actions(db, [
            "REPORT_GENERATED", "REPORT_EXPORTED", "EXPENSE_CREATED", "OCR_FIELD_CORRECTED",
            "EXPENSE_UPDATED", "EXPENSE_RETURNED", "RECEIPT_SCANNED",
        ])

        def in_scope(log, d) -> bool:
            if project_id is None:
                return True
            if d.get("project_id") is not None:
                return d.get("project_id") == project_id
            if d.get("expense_id") is not None:
                return d.get("expense_id") in expense_ids
            return log.entity_name == "expenses" and log.entity_id in expense_ids

        report_ids = set()
        report_numbers = {}
        first_export = {}
        generated_minutes = []
        encoding_all, encoding_ocr, encoding_manual = [], [], []
        corrections = edits = returns = scans = 0
        ocr_confirmed = 0
        field_corrected = {f: 0 for f in OCR_FIELD_LABELS}
        field_missed = {f: 0 for f in OCR_FIELD_LABELS}
        for log in logs:
            d = _details(log)
            if log.action_type == "REPORT_GENERATED" and in_scope(log, d):
                report_ids.add(log.entity_id)
                report_numbers[log.entity_id] = d.get("report_number") or f"Report #{log.entity_id}"
                if d.get("seconds_since_start") is not None:
                    generated_minutes.append((log.entity_id, d["seconds_since_start"] / 60))
            elif log.action_type == "REPORT_EXPORTED":
                if log.entity_id not in first_export and d.get("seconds_since_start") is not None:
                    first_export[log.entity_id] = d["seconds_since_start"] / 60
            elif log.action_type == "EXPENSE_CREATED" and in_scope(log, d):
                secs = d.get("encoding_seconds")
                if secs is not None:
                    encoding_all.append(secs)
                    (encoding_ocr if d.get("entry_mode") == "OCR" else encoding_manual).append(secs)
                if d.get("entry_mode") == "OCR":
                    ocr_confirmed += 1
            elif log.action_type == "OCR_FIELD_CORRECTED" and in_scope(log, d):
                field = d.get("field")
                if d.get("kind") == "filled_in":
                    if field in field_missed:
                        field_missed[field] += 1
                else:
                    corrections += 1
                    if field in field_corrected:
                        field_corrected[field] += 1
            elif log.action_type == "EXPENSE_UPDATED" and in_scope(log, d):
                edits += 1
            elif log.action_type == "EXPENSE_RETURNED" and in_scope(log, d):
                returns += 1
            elif log.action_type == "RECEIPT_SCANNED" and in_scope(log, d):
                scans += 1

        # K1: start of compilation to first export; fall back to start -> generation when never exported
        k1 = []
        k1_reports = []
        for report_id, gen_minutes in generated_minutes:
            minutes = first_export.get(report_id, gen_minutes)
            k1.append(minutes)
            k1_reports.append(ReportTiming(report_id=report_id, report_number=report_numbers.get(report_id, ""),
                                           minutes=round(minutes, 1)))
        ocr_fields = []
        for field, label in OCR_FIELD_LABELS.items():
            corrected, missed = field_corrected[field], field_missed[field]
            kept = max(ocr_confirmed - corrected - missed, 0)
            ocr_fields.append(OcrFieldStat(
                field=field, label=label, receipts=ocr_confirmed, corrected=corrected, missed=missed,
                kept_pct=round(kept / ocr_confirmed * 100, 1) if ocr_confirmed else None,
            ))
        live = [e for e in expenses if e.status != "REJECTED"]
        with_receipt = sum(1 for e in live if e.receipt_images)
        with_funding = sum(1 for e in live if any(s.funding_source in ("DOST_REIMBURSABLE", "CITU_COUNTERPART") for s in e.splits))
        matched = [e for e in live if e.classification_rule_id is not None]
        agree = sum(1 for e in matched if not any(s.is_overridden for s in e.splits))

        sus = SusService.summary(db)
        notes = [
            "Durations are measured from the activity log; they need the timed simulation (SDD §4.6) before they say anything about the As-Is baseline.",
        ]
        return KpiSummary(
            project_id=project_id,
            k1_report_minutes=_stats(k1),
            k1_within_target=sum(1 for m in k1 if m <= 60),
            k2_encoding_seconds=_stats(encoding_all),
            k2_encoding_seconds_ocr=_stats(encoding_ocr),
            k2_encoding_seconds_manual=_stats(encoding_manual),
            k5_evidence_linkage_pct=round(with_receipt / len(live) * 100, 1) if live else None,
            k8_funding_coverage_pct=round(with_funding / len(live) * 100, 1) if live else None,
            k9_classification_agreement_pct=round(agree / len(matched) * 100, 1) if matched else None,
            k9_rule_matched_expenses=len(matched),
            k10_ocr_field_corrections=corrections,
            k10_expense_edits=edits,
            k10_expenses_returned=returns,
            k15_sus_mean=sus.mean,
            k15_sus_responses=sus.responses,
            receipts_scanned=scans,
            expenses_total=len(expenses),
            k1_reports=k1_reports,
            ocr_receipts_confirmed=ocr_confirmed,
            ocr_fields=ocr_fields,
            notes=notes,
        )

    # ------------------------------------------------------------------
    # Timed-simulation baselines (SDD Table 4.3)
    # ------------------------------------------------------------------
    @staticmethod
    def get_baselines(db: Session) -> BaselinesResponse:
        stored = {b.key: b for b in EvaluationBaselineRepository.get_all(db)}
        rows = []
        latest = None
        for key, label, kind in BASELINE_ROWS:
            b = stored.get(key)
            rows.append(BaselineRow(
                key=key, label=label, kind=kind,
                as_is_minutes=b.as_is_minutes if b else None,
                to_be_minutes=b.to_be_minutes if b and kind == "phase" else None,
                note=b.note if b else None,
            ))
            if b and b.updated_at and (latest is None or b.updated_at > latest.updated_at):
                latest = b
        updated_by = None
        if latest and latest.updated_by_id:
            user = UserRepository.get_by_id(db, latest.updated_by_id)
            updated_by = user.full_name if user else None
        return BaselinesResponse(rows=rows, updated_at=latest.updated_at if latest else None, updated_by=updated_by)

    @staticmethod
    def save_baselines(db: Session, body: BaselinesUpdate, acting_user: User, client_ip: str | None) -> BaselinesResponse:
        allowed = {key: kind for key, _label, kind in BASELINE_ROWS}
        unknown = [r.key for r in body.rows if r.key not in allowed]
        if unknown:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unknown baseline key(s): {', '.join(unknown)}")
        now = datetime.now(timezone.utc)
        changes = []
        try:
            for r in body.rows:
                row = EvaluationBaselineRepository.get_by_key(db, r.key)
                if row is None:
                    row = EvaluationBaselineRepository.add(db, EvaluationBaseline(key=r.key))
                before = {"as_is": str(row.as_is_minutes) if row.as_is_minutes is not None else None,
                          "to_be": str(row.to_be_minutes) if row.to_be_minutes is not None else None}
                row.as_is_minutes = r.as_is_minutes
                row.to_be_minutes = r.to_be_minutes if allowed[r.key] == "phase" else None
                row.note = (r.note or "").strip() or None
                row.updated_by_id = acting_user.id
                row.updated_at = now
                after = {"as_is": str(row.as_is_minutes) if row.as_is_minutes is not None else None,
                         "to_be": str(row.to_be_minutes) if row.to_be_minutes is not None else None}
                if before != after:
                    changes.append({"key": r.key, "before": before, "after": after})
            ActivityLogRepository.insert(
                db=db,
                action_type="BASELINES_UPDATED",
                entity_name="evaluation_baselines",
                entity_id=None,
                user_id=acting_user.id,
                details={"changes": changes},
                ip_address=client_ip,
                commit=False,
            )
            db.commit()
        except Exception:
            db.rollback()
            raise
        return KpiService.get_baselines(db)


class SusService:
    """System Usability Scale questionnaire (REQ-406, KPI K15)."""

    @staticmethod
    def submit(db: Session, answers: List[int], comment: str | None, acting_user: User) -> SusResult:
        if any(a not in (1, 2, 3, 4, 5) for a in answers):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Each SUS answer must be between 1 and 5.")
        score = sus_score(answers)
        row = SusResponse(
            user_id=acting_user.id,
            answers_json=json.dumps(answers),
            score=Decimal(str(score)),
            comment=(comment or "").strip() or None,
        )
        db.add(row)
        db.flush()
        ActivityLogRepository.insert(
            db=db,
            action_type="SUS_SUBMITTED",
            entity_name="sus_responses",
            entity_id=row.id,
            user_id=acting_user.id,
            details={"score": score},
            commit=False,
        )
        db.commit()
        return SusResult(id=row.id, score=score)

    @staticmethod
    def summary(db: Session) -> SusSummary:
        rows = list(db.execute(select(SusResponse)).scalars().all())
        if not rows:
            return SusSummary(responses=0, mean=None, median=None, min=None, max=None, meets_target=None,
                              item_means=[None] * 10, item_contributions=[None] * 10, scores=[], band=None)
        scores = [float(r.score) for r in rows]
        answers = [json.loads(r.answers_json) for r in rows]
        item_means = [round(statistics.mean(a[i] for a in answers), 2) for i in range(10)]
        # Odd statements are positive (answer - 1), even ones negative (5 - answer): 0-4 points each
        item_contributions = [round(statistics.mean((a[i] - 1) if i % 2 == 0 else (5 - a[i]) for a in answers), 2)
                              for i in range(10)]
        mean = round(statistics.mean(scores), 1)
        return SusSummary(
            responses=len(rows),
            mean=mean,
            median=round(statistics.median(scores), 1),
            min=min(scores),
            max=max(scores),
            meets_target=mean >= 70,
            item_means=item_means,
            item_contributions=item_contributions,
            scores=sorted(scores),
            band=sus_band(mean),
        )
