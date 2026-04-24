import os
import sqlite3
from typing import Any, Iterable, List, Optional

from .config import SQLITE_DB_PATH, BASE_DIR


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(SQLITE_DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """
    Initialize SQLite schema from sql/schema.sql if tables do not exist.
    Also ensures newer columns (like clinician_id) are added when missing.
    """
    schema_path = os.path.join(BASE_DIR, "sql", "schema.sql")
    if not os.path.isfile(schema_path):
        return

    conn = get_connection()
    try:
        with open(schema_path, "r", encoding="utf-8") as f:
            conn.executescript(f.read())

        # Ensure newer columns exist on patients (for older DBs)
        try:
            cols = conn.execute("PRAGMA table_info(patients)").fetchall()
            col_names = {c[1] for c in cols}
            if "clinician_id" not in col_names:
                conn.execute("ALTER TABLE patients ADD COLUMN clinician_id INTEGER")
            if "blood_pressure" not in col_names:
                conn.execute("ALTER TABLE patients ADD COLUMN blood_pressure TEXT")
            if "sugar_level" not in col_names:
                conn.execute("ALTER TABLE patients ADD COLUMN sugar_level TEXT")
            if "photo_path" not in col_names:
                conn.execute("ALTER TABLE patients ADD COLUMN photo_path TEXT")
        except sqlite3.OperationalError:
            # If patients table does not exist yet or ALTER fails, ignore silently
            pass

        # Ensure newer columns exist on clinicians (for older DBs)
        try:
            cols = conn.execute("PRAGMA table_info(clinicians)").fetchall()
            col_names = {c[1] for c in cols}
            if "degree" not in col_names:
                conn.execute("ALTER TABLE clinicians ADD COLUMN degree TEXT")
            if "phone" not in col_names:
                conn.execute("ALTER TABLE clinicians ADD COLUMN phone TEXT")
            if "gender" not in col_names:
                conn.execute("ALTER TABLE clinicians ADD COLUMN gender TEXT")
            if "approval_status" not in col_names:
                conn.execute("ALTER TABLE clinicians ADD COLUMN approval_status TEXT DEFAULT 'pending'")
            if "is_active" not in col_names:
                conn.execute("ALTER TABLE clinicians ADD COLUMN is_active INTEGER DEFAULT 1")
        except sqlite3.OperationalError:
            # If clinicians table does not exist yet or ALTER fails, ignore silently
            pass

        conn.commit()
    finally:
        conn.close()


def fetch_all(query: str, params: Optional[Iterable[Any]] = None) -> List[dict]:
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(query, params or ())
        rows = cursor.fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def fetch_one(query: str, params: Optional[Iterable[Any]] = None) -> Optional[dict]:
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(query, params or ())
        row = cursor.fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def execute(query: str, params: Optional[Iterable[Any]] = None) -> int:
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(query, params or ())
        conn.commit()
        return cursor.lastrowid or 0
    finally:
        conn.close()


# Ensure DB schema exists on first import
init_db()


