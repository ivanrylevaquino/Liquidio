"""
Optional AI narrative and chart data for a liquidation report (REQ-408, UC-5.1).

Core reporting never depends on this module. The Gemini API (free tier, as named
in SDD Module 5) is called only when GEMINI_API_KEY is set; any error, timeout or
empty answer falls back to a deterministic template. Only aggregated totals and
line-item names are sent, never vendor names, payors or receipt images.
"""
import logging
from decimal import Decimal
from typing import List

import httpx
from sqlalchemy.orm import Session

from backend.app.core.config import settings
from backend.app.models.user import User
from backend.app.repositories.activity_log_repository import ActivityLogRepository
from backend.app.schemas.insights import ChartBar, InsightsResponse
from backend.app.schemas.report import ReportDetail
from backend.app.services.report_narrative import template_narrative
from backend.app.services.report_service import ReportService

logger = logging.getLogger("liquidio.insights")
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def _prompt(r: ReportDetail) -> str:
    t = r.totals
    lines = "\n".join(
        f"- {li.item_code} {li.category_name}: approved {li.approved_dost}, prior {li.prior_dost}, "
        f"this report {li.this_report}, cumulative {li.cumulative}, balance {li.balance}"
        for li in r.line_items
    )
    return (
        "You write short executive summaries of research-grant liquidation reports for a university project office "
        "in the Philippines. Using ONLY the figures below, write exactly three short paragraphs: (1) what this report "
        "claims and the cumulative position against the approved DOST budget, (2) the main line items and the CIT-U "
        "counterpart total, (3) budget health and anything to watch. Amounts are in Philippine pesos (write 'PHP'). "
        "Do not invent figures, names or recommendations that are not supported by the data. Plain text, no headings.\n\n"
        f"Report: {r.summary.report_number}; period {r.summary.period_start} to {r.summary.period_end}\n"
        f"DOST claimed this report: {t.dost_this_report} ({t.item_count} items)\n"
        f"Prior cumulative DOST: {t.prior_cumulative_dost}; cumulative to date: {t.cumulative_dost}\n"
        f"Approved DOST budget: {t.approved_dost_budget}; balance: {t.balance_dost}\n"
        f"CIT-U counterpart in annex: {t.citu_this_report} ({t.annex_count} items)\n"
        f"Line items:\n{lines}\n"
    )


def gemini_narrative(r: ReportDetail, client: httpx.Client | None = None) -> str | None:
    if not settings.GEMINI_API_KEY:
        return None
    http = client or httpx.Client(timeout=20.0)
    try:
        resp = http.post(
            GEMINI_URL.format(model=settings.GEMINI_MODEL),
            headers={"x-goog-api-key": settings.GEMINI_API_KEY, "Content-Type": "application/json"},
            json={
                "contents": [{"parts": [{"text": _prompt(r)}]}],
                "generationConfig": {"temperature": 0.2, "maxOutputTokens": 700},
            },
        )
        if resp.status_code != 200:
            logger.info("Gemini returned %s; using template", resp.status_code)
            return None
        parts = resp.json()["candidates"][0]["content"]["parts"]
        text = "".join(p.get("text", "") for p in parts).strip()
        return text or None
    except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
        logger.info("Gemini unavailable (%s); using template", exc)
        return None


class InsightsService:
    @staticmethod
    def generate(db: Session, report_id: int, acting_user: User, client_ip: str | None,
                 client: httpx.Client | None = None) -> InsightsResponse:
        report = ReportService.detail(db, report_id)
        narrative = gemini_narrative(report, client)
        source = "gemini" if narrative else "template"
        notes: List[str] = []
        if narrative is None:
            narrative = template_narrative(report)
            if settings.GEMINI_API_KEY:
                notes.append("The AI service did not answer; a template summary is shown instead.")
        else:
            notes.append("AI-generated summary: check every figure against the report before using it.")

        ActivityLogRepository.insert(
            db=db,
            action_type="INSIGHTS_GENERATED",
            entity_name="liquidation_reports",
            entity_id=report_id,
            user_id=acting_user.id,
            details={"source": source, "report_number": report.summary.report_number},
            ip_address=client_ip,
        )
        return InsightsResponse(
            report_id=report_id,
            source=source,
            narrative=narrative,
            budget_vs_actual=[
                ChartBar(
                    item_code=li.item_code or "",
                    category_name=li.category_name or "",
                    approved_dost=li.approved_dost,
                    cumulative_dost=li.cumulative,
                    this_report=li.this_report,
                )
                for li in report.line_items
            ],
            dost_total=report.totals.dost_this_report,
            citu_total=report.totals.citu_this_report,
            notes=notes,
        )
