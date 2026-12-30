"""Loopback-only production preview with disposable Local or secured SQLite fixtures."""
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time
from uuid import uuid4

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.testclient import TestClient
import uvicorn

from agentic_company.db import ConversationMessageRow, ConversationRow, WorkspaceRow
from agentic_company.main import create_app
from agentic_company.managed_identity_models import IdentityObservationRow, IdentityPolicyRevisionRow, ManagedMembershipRow
from agentic_company.oidc import SecuritySettings
from agentic_company.security import digest, principal_id
from agentic_company.security_models import SessionRow, WorkspaceMemberRow

mode, out, command = sys.argv[1], Path(sys.argv[2]).resolve(), sys.argv[3]
assert mode in ("local","oidc")
out.mkdir(parents=True,exist_ok=True)
port=5204 if mode=="local" else 5205
os.environ.update(AGENTIC_COMPANY_DB_BOOTSTRAP="true" if mode=="local" else "false", AGENTIC_COMPANY_ROUTINE_AUTO_SCHEDULER_ENABLED="false")
issuer="https://synthetic-identity.invalid/realms/p07"
settings=SecuritySettings(mode=mode,issuer=issuer,client_id="p07-browser",audience="p07-api",
    public_url=f"https://127.0.0.1:{port}",client_secret=secrets.token_urlsafe(32),
    admin_subjects=frozenset({"p07-bootstrap-admin"}))
app=create_app(f"sqlite:///{out / 'preview.sqlite3'}",security_settings=settings)
private=out/"fixture-private.json"

def id():
    return str(uuid4())

if command=="seed":
    assert not private.exists()
    with TestClient(app) as client:
        with app.state.security.factory.begin() as s:
            workspaces={name:WorkspaceRow(id=id(),name=title,blueprint_id="blank",description="Synthetic fixture")
                        for name,title in (("primary","P07 Preview Workshop"),("secondary","P07 Second Workshop"),
                                           ("archived","P07 Archived Workshop"),("empty","P07 Empty Preview"))}
            workspaces["archived"].archived_at=datetime.now(timezone.utc)
            s.add_all(workspaces.values())
            s.flush()
            tokens={}
            people={"local":"local-operator"}
            now=int(time.time())
            if mode=="oidc":
                people={}
                for name in ("editor","other","managed","expired"):
                    tokens[name]=secrets.token_urlsafe(32)
                    subject="p07-"+name
                    people[name]=principal_id(issuer,subject)
                    s.add(SessionRow(token_hash=digest(tokens[name]),issuer=issuer,subject=subject,
                        display_name="Synthetic "+name,csrf_token=secrets.token_urlsafe(32),
                        expires_at=now+(-20 if name=="expired" else 10800)))
                for name in ("editor","other","expired"):
                    for scope in ("primary","secondary","archived"):
                        s.add(WorkspaceMemberRow(workspace_id=workspaces[scope].id,principal_id=people[name],
                                                subject="p07-"+name,role="editor"))
                s.add(IdentityPolicyRevisionRow(workspace_id=workspaces["primary"].id,version=1,
                        issuer=issuer,rules_json="[]",proposal_sha256="b"*64,enabled=True,
                        activated_by=people["editor"],activated_at=now))
                s.add(IdentityObservationRow(principal_id=people["managed"],issuer=issuer,issued_at=now,
                        claims_sha256="c"*64,conflicted=False))
                s.flush()
                s.add(ManagedMembershipRow(workspace_id=workspaces["primary"].id,principal_id=people["managed"],
                        policy_version=1,role="viewer",session_hash=digest(tokens["managed"]),
                        observed_at=now,expires_at=now+5400))
            threads={}
            for name,owner in people.items():
                threads[name]={}
                for scope,count in (("primary",2),("secondary",1),("archived",1)):
                    threads[name][scope]=[]
                    for n in range(count):
                        cid=id()
                        wid=workspaces[scope].id
                        messages=24 if scope=="primary" and n==0 else 2
                        s.add(ConversationRow(id=cid,workspace_id=wid,owner_principal_id=owner,request_key=id(),
                            title=(f"Private workshop for {name}" if scope=="primary" and n==0 and mode=="oidc" else f"Workshop {scope} thread {n+1}"),assistant_mode=True,next_sequence=messages+1))
                        s.flush()
                        for seq in range(1,messages+1):
                            s.add(ConversationMessageRow(workspace_id=wid,conversation_id=cid,request_key=id(),sequence=seq,
                                author_principal_id=owner,content=(f"Private saved note for {name} {seq}." if scope=="primary" and n==0 and mode=="oidc" else f"Fixture note {seq}. Check the documented workshop milestone before the next meeting.")))
                        threads[name][scope].append(cid)
            work={name:record.id for name,record in workspaces.items()}
        if mode=="local":
            for title in ("Verify the workshop checklist","Prepare the launch brief"):
                client.post(f"/api/workspaces/{work['primary']}/manual-tasks",json={
                    "request_id":id(),"title":title,"expected_result":"Record the supported launch steps.","assign_to_self":True
                }).raise_for_status()
        private.touch(mode=0o600)
        private.write_text(json.dumps({"workspaces":work,"threads":threads,"tokens":tokens,"people":people}))
        if mode=="local":
            (out/"preview-workspaces.json").write_text(json.dumps({"populated":work["primary"],"empty":work["empty"]}))
    sys.exit(0)

assert command=="serve" and private.is_file()
dist=Path("apps/web/dist").resolve()
index=dist/"index.html"
commit, tree=subprocess.check_output(["git","rev-parse","HEAD","HEAD^{tree}"],text=True).splitlines()
runtime={"source_commit":commit,"source_tree":tree,"index_sha256":sha256(index.read_bytes()).hexdigest(),
         "database":f"isolated disposable SQLite fixture ({mode})","version":"SQLite bootstrap"}
front=FastAPI()
front.mount("/assets",StaticFiles(directory=dist/"assets"))

@front.get("/__p07_build")
def build():
    return runtime

@front.get("/{path:path}",include_in_schema=False)
def frontend(path: str):
    asset=dist/path
    if path and asset.resolve().is_relative_to(dist) and asset.is_file():
        return FileResponse(asset)
    return FileResponse(index)

async def dispatch(scope, receive, send):
    # Mirror the frontend reverse proxy: all API routes retain the production middleware.
    asgi = app if scope["type"]=="lifespan" or scope.get("path","").startswith("/api/") else front
    await asgi(scope, receive, send)

tls = {"ssl_certfile":str(out/"tls.crt"),"ssl_keyfile":str(out/"tls.key")} if mode=="oidc" else {}
uvicorn.run(dispatch,host="127.0.0.1",port=port,log_level="warning",**tls)
