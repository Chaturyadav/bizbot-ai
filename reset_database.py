"""
BizBot AI - Local Development Database Reset Utility
====================================================
SAFE DATA RESET FOR LOCAL DEVELOPMENT ONLY.

This utility resets transactional data from:
  - leads
  - messages
  - appointments
  - followups
  - processed_messages

It 100% PRESERVES:
  - Database tables & schema
  - Primary & Foreign keys
  - State machine columns (conversation_state)
  - Booking normalization columns (pending_service, pending_time)
  - SQLite/Supabase compatibility

Usage:
  Interactive mode:
    python reset_database.py

  Non-interactive / scripted mode:
    python reset_database.py --confirm
"""

import os
import sys
import sqlite3
import argparse
import logging
from typing import Dict, List, Tuple

# Set up logging
logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

# Import database settings
try:
    import database
    DB_FILE = database.DB_FILE
    is_supabase_configured = database.is_supabase_configured
except ImportError:
    DB_FILE = "bizbot.db"
    def is_supabase_configured():
        return False

# Target transactional tables in safe deletion order (child tables first)
TRANSACTIONAL_TABLES = [
    "messages",
    "appointments",
    "followups",
    "processed_messages",
    "leads",
]


def check_environment_safety() -> bool:
    """
    Ensure the reset is ONLY run against the local SQLite development database.
    Refuse execution if remote/Supabase credentials are fully configured.
    """
    if is_supabase_configured():
        logger.error(
            "SAFETY CHECK FAILED: Supabase remote database is configured in the environment!\n"
            "This utility is strictly for LOCAL SQLite development data resets.\n"
            "Aborting reset to protect remote/production data."
        )
        return False
    return True


def get_table_counts(conn: sqlite3.Connection) -> Dict[str, int]:
    """Retrieve row counts for all transactional tables."""
    cursor = conn.cursor()
    counts = {}
    for table in TRANSACTIONAL_TABLES:
        try:
            cursor.execute(f"SELECT COUNT(*) FROM {table}")
            counts[table] = cursor.fetchone()[0]
        except sqlite3.OperationalError:
            counts[table] = 0
    return counts


def verify_schema_integrity(conn: sqlite3.Connection) -> List[str]:
    """
    Verify all expected tables and columns exist in the database.
    Returns a list of verified table definitions.
    """
    cursor = conn.cursor()
    verified = []
    
    # Verify tables in sqlite_master
    cursor.execute("SELECT name, sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%';")
    existing_tables = dict(cursor.fetchall())
    
    for table in TRANSACTIONAL_TABLES:
        if table in existing_tables:
            cursor.execute(f"PRAGMA table_info({table})")
            columns = [row[1] for row in cursor.fetchall()]
            verified.append(f"  [OK] {table} (columns: {', '.join(columns)})")
        else:
            logger.warning(f"Table '{table}' not found during schema verification.")
            
    return verified


def reset_development_database(force_confirm: bool = False) -> bool:
    """
    Execute a safe data reset on the local SQLite development database.
    """
    print("\n" + "=" * 72)
    print(" BIZBOT AI - LOCAL DEVELOPMENT DATABASE RESET")
    print("=" * 72)
    print("\nWARNING: THIS WILL DELETE ALL LOCAL BIZBOT TRANSACTIONAL DATA.\n")

    # 1. Environment & Remote Protection Check
    if not check_environment_safety():
        return False

    if not os.path.exists(DB_FILE):
        print(f"Target SQLite database '{DB_FILE}' does not exist yet.")
        print("Initializing clean SQLite schema...")
        if 'database' in globals() and hasattr(database, 'init_sqlite_db'):
            database.init_sqlite_db()
        print(f"Clean database '{DB_FILE}' initialized successfully.")
        return True

    # 2. Inspect current data
    conn = sqlite3.connect(DB_FILE)
    initial_counts = get_table_counts(conn)

    print(f"Target Database File: {os.path.abspath(DB_FILE)}")
    print("\nTransactional tables to be cleared:")
    total_rows = sum(initial_counts.values())
    for table in TRANSACTIONAL_TABLES:
        print(f"  * {table:<22} : {initial_counts.get(table, 0):>4} rows")
    print(f"  {'Total rows to purge':<22} : {total_rows:>4} rows\n")

    # 3. Confirmation Requirement
    if not force_confirm:
        print("To proceed with resetting this local database, please confirm.")
        try:
            user_input = input("Type 'RESET' or 'yes' to proceed (or press Enter to cancel): ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nOperation cancelled by user.")
            conn.close()
            return False

        if user_input.upper() not in ["RESET", "YES", "Y"]:
            print("\n[CANCELLED] Reset aborted. No data was deleted.")
            conn.close()
            return False

    # 4. Perform Data Deletion (Preserving Schema)
    print("Executing data purge...")
    cursor = conn.cursor()
    deleted_counts = {}

    try:
        # Disable foreign keys temporarily during bulk cleanup to avoid constraint hitches
        cursor.execute("PRAGMA foreign_keys = OFF;")

        for table in TRANSACTIONAL_TABLES:
            cursor.execute(f"SELECT COUNT(*) FROM {table}")
            before_count = cursor.fetchone()[0]
            
            cursor.execute(f"DELETE FROM {table};")
            deleted_counts[table] = before_count
            print(f"  [OK] Cleared table: {table:<20} ({before_count} rows deleted)")

        # Reset autoincrement primary key sequences if sequence table exists
        try:
            cursor.execute("DELETE FROM sqlite_sequence WHERE name IN ('leads', 'messages', 'appointments', 'followups');")
            print("  [OK] Reset SQLite autoincrement sequence counters")
        except sqlite3.OperationalError:
            pass

        # Re-enable foreign keys
        cursor.execute("PRAGMA foreign_keys = ON;")
        conn.commit()

        # Vacuum to defragment storage
        cursor.execute("VACUUM;")
        print("  [OK] Database storage optimized (VACUUM completed)")

    except Exception as e:
        conn.rollback()
        logger.error(f"Error during database reset: {e}")
        conn.close()
        return False

    # 5. Post-Reset Verification
    final_counts = get_table_counts(conn)
    print("\n" + "-" * 72)
    print(" POST-RESET VERIFICATION & INTEGRITY CHECK")
    print("-" * 72)
    
    all_zero = True
    for table in TRANSACTIONAL_TABLES:
        remaining = final_counts.get(table, 0)
        status = "PASSED (0 rows)" if remaining == 0 else f"FAILED ({remaining} rows remaining)"
        print(f"  * {table:<22} : {status}")
        if remaining != 0:
            all_zero = False

    print("\nPreserved Database Schema & Tables:")
    schema_details = verify_schema_integrity(conn)
    for detail in schema_details:
        print(detail)

    conn.close()

    # Re-run database initialization helper to ensure full compatibility
    try:
        if 'database' in globals() and hasattr(database, 'init_sqlite_db'):
            database.init_sqlite_db()
            print("  [OK] database.init_sqlite_db() executed cleanly")
    except Exception as e:
        logger.error(f"Database re-initialization verification failed: {e}")
        return False

    if all_zero:
        print("\n" + "=" * 72)
        print(" SUCCESS: Database reset complete. Database is clean and ready for testing.")
        print("=" * 72 + "\n")
        return True
    else:
        print("\n" + "=" * 72)
        print(" WARNING: Some records were not cleared.")
        print("=" * 72 + "\n")
        return False


def main():
    parser = argparse.ArgumentParser(
        description="BizBot AI Safe Local Database Reset Utility (Development Only)"
    )
    parser.add_argument(
        "--confirm", "-y", "--yes",
        action="store_true",
        dest="force_confirm",
        help="Bypass interactive confirmation prompt (useful for automated testing/scripts)"
    )
    args = parser.parse_args()

    success = reset_development_database(force_confirm=args.force_confirm)
    if not success:
        sys.exit(1)


if __name__ == "__main__":
    main()
