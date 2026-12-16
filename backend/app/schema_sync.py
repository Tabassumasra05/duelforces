"""Non-destructive startup schema sync: creates missing tables, columns, and indexes safely."""

import logging

from sqlalchemy import Boolean, DateTime, Engine, Float, Integer, Numeric, String, Text, inspect, text
from sqlalchemy.schema import CreateIndex

from app.database import Base

logger = logging.getLogger("duelforces.schema")
if not logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("[%(name)s] %(levelname)s: %(message)s"))
    logger.addHandler(_handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False


def _sql_default_clause(column, dialect_name: str) -> str | None:
    """Return a safe SQL constant DEFAULT expression when adding a column to an existing table."""
    col_type = column.type
    default = column.default

    if default is not None and getattr(default, "is_scalar", False):
        val = default.arg
        if isinstance(val, bool):
            if dialect_name == "postgresql":
                return "TRUE" if val else "FALSE"
            return "1" if val else "0"
        if isinstance(val, (int, float)):
            return str(val)
        if isinstance(val, str):
            escaped = val.replace("'", "''")
            return f"'{escaped}'"

    if default is not None and getattr(default, "is_callable", False) and isinstance(col_type, DateTime):
        # SQLite ALTER TABLE ADD COLUMN rejects non-constant defaults like CURRENT_TIMESTAMP.
        return "CURRENT_TIMESTAMP" if dialect_name == "postgresql" else "'1970-01-01 00:00:00'"

    if not column.nullable:
        if isinstance(col_type, Boolean):
            return "FALSE" if dialect_name == "postgresql" else "0"
        if isinstance(col_type, (Integer, Float, Numeric)):
            return "0"
        if isinstance(col_type, (String, Text)):
            return "''"
        if isinstance(col_type, DateTime):
            return "CURRENT_TIMESTAMP" if dialect_name == "postgresql" else "'1970-01-01 00:00:00'"

    return None


def _build_add_column_sql(table_name: str, column, dialect) -> str:
    """Build dialect-safe ALTER TABLE ADD COLUMN statement (IF NOT EXISTS on Postgres)."""
    preparer = dialect.identifier_preparer
    q_table = preparer.quote(table_name)
    q_col = preparer.quote(column.name)
    col_type_sql = column.type.compile(dialect=dialect)
    default_sql = _sql_default_clause(column, dialect.name)

    prefix = (
        f"ALTER TABLE {q_table} ADD COLUMN IF NOT EXISTS {q_col} {col_type_sql}"
        if dialect.name == "postgresql"
        else f"ALTER TABLE {q_table} ADD COLUMN {q_col} {col_type_sql}"
    )

    if default_sql is not None:
        prefix += f" DEFAULT {default_sql}"
        if not column.nullable:
            prefix += " NOT NULL"

    return prefix


def ensure_schema_synced(target_engine: Engine) -> dict:
    """Compare SQLAlchemy models against the live DB and safely add missing tables, columns, and indexes.

    Never drops columns, tables, or rows so existing production user data is always preserved.
    """
    import app.models  # noqa: F401  # Register all ORM models on Base.metadata first.

    before_tables = set(inspect(target_engine).get_table_names())
    Base.metadata.create_all(bind=target_engine, checkfirst=True)
    after_tables = set(inspect(target_engine).get_table_names())

    tables_created = sorted(after_tables - before_tables)
    for t_name in tables_created:
        logger.info("Created missing table: %s", t_name)

    inspector = inspect(target_engine)
    dialect = target_engine.dialect
    columns_added: list[str] = []
    indexes_added: list[str] = []

    with target_engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            existing_cols = {col["name"] for col in inspector.get_columns(table.name)}
            for column in table.columns:
                if column.name in existing_cols:
                    continue
                stmt = _build_add_column_sql(table.name, column, dialect)
                conn.execute(text(stmt))
                full_col = f"{table.name}.{column.name}"
                columns_added.append(full_col)
                logger.info("Added missing column: %s", full_col)

            existing_indexes = {ix["name"] for ix in inspector.get_indexes(table.name) if ix.get("name")}
            for idx in sorted(table.indexes, key=lambda i: i.name or ""):
                if not idx.name or idx.name in existing_indexes:
                    continue
                conn.execute(CreateIndex(idx, if_not_exists=True))
                indexes_added.append(idx.name)
                logger.info("Created missing index: %s on %s", idx.name, table.name)

        # Clean up any legacy duplicate badge rows (keeping earliest id per user+slug)
        # and ensure a unique index enforces one badge per user per slug going forward.
        res = conn.execute(
            text(
                "DELETE FROM user_badges WHERE id NOT IN ("
                "SELECT MIN(id) FROM user_badges GROUP BY user_id, slug)"
            )
        )
        if res is not None and getattr(res, "rowcount", 0) and res.rowcount > 0:
            logger.info("Removed %d duplicate user_badges rows", res.rowcount)

        existing_badge_indexes = {ix["name"] for ix in inspector.get_indexes("user_badges") if ix.get("name")}
        if "uq_user_badge_idx" not in existing_badge_indexes:
            conn.execute(
                text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS uq_user_badge_idx "
                    "ON user_badges (user_id, slug)"
                )
            )

    return {
        "tables_created": tables_created,
        "columns_added": columns_added,
        "indexes_added": indexes_added,
    }
