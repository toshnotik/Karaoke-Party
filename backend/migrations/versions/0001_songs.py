from alembic import op
import sqlalchemy as sa


revision = "0001_songs"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "songs",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("artist", sa.String(), nullable=False),
        sa.Column("year", sa.Integer()),
        sa.Column("audio_file", sa.String(), nullable=False),
        sa.Column("preview_start", sa.Integer(), nullable=False),
        sa.Column("preview_duration", sa.Integer(), nullable=False),
        sa.Column("chorus_start", sa.Float()),
        sa.Column("chorus_duration", sa.Float()),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.current_timestamp(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.current_timestamp(), nullable=False),
    )


def downgrade():
    op.drop_table("songs")
