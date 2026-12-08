import re
from decimal import Decimal
from typing import List

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.app.models.classification_rule import ClassificationRule
from backend.app.models.line_item_budget import LineItemBudget
from backend.app.models.user import User
from backend.app.repositories.activity_log_repository import ActivityLogRepository
from backend.app.repositories.classification_rule_repository import ClassificationRuleRepository
from backend.app.repositories.line_item_budget_repository import LineItemBudgetRepository
from backend.app.repositories.project_repository import ProjectRepository
from backend.app.schemas.classification import (
    ClassificationRuleCreate,
    ClassificationRuleUpdate,
    SuggestedSplitPart,
    SuggestionResponse,
)

DOST = "DOST_REIMBURSABLE"
CITU = "CITU_COUNTERPART"


def _keyword_matches(keyword: str, text: str) -> bool:
    """Whole-word, case-insensitive match so 'travel' does not match 'unravel'."""
    kw = keyword.strip().lower()
    if not kw:
        return False
    pattern = r"(?<![a-z0-9])" + re.escape(kw) + r"(?![a-z0-9])"
    return re.search(pattern, text) is not None


class ClassificationService:
    """
    Deterministic funding-source rule engine (REQ-301, SDD FundingRuleEngine).
    Rules are evaluated by ascending priority, then longer keywords first, then id.
    The first keyword found in the vendor, description or line-item category wins.
    No match: the line item's own funding decides, otherwise DOST Reimbursable
    is suggested and staff are asked to review (SRS UC-3.1 alt flow 2a).
    """

    @staticmethod
    def suggest_for(
        rules: List[ClassificationRule],
        line_item: LineItemBudget | None,
        vendor_name: str | None,
        description: str | None,
        amount: Decimal | None = None,
    ) -> SuggestionResponse:
        parts = [vendor_name or "", description or ""]
        if line_item is not None:
            parts += [line_item.category_name or "", line_item.item_code or ""]
        text = " ".join(parts).lower()

        ordered = sorted(
            (r for r in rules if r.is_active),
            key=lambda r: (r.priority, -len(r.keyword_or_category or ""), r.id or 0),
        )
        suggestion: SuggestionResponse | None = None
        for rule in ordered:
            if _keyword_matches(rule.keyword_or_category, text):
                label = "DOST Reimbursable" if rule.funding_source == DOST else "CIT-U Counterpart"
                suggestion = SuggestionResponse(
                    funding_source=rule.funding_source,
                    rule_id=rule.id,
                    rule_keyword=rule.keyword_or_category,
                    reason=f"Rule '{rule.keyword_or_category}' → {label}"
                    + (f": {rule.description}" if rule.description else ""),
                )
                break

        if suggestion is None:
            if line_item is not None and Decimal(str(line_item.dost_allotment)) == 0 and Decimal(str(line_item.citu_allotment)) > 0:
                suggestion = SuggestionResponse(
                    funding_source=CITU,
                    reason=f"No rule matched; line item '{line_item.item_code}' only has a CIT-U counterpart allotment.",
                    is_default=True,
                )
            else:
                suggestion = SuggestionResponse(
                    funding_source=DOST,
                    reason="No rule matched; defaulting to DOST Reimbursable. Please review counterpart eligibility.",
                    is_default=True,
                )

        # Budget-aware split hint: DOST balance too small for the whole amount
        if (
            amount is not None
            and amount > 0
            and line_item is not None
            and suggestion.funding_source == DOST
        ):
            remaining_dost = Decimal(str(line_item.remaining_dost))
            if remaining_dost < amount:
                dost_part = max(remaining_dost, Decimal("0.00"))
                citu_part = amount - dost_part
                split: List[SuggestedSplitPart] = []
                if dost_part > 0:
                    split.append(SuggestedSplitPart(funding_source=DOST, line_item_id=line_item.id, amount=dost_part))
                split.append(SuggestedSplitPart(funding_source=CITU, line_item_id=line_item.id, amount=citu_part))
                suggestion.suggested_split = split
                suggestion.split_reason = (
                    f"Remaining DOST balance of '{line_item.item_code}' is PHP {remaining_dost:,.2f}; "
                    f"the excess PHP {citu_part:,.2f} could be charged to the CIT-U counterpart."
                )
        return suggestion

    @staticmethod
    def suggest(
        db: Session,
        project_id: int,
        line_item_id: int | None,
        vendor_name: str | None,
        description: str | None,
        amount: Decimal | None = None,
    ) -> SuggestionResponse:
        project = ProjectRepository.get_by_id(db, project_id)
        if not project:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project with ID {project_id} not found.")
        line_item = None
        if line_item_id is not None:
            line_item = LineItemBudgetRepository.get_by_project_and_id(db, project_id, line_item_id)
            if not line_item:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Line item with ID {line_item_id} not found in this project."
                )
        rules = ClassificationRuleRepository.get_all(db, include_inactive=False)
        return ClassificationService.suggest_for(rules, line_item, vendor_name, description, amount)

    # ------------------------------------------------------------------
    # Rule maintenance (ADMIN)
    # ------------------------------------------------------------------
    @staticmethod
    def list_rules(db: Session) -> List[ClassificationRule]:
        return ClassificationRuleRepository.get_all(db, include_inactive=True)

    @staticmethod
    def create_rule(db: Session, rule_in: ClassificationRuleCreate, acting_user: User, client_ip: str | None) -> ClassificationRule:
        rule = ClassificationRule(
            keyword_or_category=rule_in.keyword_or_category.strip().lower(),
            funding_source=rule_in.funding_source,
            description=rule_in.description,
            priority=rule_in.priority,
            is_active=rule_in.is_active,
        )
        created = ClassificationRuleRepository.create(db, rule)
        ActivityLogRepository.insert(
            db=db,
            action_type="RULE_CREATED",
            entity_name="classification_rules",
            entity_id=created.id,
            user_id=acting_user.id,
            details={
                "keyword": created.keyword_or_category,
                "funding_source": created.funding_source,
                "priority": created.priority,
                "is_active": created.is_active,
            },
            ip_address=client_ip,
        )
        return created

    @staticmethod
    def update_rule(
        db: Session, rule_id: int, rule_in: ClassificationRuleUpdate, acting_user: User, client_ip: str | None
    ) -> ClassificationRule:
        rule = ClassificationRuleRepository.get_by_id(db, rule_id)
        if not rule:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Rule with ID {rule_id} not found.")
        before = {
            "keyword": rule.keyword_or_category,
            "funding_source": rule.funding_source,
            "description": rule.description,
            "priority": rule.priority,
            "is_active": rule.is_active,
        }
        rule.keyword_or_category = rule_in.keyword_or_category.strip().lower()
        rule.funding_source = rule_in.funding_source
        rule.description = rule_in.description
        rule.priority = rule_in.priority
        rule.is_active = rule_in.is_active
        updated = ClassificationRuleRepository.update(db, rule)
        ActivityLogRepository.insert(
            db=db,
            action_type="RULE_UPDATED",
            entity_name="classification_rules",
            entity_id=updated.id,
            user_id=acting_user.id,
            details={
                "before": before,
                "after": {
                    "keyword": updated.keyword_or_category,
                    "funding_source": updated.funding_source,
                    "description": updated.description,
                    "priority": updated.priority,
                    "is_active": updated.is_active,
                },
            },
            ip_address=client_ip,
        )
        return updated
