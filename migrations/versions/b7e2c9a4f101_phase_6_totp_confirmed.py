"""phase 6 totp_confirmed flag on user

Revision ID: b7e2c9a4f101
Revises: c80979f1acac
Create Date: 2026-12-24

Once an Authority user completes TOTP setup, later logins go straight
to /totp/verify instead of repeating setup on every sign-in.
"""
from alembic import op
import sqlalchemy as sa


revision = 'b7e2c9a4f101'
down_revision = 'c80979f1acac'
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    cols = [c["name"] for c in sa.inspect(bind).get_columns("user")]
    if "totp_confirmed" not in cols:
        with op.batch_alter_table('user', schema=None) as batch_op:
            batch_op.add_column(sa.Column('totp_confirmed', sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade():
    bind = op.get_bind()
    cols = [c["name"] for c in sa.inspect(bind).get_columns("user")]
    if "totp_confirmed" in cols:
        with op.batch_alter_table('user', schema=None) as batch_op:
            batch_op.drop_column('totp_confirmed')
