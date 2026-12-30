#!/usr/bin/env python3
"""ACP v1 stdio adapter for one explicitly approved native coding binding.

No IDE filesystem, shell, MCP subprocess or permission request is invoked.
One prompt submits one native proposal; status is a separate read. Native
approval, patch application, functional QA and cancellation remain native.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import math
import os
from pathlib import PurePath
import re
import sys
import threading
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import (HTTPRedirectHandler, HTTPSHandler, ProxyHandler,
                            Request, build_opener)
from uuid import uuid4

MAX_LINE = 65536
MAX_RESPONSE = 131072


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


class RpcFailure(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message


def strict_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON member")
        result[key] = value
    return result


def no_constant(_):
    raise ValueError("Invalid JSON constant")


def decode(raw):
    value = json.loads(raw.decode("utf-8"), object_pairs_hook=strict_pairs, parse_constant=no_constant)
    pending = [(value, 0)]
    count = 0
    while pending:
        item, depth = pending.pop()
        count += 1
        if depth > 32 or count > 8192:
            raise ValueError("JSON structure exceeds ACP limit")
        if isinstance(item, str):
            item.encode("utf-8")
        elif isinstance(item, float) and not math.isfinite(item):
            raise ValueError("Non-finite JSON number")
        elif isinstance(item, dict):
            for key, child in item.items():
                key.encode("utf-8")
                pending.append((child, depth + 1))
        elif isinstance(item, list):
            pending.extend((child, depth + 1) for child in item)
    return value


def valid_id(value):
    return ((type(value) is int and -(2**53 - 1) <= value <= 2**53 - 1)
            or (isinstance(value, str) and 1 <= len(value) <= 128
                and all(32 <= ord(ch) <= 126 for ch in value)))


def native_id(value):
    return isinstance(value, str) and re.fullmatch(
        r"[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}", value) is not None


def evidence_view(value, proposal):
    """Keep only the execution and report identities exposed by the native reader."""
    if (not isinstance(value, dict) or not native_id(value.get("execution_id"))
            or proposal["state"] != "accepted" or proposal["delivery_state"] != "functional_qa_required"
            or value.get("source_sha256") != proposal["replacement_sha256"]):
        raise ValueError("Execution does not match the accepted proposal")
    receipt, verdict = value.get("functional_receipt_sha256"), value.get("review_verdict")
    tests = proposal["functional_tests"]
    if (tests not in ("not_run", "passed", "failed") or (receipt is None and tests != "not_run")
            or verdict not in (None, "accepted", "changes_required")
            or verdict and not receipt or verdict == "accepted" and tests != "passed"
            or proposal["reviewed_functional_evidence"] != (verdict == "accepted")):
        raise ValueError("Functional evidence is inconsistent")
    for key in ("source_sha256", "static_report_sha256", "functional_receipt_sha256"):
        if key == "functional_receipt_sha256" and receipt is None:
            continue
        if not isinstance(value.get(key), str) or not re.fullmatch(r"[a-f0-9]{64}", value[key]):
            raise ValueError("Invalid evidence digest")
    return {"execution_id": value["execution_id"], "source_sha256": value["source_sha256"],
            "static_report_sha256": value["static_report_sha256"],
            "functional_receipt_sha256": receipt, "review_verdict": verdict}


def native_view(value, binding_sha, method):
    """Project only the exact authorized native ACP status/admission shape."""
    if (not isinstance(value, dict) or value.get("binding_sha256") != binding_sha
            or value.get("completion_verified") is not False):
        raise ValueError("Native binding identity changed")
    task = value.get("task_id")
    if not native_id(task):
        raise ValueError("Invalid native Task")
    if method == "POST":
        if value.get("release_ready") is not False:
            raise ValueError("Invalid admission claim")
        keys = ("binding_sha256", "task_id", "patch_id", "patch_state", "delivery_state",
                "release_ready", "completion_verified")
        if (not native_id(value.get("patch_id"))
                or any(not isinstance(value.get(key), str) or not 1 <= len(value[key]) <= 64
                       for key in ("patch_state", "delivery_state"))):
            raise ValueError("Invalid admission receipt")
        return {key: value[key] for key in keys}
    keys = ("binding_sha256", "task_id", "task_version", "task_state", "file_path",
            "completion_verified")
    if (type(value.get("task_version")) is not int or value["task_version"] < 1
            or not isinstance(value.get("task_state"), str)
            or not isinstance(value.get("file_path"), str)):
        raise ValueError("Invalid status receipt")
    out = {key: value[key] for key in keys}
    proposal = value.get("proposal")
    if proposal is not None:
        if (not isinstance(proposal, dict) or proposal.get("release_ready") is not False
                or type(proposal.get("diff_omitted")) is not bool
                or type(proposal.get("reviewed_functional_evidence")) is not bool):
            raise ValueError("Invalid proposal receipt")
        diff = proposal.get("diff")
        if (diff is not None and (not isinstance(diff, str) or len(diff.encode("utf-8")) > 32768)
                or (diff is None) != proposal["diff_omitted"]):
            raise ValueError("Invalid proposal diff")
        props = ("id", "state", "delivery_state", "preimage_sha256", "replacement_sha256",
                 "functional_tests", "reviewed_functional_evidence", "diff", "diff_omitted",
                 "release_ready")
        if (any(key not in proposal for key in props)
                or not native_id(proposal["id"])
                or any(not isinstance(proposal.get(key), str) or not 1 <= len(proposal[key]) <= 64
                       for key in ("state", "delivery_state", "functional_tests"))
                or any(proposal[key] is not None and
                       (not isinstance(proposal[key], str) or not re.fullmatch(r"[a-f0-9]{64}", proposal[key]))
                       for key in ("preimage_sha256", "replacement_sha256"))):
            raise ValueError("Incomplete proposal receipt")
        evidence = proposal.get("evidence")
        proposal = {key: proposal[key] for key in props}
        if evidence is not None:
            proposal["evidence"] = evidence_view(evidence, proposal)
        elif proposal["reviewed_functional_evidence"] or proposal["functional_tests"] != "not_run":
            raise ValueError("Functional outcome requires an exact evidence receipt")
    out["proposal"] = proposal
    return out


class Adapter:
    def __init__(self, args):
        self.args = args
        self.endpoint = args.endpoint
        self.opener = build_opener(ProxyHandler({}), NoRedirect(), HTTPSHandler())
        self.lock = threading.Lock()
        self.output_lock = threading.Lock()
        self.initialized = False
        self.session = None
        self.bound_path = None
        self.last_task_version = 0
        self.pending = None
        self.executor = concurrent.futures.ThreadPoolExecutor(max_workers=1)

    def send(self, value):
        encoded = json.dumps(value, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
        with self.output_lock:
            sys.stdout.write(encoded + "\n")
            sys.stdout.flush()

    def result(self, ident, result):
        self.send({"jsonrpc": "2.0", "id": ident, "result": result})

    def error(self, ident, error):
        self.send({"jsonrpc": "2.0", "id": ident, "error": {"code": error.code, "message": error.message}})

    def notify(self, session, text):
        self.send({"jsonrpc": "2.0", "method": "session/update", "params": {
            "sessionId": session, "update": {"sessionUpdate": "agent_message_chunk",
                                           "content": {"type": "text", "text": text}}}})

    def request(self, method="GET", payload=None, *, cancel=False):
        token = os.environ.get(self.args.token_env)
        if not token or len(token) > 16384 or any(not 33 <= ord(ch) <= 126 for ch in token):
            raise RpcFailure(-32000, "Configure the dedicated human API bearer token")
        url = self.endpoint + ("/cancel" if cancel else "/proposal" if method == "POST" else "")
        body = json.dumps(payload, ensure_ascii=True, separators=(",", ":")).encode() if payload is not None else None
        req = Request(url, data=body, method=method, headers={
            "Authorization": "Bearer " + token, "Content-Type": "application/json",
            "Accept": "application/json", "Accept-Encoding": "identity"})
        try:
            with self.opener.open(req, timeout=15) as response:
                if (response.geturl() != url
                        or response.headers.get_content_type() != "application/json"
                        or response.headers.get("Content-Encoding", "identity").lower() != "identity"):
                    raise ValueError()
                raw = response.read(MAX_RESPONSE + 1)
            if len(raw) > MAX_RESPONSE:
                raise ValueError()
            return native_view(decode(raw), self.args.binding_sha, method)
        except HTTPError as exc:
            code = -32000 if exc.code in (401, 403) else -32603
            raise RpcFailure(code, "Native authorization or binding unavailable; inspect the native UI") from None
        except (URLError, OSError, ValueError, UnicodeError, RecursionError):
            raise RpcFailure(-32603, "Native exchange unavailable; a submitted proposal may already exist; inspect status") from None

    def initialize(self, params):
        if self.initialized or type(params.get("protocolVersion")) is not int or params["protocolVersion"] < 1:
            raise RpcFailure(-32602, "ACP protocol version 1 required")
        self.initialized = True
        return {"protocolVersion": 1, "agentCapabilities": {"loadSession": False,
                    "promptCapabilities": {"image": False, "audio": False, "embeddedContext": False},
                    "mcpCapabilities": {"http": False, "sse": False}},
                "agentInfo": {"name": "agentic-company-acp", "version": "1.0.0"},
                "authMethods": []}

    def new(self, params):
        if (params.get("cwd") != self.args.cwd or params.get("mcpServers", []) != []
                or self.session is not None):
            raise RpcFailure(-32602, "One exact local directory label and no client MCP servers are supported")
        status = self.request()
        self.bound_task_id = status["task_id"]
        self.bound_path = status["file_path"]
        self.last_task_version = status["task_version"]
        self.session = str(uuid4())
        return {"sessionId": self.session}

    def start_prompt(self, ident, params):
        if self.session is None or params.get("sessionId") != self.session:
            raise RpcFailure(-32602, "Session unavailable")
        prompt = params.get("prompt")
        if (not isinstance(prompt, list) or not 1 <= len(prompt) <= 8
                or any(not isinstance(item, dict) or item.get("type") != "text"
                       or not isinstance(item.get("text"), str)
                       or set(item) - {"type", "text", "annotations", "_meta"}
                       for item in prompt)):
            raise RpcFailure(-32602, "Only bounded text prompts are supported")
        instruction = "\n".join(item["text"] for item in prompt).strip()
        if len(instruction) > 1200 or len(instruction.encode("utf-8")) > 4800 or "\x00" in instruction:
            raise RpcFailure(-32602, "Instruction exceeds limit")
        if instruction.lower().startswith("watch"):
            if not instruction.startswith("watch ") or not native_id(instruction[6:]):
                raise RpcFailure(-32602, "Use watch <exact patch UUID> for read-only observation")
        elif instruction.lower().startswith("cancel"):
            if (not getattr(self.args, "allow_cancel_queued", False)
                    or not instruction.startswith("cancel queued ") or not native_id(instruction[14:])):
                raise RpcFailure(-32602, "Use --allow-cancel-queued and cancel queued <exact patch UUID>")
        elif instruction != "status" and (len(instruction) < 10 or not self.args.confirm_send_source):
            raise RpcFailure(-32602, "Explicit launch consent and a clear instruction are required")
        with self.lock:
            if self.pending is not None:
                raise RpcFailure(-32602, "A prompt is already pending")
            state = {"cancelled": False, "network_started": False, "stop": threading.Event()}
            self.pending = state
        self.executor.submit(self.prompt, ident, self.session, instruction, state)

    def check_task(self, value):
        if value.get("task_id") != self.bound_task_id:
            raise RpcFailure(-32603, "Native Task changed. Inspect the native UI before continuing.")

    def check_status(self, value):
        self.check_task(value)
        # Each prompt starts a new poll loop, but the file binding and version
        # floor belong to the entire local session.
        if (value["task_version"] < self.last_task_version or
                self.bound_path is not None and value["file_path"] != self.bound_path):
            raise RpcFailure(-32603, "Task version or file changed. Inspect the native status.")
        self.bound_path = value["file_path"]
        self.last_task_version = value["task_version"]

    def watch(self, ident, session, patch_id, stop):
        """Read only the exact admitted proposal. Stopping observation does not cancel native work."""
        previous = None
        observed_digests = {}
        for attempt in range(6):
            if stop.wait(1 if attempt else 0):
                break
            value = self.request()
            if stop.is_set():
                break
            self.check_status(value)
            item = value.get("proposal")
            if not item or item["id"] != patch_id:
                raise RpcFailure(-32603, "Proposal changed. Inspect the exact native status.")
            # Queued proposals may acquire digests later. Never switch known content.
            for field in ("preimage_sha256", "replacement_sha256"):
                current = item.get(field)
                if field in observed_digests and current != observed_digests[field]:
                    raise RpcFailure(-32603, "Proposal content changed. Inspect the native status.")
                if current is not None:
                    observed_digests[field] = current
            update = {key: item[key] for key in ("id", "state", "delivery_state",
                                                 "functional_tests", "reviewed_functional_evidence")}
            update["evidence"] = item.get("evidence")
            if update != previous:
                self.notify(session, "Native observation only. No completion or release decision.\n" +
                            json.dumps(update, ensure_ascii=True, sort_keys=True))
                previous = update
            if item["delivery_state"] != "proposal_queued" or item["state"] in ("failed", "cancelled"):
                break
        else:
            self.notify(session, "Observation ended. Inspect status again before taking action.")
        self.result(ident, {"stopReason": "cancelled" if stop.is_set() else "end_turn"})

    def prompt(self, ident, session, instruction, state):
        try:
            with self.lock:
                cancelled = state["cancelled"]
                if not cancelled:
                    state["network_started"] = True
            if cancelled:
                self.result(ident, {"stopReason": "cancelled"})
                return
            if instruction.startswith("watch "):
                self.watch(ident, session, instruction[6:], state["stop"])
                return
            if instruction.startswith("cancel queued "):
                patch = instruction[14:]
                value = self.request("POST", {"expected_binding_sha256": self.args.binding_sha,
                    "patch_id": patch, "confirm": "cancel unclaimed proposal"}, cancel=True)
                self.check_task(value)
                if (value.get("patch_id") != patch or value.get("patch_state") != "cancelled"
                        or value.get("delivery_state") != "cancelled"):
                    raise RpcFailure(-32603, "Cancellation unverified. Inspect native status.")
                self.notify(session, "Native queued proposal cancelled: " + patch)
                self.result(ident, {"stopReason": "end_turn"})
                return
            if instruction == "status":
                value = self.request()
                self.check_status(value)
                self.notify(session, "Native status (not a completion or release decision):\n" +
                            json.dumps(value, ensure_ascii=True, indent=2))
            else:
                value = self.request("POST", {"expected_binding_sha256": self.args.binding_sha,
                    "instruction": instruction, "consent_send_source_to_model": True, "confirm": True})
                self.check_task(value)
                self.notify(session, "Native proposal admission only. Independent review, application and QA remain required.\n" +
                            json.dumps(value, ensure_ascii=True, indent=2))
            with self.lock:
                cancelled = state["cancelled"]
            if cancelled:
                # The remote call has crossed the boundary. Do not falsely
                # report remote cancellation or repeat/undo the native write.
                self.notify(session, "Cancellation arrived after the native request started. Remote work was not canceled; inspect native status.")
            self.result(ident, {"stopReason": "end_turn"})
        except RpcFailure as exc:
            self.error(ident, exc)
        except (ValueError, UnicodeError, OSError):
            self.error(ident, RpcFailure(-32603, "Native proposal status unavailable"))
        finally:
            with self.lock:
                self.pending = None

    def receive(self, message):
        ident = message.get("id")
        if (message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"), str)
                or set(message) - {"jsonrpc", "id", "method", "params"}
                or "id" in message and not valid_id(ident)):
            raise RpcFailure(-32600, "Invalid JSON-RPC request")
        method, params = message["method"], message.get("params", {})
        if not isinstance(params, dict):
            raise RpcFailure(-32602, "Invalid params")
        if method == "session/cancel" and ident is None:
            with self.lock:
                if self.pending is not None and params.get("sessionId") == self.session:
                    self.pending["cancelled"] = True
                    if "stop" in self.pending:
                        self.pending["stop"].set()
            return
        if ident is None:
            return
        if method == "initialize":
            self.result(ident, self.initialize(params))
            return
        if not self.initialized:
            raise RpcFailure(-32600, "Initialize before creating a session")
        if method == "session/new":
            self.result(ident, self.new(params))
        elif method == "session/prompt":
            self.start_prompt(ident, params)
        else:
            raise RpcFailure(-32601, "Method unavailable in the scoped proposal profile")

    def run(self):
        try:
            while True:
                raw = sys.stdin.buffer.readline(MAX_LINE + 1)
                if not raw:
                    break
                if len(raw) > MAX_LINE or not raw.endswith(b"\n"):
                    self.error(None, RpcFailure(-32600, "Request exceeds frame limit"))
                    break
                ident = None
                try:
                    value = decode(raw)
                    if not isinstance(value, dict):
                        raise RpcFailure(-32600, "One JSON-RPC object required")
                    ident = value.get("id")
                    self.receive(value)
                except RpcFailure as exc:
                    self.error(ident if valid_id(ident) else None, exc)
                except (ValueError, UnicodeError, RecursionError):
                    self.error(None, RpcFailure(-32700, "Invalid JSON frame"))
        finally:
            with self.lock:
                if self.pending is not None:
                    self.pending["cancelled"] = True
                    if "stop" in self.pending:
                        self.pending["stop"].set()
            self.executor.shutdown(wait=True, cancel_futures=False)


def main():
    parser = argparse.ArgumentParser(description="Scoped Agentic Company ACP v1 proposal adapter")
    parser.add_argument("--endpoint", required=True, help="Exact HTTPS native ACP binding URL")
    parser.add_argument("--binding-sha", required=True)
    parser.add_argument("--cwd", required=True, help="Exact absolute IDE directory label; no local file access")
    parser.add_argument("--token-env", default="AGENTIC_ACP_HUMAN_TOKEN")
    parser.add_argument("--confirm-send-source", action="store_true")
    parser.add_argument("--allow-cancel-queued", action="store_true",
                        help="Allow explicit cancel queued <patch UUID> before the first snapshot claim")
    args = parser.parse_args()
    target = urlsplit(args.endpoint)
    if (target.scheme != "https" or not target.hostname or target.username or target.password
            or target.query or target.fragment or target.port not in (None, 443)
            or not args.endpoint.isascii() or "%" in args.endpoint or "\\" in args.endpoint
            or not re.fullmatch(r"/api/workspaces/[a-f0-9-]{36}/interop/acp/bindings/[a-z][a-z0-9_-]{0,63}", target.path)
            or not re.fullmatch(r"[a-f0-9]{64}", args.binding_sha)
            or not PurePath(args.cwd).is_absolute()
            or not re.fullmatch(r"AGENTIC_ACP_[A-Z0-9_]{1,64}", args.token_env)):
        parser.error("Exact HTTPS binding, SHA, absolute cwd and dedicated token variable required")
    Adapter(args).run()


if __name__ == "__main__":
    main()
