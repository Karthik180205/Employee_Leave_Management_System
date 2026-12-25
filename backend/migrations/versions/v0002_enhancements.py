from datetime import date, datetime
from pathlib import Path
import sqlite3
from zoneinfo import ZoneInfo

from sqlalchemy import Engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase

CURRENT_VERSION = 3
KOLKATA = ZoneInfo("Asia/Kolkata")


def _table_exists(connection: sqlite3.Connection, name: str) -> bool:
    return connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (name,),
    ).fetchone() is not None


def _columns(connection: sqlite3.Connection, table: str) -> set[str]:
    return {row[1] for row in connection.execute(f'PRAGMA table_info("{table}")')}


def _backup_database(engine: Engine) -> Path | None:
    database_path = make_url(str(engine.url)).database
    if not database_path or database_path == ":memory:":
        return None

    source_path = Path(database_path)
    if not source_path.is_absolute():
        source_path = Path.cwd() / source_path
    if not source_path.exists():
        return None

    backup_dir = source_path.parent / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(KOLKATA).strftime("%Y%m%d-%H%M%S-%f")
    backup_path = backup_dir / (
        f"{source_path.stem}-before-v{CURRENT_VERSION}-{timestamp}.sqlite3"
    )
    source = sqlite3.connect(source_path)
    destination = sqlite3.connect(backup_path)
    try:
        source.backup(destination)
        integrity = destination.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            raise RuntimeError(f"SQLite backup integrity check failed: {integrity}")
    finally:
        destination.close()
        source.close()
    return backup_path


def _rebuild_legacy_tables(connection: sqlite3.Connection) -> None:
    year = datetime.now(KOLKATA).date().year
    period_start = date(year, 1, 1).isoformat()
    period_end = date(year, 12, 31).isoformat()

    connection.execute(
        """
        CREATE TABLE users_new (
            id INTEGER NOT NULL PRIMARY KEY,
            name VARCHAR(120) NOT NULL,
            email VARCHAR(254) NOT NULL UNIQUE,
            password_hash VARCHAR(512) NOT NULL,
            role VARCHAR(20) NOT NULL CHECK (role IN ('EMPLOYEE', 'MANAGER', 'HR')),
            manager_id INTEGER REFERENCES users(id),
            employment_start_date DATE,
            is_active BOOLEAN NOT NULL DEFAULT 1
        )
        """
    )
    connection.execute(
        """
        INSERT INTO users_new
            (id, name, email, password_hash, role, manager_id, employment_start_date, is_active)
        SELECT id, name, email, password_hash, role, manager_id, NULL, 1
        FROM users
        """
    )
    connection.execute("DROP TABLE users")
    connection.execute("ALTER TABLE users_new RENAME TO users")

    connection.execute(
        """
        CREATE TABLE leave_types_new (
            id INTEGER NOT NULL PRIMARY KEY,
            name VARCHAR(80) NOT NULL UNIQUE,
            code VARCHAR(40) NOT NULL UNIQUE,
            description TEXT NOT NULL DEFAULT '',
            annual_entitlement INTEGER,
            max_days_per_request INTEGER,
            minimum_advance_working_days INTEGER NOT NULL DEFAULT 0,
            minimum_service_days INTEGER,
            paid BOOLEAN NOT NULL DEFAULT 1,
            eligibility_criteria TEXT,
            requires_document BOOLEAN NOT NULL DEFAULT 0,
            documentation_threshold_days INTEGER,
            retrospective_allowed BOOLEAN NOT NULL DEFAULT 0,
            carry_forward_allowed BOOLEAN NOT NULL DEFAULT 0,
            maximum_carry_forward_days INTEGER,
            accrues_over_time BOOLEAN NOT NULL DEFAULT 0,
            balance_deduction BOOLEAN NOT NULL DEFAULT 1,
            entitlement_type VARCHAR(20) NOT NULL DEFAULT 'ANNUAL',
            count_weekends BOOLEAN NOT NULL DEFAULT 1,
            count_holidays BOOLEAN NOT NULL DEFAULT 1,
            balance_pool_key VARCHAR(80),
            event_limit_per_year INTEGER,
            active BOOLEAN NOT NULL DEFAULT 1
        )
        """
    )
    connection.execute(
        """
        INSERT INTO leave_types_new
            (id, name, code, description, minimum_advance_working_days, paid,
             retrospective_allowed, balance_deduction, entitlement_type,
             count_weekends, count_holidays, active)
        SELECT id,
            CASE lower(name)
                WHEN 'casual' THEN 'Casual Leave'
                WHEN 'sick' THEN 'Sick Leave'
                ELSE name
            END,
            upper(replace(name, ' ', '_')),
            'Legacy leave type; policy configuration is seeded separately.',
            0, 1, 1, 1, 'ANNUAL', 1, 1, 1
        FROM leave_types
        """
    )
    connection.execute("DROP TABLE leave_types")
    connection.execute("ALTER TABLE leave_types_new RENAME TO leave_types")

    connection.execute(
        """
        CREATE TABLE leave_balances_new (
            id INTEGER NOT NULL PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id),
            pool_key VARCHAR(80) NOT NULL,
            period_start DATE NOT NULL,
            period_end DATE NOT NULL,
            total_leaves INTEGER NOT NULL DEFAULT 0 CHECK (total_leaves >= 0),
            used_leaves INTEGER NOT NULL DEFAULT 0
                CHECK (used_leaves >= 0 AND used_leaves <= total_leaves),
            CHECK (period_end >= period_start),
            UNIQUE (user_id, pool_key, period_start, period_end)
        )
        """
    )
    connection.execute(
        """
        INSERT INTO leave_balances_new
            (id, user_id, pool_key, period_start, period_end, total_leaves, used_leaves)
        SELECT user_id, user_id, 'LEGACY_SHARED_20', ?, ?, total_leaves, used_leaves
        FROM leave_balances
        """,
        (period_start, period_end),
    )
    connection.execute("DROP TABLE leave_balances")
    connection.execute("ALTER TABLE leave_balances_new RENAME TO leave_balances")

    connection.execute(
        """
        CREATE TABLE leave_requests_new (
            id INTEGER NOT NULL PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id),
            leave_type_id INTEGER NOT NULL REFERENCES leave_types(id),
            start_date DATE NOT NULL,
            end_date DATE NOT NULL,
            total_days INTEGER NOT NULL CHECK (total_days > 0),
            reason VARCHAR(500) NOT NULL,
            status VARCHAR(24) NOT NULL CHECK
                (status IN ('PENDING', 'MANAGER_APPROVED', 'MANAGER_REJECTED', 'HR_REJECTED')),
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL,
            original_manager_id INTEGER REFERENCES users(id),
            assigned_manager_id INTEGER REFERENCES users(id),
            manager_decided_at DATETIME,
            manager_decided_by INTEGER REFERENCES users(id),
            manager_rejection_reason VARCHAR(1000),
            hr_reviewed_at DATETIME,
            hr_reviewed_by INTEGER REFERENCES users(id),
            hr_rejection_reason VARCHAR(1000),
            balance_pool_key VARCHAR(80),
            event_entitlement_id INTEGER REFERENCES leave_event_entitlements(id),
            chat_confirmation_id VARCHAR(64) UNIQUE,
            balance_deducted INTEGER NOT NULL DEFAULT 0 CHECK (balance_deducted >= 0),
            submission_source VARCHAR(20) NOT NULL DEFAULT 'MANUAL',
            event_reference VARCHAR(160),
            requires_manager_assignment BOOLEAN NOT NULL DEFAULT 0,
            CHECK (end_date >= start_date)
        )
        """
    )
    connection.execute(
        """
        INSERT INTO leave_requests_new
            (id, user_id, leave_type_id, start_date, end_date, total_days, reason, status,
             created_at, updated_at, original_manager_id, assigned_manager_id, manager_decided_at,
             manager_decided_by, balance_pool_key, event_entitlement_id, balance_deducted, submission_source,
             requires_manager_assignment)
        SELECT r.id, r.user_id, r.leave_type_id, r.start_date, r.end_date, r.total_days,
            r.reason,
            CASE r.status
                WHEN 'Pending' THEN 'PENDING'
                WHEN 'Approved' THEN 'MANAGER_APPROVED'
                WHEN 'Rejected' THEN 'MANAGER_REJECTED'
                ELSE r.status
            END,
            r.created_at, r.created_at, u.manager_id, u.manager_id, r.decided_at, r.decided_by,
            CASE
                WHEN r.status IN ('Pending', 'Approved') THEN 'LEGACY_SHARED_20'
                ELSE NULL
            END,
            NULL,
            CASE WHEN r.status = 'Approved' THEN r.total_days ELSE 0 END,
            'MANUAL', CASE WHEN u.manager_id IS NULL THEN 1 ELSE 0 END
        FROM leave_requests AS r
        JOIN users AS u ON u.id = r.user_id
        """
    )
    connection.execute("DROP TABLE leave_requests")
    connection.execute("ALTER TABLE leave_requests_new RENAME TO leave_requests")


def _ensure_v3_columns(connection: sqlite3.Connection) -> None:
    if _table_exists(connection, "leave_requests") and (
        "event_entitlement_id" not in _columns(connection, "leave_requests")
    ):
        connection.execute(
            "ALTER TABLE leave_requests ADD COLUMN event_entitlement_id "
            "INTEGER REFERENCES leave_event_entitlements(id)"
        )
    if _table_exists(connection, "manager_delegations") and (
        "activated_by_id" not in _columns(connection, "manager_delegations")
    ):
        connection.execute(
            "ALTER TABLE manager_delegations ADD COLUMN activated_by_id "
            "INTEGER REFERENCES users(id)"
        )
    if _table_exists(connection, "leave_requests") and (
        "chat_confirmation_id" not in _columns(connection, "leave_requests")
    ):
        connection.execute(
            "ALTER TABLE leave_requests ADD COLUMN chat_confirmation_id VARCHAR(64)"
        )
    if _table_exists(connection, "leave_requests"):
        connection.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_leave_request_chat_confirmation "
            "ON leave_requests(chat_confirmation_id)"
        )


def _backfill_pending_balance_pools(connection: sqlite3.Connection) -> None:
    if not _table_exists(connection, "leave_requests") or not _table_exists(
        connection, "leave_balances"
    ):
        return
    connection.execute(
        """
        UPDATE leave_requests
        SET balance_pool_key = (
            SELECT CASE
                WHEN EXISTS (
                    SELECT 1
                    FROM leave_balances AS b
                    WHERE b.user_id = leave_requests.user_id
                      AND b.pool_key = p.balance_pool_key
                      AND b.period_start <= leave_requests.start_date
                      AND b.period_end >= leave_requests.end_date
                ) THEN p.balance_pool_key
                ELSE 'LEGACY_SHARED_20'
            END
            FROM leave_types AS p
            WHERE p.id = leave_requests.leave_type_id
        )
        WHERE leave_requests.status = 'PENDING'
          AND leave_requests.balance_pool_key IS NULL
          AND EXISTS (
              SELECT 1
              FROM leave_types AS p
              WHERE p.id = leave_requests.leave_type_id
                AND p.balance_deduction = 1
                AND EXISTS (
                    SELECT 1
                    FROM leave_balances AS b
                    WHERE b.user_id = leave_requests.user_id
                      AND b.period_start <= leave_requests.start_date
                      AND b.period_end >= leave_requests.end_date
                      AND b.pool_key IN (p.balance_pool_key, 'LEGACY_SHARED_20')
                )
          )
        """
    )


def upgrade(engine: Engine, base: type[DeclarativeBase]) -> Path | None:
    raw = engine.raw_connection()
    connection = raw.driver_connection
    backup_path: Path | None = None
    try:
        if _table_exists(connection, "schema_migrations"):
            version_row = connection.execute(
                "SELECT MAX(version) FROM schema_migrations"
            ).fetchone()
            version = version_row[0] or 0
        else:
            version = 0

        if version < 2 and _table_exists(connection, "users"):
            if not {"code", "active"}.issubset(_columns(connection, "leave_types")):
                backup_path = _backup_database(engine)
                connection.execute("PRAGMA foreign_keys=OFF")
                try:
                    connection.execute("BEGIN IMMEDIATE")
                    _rebuild_legacy_tables(connection)
                    connection.commit()
                except Exception:
                    connection.rollback()
                    raise
                finally:
                    connection.execute("PRAGMA foreign_keys=ON")

        raw.commit()
    finally:
        raw.close()

    base.metadata.create_all(bind=engine)
    raw = engine.raw_connection()
    connection = raw.driver_connection
    try:
        _ensure_v3_columns(connection)
        _backfill_pending_balance_pools(connection)
        connection.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations "
            "(version INTEGER PRIMARY KEY, applied_at DATETIME NOT NULL)"
        )
        connection.execute(
            "INSERT OR IGNORE INTO schema_migrations (version, applied_at) VALUES (?, ?)",
            (CURRENT_VERSION, datetime.now(KOLKATA).isoformat()),
        )
        raw.commit()

        if _table_exists(connection, "leave_decision_history"):
            connection.execute(
                """
                INSERT INTO leave_decision_history
                    (leave_request_id, previous_status, new_status, actor_id, occurred_at,
                     reason, source)
                SELECT r.id, NULL, r.status, r.manager_decided_by, r.manager_decided_at,
                    NULL, 'LEGACY_MIGRATION'
                FROM leave_requests AS r
                WHERE r.status IN ('MANAGER_APPROVED', 'MANAGER_REJECTED')
                  AND NOT EXISTS (
                      SELECT 1 FROM leave_decision_history AS h
                      WHERE h.leave_request_id = r.id
                        AND h.source = 'LEGACY_MIGRATION'
                  )
                """
            )
            raw.commit()
    finally:
        raw.close()
    return backup_path
