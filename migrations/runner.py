import os
import sys
from pathlib import Path

import psycopg

MIGRATIONS_DIR = Path(__file__).resolve().parent


def run_sql_file(conn: psycopg.Connection, path: Path) -> None:
    sql = path.read_text(encoding="utf-8")
    with conn.cursor() as cur:
        cur.execute(sql)
    conn.commit()


def main(command: str) -> None:
    db_url = os.environ.get("DATABASE_URL")
    if not db_url:
        raise SystemExit("DATABASE_URL is not set")

    with psycopg.connect(db_url) as conn:
        if command == "migrate":
            run_sql_file(conn, MIGRATIONS_DIR / "001_initial_schema.sql")
            print("Applied 001_initial_schema.sql")
            run_sql_file(conn, MIGRATIONS_DIR / "003_engine_calculations.sql")
            print("Applied 003_engine_calculations.sql")
            run_sql_file(conn, MIGRATIONS_DIR / "004_telegram_channel.sql")
            print("Applied 004_telegram_channel.sql")
        elif command == "seed":
            run_sql_file(conn, MIGRATIONS_DIR / "002_seed_tenants.sql")
            print("Applied 002_seed_tenants.sql")
        elif command == "reconcile":
            sql = (MIGRATIONS_DIR / "reconcile_outbox.sql").read_text(encoding="utf-8")
            with conn.cursor() as cur:
                cur.execute(sql)
                rows = cur.fetchall()
            if rows:
                print(f"RECONCILIATION FAILED: {len(rows)} mismatch(es): {rows}")
                raise SystemExit(1)
            print("Reconciliation OK: 0 mismatches")
        else:
            raise SystemExit(f"Unknown command: {command} (use migrate|seed|reconcile)")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "migrate")
