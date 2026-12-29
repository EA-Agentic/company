"""Loopback-only preview serving the exact built React assets and disposable API."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.testclient import TestClient
import uvicorn

from agentic_company.db import ConversationRow
from agentic_company.main import create_app
from agentic_company.oidc import SecuritySettings

out = Path(sys.argv[1])
settings = json.loads((out / "db.json").read_text())
os.environ.update(AGENTIC_COMPANY_DB_BOOTSTRAP="false",
    AGENTIC_COMPANY_EXPECTED_DB_ROLE="agentic_company_api", AGENTIC_COMPANY_ROUTINE_AUTO_SCHEDULER_ENABLED="false")
app = create_app(settings["AGENTIC_COMPANY_TEST_DB_API_URL"], security_settings=SecuritySettings(mode="local"))
fixtures = out / "preview-workspaces.json"
if sys.argv[2] == "seed":
    assert not fixtures.exists()
    with TestClient(app) as client:
        records = [client.post("/api/workspaces",json={"name":name,"blueprint_id":"blank"}).raise_for_status().json()
                   for name in ("P07 Preview Workshop", "P07 Empty Preview")]
        wid = records[0]["id"]
        root = f"/api/workspaces/{wid}"
        client.post(root+"/manual-tasks",json={
            "request_id":str(uuid4()),"title":"Verify the workshop checklist",
            "expected_result":"Save the reviewed checklist.","assign_to_self":True}).raise_for_status()
        client.post(root+"/manual-tasks",json={
            "request_id":str(uuid4()),"title":"Prepare the launch brief",
            "expected_result":"Record the supported launch steps."}).raise_for_status()
        chat = client.post(root+"/conversations",json={"request_id":str(uuid4()),
            "title":"Summarize synthetic workshop notes"}).raise_for_status().json()
        with app.state.security.factory.begin() as session:
            session.get(ConversationRow,chat["id"]).assistant_mode=True
        fixtures.write_text(json.dumps({"populated":wid,"empty":records[1]["id"]}))
    sys.exit(0)

assert fixtures.is_file()
dist=Path("apps/web/dist").resolve()
index=dist/"index.html"
commit, tree=subprocess.check_output(["git","rev-parse","HEAD","HEAD^{tree}"],text=True).splitlines()
runtime={"source_commit":commit,"source_tree":tree,"index_sha256":sha256(index.read_bytes()).hexdigest(),
         "database":"isolated synthetic fixture","version":"0150_retention_events"}
app.mount("/assets",StaticFiles(directory=dist/"assets"))

@app.get("/__p07_build")
def build():
    return runtime

@app.get("/{path:path}",include_in_schema=False)
def frontend(path: str):
    asset=dist/path
    if path and asset.resolve().is_relative_to(dist) and asset.is_file():
        return FileResponse(asset)
    return FileResponse(index)

uvicorn.run(app,host="127.0.0.1",port=int(sys.argv[2]),log_level="warning")
