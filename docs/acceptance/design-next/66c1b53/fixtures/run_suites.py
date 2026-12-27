"""Run repository browser checks on one built, loopback-only P07 candidate."""
import json
from pathlib import Path
import subprocess
import sys
import time

out = Path(sys.argv[1]).resolve()
shard = sys.argv[2]
origin = "http://127.0.0.1:5173"
fixture_id = "12345678-1234-4123-8123-123456789abc"
workspace_id = json.loads((out / "preview-workspaces.json").read_text())["populated"]
chrome = ["--chrome", "/usr/bin/google-chrome"]
base = ["--base-url", origin]
workspace = ["--workspace-id", workspace_id]
runs = {
    "core": [
        ("recovery", "workspace_recovery_browser", base + ["--output", str(out / "recovery")]),
        ("assistant", "workspace_assistant_browser", base + ["--evidence-dir", str(out / "assistant")]),
        ("overview", "ux1_overview_states_browser", base + workspace),
        ("scope", "ux1_scope_browser", base + ["--report", str(out / "scope.json")]),
        ("scoped-lists", "ux1_scoped_lists_browser", base + ["--workspace-id",fixture_id,"--output",str(out/"scoped-lists")]),
        ("integration", "workspace_journeys_browser", ["--port", "5546", "--output", str(out / "integration")]),
        ("performance", "ux1_performance_browser", base + workspace + ["--server-mode", "preview", "--report", str(out / "performance.json")]),
        ("responsive", "ux1_responsive_data_browser", base + workspace + ["--skip-zoom"]),
        ("accessibility-390", "ux1_accessibility_browser", base + ["--workspace-id",fixture_id,"--width","390","--report",str(out/"axe-390.json")]),
        ("accessibility-1440", "ux1_accessibility_browser", base + ["--workspace-id",fixture_id,"--width","1440","--report",str(out/"axe-1440.json")]),
    ],
    "advanced": [
        ("team", "m3_team", base + ["--output", str(out / "team")]),
        ("studio", "m3_studio", base + ["--output", str(out / "studio")]),
        ("native-studio", "m3_native_studio", ["--output", str(out / "native-studio")]),
        ("memory-skills", "m3_memory_skills", base + ["--output", str(out / "memory-skills")]),
        ("knowledge", "m3_knowledge", base + ["--output", str(out / "knowledge")]),
        ("memory", "m7_memory", ["--output", str(out / "memory")]),
        ("routines", "m4_routines", base + ["--output", str(out / "routines")]),
        ("output", "m4_output", ["--output", str(out / "output")]),
        ("manifest", "m4_manifest", ["--output", str(out / "manifest")]),
        ("settings", "m3_settings", base + ["--output", str(out / "settings")]),
        ("registry", "m6_registry_browser", []),
        ("protocol", "m6_protocol_studio", ["--screenshots", str(out / "protocol")]),
        ("evaluation", "m7_evaluation", ["--output", str(out / "evaluation")]),
    ],
}
for name, script, args in runs[shard]:
    command = [f"scripts/smoke_{script}.py", *chrome, *args]
    start = time.monotonic()
    with (out / f"{name}.log").open("w") as log:
        try:
            result = subprocess.run([sys.executable,*command],stdout=log,stderr=subprocess.STDOUT,timeout=420)
            exit_code = result.returncode
        except subprocess.TimeoutExpired:
            exit_code = 124
    print(json.dumps({"name":name,"command":command,"exit_code":exit_code,"seconds":round(time.monotonic()-start,2)}),flush=True)
