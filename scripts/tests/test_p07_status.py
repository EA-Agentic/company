import json
from pathlib import Path
import runpy

import pytest


def test_p07_status_reports_the_ledger_without_promotion():
    root = Path(__file__).resolve().parents[2]
    summarize = runpy.run_path(str(root / "scripts/p07_status.py"))["summarize"]
    ledger = json.loads((root / "docs/design/next/design-progress.json").read_text())
    original = json.dumps(ledger)
    report = summarize(ledger)
    for name, count in (("cards", 64), ("gates", 12)):
        section = report[name]
        assert sum(section["source_state"].values()) == count
        assert len(section["pending"]) + section["acceptance"].get("PASS", 0) == count
    assert json.dumps(ledger) == original
    assert len(report["by_gate"]) == 12
    assert sum(len(entry["pending"]) for entry in report["by_gate"].values()) == len(report["cards"]["pending"])
    ledger["entries"][1]["id"] = "DSN-99-99"
    with pytest.raises(ValueError):
        summarize(ledger)
    ledger["entries"][1]["id"] = ledger["entries"][0]["id"]
    with pytest.raises(ValueError):
        summarize(ledger)
