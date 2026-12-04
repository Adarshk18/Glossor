"""Tagged messages and saved sources on chat messages

reply_to_id: the earlier message a question tags (set to NULL if that
message is deleted). sources: the cited pages of an answer, so they show
again when a conversation is reopened.

Revision ID: b35179773d78
Revises: 6a4c74f2b8a3
Create Date: 2026-12-04 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b35179773d78'
down_revision: Union[str, None] = '6a4c74f2b8a3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('chat_messages', sa.Column('reply_to_id', sa.UUID(), nullable=True))
    op.create_foreign_key(
        'chat_messages_reply_to_id_fkey',
        'chat_messages',
        'chat_messages',
        ['reply_to_id'],
        ['id'],
        ondelete='SET NULL',
    )
    op.add_column('chat_messages', sa.Column('sources', sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column('chat_messages', 'sources')
    op.drop_constraint('chat_messages_reply_to_id_fkey', 'chat_messages', type_='foreignkey')
    op.drop_column('chat_messages', 'reply_to_id')
