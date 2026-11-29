
"""DeviceSense database management.

Provides safe SQLite operations for local device monitoring.
Existing database schema and historical records are preserved.
"""

import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

import pandas as pd


# ---------------------------------------------------------
# PATHS AND DATABASE CONFIGURATION
# ---------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent

DB_NAME = str(PROJECT_ROOT / "monitor_data.db")

REPORTS_DIR = PROJECT_ROOT / "reports"

SQLITE_TIMEOUT = 15
SQLITE_BUSY_TIMEOUT_MS = 15000


# ---------------------------------------------------------
# DATABASE CONNECTION
# ---------------------------------------------------------

def _connect():
    """Create a configured SQLite connection."""

    conn = sqlite3.connect(
        DB_NAME,
        timeout=SQLITE_TIMEOUT,
    )

    try:
        conn.execute(
            f"PRAGMA busy_timeout = {SQLITE_BUSY_TIMEOUT_MS}"
        )
        return conn

    except Exception:
        conn.close()
        raise


# ---------------------------------------------------------
# INITIALIZE DATABASE
# ---------------------------------------------------------

def init_db():
    """Create required tables without modifying existing records."""

    with closing(_connect()) as conn:

        # WAL lets the app read while the background recorder writes.
        try:
            conn.execute("PRAGMA journal_mode=WAL")
        except sqlite3.Error:
            pass

        with conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS system_stats (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                    cpu REAL,
                    ram REAL,
                    disk REAL
                )
                """
            )

            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    username TEXT PRIMARY KEY,
                    password TEXT
                )
                """
            )

            # Makes "last hour" and "last day" queries fast.
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_system_stats_timestamp
                ON system_stats(timestamp)
                """
            )


# ---------------------------------------------------------
# INSERT MONITORING DATA
# ---------------------------------------------------------

def insert_stats(cpu, ram, disk):
    """Insert one CPU, RAM and disk monitoring record."""

    values = (cpu, ram, disk)

    with closing(_connect()) as conn:
        with conn:
            conn.execute(
                """
                INSERT INTO system_stats (cpu, ram, disk)
                VALUES (?, ?, ?)
                """,
                values,
            )


def purge_old_stats(days=30):
    """Delete records older than the given number of days."""

    with closing(_connect()) as conn:
        with conn:
            conn.execute(
                "DELETE FROM system_stats "
                "WHERE timestamp < datetime('now', ?)",
                (f"-{int(days)} days",),
            )


def count_stats():
    """Return the number of saved monitoring records."""

    with closing(_connect()) as conn:
        return conn.execute(
            "SELECT COUNT(*) FROM system_stats"
        ).fetchone()[0]


# ---------------------------------------------------------
# RETRIEVE MONITORING HISTORY
# ---------------------------------------------------------

def get_all_stats():
    """Return the complete monitoring history (times are in UTC).

    Kept for older code. For charts use get_recent_stats(), which is
    faster and converts the time to the time on this computer.
    """

    query = """
        SELECT id, timestamp, cpu, ram, disk
        FROM system_stats
        ORDER BY timestamp ASC, id ASC
    """

    with closing(_connect()) as conn:
        return pd.read_sql_query(query, conn)


def get_recent_stats(hours=None, max_points=1500):
    """Return recent history with LOCAL time, averaged to max_points rows.

    hours=None means all saved data. Long periods are averaged into
    buckets so charts stay fast even with a very large database.
    """

    where, params = "", []

    if hours:
        where = "WHERE timestamp >= datetime('now', ?)"
        params = [f"-{int(hours * 60)} minutes"]

    with closing(_connect()) as conn:

        if hours:
            span_seconds = hours * 3600
        else:
            row = conn.execute(
                "SELECT strftime('%s', 'now') - strftime('%s', MIN(timestamp)) "
                "FROM system_stats"
            ).fetchone()
            span_seconds = row[0] or 0

        bucket = max(1, int(span_seconds / max_points))

        query = f"""
            SELECT MAX(id) AS id,
                   MAX(timestamp) AS timestamp,
                   AVG(cpu) AS cpu,
                   AVG(ram) AS ram,
                   AVG(disk) AS disk
            FROM system_stats
            {where}
            GROUP BY CAST(strftime('%s', timestamp) AS INTEGER) / {bucket}
            ORDER BY 2
        """

        df = pd.read_sql_query(query, conn, params=params)

    if df.empty:
        return pd.DataFrame(
            columns=["id", "timestamp", "cpu", "ram", "disk"]
        )

    # SQLite stores UTC. Convert it to the time on this computer.
    stamps = pd.to_datetime(df["timestamp"], utc=True, errors="coerce")
    local_zone = datetime.now().astimezone().tzinfo
    df["timestamp"] = stamps.dt.tz_convert(local_zone).dt.tz_localize(None)

    return df.dropna(subset=["timestamp"]).reset_index(drop=True)


# ---------------------------------------------------------
# LEGACY CSV REPORT COMPATIBILITY
# ---------------------------------------------------------

def generate_report():
    """Generate the legacy CSV report.

    Retained for backward compatibility with existing code.
    """

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    df = get_all_stats()

    report_path = REPORTS_DIR / "system_report.csv"

    df.to_csv(
        report_path,
        index=False,
        encoding="utf-8-sig",
    )

    return str(report_path)