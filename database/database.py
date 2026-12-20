
import sqlite3
from pathlib import Path
from contextlib import contextmanager
from typing import Any, Iterable

# Project directory
BASE_DIR = Path(__file__).resolve().parent

# Database location
DB_PATH = BASE_DIR / "pharma.db"
DATABASE_PATH = DB_PATH

# SQL schema location
SCHEMA_PATH = BASE_DIR / "schema.sql"


def get_connection(database_path: str | Path = DB_PATH):
    """Create a connection to the SQLite database."""

    connection = sqlite3.connect(
        str(database_path),
        timeout=30
    )

    # Return rows as dictionary-like objects
    connection.row_factory = sqlite3.Row

    # Enable foreign key relationships
    connection.execute("PRAGMA foreign_keys = ON")

    return connection


@contextmanager
def get_db():
    """Provide a database connection with automatic cleanup."""

    connection = get_connection()

    try:
        yield connection
        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def initialize_database():
    """Create all database tables."""

    if not SCHEMA_PATH.exists():
        raise FileNotFoundError(
            f"SQL schema not found: {SCHEMA_PATH}"
        )

    connection = get_connection()
    try:
        schema = SCHEMA_PATH.read_text(encoding="utf-8")
        connection.executescript(schema)
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()

    print("Database initialized successfully.")
    print(f"Database location: {DB_PATH}")


def test_connection():
    """Check database connectivity."""

    try:
        with get_db() as connection:
            result = connection.execute(
                "SELECT sqlite_version()"
            ).fetchone()

            print("Database connection successful.")
            print("SQLite version:", result[0])

    except sqlite3.Error as error:
        print("Database connection failed:", error)


def init_db():
    """Compatibility alias for applications that call init_db()."""
    initialize_database()


def close_connection(connection):
    """Close a connection returned by get_connection()."""
    if connection is not None:
        connection.close()


def execute_query(query: str, parameters: Iterable[Any] = ()):
    """Execute a write statement and return its inserted id, when available."""
    with get_db() as connection:
        cursor = connection.execute(query, tuple(parameters))
        return cursor.lastrowid


def fetch_all(query: str, parameters: Iterable[Any] = ()):
    """Return all rows for a parameterized SELECT statement."""
    with get_db() as connection:
        return connection.execute(query, tuple(parameters)).fetchall()


def fetch_one(query: str, parameters: Iterable[Any] = ()):
    """Return the first row for a parameterized SELECT statement, or None."""
    with get_db() as connection:
        return connection.execute(query, tuple(parameters)).fetchone()


if __name__ == "__main__":
    initialize_database()
    test_connection()
