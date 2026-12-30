"""ACP stdio framing and exact native receipt boundaries, without network."""
from pathlib import Path
import sys
from types import SimpleNamespace
from uuid import uuid4

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import agentic_acp as acp


def native_status():
    return {"binding_sha256":"a"*64,"task_id":str(uuid4()),"task_version":1,
            "task_state":"active","file_path":"src/fixture.py","completion_verified":False,
            "proposal":{"id":str(uuid4()),"state":"proposed","delivery_state":"proposal_ready",
                "preimage_sha256":"b"*64,"replacement_sha256":"c"*64,"functional_tests":"not_run",
                "reviewed_functional_evidence":False,"diff":"-old\n+new\n","diff_omitted":False,
                "release_ready":False,"unexpected_secret":"DO_NOT_EXPOSE"},"internal_secret":"DO_NOT_EXPOSE"}


def test_native_receipt_projection_and_boundaries():
    value = native_status()
    out = acp.native_view(value, "a"*64, "GET")
    assert out["proposal"]["diff"] == "-old\n+new\n"
    assert "internal_secret" not in out and "unexpected_secret" not in out["proposal"]
    for forged in ({**value,"binding_sha256":"0"*64},{**value,"completion_verified":True},
                   {**value,"proposal":{**value["proposal"],"release_ready":True}},
                   {**value,"proposal":{**value["proposal"],"diff_omitted":True}},
                   {**value,"proposal":{**value["proposal"],"id":{"secret":"malformed"}}}):
        with pytest.raises(ValueError):
            acp.native_view(forged, "a"*64, "GET")
    admission = {**value,"patch_id":str(uuid4()),"patch_state":"queued","delivery_state":"proposal_queued",
                 "release_ready":False}
    assert acp.native_view(admission,"a"*64,"POST")["completion_verified"] is False
    assert "proposal" not in acp.native_view(admission,"a"*64,"POST")


@pytest.mark.parametrize("data", [b'{"x":1e999}', b'{"x":"\\udc00"}', b'{"x":1,"x":2}', '{"x":0}'.encode("utf-16")])
def test_strict_acp_json(data):
    with pytest.raises((ValueError,UnicodeError)):
        acp.decode(data)


def test_rpc_cancel_no_duplicate_remote_request_or_false_cancellation(monkeypatch):
    adapter = acp.Adapter(SimpleNamespace(endpoint="https://fixture.example",binding_sha="a"*64,
        cwd="/fixture",confirm_send_source=True))
    messages, calls = [], []
    adapter.send = messages.append
    adapter.session = str(uuid4())
    adapter.bound_task_id = str(uuid4())
    state = {"cancelled":True,"network_started":False}
    def send(*args, **kwargs):
        calls.append(args)
        adapter.receive({"jsonrpc":"2.0","method":"session/cancel","params":{"sessionId":adapter.session}})
        return {"proposal":"queued", "task_id":adapter.bound_task_id}
    monkeypatch.setattr(adapter,"request",send)
    try:
        adapter.prompt("before",adapter.session,"Create fixture",state)
        assert not calls and messages[-1]["result"]["stopReason"]=="cancelled"
        state={"cancelled":False,"network_started":False}
        adapter.pending=state
        adapter.prompt("after",adapter.session,"Create fixture",state)
        assert len(calls)==1 and messages[-1]["result"]["stopReason"]=="end_turn"
        assert any("Remote work was not canceled" in m.get("params",{}).get("update",{}).get("content",{}).get("text","") for m in messages)
        assert adapter.pending is None
        with pytest.raises(acp.RpcFailure):
            adapter.receive({"jsonrpc":"2.0","id":{"bad":1},"method":"initialize"})
    finally:
        adapter.executor.shutdown(wait=True)


def test_session_rejects_changed_task_receipt(monkeypatch):
    status = native_status()
    adapter = acp.Adapter(SimpleNamespace(endpoint="https://fixture.example", binding_sha="a"*64,
                                         cwd="/fixture", confirm_send_source=False))
    try:
        monkeypatch.setattr(adapter, "request", lambda: status)
        adapter.new({"cwd": "/fixture"})
        adapter.check_task(status)
        with pytest.raises(acp.RpcFailure):
            adapter.check_task({**status, "task_id": str(uuid4())})
        with pytest.raises(ValueError):
            acp.native_view({**status, "task_id": "-"*36}, "a"*64, "GET")
    finally:
        adapter.executor.shutdown()


def test_explicit_queue_cancellation_requires_permission_and_exact_receipt(monkeypatch):
    adapter = acp.Adapter(SimpleNamespace(endpoint="https://fixture.example", binding_sha="a"*64,
        cwd="/fixture", confirm_send_source=True, allow_cancel_queued=False))
    messages, calls = [], []
    adapter.send = messages.append
    adapter.session = str(uuid4())
    adapter.bound_task_id = str(uuid4())
    patch = str(uuid4())
    params = {"sessionId": adapter.session, "prompt": [{"type": "text", "text": "cancel queued " + patch}]}
    def send(method, body, *, cancel):
        assert method == "POST" and cancel and "instruction" not in body
        calls.append(body)
        return {"task_id":adapter.bound_task_id,"patch_id":patch if len(calls)==1 else str(uuid4()),
                "delivery_state":"cancelled","patch_state":"cancelled"}
    monkeypatch.setattr(adapter, "request", send)
    try:
        with pytest.raises(acp.RpcFailure):
            adapter.start_prompt(1, params)
        assert not calls
        adapter.args.allow_cancel_queued = True
        for i in (1,2):
            adapter.start_prompt(i, params)
            adapter.executor.submit(lambda: None).result(timeout=5)
            assert calls[-1]["patch_id"] == patch
            assert ("result" if i==1 else "error") in messages[-1]
    finally:
        adapter.executor.shutdown(wait=True)


def test_status_only_projects_exact_reviewed_receipts():
    value = native_status()
    item = value["proposal"]
    item.update(state="accepted", delivery_state="functional_qa_required", diff=None,
                diff_omitted=True, functional_tests="passed", reviewed_functional_evidence=True)
    evidence = {"execution_id": str(uuid4()), "source_sha256": item["replacement_sha256"],
                "static_report_sha256": "1"*64, "functional_receipt_sha256": "2"*64,
                "review_verdict": "accepted", "reviewer_subject": "private", "note": "private"}
    item["evidence"] = evidence
    result = acp.native_view(value, "a"*64, "GET")
    assert "private" not in str(result)
    assert result["proposal"]["evidence"]["functional_receipt_sha256"] == "2"*64
    for bad in (None, {**evidence, "source_sha256": "3"*64}, {**evidence, "functional_receipt_sha256": None},
                {**evidence, "review_verdict": "changes_required"}, {**evidence, "execution_id": "bad"}):
        item["evidence"] = bad
        with pytest.raises(ValueError):
            acp.native_view(value, "a"*64, "GET")


def test_watch_observes_only_the_bound_patch_without_write_or_diff(monkeypatch):
    status = native_status()
    patch = status["proposal"]["id"]
    adapter = acp.Adapter(SimpleNamespace(endpoint="https://fixture.example", binding_sha="a"*64,
                                         cwd="/fixture", confirm_send_source=True))
    messages, calls = [], []

    def read_only():
        calls.append("GET")
        return status

    monkeypatch.setattr(adapter, "request", read_only)
    monkeypatch.setattr(adapter, "send", messages.append)
    try:
        session = adapter.new({"cwd": "/fixture"})["sessionId"]

        def prompt(text):
            adapter.start_prompt(1, {"sessionId": session, "prompt": [{"type": "text", "text": text}]})
            adapter.executor.submit(lambda: None).result(timeout=5)

        with pytest.raises(acp.RpcFailure):
            prompt("watch malformed-patch")
        prompt("watch " + patch)
        assert patch in str(messages) and "+new" not in str(messages)
        assert messages[-1]["result"]["stopReason"] == "end_turn"
        prompt("watch " + str(uuid4()))
        assert "error" in messages[-1] and calls == ["GET"] * 3

        def stop_after_read():
            adapter.receive({"jsonrpc": "2.0", "method": "session/cancel", "params": {"sessionId": session}})
            return status

        monkeypatch.setattr(adapter, "request", stop_after_read)
        prompt("watch " + patch)
        assert messages[-1]["result"]["stopReason"] == "cancelled"
    finally:
        adapter.executor.shutdown(wait=True)


def test_watch_rejects_replaced_content_for_same_proposal(monkeypatch):
    status = native_status()
    item = status["proposal"]
    item.update(state="queued", delivery_state="proposal_queued", replacement_sha256="b"*64)
    adapter = acp.Adapter(SimpleNamespace(endpoint="https://fixture.example", binding_sha="a"*64,
                                         cwd="/fixture", confirm_send_source=True))
    try:
        adapter.bound_task_id = status["task_id"]
        reads = iter([status, {**status, "proposal": {**item, "replacement_sha256": "c"*64}}])
        monkeypatch.setattr(adapter, "request", lambda: next(reads))
        monkeypatch.setattr(adapter, "notify", lambda *args: None)
        stop = SimpleNamespace(wait=lambda delay: False, is_set=lambda: False)
        with pytest.raises(acp.RpcFailure, match="Proposal content changed"):
            adapter.watch(1, "session", item["id"], stop)
    finally:
        adapter.executor.shutdown(wait=True)


@pytest.mark.parametrize("change", [{"task_version": 1}, {"file_path": "other.txt"}])
def test_watch_rejects_regressing_task_or_file_switch(monkeypatch, change):
    status = native_status()
    status["task_version"] = 2
    item = status["proposal"]
    item.update(state="queued", delivery_state="proposal_queued", replacement_sha256="b"*64)
    adapter = acp.Adapter(SimpleNamespace(endpoint="https://fixture.example", binding_sha="a"*64,
                                         cwd="/fixture", confirm_send_source=True))
    try:
        adapter.bound_task_id = status["task_id"]
        reads = iter([status, {**status, **change}])
        monkeypatch.setattr(adapter, "request", lambda: next(reads))
        monkeypatch.setattr(adapter, "notify", lambda *args: None)
        stop = SimpleNamespace(wait=lambda delay: False, is_set=lambda: False)
        with pytest.raises(acp.RpcFailure, match="Task version or file changed"):
            adapter.watch(1, "session", item["id"], stop)
    finally:
        adapter.executor.shutdown(wait=True)


@pytest.mark.parametrize("change", [{"task_version": 1}, {"file_path": "different.txt"}])
def test_watch_checks_first_read_against_session_status(monkeypatch, change):
    status = {**native_status(), "task_version": 2}
    adapter = acp.Adapter(SimpleNamespace(endpoint="https://fixture.example", binding_sha="a"*64,
                                         cwd="/fixture", confirm_send_source=False))
    try:
        monkeypatch.setattr(adapter, "request", lambda: status)
        session = adapter.new({"cwd": "/fixture"})["sessionId"]
        adapter.check_status({**status, "task_version": 3})
        monkeypatch.setattr(adapter, "request", lambda: {**status, "task_version": 3, **change})
        monkeypatch.setattr(adapter, "notify", lambda *args: pytest.fail("stale observation"))
        stop = SimpleNamespace(wait=lambda delay: False, is_set=lambda: False)
        with pytest.raises(acp.RpcFailure, match="Task version or file changed"):
            adapter.watch(1, session, status["proposal"]["id"], stop)
    finally:
        adapter.executor.shutdown(wait=True)
