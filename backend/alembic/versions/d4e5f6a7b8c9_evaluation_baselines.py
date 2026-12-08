"""evaluation_baselines

Revision ID: d4e5f6a7b8c9
Revises: c3d4e5f6a7b8
Create Date: 2026-12-09 12:00:00.000000

REQ-406: store the timed-simulation results (SDD Table 4.3) and the As-Is
baselines for K1/K2 so the evaluation screen can show before-and-after.
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = 'd4e5f6a7b8c9'
down_revision: Union[str, None] = 'c3d4e5f6a7b8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'evaluation_baselines',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('key', sa.String(length=50), nullable=False),
        sa.Column('as_is_minutes', sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column('to_be_minutes', sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column('note', sa.String(length=255), nullable=True),
        sa.Column('updated_by_id', sa.Integer(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['updated_by_id'], ['users.id'], name='fk_evaluation_baselines_updated_by_id'),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('evaluation_baselines', schema=None) as batch_op:
        batch_op.create_index('ix_evaluation_baselines_key', ['key'], unique=True)


def downgrade() -> None:
    with op.batch_alter_table('evaluation_baselines', schema=None) as batch_op:
        batch_op.drop_index('ix_evaluation_baselines_key')
    op.drop_table('evaluation_baselines')
