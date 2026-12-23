"""profiles.email: the team list and invitation checks need each member's address (Supabase keeps the master copy)."""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE app.profiles ADD COLUMN email text CHECK (email = lower(email) AND char_length(email) <= 254)"
    )
    op.execute("CREATE UNIQUE INDEX ux_profiles_email ON app.profiles (email)")


def downgrade() -> None:
    op.execute("ALTER TABLE app.profiles DROP COLUMN email")
