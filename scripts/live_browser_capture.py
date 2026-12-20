"""Operator-only public HTML capture followed by isolated, offline screenshot.
No browser navigation, live scripts, credentials, or automatic retries.
Run with the API package and scripts directory on PYTHONPATH.
"""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from agentic_company.provider_egress import read_public_https
from agentic_company.tool_registry import approved_https_urls
from workbench_sandbox import Manifest, WorkbenchError, _save_receipt, _private_directory, run


def capture(*, workspace_id: str, run_id: str, url: str, image_id: str,
            approved_sha256: str, output_root: Path, socket: Path) -> dict:
    request = {"version": 1, "workspace_id": workspace_id, "run_id": run_id,
               "url": url, "image_id": image_id}
    raw = json.dumps(request, sort_keys=True, separators=(",", ":")).encode()
    if hashlib.sha256(raw).hexdigest() != approved_sha256:
        raise WorkbenchError("LIVE_CAPTURE_REVIEW_MISMATCH")
    if url not in approved_https_urls("AGENTIC_COMPANY_APPROVED_BROWSER_URLS"):
        raise WorkbenchError("LIVE_CAPTURE_NOT_APPROVED")
    # Manifest validation before constructing any path or making a request.
    checked = Manifest(**{"workspace_id": workspace_id, "run_id": run_id,
        "capability": "browser.screenshot", "source_path": "page.html",
        "source_sha256": "0" * 64, "image_id": image_id})
    root = _private_directory(output_root.resolve(strict=True))
    claim = root / f".live-{checked.workspace_id}.{checked.run_id}"
    try:
        claim.mkdir(mode=0o700)
    except FileExistsError:
        raise WorkbenchError("LIVE_CAPTURE_ALREADY_RECORDED") from None
    _save_receipt(claim / "attempt.json", {**request, "approved_sha256": approved_sha256,
        "created_at": datetime.now(timezone.utc).isoformat()})
    data, content_type = read_public_https(url)
    observed = datetime.now(timezone.utc).isoformat()
    # A slow response may overlap a policy refresh. Never retry a claimed GET.
    if url not in approved_https_urls("AGENTIC_COMPANY_APPROVED_BROWSER_URLS"):
        raise WorkbenchError("LIVE_CAPTURE_REVOKED")
    if not data or len(data) > 65536 or content_type.split(";", 1)[0].strip().lower() != "text/html":
        raise WorkbenchError("LIVE_CAPTURE_HTML_REQUIRED")
    source_sha = hashlib.sha256(data).hexdigest()
    manifest = Manifest(**{"workspace_id": workspace_id, "run_id": run_id,
        "capability": "browser.screenshot", "source_path": "page.html",
        "source_sha256": source_sha, "image_id": image_id})
    manifest_sha = hashlib.sha256(json.dumps({"version": 1, **manifest.__dict__}, sort_keys=True,
        separators=(",", ":")).encode()).hexdigest()
    with TemporaryDirectory(prefix="agentic-live-capture-") as temporary:
        tree = Path(temporary)
        (tree / "page.html").write_bytes(data)
        result = run(manifest, manifest_sha=manifest_sha, worktree=tree,
                     output_root=root, socket=socket)
    if url not in approved_https_urls("AGENTIC_COMPANY_APPROVED_BROWSER_URLS"):
        raise WorkbenchError("LIVE_CAPTURE_REVOKED")
    receipt = {"version": 1, "approved_sha256": approved_sha256, "url": url,
               "observed_at": observed, "redirect_chain": [], "image_id": image_id,
               "profile": "http.read-v1/workbench-browser-v1", "functional_qa": False,
               "source_sha256": source_sha, "result": result}
    _save_receipt(claim / "result.json", receipt)
    return receipt
