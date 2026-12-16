"""Tests for non-destructive startup schema sync against old SQLite & Postgres schemas."""

from contextlib import contextmanager
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import Column, DateTime, Integer, String, create_engine, inspect, text
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db, utcnow
from app.main import app
from app.models import Duel, Room, RoomPlayer, User
from app.schema_sync import _build_add_column_sql, ensure_schema_synced
from app.security import hash_secret


def _create_old_303d649_sqlite_db(db_path: Path):
    """Build a populated SQLite database matching commit 303d649 BEFORE scaling columns/indexes/tables."""
    old_engine = create_engine(f"sqlite:///{db_path.as_posix()}", connect_args={"check_same_thread": False})

    # Start from current tables, then recreate modified tables with their exact 303d649 schemas
    # and drop global_sync_state so ensure_schema_synced has real work to do.
    Base.metadata.create_all(bind=old_engine)
    with old_engine.begin() as conn:
        for t in ("global_sync_state", "room_player_problems", "room_problems", "room_players", "rooms", "duels", "notifications", "password_reset_tokens", "matchmaking_queue"):
            conn.execute(text(f"DROP TABLE IF EXISTS {t}"))

        conn.execute(text("""
            CREATE TABLE password_reset_tokens (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                token_hash VARCHAR(64) NOT NULL UNIQUE,
                expires_at DATETIME NOT NULL,
                used BOOLEAN NOT NULL DEFAULT 0,
                created_at DATETIME NOT NULL
            )
        """))
        conn.execute(text("""
            CREATE TABLE duels (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                challenger_id INTEGER NOT NULL,
                opponent_id INTEGER,
                is_open BOOLEAN NOT NULL DEFAULT 0,
                platform VARCHAR(16) NOT NULL,
                problem_count INTEGER NOT NULL,
                cf_count INTEGER NOT NULL DEFAULT 0,
                lc_count INTEGER NOT NULL DEFAULT 0,
                cf_min_rating INTEGER,
                cf_max_rating INTEGER,
                cf_increasing_difficulty BOOLEAN NOT NULL DEFAULT 0,
                cf_min_year INTEGER,
                lc_difficulties_json TEXT NOT NULL DEFAULT '[]',
                include_tags_json TEXT NOT NULL DEFAULT '[]',
                exclude_tags_json TEXT NOT NULL DEFAULT '[]',
                duration_minutes INTEGER NOT NULL,
                is_rated BOOLEAN NOT NULL DEFAULT 1,
                status VARCHAR(24) NOT NULL DEFAULT 'pending',
                cancel_reason VARCHAR(255),
                invite_expires_at DATETIME NOT NULL,
                ready_deadline DATETIME,
                challenger_ready BOOLEAN NOT NULL DEFAULT 0,
                opponent_ready BOOLEAN NOT NULL DEFAULT 0,
                challenger_rerolls INTEGER NOT NULL DEFAULT 0,
                opponent_rerolls INTEGER NOT NULL DEFAULT 0,
                start_time DATETIME,
                end_time DATETIME,
                last_checked_at DATETIME,
                winner_id INTEGER,
                is_draw BOOLEAN NOT NULL DEFAULT 0,
                challenger_rating_before INTEGER,
                challenger_rating_after INTEGER,
                opponent_rating_before INTEGER,
                opponent_rating_after INTEGER,
                created_at DATETIME NOT NULL,
                completed_at DATETIME
            )
        """))
        conn.execute(text("""
            CREATE TABLE notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                kind VARCHAR(32) NOT NULL,
                title VARCHAR(160) NOT NULL,
                body VARCHAR(400) NOT NULL,
                link VARCHAR(255),
                is_read BOOLEAN NOT NULL DEFAULT 0,
                created_at DATETIME NOT NULL
            )
        """))
        conn.execute(text("""
            CREATE TABLE rooms (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code VARCHAR(6) NOT NULL UNIQUE,
                host_id INTEGER NOT NULL,
                mode VARCHAR(16) NOT NULL,
                max_players INTEGER NOT NULL,
                is_public BOOLEAN NOT NULL DEFAULT 0,
                platform VARCHAR(16) NOT NULL,
                problem_count INTEGER NOT NULL,
                cf_count INTEGER NOT NULL DEFAULT 0,
                lc_count INTEGER NOT NULL DEFAULT 0,
                cf_min_rating INTEGER,
                cf_max_rating INTEGER,
                cf_increasing_difficulty BOOLEAN NOT NULL DEFAULT 0,
                cf_min_year INTEGER,
                lc_difficulties_json TEXT NOT NULL DEFAULT '[]',
                include_tags_json TEXT NOT NULL DEFAULT '[]',
                exclude_tags_json TEXT NOT NULL DEFAULT '[]',
                duration_minutes INTEGER NOT NULL,
                is_rated BOOLEAN NOT NULL DEFAULT 1,
                status VARCHAR(24) NOT NULL DEFAULT 'WAITING',
                cancel_reason VARCHAR(255),
                invited_user_id INTEGER,
                invite_expires_at DATETIME,
                expires_at DATETIME NOT NULL,
                ready_deadline DATETIME,
                start_time DATETIME,
                end_time DATETIME,
                last_checked_at DATETIME,
                completed_at DATETIME,
                created_at DATETIME NOT NULL
            )
        """))
        conn.execute(text("""
            CREATE TABLE room_players (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                room_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                joined_at DATETIME NOT NULL,
                is_ready BOOLEAN NOT NULL DEFAULT 0,
                rerolls_used INTEGER NOT NULL DEFAULT 0,
                gave_up BOOLEAN NOT NULL DEFAULT 0,
                total_solved INTEGER NOT NULL DEFAULT 0,
                total_solve_seconds INTEGER NOT NULL DEFAULT 0,
                final_rank INTEGER,
                rating_before INTEGER,
                rating_after INTEGER
            )
        """))
        conn.execute(text("""
            CREATE TABLE room_problems (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                room_id INTEGER NOT NULL,
                position INTEGER NOT NULL,
                platform VARCHAR(16) NOT NULL,
                problem_key VARCHAR(255) NOT NULL,
                title VARCHAR(255) NOT NULL,
                difficulty_label VARCHAR(32) NOT NULL,
                url VARCHAR(500) NOT NULL
            )
        """))
        conn.execute(text("""
            CREATE TABLE room_player_problems (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                room_id INTEGER NOT NULL,
                room_problem_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                status VARCHAR(16) NOT NULL DEFAULT 'not_tried',
                solve_seconds INTEGER
            )
        """))
        conn.execute(text("""
            CREATE TABLE matchmaking_queue (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL UNIQUE,
                platform VARCHAR(16) NOT NULL,
                duel_rating INTEGER NOT NULL,
                joined_at DATETIME NOT NULL,
                last_polled_at DATETIME NOT NULL
            )
        """))

        # Insert realistic existing rows from before the migration.
        now_str = utcnow().strftime("%Y-%m-%d %H:%M:%S")
        conn.execute(
            text(
                "INSERT INTO users (id, email, username, full_name, password_hash, bio, is_verified, is_banned, duel_rating, duels_played, duel_wins, duel_losses, duel_draws, current_streak, best_streak, created_at, updated_at) "
                "VALUES (1, 'old1@example.com', 'old_alice', 'Old Alice', :pw, '', 1, 0, 1216, 1, 1, 0, 0, 1, 1, :ts, :ts),"
                "       (2, 'old2@example.com', 'old_bob', 'Old Bob', :pw, '', 1, 0, 1184, 1, 0, 1, 0, 0, 0, :ts, :ts)"
            ),
            {"pw": hash_secret("Password1"), "ts": now_str},
        )
        conn.execute(
            text(
                "INSERT INTO rooms (id, code, host_id, mode, max_players, platform, problem_count, duration_minutes, is_rated, status, expires_at, start_time, end_time, completed_at, created_at) "
                "VALUES (10, 'OLD999', 1, 'DUEL', 2, 'codeforces', 1, 30, 1, 'FINISHED', :ts, :ts, :ts, :ts, :ts)"
            ),
            {"ts": now_str},
        )
        conn.execute(
            text(
                "INSERT INTO room_players (room_id, user_id, joined_at, is_ready, total_solved, total_solve_seconds, final_rank, rating_before, rating_after) "
                "VALUES (10, 1, :ts, 1, 1, 120, 1, 1200, 1216),"
                "       (10, 2, :ts, 1, 0, 0, 2, 1200, 1184)"
            ),
            {"ts": now_str},
        )

    return old_engine


def test_sqlite_migration_from_old_schema_and_profile_page_works(caplog):
    tmp_dir = Path(tempfile.mkdtemp(prefix="df_mig_"))
    db_path = tmp_dir / "old_duelforces.db"
    old_engine = _create_old_303d649_sqlite_db(db_path)

    with caplog.at_level("INFO", logger="duelforces.schema"):
        summary = ensure_schema_synced(old_engine)

    # New table, missing columns, and missing indexes were all added cleanly.
    assert "global_sync_state" in summary["tables_created"]
    for expected_col in (
        "rooms.last_cf_fallback_at",
        "room_players.last_quick_checked_at",
        "room_players.final_verified",
        "duels.last_cf_fallback_at",
        "duels.challenger_quick_checked_at",
        "duels.opponent_quick_checked_at",
        "duels.challenger_final_verified",
        "duels.opponent_final_verified",
        "matchmaking_queue.problem_count",
    ):
        assert expected_col in summary["columns_added"]

    assert "ix_rooms_status_cf_count" in summary["indexes_added"]
    assert "ix_room_players_user_final_rank" in summary["indexes_added"]
    assert "Added missing column: room_players.final_verified" in caplog.text

    # Existing rows were never dropped or overwritten, and defaults populated cleanly.
    OldSession = sessionmaker(autocommit=False, autoflush=False, bind=old_engine)
    s = OldSession()
    try:
        assert s.query(User).count() == 2
        assert s.query(Room).filter(Room.code == "OLD999").count() == 1
        rp = s.query(RoomPlayer).filter(RoomPlayer.room_id == 10, RoomPlayer.user_id == 1).first()
        assert rp.final_verified is False
        assert rp.last_quick_checked_at is None
        assert s.query(Duel).count() == 0
    finally:
        s.close()

    # Running again is idempotent (nothing missing).
    second = ensure_schema_synced(old_engine)
    assert second == {"tables_created": [], "columns_added": [], "indexes_added": []}

    # Verify the Profile Page endpoint works cleanly against the migrated DB!
    def override_get_db():
        db = OldSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as c:
            login = c.post("/api/auth/login", json={"identifier": "old_alice", "password": "Password1"})
            assert login.status_code == 200, login.text
            prof = c.get("/api/users/old_alice/profile")
            assert prof.status_code == 200, prof.text
            data = prof.json()
            assert data["user"]["username"] == "old_alice"
            assert data["duel_stats"]["wins"] == 1
            assert data["duel_stats"]["by_mode"]["duel"]["played"] == 1
    finally:
        app.dependency_overrides.pop(get_db, None)
        old_engine.dispose()


def test_postgres_dialect_migration_sql_and_future_column_handling(monkeypatch):
    pg_dialect = postgresql.dialect()

    # Verify dialect SQL generation for nullable and non-nullable future columns.
    sql_ts = _build_add_column_sql("rooms", Column("last_cf_fallback_at", DateTime, nullable=True), pg_dialect)
    assert sql_ts == 'ALTER TABLE rooms ADD COLUMN IF NOT EXISTS last_cf_fallback_at TIMESTAMP WITHOUT TIME ZONE'

    sql_future_str = _build_add_column_sql("users", Column("nickname", String(50), default="", nullable=False), pg_dialect)
    assert sql_future_str == "ALTER TABLE users ADD COLUMN IF NOT EXISTS nickname VARCHAR(50) DEFAULT '' NOT NULL"

    # Simulate an existing Neon Postgres DB missing global_sync_state + new 53bfe10 columns/indexes.
    executed_sqls = []
    old_cols_override = {
        "rooms": {"last_cf_fallback_at"},
        "room_players": {"last_quick_checked_at", "final_verified"},
        "duels": {
            "last_cf_fallback_at",
            "challenger_quick_checked_at",
            "opponent_quick_checked_at",
            "challenger_final_verified",
            "opponent_final_verified",
        },
        "matchmaking_queue": {"problem_count"},
    }
    old_indexes_override = {
        "rooms": {"ix_rooms_status_end_time", "ix_rooms_status_public_expires", "ix_rooms_invited_status", "ix_rooms_status_cf_count"},
        "room_players": {"ix_room_players_room_gave_up", "ix_room_players_user_final_rank"},
        "duels": {"ix_duels_status_end_time", "ix_duels_status_cf_count"},
    }

    class FakeConn:
        def execute(self, stmt, *args, **kwargs):
            compiled = str(stmt.compile(dialect=pg_dialect)) if hasattr(stmt, "compile") else str(stmt)
            executed_sqls.append(compiled)

    class FakeInspector:
        def get_table_names(self):
            return [t.name for t in Base.metadata.sorted_tables if t.name != "global_sync_state"]

        def get_columns(self, table_name):
            omitted = old_cols_override.get(table_name, set())
            table = Base.metadata.tables[table_name]
            return [{"name": c.name} for c in table.columns if c.name not in omitted]

        def get_indexes(self, table_name):
            omitted = old_indexes_override.get(table_name, set())
            table = Base.metadata.tables[table_name]
            return [{"name": ix.name} for ix in table.indexes if ix.name and ix.name not in omitted]

    class FakePostgresEngine:
        dialect = pg_dialect

        @contextmanager
        def begin(self):
            yield FakeConn()

    import app.schema_sync as schema_sync_mod

    monkeypatch.setattr(schema_sync_mod, "inspect", lambda eng: FakeInspector())
    monkeypatch.setattr(Base.metadata, "create_all", lambda bind, checkfirst=True: executed_sqls.append("CREATE_ALL_MISSING_TABLES"))

    summary = ensure_schema_synced(FakePostgresEngine())
    assert "rooms.last_cf_fallback_at" in summary["columns_added"]
    assert "room_players.final_verified" in summary["columns_added"]
    assert "duels.challenger_final_verified" in summary["columns_added"]
    assert "matchmaking_queue.problem_count" in summary["columns_added"]
    assert "ix_rooms_status_cf_count" in summary["indexes_added"]

    assert any("ALTER TABLE rooms ADD COLUMN IF NOT EXISTS last_cf_fallback_at" in s for s in executed_sqls)
    assert any("ALTER TABLE room_players ADD COLUMN IF NOT EXISTS final_verified BOOLEAN DEFAULT FALSE NOT NULL" in s for s in executed_sqls)
    assert any("CREATE INDEX IF NOT EXISTS ix_rooms_status_cf_count" in s for s in executed_sqls)
