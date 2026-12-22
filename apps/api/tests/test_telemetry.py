"""A broken HTTP observation sink must leave dispatch and tool receipts intact."""
import logging

from sqlalchemy import select

from agentic_company.tool_models import ToolInvocationRow
from test_model_connections import master_key  # noqa: F401
from test_run_capabilities import answer, bundle, dispatch, proposal, queue  # noqa: F401


def test_broken_observer_does_not_repeat_the_tool_or_provider(bundle, monkeypatch):
    attempts = []
    def outage(message, *args, **kwargs):
        attempts.append(message)
        raise OSError("Synthetic exporter outage")

    monkeypatch.setenv("AGENTIC_COMPANY_HTTP_TELEMETRY_ENABLED", "true")
    monkeypatch.setattr(logging.getLogger("uvicorn.error"), "info", outage)
    run = queue(bundle, bundle["grants"])
    sends = []
    def send(*args, **kwargs):
        sends.append(1)
        return proposal(bundle) if len(sends) == 1 else answer(bundle["model"])

    assert dispatch(bundle, run, send).state == "completed"
    client = bundle["client"]
    path = bundle["path"] + "/run/trace"
    first = client.get(path).raise_for_status()
    trace = first.json()
    assert client.get(path).raise_for_status().json() == trace
    assert attempts and len(trace["admission_request_sha256"]) == 64
    assert [call["step_id"] for call in trace["model_calls"]] == [f"{run}:1", f"{run}:2"]
    assert bundle["allowed"] not in first.text and "catalog-search" not in first.text
    assert dispatch(bundle, run, send).state == "not_claimed" and len(sends) == 2
    with bundle["factory"]() as session:
        ids = session.scalars(select(ToolInvocationRow.id).where(ToolInvocationRow.run_id == run)).all()
        assert ids == [trace["model_calls"][0]["tool_receipt"]["id"]]
