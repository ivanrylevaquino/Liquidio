"""plain_rule_descriptions

Revision ID: e5f6a7b8c9d0
Revises: d4e5f6a7b8c9
Create Date: 2026-12-12 12:00:00.000000

Drop the document references "(SRS UC-3.1 example)" and "(SDD FundingRuleEngine example)" from the seeded charging-rule
descriptions so users see plain wording on the Rules screen.
"""
from typing import Sequence, Union
from alembic import op


revision: str = 'e5f6a7b8c9d0'
down_revision: Union[str, None] = 'd4e5f6a7b8c9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SUFFIXES = (' (SRS UC-3.1 example)', ' (SDD FundingRuleEngine example)')


def upgrade() -> None:
    for suffix in SUFFIXES:
        op.execute(
            f"UPDATE classification_rules SET description = REPLACE(description, '{suffix}', '') "
            f"WHERE description LIKE '%{suffix}'"
        )


def downgrade() -> None:
    pass  # wording only; nothing to restore
