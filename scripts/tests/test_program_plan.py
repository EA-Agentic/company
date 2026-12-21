"""Focused tests for program coverage, dependency and honest progress reporting."""
import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import program_plan


class ProgramPlanTests(unittest.TestCase):
    def test_pending_keeps_started_cards_and_does_not_infer_acceptance(self):
        tasks = {key: {"depends_on": deps, "title": key, "milestone": "M5", "gates": ["api"]}
                 for key, deps in [("a", []), ("b", ["a"]), ("c", ["b"]), ("d", ["c", "b"])]}
        states = {"a": {"status": "done"}, "b": {"status": "in_progress"}}
        before = copy.deepcopy(states)
        rows = program_plan.pending_work(tasks, states)
        self.assertEqual([(r["id"], r["wave"], r["blocked_by"]) for r in rows],
                         [("b", 1, []), ("c", 2, ["b"]), ("d", 3, ["b", "c"])])
        self.assertEqual(states, before)

    def setUp(self):
        plan = program_plan.ROOT / "docs" / "plan"
        self.core = program_plan.read_json(plan / "backlog.json")
        self.program = program_plan.read_json(plan / "program.json")
        self.ecosystem = (plan / "ECOSYSTEM_EXTENSION.md").read_text(encoding="utf-8")
        self.progress = program_plan.read_json(plan / "progress.json")
        self.extra = {"schema_version": 1, "tasks": {}}

    def assemble(self):
        return program_plan.assemble(self.core, self.program, self.ecosystem, self.progress, self.extra)

    def test_extension_owner_must_be_unique_and_cover_every_card(self):
        domain = self.program["ecosystem_ownership"][0]
        domain["cards"].append(domain["cards"][0])
        with self.assertRaisesRegex(ValueError, "duplicate ecosystem ownership"):
            self.assemble()
        domain["cards"].pop()
        domain["cards"].pop()
        with self.assertRaisesRegex(ValueError, "cover every extension card"):
            self.assemble()

    def test_in_progress_card_requires_exact_commit(self):
        # A completed delivery card must not remove coverage for active work.
        valid = {"status": "in_progress", "branch": "feat/sample", "commit": "a" * 40}
        self.progress = {"schema_version": 1, "tasks": {"DEL-04": valid}}
        self.assemble()
        for field, value in (("commit", None), ("commit", "abc1234"), ("branch", None)):
            with self.subTest(field=field, value=value):
                self.progress["tasks"]["DEL-04"] = {**valid, field: value}
                with self.assertRaisesRegex(ValueError, "branch and exact source commit"):
                    self.assemble()

    def test_complete_inventory_and_status(self):
        tasks, states = self.assemble()
        self.assertEqual(len(tasks), len(self.core["tasks"]) + len(self.program["ecosystem_gates"])
                         + len(self.program["assurance"]))
        rows = program_plan.summary(self.program, tasks, states)
        self.assertEqual(sum(r["total"] for r in rows), len(tasks))
        self.assertEqual(sum(r["done"] for r in rows),
                         sum(s["status"] == "done" for s in states.values()))

    def test_duplicate_assignment(self):
        self.program["milestones"][1]["tasks"].append(self.program["milestones"][0]["tasks"][0])
        with self.assertRaisesRegex(ValueError, "multiply assigned"):
            self.assemble()

    def test_missing_assignment(self):
        self.program["milestones"][0]["tasks"].pop()
        with self.assertRaisesRegex(ValueError, "unassigned"):
            self.assemble()

    def test_unknown_dependency(self):
        self.program["assurance"][0]["depends_on"].append("MISSING-01")
        with self.assertRaisesRegex(ValueError, "unknown dependency"):
            self.assemble()

    def test_cycle(self):
        self.program["assurance"][0]["depends_on"].append(self.program["assurance"][0]["id"])
        with self.assertRaisesRegex(ValueError, "cycle"):
            self.assemble()

    def test_additional_ledger_cannot_override_core(self):
        card = self.core["tasks"][0]["id"]
        self.extra["tasks"][card] = {"status": "not_started"}
        with self.assertRaisesRegex(ValueError, "incorrect ledger"):
            self.assemble()

    def test_done_without_evidence_fails_closed(self):
        card = self.program["assurance"][0]["id"]
        self.extra["tasks"][card] = {"status": "done", "commit": "a" * 40,
                                     "branch": "test", "local_reason": "synthetic", "evidence": []}
        with self.assertRaisesRegex(ValueError, "requires latest PASS"):
            self.assemble()

    def test_ready_respects_dependencies(self):
        tasks, states = self.assemble()
        for row in program_plan.ready(self.program, tasks, states, len(tasks)):
            self.assertTrue(all(states.get(dep, {}).get("status") == "done"
                                for dep in tasks[row["id"]]["depends_on"]))
            self.assertEqual(row["requires_coordinator_brief"], row["origin"] != "core")


if __name__ == "__main__":
    unittest.main()
