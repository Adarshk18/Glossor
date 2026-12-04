"""Plain-language failure messages on documents

Earlier versions stored the raw exception text when a PDF failed to process
("An unexpected error occurred during processing: ...", "Failed to read PDF
file: ..."). Those rows get the plain messages the app uses now.

Revision ID: 147cebcfdd0e
Revises: b35179773d78
Create Date: 2026-12-04 19:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '147cebcfdd0e'
down_revision: Union[str, None] = 'b35179773d78'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

PROCESSING_FAILED = (
    "Something went wrong while reading this PDF. Please delete it and upload it again."
)
UNREADABLE = (
    "We couldn't open this file as a PDF. It may be damaged: try saving it "
    "as a PDF again, then upload it."
)


def upgrade() -> None:
    update = (
        "UPDATE documents SET error_message = :note "
        "WHERE status = 'failed' AND error_message ILIKE :pattern"
    )
    op.execute(
        sa.text(update).bindparams(note=PROCESSING_FAILED, pattern="An unexpected error occ%")
    )
    op.execute(
        sa.text(update).bindparams(note=UNREADABLE, pattern="Failed to read PDF file%")
    )


def downgrade() -> None:
    # The original exception texts weren't kept, and the plain messages are
    # still correct on an older version.
    pass
