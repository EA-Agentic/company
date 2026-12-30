"""Configuration restrictions only narrow native permissions."""
import json
from uuid import uuid4

import pytest
from fastapi import HTTPException

from agentic_company.config_ownership import SETTING, _rules, check_owners, require_action


@pytest.mark.parametrize("operation", ["activate", "sandbox", "staging", "publish"])
def test_scoped_operator_restrictions(monkeypatch, operation):
    wid = str(uuid4())
    monkeypatch.setenv(SETTING, json.dumps({wid: {operation: ["publisher"]}}))
    require_action(wid, operation, "publisher")
    require_action(str(uuid4()), operation, "another")
    with pytest.raises(HTTPException) as denied:
        require_action(wid, operation, "another")
    assert denied.value.status_code == 403


def test_all_changed_owners_must_allow_the_same_reviewer(monkeypatch):
    wid = str(uuid4())
    document = {wid: {"skill/*": ["one", "both"], "skill/editor": ["two", "both"],
                      "agent/*": ["both"]}}
    monkeypatch.setenv(SETTING, json.dumps(document))
    changes = [{"before": {"resource_kind": "skill", "resource_id": "editor"}, "after": None},
               {"before": None, "after": {"resource_kind": "agent", "resource_id": "a"}}]
    check_owners(_rules(wid), changes, "both")
    for identity in ("one", "two", "local-operator"):
        with pytest.raises(HTTPException) as exc:
            check_owners(_rules(wid), changes, identity)
        assert exc.value.status_code == 403


@pytest.mark.parametrize("raw", ["", "{}", "[]", "null", '{"activate":["*"]}',
    '{"skill/*":[]}', '{"skill/*":["a"],"skill/*":["b"]}', '{"misspelled":["x"]}'])
def test_invalid_rules_stop_mutations(monkeypatch, raw):
    wid = str(uuid4())
    monkeypatch.setenv(SETTING, '{"' + wid + '":' + raw + '}')
    with pytest.raises(HTTPException) as exc:
        require_action(wid, "activate", "a")
    assert exc.value.status_code == 503
