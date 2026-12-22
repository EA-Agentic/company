import os

import pytest
from fastapi.testclient import TestClient
from agentic_company.chat_model_worker import ChatModelWorker
from agentic_company.conversation_compaction import SUMMARY_REQUEST
from agentic_company.conversation_context import ConversationAuthoritySettings
from agentic_company.main import create_app
from test_chat_dispatch import result
from test_chat_execution_path import start_body
from test_chat_transcript import add_message_turn
from test_conversation_compaction import _thread, _confirm
from test_model_connections import master_key

@pytest.mark.parametrize("too_long",[False,True])
def test_restricted_worker_summary_receipt(monkeypatch, master_key, too_long):
    url = os.environ["AGENTIC_COMPANY_TEST_DB_API_URL"]
    model_url = os.environ["AGENTIC_COMPANY_TEST_DB_MODEL_URL"]
    monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE","agentic_company_api")
    app=create_app(url)
    with TestClient(app) as client:
        wid, model, cid, base, _, _, producer, _, _ = _thread(client,app,5,request_text=SUMMARY_REQUEST)

        def admit(tid):
            quote=client.get(base+"/readiness",params={"turn_id":tid}).raise_for_status().json()
            assert quote["ready"]
            return client.post(base+f"/turns/{tid}/start",json={**start_body(quote),
                "expected_context_sha256":quote["context_sha256"]}).raise_for_status().json()["run_id"]

        run=admit(producer["id"])
        sends=[]
        def transport(_url,_key,payload,**_kwargs):
            sends.append(payload["messages"][-1]["content"])
            reply=result(model["model_id"])
            if too_long:
                reply["choices"][0]["message"]["content"]="X"*1201
            return reply

        monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE","agentic_company_model_worker")
        worker=ChatModelWorker(model_url,ConversationAuthoritySettings("local"),send=transport)
        try:
            assert worker.run_once() and not worker.run_once()
            message, turn, _ = add_message_turn(client,wid,cid,"Continue with current constraints.")
            endpoint=base+"/compaction/"+message["id"]
            receipt=client.get(endpoint+"/source/"+message["id"]).raise_for_status().json().get("native_summary")
            payload={"first_recent_message_id":message["id"],"excerpts":[],"summary_run_id":run,
                     "current_constraints":"Read-only fixture."}
            response=client.post(endpoint+"/preview",json=payload)
            if too_long:
                assert receipt is None and response.status_code==409
                assert sends==[SUMMARY_REQUEST]
            else:
                assert receipt["run_id"]==run
                preview=response.raise_for_status().json()
                assert _confirm(client,endpoint,payload,preview).status_code==201
                admit(turn["id"])
                assert worker.run_once() and not worker.run_once()
                assert sends==[SUMMARY_REQUEST,message["content"]]
        finally:
            worker.engine.dispose()
