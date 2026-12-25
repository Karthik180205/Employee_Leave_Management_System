import sqlite3
from pathlib import Path

from sqlalchemy import create_engine, text

from backend.database import Base
from backend.migrations.versions.v0003_feedback import upgrade as upgrade_feedback
from backend.models import FeedbackEntry
from backend.migrations.versions.v0002_enhancements import upgrade


def create_legacy_database(path: Path) -> None:
    connection = sqlite3.connect(path)
    connection.executescript(
        """
        CREATE TABLE users (
            id INTEGER PRIMARY KEY,
            name VARCHAR(120) NOT NULL,
            email VARCHAR(254) NOT NULL UNIQUE,
            password_hash VARCHAR(512) NOT NULL,
            role VARCHAR(20) NOT NULL,
            manager_id INTEGER
        );
        CREATE TABLE leave_types (
            id INTEGER PRIMARY KEY,
            name VARCHAR(40) NOT NULL UNIQUE
        );
        CREATE TABLE leave_balances (
            user_id INTEGER PRIMARY KEY,
            total_leaves INTEGER NOT NULL,
            used_leaves INTEGER NOT NULL
        );
        CREATE TABLE leave_requests (
            id INTEGER PRIMARY KEY,
            user_id INTEGER NOT NULL,
            leave_type_id INTEGER NOT NULL,
            start_date DATE NOT NULL,
            end_date DATE NOT NULL,
            total_days INTEGER NOT NULL,
            reason VARCHAR(500) NOT NULL,
            status VARCHAR(20) NOT NULL,
            created_at DATETIME NOT NULL,
            decided_at DATETIME,
            decided_by INTEGER
        );
        INSERT INTO users VALUES
            (1, 'Morgan Manager', 'manager@example.com', 'manager-hash', 'MANAGER', NULL),
            (2, 'Alex Employee', 'employee@example.com', 'employee-hash', 'EMPLOYEE', 1);
        INSERT INTO leave_types VALUES (1, 'Casual'), (2, 'Sick');
        INSERT INTO leave_balances VALUES (2, 20, 4);
        INSERT INTO leave_requests VALUES
            (8, 2, 1, '2026-03-01', '2026-03-04', 4, 'Approved history',
             'Approved', '2026-02-01T10:00:00', '2026-02-02T10:00:00', 1),
            (9, 2, 2, '2026-04-01', '2026-04-02', 2, 'Rejected history',
             'Rejected', '2026-03-01T10:00:00', '2026-03-02T10:00:00', 1),
            (10, 2, 1, '2026-05-01', '2026-05-01', 1, 'Pending history',
             'Pending', '2026-04-01T10:00:00', NULL, NULL);
        """
    )
    connection.commit()
    connection.close()


def test_legacy_migration_backups_preserves_decisions_and_balances(tmp_path: Path) -> None:
    database_path = tmp_path / "leave_management.db"
    create_legacy_database(database_path)
    engine = create_engine(f"sqlite:///{database_path}")

    backup_path = upgrade(engine, Base)

    assert backup_path is not None and backup_path.exists()
    backup = sqlite3.connect(backup_path)
    assert backup.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert backup.execute("SELECT COUNT(*) FROM leave_requests").fetchone()[0] == 3
    backup.close()

    with engine.connect() as connection:
        users = connection.execute(
            text("SELECT id, role, password_hash FROM users ORDER BY id")
        ).all()
        assert users == [
            (1, "MANAGER", "manager-hash"),
            (2, "EMPLOYEE", "employee-hash"),
        ]
        requests = connection.execute(
            text(
                "SELECT id, status, reason, total_days, manager_decided_by, balance_pool_key "
                "FROM leave_requests ORDER BY id"
            )
        ).all()
        assert requests == [
            (8, "MANAGER_APPROVED", "Approved history", 4, 1, "LEGACY_SHARED_20"),
            (9, "MANAGER_REJECTED", "Rejected history", 2, 1, None),
            (10, "PENDING", "Pending history", 1, None, "LEGACY_SHARED_20"),
        ]
        balance = connection.execute(
            text(
                "SELECT total_leaves, used_leaves, pool_key "
                "FROM leave_balances WHERE user_id = 2"
            )
        ).one()
        assert balance == (20, 4, "LEGACY_SHARED_20")
        decisions = connection.execute(
            text("SELECT COUNT(*) FROM leave_decision_history")
        ).scalar_one()
        assert decisions == 2
        version = connection.execute(
            text("SELECT MAX(version) FROM schema_migrations")
        ).scalar_one()
        assert version == 3
        request_columns = {
            row[1]
            for row in connection.exec_driver_sql(
                "PRAGMA table_info(leave_requests)"
            ).all()
        }
        assert {"assigned_manager_id", "event_entitlement_id", "chat_confirmation_id"} <= request_columns
        delegation_columns = {
            row[1]
            for row in connection.exec_driver_sql(
                "PRAGMA table_info(manager_delegations)"
            ).all()
        }
        assert "activated_by_id" in delegation_columns
        assert connection.exec_driver_sql("PRAGMA foreign_key_check").all() == []

    with engine.begin() as connection:
        connection.execute(
            text("UPDATE leave_requests SET balance_pool_key = NULL WHERE id = 10")
        )
    assert upgrade(engine, Base) is None
    with engine.connect() as connection:
        assert connection.execute(
            text("SELECT balance_pool_key FROM leave_requests WHERE id = 10")
        ).scalar_one() == "LEGACY_SHARED_20"
    engine.dispose()


def test_feedback_migration_is_additive_and_repeatable() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    FeedbackEntry.__table__.drop(engine)
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO users (id, name, email, password_hash, role, is_active) "
                "VALUES (1, 'Alex Employee', 'employee@example.com', 'hash', 'EMPLOYEE', 1)"
            )
        )
    upgrade_feedback(engine)
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO feedback "
                "(user_id, category, rating, subject, description, status, created_at, updated_at) "
                "VALUES (1, 'GENERAL', 5, 'Helpful', 'The portal works well.', "
                "'SUBMITTED', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
            )
        )

    upgrade_feedback(engine)

    with engine.connect() as connection:
        assert connection.execute(text("SELECT COUNT(*) FROM feedback")).scalar_one() == 1
        assert connection.execute(text("SELECT MAX(version) FROM schema_migrations")).scalar_one() == 4
        assert connection.execute(text("SELECT COUNT(*) FROM users")).scalar_one() == 1
        assert connection.exec_driver_sql("PRAGMA foreign_key_check").all() == []
    engine.dispose()
