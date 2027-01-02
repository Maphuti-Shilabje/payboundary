import pytest

from scripts import check_stack


def test_format_report_and_exit_code_allow_optional_warn() -> None:
    checks = [
        check_stack.CheckResult(
            "postgres", "PASS", "connected, outbox reconciliation 0 mismatches"
        ),
        check_stack.CheckResult("api", "PASS", "ok (llm=groq, telegram=configured)"),
        check_stack.CheckResult("web_proxy", "WARN", "not running", required=False),
    ]
    report = check_stack.format_report(checks)
    assert "[PASS] postgres" in report
    assert "[PASS] api" in report
    assert "[WARN] web_proxy" in report
    assert check_stack.compute_exit_code(checks) == 0


def test_compute_exit_code_fails_on_required_failure() -> None:
    checks = [
        check_stack.CheckResult("postgres", "PASS", "connected"),
        check_stack.CheckResult("api", "FAIL", "connection refused", required=True),
    ]
    assert check_stack.compute_exit_code(checks) == 1


def test_main_db_only_skips_http_checks(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(
        check_stack,
        "check_postgres",
        lambda _url: check_stack.CheckResult("postgres", "PASS", "ok"),
    )

    def _should_not_run(_url: str) -> check_stack.CheckResult:
        raise AssertionError("HTTP check should be skipped when --db-only is set")

    monkeypatch.setattr(check_stack, "check_api", _should_not_run)
    monkeypatch.setattr(check_stack, "check_web_proxy", _should_not_run)

    rc = check_stack.main(["--db-only"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "[PASS] postgres" in out
