"""Local diagnostic check for PayBoundary Postgres, API, and Next.js proxy."""

from __future__ import annotations

import argparse
import os
import sys
from dataclasses import dataclass
from pathlib import Path

import httpx
import psycopg

DEFAULT_DB_URL = "postgresql://payboundary:payboundary@localhost:5434/payboundary"
DEFAULT_API_URL = "http://127.0.0.1:8000"
DEFAULT_WEB_URL = "http://127.0.0.1:3000"
RECONCILE_SQL_PATH = Path(__file__).resolve().parents[1] / "migrations" / "reconcile_outbox.sql"


@dataclass(frozen=True)
class CheckResult:
    name: str
    status: str  # "PASS", "WARN", or "FAIL"
    detail: str
    required: bool = True


def check_postgres(db_url: str) -> CheckResult:
    try:
        sql = RECONCILE_SQL_PATH.read_text(encoding="utf-8")
        with psycopg.connect(db_url, connect_timeout=3) as conn, conn.cursor() as cur:
            cur.execute("SELECT 1")
            cur.execute(sql)
            mismatches = len(cur.fetchall())
    except Exception as exc:
        return CheckResult("postgres", "FAIL", f"unreachable ({exc})", required=True)

    if mismatches != 0:
        return CheckResult(
            "postgres",
            "FAIL",
            f"connected, but outbox reconciliation found {mismatches} mismatch(es)",
            required=True,
        )
    return CheckResult("postgres", "PASS", "connected, outbox reconciliation 0 mismatches")


def check_api(api_url: str) -> CheckResult:
    url = f"{api_url.rstrip('/')}/health"
    try:
        resp = httpx.get(url, timeout=3.0)
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:
        return CheckResult("api", "FAIL", f"{url} unreachable ({exc})", required=True)

    provider = data.get("llm_provider", "unknown")
    telegram = data.get("telegram_channel", "unknown")
    return CheckResult("api", "PASS", f"ok (llm={provider}, telegram={telegram})")


def check_web_proxy(web_url: str) -> CheckResult:
    url = f"{web_url.rstrip('/')}/backend/health"
    try:
        resp = httpx.get(url, timeout=3.0)
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:
        return CheckResult("web_proxy", "WARN", f"{url} not reachable ({exc})", required=False)

    status = data.get("status", "ok")
    return CheckResult("web_proxy", "PASS", f"proxy ok (status={status})", required=False)


def format_report(checks: list[CheckResult]) -> str:
    return "\n".join(f"[{c.status:<4}] {c.name:<10} {c.detail}" for c in checks)


def compute_exit_code(checks: list[CheckResult]) -> int:
    return 1 if any(c.required and c.status == "FAIL" for c in checks) else 0


def run_checks(
    *,
    db_url: str,
    api_url: str,
    web_url: str,
    db_only: bool = False,
) -> list[CheckResult]:
    results = [check_postgres(db_url)]
    if not db_only:
        results.append(check_api(api_url))
        results.append(check_web_proxy(web_url))
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify local PayBoundary stack health.")
    parser.add_argument(
        "--db-only",
        action="store_true",
        help="Check Postgres connectivity and outbox reconciliation only.",
    )
    args = parser.parse_args(argv)

    checks = run_checks(
        db_url=os.environ.get("DATABASE_URL", DEFAULT_DB_URL),
        api_url=os.environ.get("API_URL", DEFAULT_API_URL),
        web_url=os.environ.get("WEB_URL", DEFAULT_WEB_URL),
        db_only=args.db_only,
    )
    print(format_report(checks))
    return compute_exit_code(checks)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
