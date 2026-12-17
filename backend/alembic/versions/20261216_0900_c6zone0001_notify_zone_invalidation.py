"""Notify C6 subscribers of committed zone deactivation and deletion."""

from alembic import op

revision = "c6zone0001"
down_revision = "mapseed0001"
branch_labels = None
depends_on = None


def _replace_zone_update_trigger(columns: str) -> None:
    op.execute("DROP TRIGGER c6_zones_update_notify ON zones")
    op.execute(
        f"CREATE TRIGGER c6_zones_update_notify AFTER UPDATE OF {columns} ON zones "
        "FOR EACH STATEMENT EXECUTE FUNCTION c6_notify_event_counts()"
    )


def upgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    _replace_zone_update_trigger("name, is_active")
    op.execute(
        "CREATE TRIGGER c6_zones_delete_notify AFTER DELETE ON zones "
        "FOR EACH STATEMENT EXECUTE FUNCTION c6_notify_event_counts()"
    )


def downgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("DROP TRIGGER c6_zones_delete_notify ON zones")
    _replace_zone_update_trigger("name")
