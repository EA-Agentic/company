"""Supply the current Mission document response to the retained data browser probe."""
from pathlib import Path

import ux1_responsive_fixtures as fixture


original_install = fixture.install


def install(page, workspace_id):
    mixed = "".join(map(chr, [1587, 1601, 1575, 1585, 1588])) + " — SKU-2026"
    documents = {"items": [{
        "id": "00000000-0000-4000-8000-000000005200",
        "workspace_id": workspace_id,
        "mission_id": fixture.MISSION,
        "task_id": fixture.TASK,
        "turn_id": None,
        "run_id": None,
        "artifact_id": None,
        "created_by_current_user": False,
        "producer_kind": "native_agent_response",
        "visibility": "workspace",
        "revision": 1,
        "title": mixed,
        "filename": "synthetic-report.md",
        "media_type": "text/markdown",
        "content_sha256": "c" * 64,
        "size_bytes": 125,
        "review_version": 1,
        "availability": "unavailable",
        "unavailable_reason": "Archived synthetic fixture",
        "source_manifest_sha256": None,
        "latest_review": None,
        "created_at": fixture.STAMP,
    }], "next_cursor": None, "partial": False}
    records = fixture.records_for(workspace_id)
    records[f"missions/{fixture.MISSION}/documents"] = documents
    records[f"missions/{fixture.MISSION}/tasks/{fixture.TASK}/native-run"] = None
    records["routines"] = {"items": [], "next_before": None}
    records["version-control/branches"] = {"items": [], "initialized": False, "partial": False}
    records["version-control/changes"] = {"items": [], "next_before": None}
    # Keep the original synthetic claims and reject all unexpected requests.
    errors = original_install(page, workspace_id, records=records, http_errors={
        "model-runs/unknown": 404, "model-connections/budget-policy/current": 404})
    return errors


fixture.install = install
source = Path("scripts/smoke_ux1_responsive_data_browser.py")
original = source.read_text()
marker = "        if section == 'team':\n"
assert original.count(marker) == 1
patched = original.replace(marker, marker +
    "            page.get_by_text('Explore configured team structure', exact=True).click()\n")
exec(compile(patched, str(source), "exec"), {"__name__": "__main__", "__file__": str(source)})
