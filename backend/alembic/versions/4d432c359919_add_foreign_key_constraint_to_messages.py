"""add foreign key constraint to messages

Revision ID: 4d432c359919
Revises: 3c5dd9f553ae
Create Date: 2025-10-08 11:43:03.267124

"""

from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "4d432c359919"
down_revision: Union[str, Sequence[str], None] = "3c5dd9f553ae"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Add foreign key constraint to messages.session_id
    op.create_foreign_key(
        "fk_messages_session_id_sessions",
        "messages",
        "sessions",
        ["session_id"],
        ["id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    """Downgrade schema."""
    # Remove foreign key constraint
    op.drop_constraint("fk_messages_session_id_sessions", "messages", type_="foreignkey")
