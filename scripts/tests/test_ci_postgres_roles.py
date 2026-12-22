"""Role CI receipt and disposable target guards."""

from pathlib import Path
import json
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ci_postgres_roles as roles


def test_receipt_requires_consistent_test_inventory(tmp_path):
    report = tmp_path / "roles.xml"
    report.write_text(
        '<testsuites><testsuite tests="2" failures="1" errors="0" skipped="0">'
        '<testcase name="test_allowed"/><testcase name="test_denied[role]"><failure>private</failure></testcase>'
        '</testsuite></testsuites>'
    )
    totals, results = roles.test_receipt(report)
    assert totals == {"tests": 2, "failures": 1, "errors": 0, "skipped": 0}
    assert [row["status"] for row in results] == ["PASS", "FAIL"]
    assert "private" not in repr(results)
    report.write_text(report.read_text().replace('failures="1"', 'failures="0"'))
    with pytest.raises(RuntimeError, match="failure totals"):
        roles.test_receipt(report)


def test_failed_readiness_removes_only_the_disposable_container(monkeypatch):
    identifier = "a" * 64
    calls = []
    monkeypatch.delenv("DOCKER_HOST", raising=False)

    def fake(*args, **kwargs):
        calls.append(args)
        replies = {"context": "unix:///var/run/docker.sock", "run": identifier, "port": "127.0.0.1:12345"}
        return replies.get(args[1], "")

    def unavailable(_url):
        raise RuntimeError("Unavailable")

    monkeypatch.setattr(roles, "command", fake)
    monkeypatch.setattr(roles, "owner_ready", unavailable)
    with pytest.raises(RuntimeError, match="Unavailable"), roles.database():
        pytest.fail("A failed fixture cannot start tests")
    assert calls[-1] == ("docker", "rm", "--force", "--volumes", identifier)
    assert calls[1][calls[1].index("--publish") + 1] == "127.0.0.1::5432"
    assert all("postgresql" not in argument for call in calls for argument in call)


def test_remote_docker_context_cannot_create_fixture(monkeypatch):
    calls = []

    def fake(*args, **kwargs):
        calls.append(args)
        return "tcp://example.invalid:2375"

    monkeypatch.setattr(roles, "command", fake)
    with pytest.raises(ValueError, match="local Unix"), roles.database():
        pytest.fail("A remote context cannot start tests")
    assert len(calls) == 1


def test_dirty_checkout_cannot_publish_passing_evidence(tmp_path, monkeypatch):
    results = iter(("a" * 40, "b" * 40, " M apps/api/changed.py"))
    monkeypatch.setattr(roles, "command", lambda *args: next(results))
    monkeypatch.setattr(roles, "database", lambda: pytest.fail("A dirty checkout cannot start a fixture"))
    report = tmp_path / "receipt.json"
    assert roles.run(report) == 1
    assert json.loads(report.read_text())["blocked_step"] == "source_checkout"


@pytest.mark.parametrize("engine", ["sqlite", "postgres"])
def test_approval_regressions_are_isolated_and_skips_fail(tmp_path, monkeypatch, engine):
    env = {"PATH": "/bin", "HOME": str(tmp_path), "LANG": "C.UTF-8",
           "AGENTIC_COMPANY_TEST_DB_API_URL": "postgresql+psycopg://agentic_company_api:synthetic@127.0.0.1/test",
           "AGENTIC_COMPANY_TEST_DB_OWNER_URL": "must-not-propagate"}

    def fake(command, **kwargs):
        scoped = kwargs["env"]
        assert "AGENTIC_COMPANY_TEST_DB_OWNER_URL" not in scoped
        assert ("AGENTIC_COMPANY_TEST_DB_API_URL" in scoped) == (engine == "postgres")
        first, second = [case.split("::")[-1] for case in roles.APPROVAL_CASES]
        Path(command[-1].split("=", 1)[1]).write_text(
            '<testsuites><testsuite tests="2" failures="0" errors="0" skipped="1">'
            f'<testcase name="{first}"/><testcase name="{second}"><skipped>private</skipped></testcase>'
            '</testsuite></testsuites>'
        )
        return roles.subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(roles.subprocess, "run", fake)
    receipt = roles.approval_receipt(tmp_path, engine, env)
    assert receipt["status"] == "FAIL"
    assert receipt["counts"]["skipped"] == 1
    assert "private" not in repr(receipt) and "synthetic" not in repr(receipt)


@pytest.mark.parametrize("target", ["example.invalid:5432", "127.0.0.1:1234"])
def test_rotation_rejects_unexpected_database_before_staging(tmp_path, target, monkeypatch):
    monkeypatch.setattr(roles.psycopg, "connect", lambda *a, **kw: pytest.fail("unexpected connection"))
    with pytest.raises(RuntimeError, match="Unexpected isolated"):
        roles.rehearse_rotation(tmp_path, f"postgresql+psycopg://owner@{target}/agentic_company",
                                5432, dict.fromkeys(roles.DB_ROLE_FILES.values()))
    assert not list(tmp_path.iterdir())
