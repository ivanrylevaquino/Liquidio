"""reports_and_evaluation

Revision ID: c3d4e5f6a7b8
Revises: b2c3d4e5f6a7
Create Date: 2026-12-08 10:10:00.000000

REQ-401 balance brought forward on each Form 3-A report.
REQ-405 report start timestamp for KPI K1.
REQ-406 System Usability Scale responses (KPI K15).
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = 'c3d4e5f6a7b8'
down_revision: Union[str, None] = 'b2c3d4e5f6a7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('liquidation_reports', schema=None) as batch_op:
        batch_op.add_column(sa.Column('prior_cumulative_dost', sa.Numeric(precision=12, scale=2), nullable=False, server_default='0'))
        batch_op.add_column(sa.Column('report_started_at', sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        'sus_responses',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=True),
        sa.Column('answers_json', sa.Text(), nullable=False),
        sa.Column('score', sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column('comment', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name='fk_sus_responses_user_id'),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('sus_responses', schema=None) as batch_op:
        batch_op.create_index('ix_sus_responses_user_id', ['user_id'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('sus_responses', schema=None) as batch_op:
        batch_op.drop_index('ix_sus_responses_user_id')
    op.drop_table('sus_responses')
    with op.batch_alter_table('liquidation_reports', schema=None) as batch_op:
        batch_op.drop_column('report_started_at')
        batch_op.drop_column('prior_cumulative_dost')
