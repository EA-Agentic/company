"""One-off verification against the two pinned, integrated develop checkouts."""
from pathlib import Path
import json
import os
import shutil
import subprocess
import sys
import tempfile
from xml.etree import ElementTree

root = Path.cwd()
fixtures = Path(__file__).parent / "fixtures"
sha = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
tree = subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], text=True).strip()
assert sha in {"a221f2e8b33d71bd89ed8f66eada140bcf5b3ac9", "0ef9934dd7acb22d64ab78d2839b4c839901c499"}
environment = dict(os.environ, PYTHONPATH=str(root / "apps/api"), PYTHONDONTWRITEBYTECODE="1")
ok = True


def run(label, args, xml=None):
    global ok
    result = subprocess.run(args, env=environment)
    cases = []
    if xml and xml.exists():
        for case in ElementTree.parse(xml).iter("testcase"):
            status = next((x for x in ("failure", "error", "skipped") if case.find(x) is not None), "passed")
            cases.append({"node": case.get("classname") + "::" + case.get("name"), "status": status})
    print("MILESTONE_RECEIPT " + json.dumps(dict(group=label, sha=sha, tree=tree, args=args,
          exit_code=result.returncode, cases=cases)), flush=True)
    ok = ok and result.returncode == 0 and (not xml or bool(cases))
    return result.returncode


with tempfile.TemporaryDirectory() as temp:
    def pytest(group, *selectors):
        xml = Path(temp) / (group + ".xml")
        run(group, [sys.executable, "-m", "pytest", "-q", "--tb=short", "--disable-warnings", "--junitxml=" + str(xml), *selectors], xml)

    for name in ("program_plan", "implementation_plan"):
        run(name, [sys.executable, "scripts/" + name + ".py", "validate"])
    run("strict-docs", [sys.executable, "-m", "mkdocs", "build", "--strict", "--site-dir", temp + "/site"])
    run("public-language", [sys.executable, "scripts/check_public_language.py"])
    run("whitespace", ["git", "diff", "--check", "HEAD^1", "HEAD"])
    if sha.startswith("a221"):
        pytest("knowledge-controls", str(fixtures / "test_knowledge_mechanics.py"))
        pytest("knowledge-import-and-scope", "apps/api/tests/test_knowledge_import_jobs.py", "apps/api/tests/test_knowledge_lifecycle.py",
               "apps/api/tests/test_knowledge_sources.py", "apps/api/tests/test_knowledge_search.py")
    else:
        pytest("foundation-contracts", str(fixtures / "test_foundation_acceptance.py"))
        pytest("foundation-plan", "scripts/tests/test_implementation_plan.py", "scripts/tests/test_program_plan.py",
               "scripts/tests/test_evaluate_platform.py", "apps/api/tests/test_schema_bootstrap.py")
        pytest("operations", "apps/api/tests/test_operations_api.py", "apps/api/tests/test_model_budget_policy.py",
               "apps/api/tests/test_model_unknown_close.py")
sys.exit(0 if ok else 1)
