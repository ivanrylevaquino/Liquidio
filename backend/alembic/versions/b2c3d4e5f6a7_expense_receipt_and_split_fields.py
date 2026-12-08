"""expense_receipt_and_split_fields

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-12-08 10:05:00.000000

REQ-105 OR/invoice number and paper file reference on expenses.
REQ-201/202/204 receipt scans that exist before the expense is confirmed.
REQ-301 rule priority and the suggestion stored on each expense.
REQ-302/303 split rows; a personal (NON_REIMBURSABLE) portion has no line item.
REQ-203/403 stored validation result and review timestamps.
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = 'b2c3d4e5f6a7'
down_revision: Union[str, None] = 'a1b2c3d4e5f6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Starter rules taken from the examples in SRS UC-3.1 / SDD FundingRuleEngine.
# They are ordinary rows: the office should review and edit them in the Rules screen.
# (Also written into database/schema.sql by scripts/export_schema.py.)
STARTER_RULES = [
    {'keyword_or_category': 'electricity', 'funding_source': 'CITU_COUNTERPART',
     'description': 'Utilities are institutional overhead (SRS UC-3.1 example)', 'priority': 10, 'is_active': True},
    {'keyword_or_category': 'orientation', 'funding_source': 'CITU_COUNTERPART',
     'description': 'Internal orientation is a counterpart cost (SRS UC-3.1 example)', 'priority': 10, 'is_active': True},
    {'keyword_or_category': 'overhead', 'funding_source': 'CITU_COUNTERPART',
     'description': 'Institutional overhead (SRS UC-3.1 example)', 'priority': 10, 'is_active': True},
    {'keyword_or_category': 'equipment', 'funding_source': 'DOST_REIMBURSABLE',
     'description': 'Project equipment is a direct cost (SDD FundingRuleEngine example)', 'priority': 20, 'is_active': True},
    {'keyword_or_category': 'travel', 'funding_source': 'DOST_REIMBURSABLE',
     'description': 'Project travel is a direct cost (SRS UC-3.1 example)', 'priority': 20, 'is_active': True},
    {'keyword_or_category': 'supplies', 'funding_source': 'DOST_REIMBURSABLE',
     'description': 'Research supplies are a direct cost (SRS UC-3.1 example)', 'priority': 30, 'is_active': True},
    {'keyword_or_category': 'contracted services', 'funding_source': 'DOST_REIMBURSABLE',
     'description': 'Contracted services are a direct cost (SRS UC-3.1 example)', 'priority': 30, 'is_active': True},
]


def upgrade() -> None:
    with op.batch_alter_table('classification_rules', schema=None) as batch_op:
        batch_op.add_column(sa.Column('priority', sa.Integer(), nullable=False, server_default='100'))
        batch_op.add_column(sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=True))

    with op.batch_alter_table('expenses', schema=None) as batch_op:
        batch_op.add_column(sa.Column('or_number', sa.String(length=50), nullable=True))
        batch_op.add_column(sa.Column('paper_file_ref', sa.String(length=100), nullable=True))
        batch_op.add_column(sa.Column('suggested_funding_source', sa.String(length=30), nullable=True))
        batch_op.add_column(sa.Column('classification_rule_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('validation_json', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('reviewed_at', sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True))
        batch_op.create_index('ix_expenses_or_number', ['or_number'], unique=False)
        batch_op.create_foreign_key(
            'fk_expenses_classification_rule_id', 'classification_rules', ['classification_rule_id'], ['id']
        )

    with op.batch_alter_table('split_allocations', schema=None) as batch_op:
        batch_op.alter_column('line_item_id', existing_type=sa.Integer(), nullable=True)

    with op.batch_alter_table('receipt_images', schema=None) as batch_op:
        batch_op.alter_column('expense_id', existing_type=sa.Integer(), nullable=True)
        batch_op.add_column(sa.Column('project_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('uploaded_by_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('content_type', sa.String(length=100), nullable=True))
        batch_op.add_column(sa.Column('storage_status', sa.String(length=20), nullable=False, server_default='LOCAL'))
        batch_op.add_column(sa.Column('ocr_fields_json', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('ocr_engine', sa.String(length=30), nullable=True))
        batch_op.create_index('ix_receipt_images_project_id', ['project_id'], unique=False)
        batch_op.create_foreign_key('fk_receipt_images_project_id', 'projects', ['project_id'], ['id'])
        batch_op.create_foreign_key('fk_receipt_images_uploaded_by_id', 'users', ['uploaded_by_id'], ['id'])

    rules = sa.table(
        'classification_rules',
        sa.column('keyword_or_category', sa.String),
        sa.column('funding_source', sa.String),
        sa.column('description', sa.String),
        sa.column('priority', sa.Integer),
        sa.column('is_active', sa.Boolean),
    )
    op.bulk_insert(rules, STARTER_RULES)


def downgrade() -> None:
    op.execute("DELETE FROM receipt_images WHERE expense_id IS NULL")
    with op.batch_alter_table('receipt_images', schema=None) as batch_op:
        batch_op.drop_constraint('fk_receipt_images_uploaded_by_id', type_='foreignkey')
        batch_op.drop_constraint('fk_receipt_images_project_id', type_='foreignkey')
        batch_op.drop_index('ix_receipt_images_project_id')
        batch_op.drop_column('ocr_engine')
        batch_op.drop_column('ocr_fields_json')
        batch_op.drop_column('storage_status')
        batch_op.drop_column('content_type')
        batch_op.drop_column('uploaded_by_id')
        batch_op.drop_column('project_id')
        batch_op.alter_column('expense_id', existing_type=sa.Integer(), nullable=False)

    op.execute("DELETE FROM split_allocations WHERE line_item_id IS NULL")
    with op.batch_alter_table('split_allocations', schema=None) as batch_op:
        batch_op.alter_column('line_item_id', existing_type=sa.Integer(), nullable=False)

    with op.batch_alter_table('expenses', schema=None) as batch_op:
        batch_op.drop_constraint('fk_expenses_classification_rule_id', type_='foreignkey')
        batch_op.drop_index('ix_expenses_or_number')
        batch_op.drop_column('updated_at')
        batch_op.drop_column('reviewed_at')
        batch_op.drop_column('validation_json')
        batch_op.drop_column('classification_rule_id')
        batch_op.drop_column('suggested_funding_source')
        batch_op.drop_column('paper_file_ref')
        batch_op.drop_column('or_number')

    with op.batch_alter_table('classification_rules', schema=None) as batch_op:
        batch_op.drop_column('created_at')
        batch_op.drop_column('priority')
