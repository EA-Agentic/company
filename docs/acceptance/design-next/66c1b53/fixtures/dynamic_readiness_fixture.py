"""Re-run the retained browser assertions with explicit asynchronous readiness waits."""
import argparse
from pathlib import Path
import sys

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("suite", choices=["memory", "studio"])
parser.add_argument("--chrome", required=True)
parser.add_argument("--output", required=True)
args = parser.parse_args()
name = "m7_memory" if args.suite == "memory" else "m3_native_studio"
source = Path(f"scripts/smoke_{name}.py")
code = source.read_text()

def replace_exact(old, new, count):
    global code
    if code.count(old) != count:
        raise ValueError(f"{name} fixture changed and needs an exact review.")
    code = code.replace(old, new)

if args.suite == "memory":
    replace_exact(
        '        checkbox.click()\n        confirm.press("Enter")',
        '        checkbox.click()\n        expect(confirm).to_be_enabled()\n'
        '        with page.expect_response(lambda r: r.request.method == "POST" and "consolidation" in r.url) as reply:\n'
        '            confirm.press("Enter")\n'
        '        print(case, "exact consolidation response", reply.value.status, flush=True)\n'
        '        assert reply.value.ok',
        1,
    )
else:
    replace_exact(
        "    page.get_by_role('button', name='Prepare test quote').press('Enter')",
        "    prepare = page.get_by_role('button', name='Prepare test quote')\n"
        "    expect(prepare).to_be_enabled()\n    prepare.press('Enter')",
        2,
    )
    replace_exact("    expect(confirm).to_be_enabled()", "    expect(confirm).to_be_enabled(timeout=18000)", 1)
    anchor = "    page.set_default_timeout(12000)"
    trace = """
    from re import sub
    def tag(url):
        return sub(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", "{id}", urlparse(url).path)
    def log_req(r):
        if "/conversations" in r.url and "/api/" in r.url:
            print("request", r.method, tag(r.url), flush=True)
    def log_res(r):
        if "/conversations" in r.url and "/api/" in r.url:
            print("response", r.request.method, r.status, tag(r.url), flush=True)
    page.on("request", log_req)
    page.on("response", log_res)
    print("profile", width, theme, flush=True)
"""
    replace_exact(anchor, anchor + trace, 1)

sys.argv = [str(source), "--chrome", args.chrome, "--output", args.output]
exec(compile(code, str(source), "exec"), {"__name__": "__main__", "__file__": str(source)})
