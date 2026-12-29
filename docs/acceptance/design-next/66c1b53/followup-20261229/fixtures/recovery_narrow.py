"""Add the repository's existing agent-owner read to the isolated recovery fixture."""
import runpy
import sys
from pathlib import Path

source = Path("scripts/smoke_workspace_recovery_browser.py")
text = source.read_text()
old = "{'owner': ['mine'], 'include_summary': ['true']},"
new = old + "\n                           {'owner': ['agent'], 'include_summary': ['true']},"
assert text.count(old) == 1
text = text.replace(old, new)
old = "owner = 'mine' if query.get('owner') == ['mine'] else None"
assert text.count(old) == 1
text = text.replace(old, "owner = query.get('owner', [None])[0]\n"
                         "        if owner == 'agent':\n"
                         "            values = [item for item in values if item.get('owner_agent_id')]")
old = "VIEWPORTS = ((1366, 768), (1440, 900), (1024, 768), (390, 900), (320, 900))"
assert text.count(old) == 1
text = text.replace(old, "VIEWPORTS = ((320, 900),)")
old = "                        page.on('pageerror', lambda error: failures.append(str(error)))"
assert text.count(old) == 1
text = text.replace(old, old + "\n                        page.on('console', lambda message: print('console', message.type, message.text[:240], flush=True) if message.type == 'error' else None)\n                        page.on('requestfailed', lambda request: print('requestfailed', request.resource_type, request.failure, flush=True))")
sys.argv[0] = str(source.resolve())
exec(compile(text, str(source.resolve()), "exec"), {"__name__": "__main__", "__file__": sys.argv[0]})
