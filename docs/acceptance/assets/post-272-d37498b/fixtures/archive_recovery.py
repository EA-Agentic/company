"""Restore an archived fictional artifact with normal Server backup and review."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, ProxyHandler, build_opener
from uuid import uuid4

from deploy import Deployment
from restore_authority import marker_digest, read_marker
from smoke_private_server import api, configure, seed_sessions, sql, source_revision

revision = source_revision()
out = Path(sys.argv[1])
image_ids={"api":sys.argv[2],"web":sys.argv[3]}
prefix = "agentic-post272-retention-" + uuid4().hex[:10]
directory = out / prefix
body=b"Disposable archived artifact, no real user content."
digest=hashlib.sha256(body).hexdigest()
source = configure(prefix+"-source",directory,revision,prefix,prebuilt=image_ids,isolated_roles=True)
target = configure(prefix+"-restore",directory,revision,prefix,prebuilt=image_ids,isolated_roles=True)
for part,image in image_ids.items():
    subprocess.run(["docker","tag",image,f"{prefix}-{part}:{revision}"],check=True)

def raw(dep, uri, identity, data=None):
    headers={"Origin":dep.values["AGENTIC_COMPANY_PUBLIC_URL"],"Cookie":"__Host-agentic_company_session="+identity[0],
             "X-CSRF-Token":identity[1],"Content-Type":"text/plain"}
    url=f"http://127.0.0.1:{dep.values['AGENTIC_COMPANY_SERVER_PORT']}"+uri
    with build_opener(ProxyHandler({})).open(Request(url,data=data,headers=headers),timeout=15) as response:
        return response.read()

def reviewed(dep, identity, route, expected_action):
    review=api(dep,"GET",route,200,identity)
    assert review["review"]["action"]==expected_action
    assert review["review"]["content_sha256"]==digest
    payload={"request_id":str(uuid4()),"expected_review_sha256":review["review_sha256"],
             "older_than_days":review["review"]["older_than_days"],"confirm_action":expected_action}
    receipt=api(dep,"POST",route,200,identity,payload)
    assert api(dep,"POST",route,200,identity,payload)==receipt
    return receipt

checks=[]
try:
    source.install(prebuilt=True)
    owner=seed_sessions(source,("admin",))["admin"]
    wid=api(source,"POST","/api/workspaces",201,owner,{"name":"Archived recovery fixture","blueprint_id":"blank"})["id"]
    base=f"/api/workspaces/{wid}"
    query=urlencode({"filename":"archived.txt","request_id":str(uuid4()),"visibility":"private"})
    aid=json.loads(raw(source,base+"/artifacts?"+query,owner,body))["id"]
    assert str(uuid4().__class__(aid))==aid
    sql(source,f"UPDATE managed_artifacts SET created_at=CURRENT_TIMESTAMP - interval '110 days' WHERE id='{aid}'")
    route=base+"/operations/retention/"+aid
    download=base+"/artifacts/"+aid+"/content"
    assert reviewed(source,owner,route,"archive")["current_status"]=="archived"
    api(source,"GET",download,404,owner)
    checks.append("exact-archive-and-idempotent-replay")
    snapshot=source.backup(directory/"snapshot")
    target.provision_permissions()
    target = Deployment("server", target.env_path)
    target.restore(snapshot,"RESTORE_EMPTY")
    assert sql(target,"SELECT count(*) FROM security_sessions")=="0"
    marker=read_marker(target.root,target.project)
    assert marker["state"]=="awaiting_review"
    target.restore_review("REVIEW_RESTORED_"+marker_digest(marker))
    target.up()
    target.smoke()
    new=seed_sessions(target,("admin",))["admin"]
    api(target,"GET",download,404,new)
    checks.append("restore-preserves-archive-and-invalidates-sessions")
    assert reviewed(target,new,route,"restore")["current_status"]=="active"
    final=raw(target,download,new)
    assert final==body and hashlib.sha256(final).hexdigest()==digest
    checks.append("explicit-restore-preserves-original-bytes")
finally:
    (out/"archived-recovery.json").write_text(json.dumps({"checks":checks,"source_commit":revision,
        "status":"PASS" if len(checks)==3 else "PARTIAL","synthetic_sha256":digest,"image_ids":image_ids},indent=2)+"\n")
    for deployment in (target,source):
        deployment.compose("down","--volumes","--remove-orphans",check=False)
