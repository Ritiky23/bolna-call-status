from pathlib import Path

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

SCHEMA_PATH = Path(__file__).resolve().parent.parent / "sql" / "schema.sql"


def create_pool(database_url: str) -> ConnectionPool:
    """Create a PostgreSQL connection pool configured with dict rows."""
    return ConnectionPool(
        conninfo=database_url,
        min_size=1,
        max_size=10,
        kwargs={"row_factory": dict_row},
        open=True,
    )


def init_db(pool: ConnectionPool) -> None:
    """Apply idempotent DDL schema on startup."""
    ddl = SCHEMA_PATH.read_text(encoding="utf-8")
    with pool.connection() as conn:
        with conn.transaction():
            conn.execute(ddl)
