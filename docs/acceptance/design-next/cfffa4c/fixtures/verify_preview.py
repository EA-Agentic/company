"""Verify the frozen worktree and exact HTTP preview bytes."""
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.request import build_opener, ProxyHandler

opener=build_opener(ProxyHandler({}))
out, port, fixtures=Path(sys.argv[1]), int(sys.argv[2]), Path(sys.argv[3])
root=Path("apps/web/dist")
index=(root/"index.html").read_bytes()
get=lambda url: opener.open(f"http://127.0.0.1:{port}"+url,timeout=10).read()
h=lambda data: sha256(data).hexdigest()
rev,tree=subprocess.check_output(["git","rev-parse","HEAD","HEAD^{tree}"],text=True).splitlines()
build=json.loads(get("/__p07_build"))
assert build["source_commit"]==rev and build["source_tree"]==tree and build["index_sha256"]==h(index)
expected=re.findall(r'["\'](/assets/[^"\']+\.(?:css|js))["\']',index.decode())
assert len(expected)>=2
assert get("/")==index
asset_sha256={}
for asset in expected:
    payload=(root/asset.lstrip("/")).read_bytes()
    assert get(asset)==payload
    asset_sha256[asset]=h(payload)
assert any(rev.encode() in (root/asset.lstrip("/")).read_bytes() for asset in expected if asset.endswith(".js"))
scopes={}
workspace_ids={item["id"] for item in json.loads(get("/api/workspaces"))}
for label,wid in json.loads(fixtures.read_text()).items():
    path=f"/workspaces/{wid}/overview"
    assert get(path)==index
    caps=json.loads(get(f"/api/workspaces/{wid}/capabilities"))
    home=json.loads(get(f"/api/workspaces/{wid}/overview/resources"))
    scopes[label]={"http_status":200,"scope_match":wid in workspace_ids, "can_read_capabilities":bool(caps["role"]),
                   "home_object":isinstance(home,dict), "task_total":home["standalone_tasks"]}
    assert scopes[label]["scope_match"] and scopes[label]["home_object"]
assert len(scopes)==2
receipt={"build":build,"asset_sha256":asset_sha256,"reads":scopes,"port":port,
 "source_clean":not subprocess.check_output(["git","status","--porcelain"],text=True),
 "lock_sha256":{"web":h(Path("apps/web/package-lock.json").read_bytes())}}
out.write_text(json.dumps(receipt,indent=2)+"\n")
print("Exact built HTML and both entry assets, two workspace capability and Home scopes: PASS")
