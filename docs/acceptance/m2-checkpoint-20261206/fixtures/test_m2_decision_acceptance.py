"""Exercise typed decisions through a deterministic native transport and private Turn reads."""
import json
from uuid import uuid4

import pytest

from agentic_company.native_decisions import NATIVE_DECISION_PREFIX
from test_chat_transcript import add_message_turn
from test_model_connections import master_key  # noqa: F401
from test_run_capabilities import answer, bundle, dispatch, queue  # noqa: F401


def question():
    return {"schema_version": 1, "kind": "input_required", "question": "Which quarter?",
            "answer_schema": {"type": "object", "required": ["quarter"], "additionalProperties": False,
                              "properties": {"quarter": {"type": "string", "title": "Quarter",
                                                         "minLength": 1, "maxLength": 8}}}}


def settle(fixture, text):
    run = queue(fixture, fixture["grants"])
    reply = answer(fixture["model"])
    reply["choices"][0]["message"]["content"] = text
    assert dispatch(fixture, run, lambda *_args, **_kw: reply).state == "completed"
    response = fixture["client"].get(fixture["path"].rsplit("/", 1)[0])
    assert response.status_code == 200
    return next(t for t in response.json()["items"] if t["id"] == fixture["turn"])


def envelope(payload):
    return NATIVE_DECISION_PREFIX + "\n" + json.dumps(payload)


@pytest.mark.parametrize("kind", ["malformed", "unknown-output", "unrecorded-tool", "ordinary"])
def test_decision_visibility(bundle, kind):
    if kind == "malformed":
        content = NATIVE_DECISION_PREFIX + "\n{"
    elif kind == "unknown-output":
        content = envelope({"schema_version": 1, "kind": "final", "summary": "Recorded artifact",
                            "output_refs": [{"output_ref": "document:" + str(uuid4()), "content_sha256": "0"*64}]})
    elif kind == "unrecorded-tool":
        content = envelope({"schema_version": 1, "kind": "tool_success", "receipt": "missing"})
    else:
        content = "An ordinary answer."
    turn = settle(bundle, content)
    if kind == "ordinary":
        assert turn["response_available"] and turn["response_text"] == content and not turn.get("decision")
    else:
        expected = "NATIVE_OUTPUT_UNAVAILABLE" if kind == "unknown-output" else "NATIVE_DECISION_INVALID"
        assert turn["blocked_reason"] == expected
        assert not turn["response_available"] and not turn.get("decision")


def test_input_origin_and_repeat_limit(bundle):
    fixture = bundle.copy()
    turns = fixture["path"].rsplit("/", 1)[0]
    cid = turns.split("/")[-2]
    for index in range(3):
        if index:
            _, turn, _ = add_message_turn(fixture["client"], fixture["wid"], cid, "Please continue")
            fixture.update(turn=turn["id"], path=turns+"/"+turn["id"])
        turn = settle(fixture, envelope(question()))
        if index < 2:
            assert turn["waiting_reason"] == {"code": "INPUT_REQUIRED", "resumable": True}
            origin = turn["decision"]["origin"]
            assert (origin["conversation_id"], origin["turn_id"], origin["run_id"]) == (cid, turn["id"], turn["run_id"])
            assert turn["decision"]["answer_schema"]["required"] == ["quarter"]
        else:
            assert turn["blocked_reason"] == "NATIVE_DECISION_REPEAT_LIMIT"
            assert not turn["response_available"] and not turn.get("decision")
