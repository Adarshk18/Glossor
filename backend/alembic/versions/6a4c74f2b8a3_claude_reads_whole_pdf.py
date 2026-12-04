"""Claude reads the whole PDF: store its Anthropic file id, drop chunks

Documents are now uploaded to Anthropic's Files API and Claude reads the
whole PDF for each question, so the text chunks (and the Qdrant vectors they
pointed to) are no longer used.

Documents that finished processing before this change have no Anthropic
copy; they are marked failed with a note asking for a fresh upload.

Revision ID: 6a4c74f2b8a3
Revises: 676891a389c2
Create Date: 2026-12-04 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '6a4c74f2b8a3'
down_revision: Union[str, None] = '676891a389c2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

REUPLOAD_NOTE = (
    "Uploaded before Glossor switched to Claude reading the whole PDF. "
    "Please upload it again."
)


def upgrade() -> None:
    op.add_column('documents', sa.Column('anthropic_file_id', sa.String(), nullable=True))
    op.add_column('documents', sa.Column('page_count', sa.Integer(), nullable=True))

    op.execute(
        sa.text(
            "UPDATE documents SET status = 'failed', error_message = :note "
            "WHERE anthropic_file_id IS NULL AND status <> 'failed'"
        ).bindparams(note=REUPLOAD_NOTE)
    )

    op.drop_index(op.f('ix_chunks_vector_id'), table_name='chunks')
    op.drop_index(op.f('ix_chunks_id'), table_name='chunks')
    op.drop_index(op.f('ix_chunks_document_id'), table_name='chunks')
    op.drop_table('chunks')


def downgrade() -> None:
    # The chunks table comes back empty: its rows and vectors are gone.
    op.create_table('chunks',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('document_id', sa.UUID(), nullable=False),
    sa.Column('chunk_index', sa.Integer(), nullable=False),
    sa.Column('content', sa.Text(), nullable=False),
    sa.Column('vector_id', sa.String(), nullable=False),
    sa.Column('token_count', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['document_id'], ['documents.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_chunks_document_id'), 'chunks', ['document_id'], unique=False)
    op.create_index(op.f('ix_chunks_id'), 'chunks', ['id'], unique=False)
    op.create_index(op.f('ix_chunks_vector_id'), 'chunks', ['vector_id'], unique=True)

    op.drop_column('documents', 'page_count')
    op.drop_column('documents', 'anthropic_file_id')
