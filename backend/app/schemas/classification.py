from decimal import Decimal
from typing import List, Literal
from pydantic import BaseModel, ConfigDict, Field

ClaimableSource = Literal["DOST_REIMBURSABLE", "CITU_COUNTERPART"]


class ClassificationRuleBase(BaseModel):
    keyword_or_category: str = Field(..., min_length=2, max_length=100)
    funding_source: ClaimableSource
    description: str | None = Field(default=None, max_length=255)
    priority: int = Field(default=100, ge=0, le=10000)
    is_active: bool = True


class ClassificationRuleCreate(ClassificationRuleBase):
    pass


class ClassificationRuleUpdate(ClassificationRuleBase):
    pass


class ClassificationRuleRead(ClassificationRuleBase):
    id: int
    model_config = ConfigDict(from_attributes=True)


class SuggestRequest(BaseModel):
    project_id: int
    line_item_id: int | None = None
    vendor_name: str | None = None
    description: str | None = None
    amount: Decimal | None = Field(default=None, ge=0)


class SuggestedSplitPart(BaseModel):
    funding_source: ClaimableSource
    line_item_id: int
    amount: Decimal


class SuggestionResponse(BaseModel):
    funding_source: ClaimableSource
    rule_id: int | None = None
    rule_keyword: str | None = None
    reason: str
    is_default: bool = False
    suggested_split: List[SuggestedSplitPart] = Field(default_factory=list)
    split_reason: str | None = None
