"""Read the P07 ledger without promoting cards or treating old receipts as current."""
from collections import Counter
import json
from pathlib import Path


def summarize(ledger):
    rows = ledger["entries"]
    ids = {row["id"] for row in rows}
    cards = [row for row in rows if row["kind"] == "source_development"]
    gates = [row for row in rows if row["kind"] == "validation_gate"]
    if len(ids) != len(rows) or len(rows) != 76 or len(cards) != 64 or len(gates) != 12:
        raise ValueError("Unexpected P07 inventory or duplicate ID")
    sizes = (4, 5, 8, 5, 5, 7, 5, 4, 4, 5, 6, 6)
    expected = {f"DSN-{phase:02d}-{number:02d}" for phase, size in enumerate(sizes)
                for number in range(1, size + 1)}
    if ({item["id"] for item in cards} != expected or
            {item["id"] for item in gates} != {f"DSN-G{i:02d}" for i in range(len(sizes))}):
        raise ValueError("P07 phase assignment changed")

    def group(items):
        return {
            "source_state": dict(Counter(row["state"] for row in items)),
            "acceptance": dict(Counter(row["acceptance"] for row in items)),
            "pending": [{"id": row["id"], "acceptance": row["acceptance"], "blockers": row["blockers"]}
                        for row in items if row["acceptance"] != "PASS"],
        }
    return {
        "scope": "Historical ledger only. No current build verification or release decision.",
        "owner_visual_acceptance": ledger["owner_visual_acceptance"],
        "by_gate": {gate["id"]: group([card for card in cards if card["id"][4:6] == gate["id"][-2:]])
                    for gate in gates},
        "cards": group(cards), "gates": group(gates),
        "recorded_source_commits": sorted({row["source_sha"] for row in rows if row.get("source_sha")}),
    }


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    path = root / "docs/design/next/design-progress.json"
    print(json.dumps(summarize(json.loads(path.read_text(encoding="utf-8"))), indent=2))
