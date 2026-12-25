from datetime import datetime, timezone

from sqlalchemy.engine import Engine

from backend.models import FeedbackEntry

CURRENT_VERSION = 4


def upgrade(engine: Engine) -> None:
    FeedbackEntry.__table__.create(bind=engine, checkfirst=True)
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TABLE IF NOT EXISTS schema_migrations "
            "(version INTEGER PRIMARY KEY, applied_at DATETIME NOT NULL)"
        )
        connection.exec_driver_sql(
            "INSERT OR IGNORE INTO schema_migrations (version, applied_at) VALUES (?, ?)",
            (CURRENT_VERSION, datetime.now(timezone.utc).isoformat()),
        )
