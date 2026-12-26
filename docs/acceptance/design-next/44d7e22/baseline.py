"""Check the frozen design inventory from the repository root."""
import json
from pathlib import Path
import re

root = Path("docs/design/next")
src = Path("apps/web/src")
program = json.loads((root / "design-program.json").read_text())
screens = (root / "SCREEN_CONTRACTS.md").read_text()
journeys = (root / "JOURNEYS.md").read_text()
ids = set()
for prefix, document, count in (("S", screens, 32), ("J", journeys, 16)):
    headings = re.findall(rf"^## ({prefix}[0-9]{{2}})", document, re.M)
    assert sorted(headings) == [f"{prefix}{i:02}" for i in range(1, count + 1)]
    ids.update(headings)
tabs = re.findall("'([a-z]+)'", (src / "routes.ts").read_text().splitlines()[0])
assert len(tabs) == 11
for tab in tabs:
    assert "/" + tab in (root / "INFORMATION_ARCHITECTURE.md").read_text(), tab
files = set(re.findall(r"[\w-]+\.(?:tsx|css|ts)\b", screens))
assert files and files <= {p.name for p in src.rglob("*")}
cards = program["cards"]
gates = program["gates"]
assert len(cards) == 64 and len(gates) == 12
done = set()
pending = cards.copy()
while pending:
    ready = [c for c in pending if set(c["implementation_dependencies"]) <= done]
    assert ready, "Unresolved or cyclic dependency"
    for card in ready:
        assert set(card["screen_ids"] + card["journey_ids"]) <= ids
        assert card["write_paths"] and card["lock_keys"]
        assert all(Path(path).exists() for path in card["write_paths"])
        assert card["id"] not in done
        done.add(card["id"])
        pending.remove(card)
for gate in gates:
    assert set(gate["source_dependencies"] + gate["acceptance_dependencies"]) <= done
    assert gate["id"] not in done
    done.add(gate["id"])
print(len(tabs), "tabs,", len(files), "source basenames,", len(ids), "contracts,", len(done), "work items")
