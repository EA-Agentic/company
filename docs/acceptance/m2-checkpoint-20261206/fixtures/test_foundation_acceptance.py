"""Verify the program checkpoint against the actual integrated checkout."""
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess

ROOT = Path.cwd()
PLAN = ROOT / "docs/plan"


def test_core_predecessors_have_accepted_gates_and_exact_commits():
    cards = {r["id"]: r for r in json.loads((PLAN / "backlog.json").read_text())["tasks"]}
    progress = json.loads((PLAN / "progress.json").read_text())["tasks"]
    for dependency in cards["GATE-00"]["depends_on"]:
        card = progress[dependency]
        assert card["status"] == "done"
        subprocess.run(["git", "cat-file", "-e", card["commit"] + "^{commit}"], check=True)
        for gate in cards[dependency]["gates"]:
            receipt = [e for e in card["evidence"] if e["gate"] == gate][-1]
            assert receipt["status"] == "PASS" and receipt["executed"] > 0
            assert receipt["failed"] == receipt["skipped"] == 0


def test_pinned_design_and_complete_authority_contract_map():
    mapping = (PLAN / "CONTRACT_MAP.md").read_text()
    assert set(re.findall(r"^\| C([1-9]) ", mapping, re.M)) == set("123456789")
    inventory = (PLAN / "ACTION_PATHS.md").read_text()
    for module in ["security", "chat_admission", "chat_run_preparation", "model_runs", "model_budgets"]:
        assert module in inventory
        assert (ROOT / "apps/api/agentic_company" / (module + ".py")).is_file()
    delta = (PLAN / "BASELINE_DELTA.md").read_text()
    for revision in ["a91815fffd0259341eccabc9c007e3706dfc2cb8", "55fdb1c"]:
        assert revision in delta
        subprocess.run(["git", "rev-parse", "--verify", revision + "^{commit}"], check=True)
    evidence = ROOT / "docs/acceptance/assets/fnd05-20261206"
    report = json.loads((evidence / "report.json").read_text())
    assert len(report["captures"]) == 8
    for name, digest in report["captures"].items():
        assert sha256((evidence / name).read_bytes()).hexdigest() == digest
    assert "owner accepted the current Work layout" in (PLAN / "VISUAL_TARGET.md").read_text()
