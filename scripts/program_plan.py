"""Report the unified program without duplicating core task state.

This is a coordinator tool, not an executor or proof that evidence is authentic.
"""
import argparse
import re
import json
from pathlib import Path

from implementation_plan import STATUSES, validate_evidence

ROOT = Path(__file__).resolve().parents[1]

# Fixed scope of the existing supplemental development-only coverage metric.
# Do not exclude a card merely because it is unstarted. These are execution,
# acceptance and rehearsal gates, with their prepared tooling retained.
# E-GATE-00 is intentionally included: it owns a source contract. Optional
# protocol assessment cards remain included as technical decision work.
DEVELOPMENT_COVERAGE_EXCLUSIONS = {
    "GATE-00": "Foundation acceptance evidence",
    "GATE-01": "Integrated Workspace usability evidence",
    "GATE-02": "Integrated native request/output/recovery evidence",
    "GATE-03": "Integrated collaboration and visibility evidence",
    "UX-22": "Human visual and native journey acceptance",
    "GATE-04": "Integrated routine and native capability evidence",
    "AUTO-06": "End-to-end routine recovery and authorization proof",
    "E-GATE-01": "Version history, native run and identity acceptance",
    "E-GATE-02": "Integrated repository/release/activation acceptance",
    "E-GATE-03": "Protocol and registry conformance acceptance",
    "E-GATE-04": "Evaluated release and portability acceptance",
    "GATE-05": "Supported installation and operational acceptance",
    "REL-01": "Actual provider compatibility and human acceptance; tooling already prepared",
    "REL-02": "Actual candidate provenance, dependency and licensing verification; tooling already prepared",
    "GATE-06": "Integrated release evidence",
    "E-GATE-05": "Integrated extension release evidence",
    "A-17": "Actual mission delivery and publication acceptance",
}


def read_json(path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate JSON key: {key}")
            result[key] = value
        return result

    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)


def extension_cards(text, gates):
    cards = []
    for line in text.splitlines():
        if not line.startswith("| E-"):
            continue
        cells = [part.strip() for part in line.split("|")]
        if len(cells) != 6 or not all(cells[1:5]):
            raise ValueError(f"malformed ecosystem row: {line}")
        card_id, title, depends_on, acceptance = cells[1:5]
        if card_id not in gates:
            raise ValueError(f"missing minimum gates for {card_id}")
        cards.append({
            "id": card_id, "title": title,
            "depends_on": [part.strip() for part in depends_on.split(",")],
            "acceptance": acceptance, "gates": gates[card_id],
        })
    return cards


def assemble(core, program, ecosystem, core_progress, additional_progress):
    if any(item.get("schema_version") != 1 for item in
           (core, program, core_progress, additional_progress)):
        raise ValueError("unsupported schema version")
    extension = extension_cards(ecosystem, program["ecosystem_gates"])
    if set(program["ecosystem_gates"]) != {card["id"] for card in extension}:
        raise ValueError("ecosystem gate catalog does not match extension cards")
    domains = {}
    for group in program.get("ecosystem_ownership", []):
        if not group.get("owner") or not group.get("failure_cases"):
            raise ValueError("ecosystem ownership requires a named domain and failure cases")
        for card_id in group["cards"]:
            if card_id in domains:
                raise ValueError(f"duplicate ecosystem ownership for {card_id}")
            domains[card_id] = group
    if set(domains) != {card["id"] for card in extension}:
        raise ValueError("ecosystem ownership must cover every extension card exactly once")
    for card in extension:
        domain = domains[card["id"]]
        card.update(owner=domain["owner"], failure_cases=domain["failure_cases"])
    entries = [(card, origin) for origin, cards in (
        ("core", core["tasks"]), ("ecosystem", extension),
        ("assurance", program["assurance"])
    ) for card in cards]
    tasks = {}
    for card, origin in entries:
        card_id = card["id"]
        if card_id in tasks:
            raise ValueError(f"duplicate card {card_id}")
        if not card.get("title") or not card.get("gates"):
            raise ValueError(f"missing title or gates for {card_id}")
        if any(gate not in core["gate_catalog"] for gate in card["gates"]):
            raise ValueError(f"unknown gate for {card_id}")
        deps = card.get("depends_on")
        if not isinstance(deps, list) or len(deps) != len(set(deps)):
            raise ValueError(f"invalid or duplicate dependencies for {card_id}")
        tasks[card_id] = dict(card, origin=origin)
    assigned = {}
    phase_ids = set()
    for phase in program["milestones"]:
        phase_id = phase["id"]
        if phase_id in phase_ids:
            raise ValueError(f"duplicate milestone {phase_id}")
        phase_ids.add(phase_id)
        for card_id in phase["tasks"]:
            if card_id not in tasks or card_id in assigned:
                raise ValueError(f"unknown or multiply assigned card {card_id}")
            assigned[card_id] = phase_id
    if set(assigned) != set(tasks):
        raise ValueError(f"unassigned cards: {sorted(set(tasks) - set(assigned))}")
    for card_id, card in tasks.items():
        card["milestone"] = assigned[card_id]
        if card["origin"] == "assurance" and card["phase"] != assigned[card_id]:
            raise ValueError(f"assurance milestone mismatch: {card_id}")
    visiting, visited = set(), set()

    def visit(card_id):
        if card_id in visiting:
            raise ValueError(f"dependency cycle at {card_id}")
        if card_id in visited:
            return
        if card_id not in tasks:
            raise ValueError(f"unknown dependency {card_id}")
        visiting.add(card_id)
        for dep in tasks[card_id]["depends_on"]:
            visit(dep)
        visiting.remove(card_id)
        visited.add(card_id)

    for card_id in tasks:
        visit(card_id)
    states = {}
    for origin, progress in (("core", core_progress), ("additional", additional_progress)):
        for card_id, state in progress["tasks"].items():
            if card_id not in tasks or (tasks[card_id]["origin"] == "core") != (origin == "core"):
                raise ValueError(f"incorrect ledger for {card_id}")
            if state.get("status") not in STATUSES:
                raise ValueError(f"invalid status for {card_id}")
            if state["status"] == "in_progress" and (
                not state.get("branch") or not re.fullmatch(r"[a-f0-9]{40}", state.get("commit") or "")
            ):
                raise ValueError(f"in-progress card requires a branch and exact source commit: {card_id}")
            states[card_id] = state
            if origin == "additional":
                errors = []
                if state["status"] == "done":
                    commit = state.get("commit", "")
                    if not isinstance(commit, str) or len(commit) != 40 or any(
                        c not in "0123456789abcdef" for c in commit.lower()
                    ):
                        errors.append("done requires an exact commit")
                    if not state.get("branch") or not (state.get("pr") or state.get("local_reason")):
                        errors.append("done requires branch and PR or local reason")
                validate_evidence(card_id, tasks[card_id], state, core["gate_catalog"], errors)
                if errors:
                    raise ValueError("; ".join(errors))
    for card_id, state in states.items():
        if state["status"] == "done" and any(
            states.get(dep, {}).get("status") != "done" for dep in tasks[card_id]["depends_on"]
        ):
            raise ValueError(f"completed card has unresolved dependency: {card_id}")
    return tasks, states


def load(root=ROOT):
    plan = root / "docs" / "plan"
    core = read_json(plan / "backlog.json")
    program = read_json(plan / "program.json")
    tasks, states = assemble(core, program, (plan / "ECOSYSTEM_EXTENSION.md").read_text(
        encoding="utf-8"), read_json(plan / "progress.json"),
        read_json(plan / "program-progress.json"))
    return program, tasks, states


def summary(program, tasks, states):
    rows = []
    for phase in program["milestones"]:
        ids = phase["tasks"]
        done = sum(states.get(card_id, {}).get("status") == "done" for card_id in ids)
        rows.append({"id": phase["id"], "title": phase["title"], "done": done,
                     "total": len(ids), "percent": round(100 * done / len(ids), 1) if ids else 0})
    return rows


def development_coverage(program, tasks, states):
    """Report source-start coverage without modifying the acceptance ledger.

    A started card can still contain substantial incomplete implementation.
    Neither 100% source-start coverage nor passing a coverage threshold
    authorizes a release, acceptance, or execution.
    """
    excluded = set(DEVELOPMENT_COVERAGE_EXCLUSIONS)
    if not excluded <= set(tasks):
        raise ValueError(f"development scope references unknown cards: {sorted(excluded - set(tasks))}")
    rows = []
    for phase in program["milestones"]:
        ids = phase["tasks"]
        source_ids = [card_id for card_id in ids if card_id not in excluded]
        missing = [card_id for card_id in source_ids
                   if states.get(card_id, {}).get("status") not in {"done", "in_progress"}]
        started = len(source_ids) - len(missing)
        canonical_started = sum(states.get(card_id, {}).get("status") in {"done", "in_progress"}
                                for card_id in ids)
        accepted = sum(states.get(card_id, {}).get("status") == "done" for card_id in ids)
        rows.append({
            "id": phase["id"], "title": phase["title"],
            "source_started": started, "source_total": len(source_ids),
            "source_coverage_percent": round(100 * started / len(source_ids), 1) if source_ids else None,
            "source_unstarted": missing,
            "verification_only": [card_id for card_id in ids if card_id in excluded],
            "canonical_started": canonical_started, "canonical_total": len(ids),
            "canonical_coverage_percent": round(100 * canonical_started / len(ids), 1) if ids else None,
            "accepted": accepted,
        })
    source_total = sum(row["source_total"] for row in rows)
    source_started = sum(row["source_started"] for row in rows)
    return {
        "metric": "started_or_accepted_source_contract_or_decision_cards",
        "implementation_completion_percent": None,
        "milestones": rows, "source_total": source_total, "source_started": source_started,
        "source_coverage_percent": round(100 * source_started / source_total, 1) if source_total else None,
        "canonical_total": len(tasks), "canonical_started": sum(row["canonical_started"] for row in rows),
        "accepted": sum(row["accepted"] for row in rows),
        "exclusion_reasons": dict(DEVELOPMENT_COVERAGE_EXCLUSIONS),
    }


def ready(program, tasks, states, limit):
    rows = []
    for phase in program["milestones"]:
        for card_id in phase["tasks"]:
            card = tasks[card_id]
            if states.get(card_id, {}).get("status", "not_started") != "not_started":
                continue
            if all(states.get(dep, {}).get("status") == "done" for dep in card["depends_on"]):
                rows.append({"id": card_id, "milestone": phase["id"], "origin": card["origin"],
                             "title": card["title"], "requires_coordinator_brief": card["origin"] != "core"})
    return rows[:limit]


def pending_work(tasks, states):
    """Order all unfinished work and retain real blockers across preview waves."""
    accepted = {key for key in tasks if states.get(key, {}).get("status") == "done"}
    pending = set(tasks) - accepted
    rows = []
    wave = 0
    while pending:
        wave += 1
        ready_ids = sorted(key for key in pending if not pending.intersection(tasks[key]["depends_on"]))
        if not ready_ids:
            raise ValueError("Pending card dependency cycle")
        for key in ready_ids:
            card = tasks[key]
            blockers = sorted(set(card["depends_on"]) - accepted)
            rows.append({"id": key, "milestone": card["milestone"], "title": card["title"],
                         "status": states.get(key, {}).get("status", "not_started"),
                         "wave": wave, "blocked_by": blockers, "gates": card["gates"]})
        pending.difference_update(ready_ids)
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("validate", "status", "next", "coverage", "pending"))
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--min-source-coverage", type=float, default=None,
                        help="Coverage reporting threshold only; not a release or acceptance gate.")
    args = parser.parse_args(argv)
    if args.limit < 1:
        parser.error("--limit must be positive")
    if args.min_source_coverage is not None and (
        args.command != "coverage" or not 0 <= args.min_source_coverage <= 100
    ):
        parser.error("--min-source-coverage requires coverage and a percentage from 0 to 100")
    try:
        program, tasks, states = load()
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"Program validation failed: {error}\n")
    if args.command == "validate":
        print(f"Program mapping valid: {len(tasks)} cards; core ledger has its own validator.")
    elif args.command == "status":
        rows = summary(program, tasks, states)
        done = sum(row["done"] for row in rows)
        result = {"milestones": rows, "done": done, "total": len(tasks),
                  "percent": round(100 * done / len(tasks), 1) if tasks else 0}
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            for row in rows:
                print(f"{row['id']} {row['title']}: {row['done']}/{row['total']} ({row['percent']}%)")
            print(f"Program: {done}/{len(tasks)} ({result['percent']}%)")
    elif args.command == "pending":
        rows = pending_work(tasks, states)
        if args.json:
            print(json.dumps(rows, indent=2))
        else:
            for row in rows:
                reason = "blocked by " + ", ".join(row["blocked_by"]) if row["blocked_by"] else "dependencies met"
                print(f"Wave {row['wave']} {row['milestone']} {row['id']} ({row['status']}, {reason}) {row['title']}")
    elif args.command == "coverage":
        try:
            result = development_coverage(program, tasks, states)
        except (ValueError, KeyError, TypeError) as error:
            parser.exit(1, f"Development coverage unavailable: {error}\n")
        below = [row["id"] for row in result["milestones"]
                 if args.min_source_coverage is not None and (
                     not row["source_total"] or
                     100 * row["source_started"] < args.min_source_coverage * row["source_total"])]
        result["minimum_source_coverage_percent"] = args.min_source_coverage
        result["milestones_below_threshold"] = below
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            print("Source-start coverage only; actual implementation completion is not measured.")
            for row in result["milestones"]:
                print(f"{row['id']} {row['title']}: source {row['source_started']}/{row['source_total']} "
                      f"({row['source_coverage_percent']}%); canonical {row['canonical_started']}/"
                      f"{row['canonical_total']}; accepted {row['accepted']}/{row['canonical_total']}")
                if row["source_unstarted"]:
                    print("  Source cards not started: " + ", ".join(row["source_unstarted"]))
            print(f"Source coverage: {result['source_started']}/{result['source_total']} "
                  f"({result['source_coverage_percent']}%)")
            print(f"Canonical started: {result['canonical_started']}/{result['canonical_total']}; "
                  f"accepted: {result['accepted']}/{result['canonical_total']}")
            if below:
                print("Below source-start threshold: " + ", ".join(below))
        return 2 if below else 0
    else:
        rows = ready(program, tasks, states, args.limit)
        if args.json:
            print(json.dumps(rows, indent=2))
        else:
            for row in rows:
                note = " [requires scoped implementation brief]" if row["requires_coordinator_brief"] else ""
                print(f"{row['id']} ({row['milestone']}): {row['title']}{note}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
