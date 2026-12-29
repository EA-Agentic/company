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
sys.argv[0] = str(source.resolve())
exec(compile(text, str(source.resolve()), "exec"), {"__name__": "__main__", "__file__": sys.argv[0]})
