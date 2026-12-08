"""restore_user_roles

Revision ID: a1b2c3d4e5f6
Revises: 9a3c4e1b2d80
Create Date: 2026-12-08 10:00:00.000000

REQ-402: roles are separated again into ENCODER, APPROVER and ADMIN.
Accounts that were merged into the single USER role become ADMIN so nobody
loses access; an admin then assigns ENCODER / APPROVER roles in the Users tab.
"""
from typing import Sequence, Union
from alembic import op


revision: str = 'a1b2c3d4e5f6'
down_revision: Union[str, None] = '9a3c4e1b2d80'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("UPDATE users SET role = 'ADMIN' WHERE role = 'USER' OR role IS NULL")


def downgrade() -> None:
    op.execute("UPDATE users SET role = 'USER'")
