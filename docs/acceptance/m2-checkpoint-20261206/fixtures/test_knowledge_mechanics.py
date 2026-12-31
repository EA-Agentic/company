"""Falsification controls for the fixed, synthetic retrieval benchmark."""
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path.cwd() / "scripts"))
from knowledge_benchmark import benchmark

DATA = Path("scripts/evaluations/knowledge_lexical_v1.json")


def test_no_executed_query_cannot_pass(tmp_path):
    dataset = json.loads(DATA.read_text())
    dataset["phases"] = [{"name": "zero", "actions": [], "queries": []}]
    path = tmp_path / "empty.json"
    path.write_text(json.dumps(dataset))
    with pytest.raises(ValueError, match="No benchmark queries were executed"):
        benchmark(path)


def test_wrong_answer_key_cannot_change_retrieved_documents(tmp_path):
    dataset = json.loads(DATA.read_text())
    baseline = benchmark(DATA)
    dataset["phases"][0]["queries"][0]["expected"] = ["b_catalog"]
    path = tmp_path / "changed.json"
    path.write_text(json.dumps(dataset))
    changed = benchmark(path)
    assert changed["status"] == "FAIL" and changed["failed_count"] >= 1
    assert baseline["status"] == "PASS"
    assert baseline["dataset_sha256"] != changed["dataset_sha256"]
    assert baseline["corpus_sha256"] == changed["corpus_sha256"]
    # Independent databases assign different source UUIDs to equal-ranked hits.
    for original, altered in zip(baseline["cases"], changed["cases"], strict=True):
        assert original["case_id"] == altered["case_id"]
        assert sorted(original["observed"]) == sorted(altered["observed"])
    assert changed["exact_match_rate"] < baseline["exact_match_rate"]
