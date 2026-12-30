"""Operator-owned restrictions intersect existing workspace permissions."""
import json
import os
from typing import get_args
from uuid import UUID

from fastapi import HTTPException

from agentic_company.config_repository import RevisionRef, historical_tree, tree_diff

SETTING = "AGENTIC_COMPANY_CONFIG_APPROVALS"
ACTIONS = {"publish", "sandbox", "staging", "activate"}
KINDS = set(get_args(RevisionRef.model_fields["resource_kind"].annotation))


def _unique(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError()
    return result


def _rules(wid):
    raw = os.getenv(SETTING)
    if raw is None:
        return {}
    try:
        if len(raw) > 65536:
            raise ValueError()
        document = json.loads(raw, object_pairs_hook=_unique)
        if not isinstance(document, dict) or not document:
            raise ValueError()
        for workspace, rules in document.items():
            if str(UUID(workspace)) != workspace or not isinstance(rules, dict) or not rules:
                raise ValueError()
            for key, principals in rules.items():
                if key not in ACTIONS:
                    kind, _, resource = key.partition("/")
                    if (kind not in KINDS or not resource or "/" in resource or
                            resource.strip() != resource or len(resource) > 64):
                        raise ValueError()
                if (not isinstance(principals, list) or not 1 <= len(principals) <= 128 or
                        any(not isinstance(p, str) or not p or len(p) > 64 or p.strip() != p
                            or p in ("*", "local-operator") for p in principals) or
                        len(set(principals)) != len(principals)):
                    raise ValueError()
        return document.get(wid, {})
    except (ValueError, RecursionError, TypeError):
        raise HTTPException(503, "Configuration approval policy unavailable") from None


def require_action(wid, action, actor):
    if action not in ACTIONS:
        raise ValueError("Unknown configuration operation")
    allowed = _rules(wid).get(action)
    if allowed is not None and actor not in allowed:
        raise HTTPException(403, "Configuration operator approval required")


def check_owners(rules, changes, reviewer):
    for change in changes:
        for ref in (change["before"], change["after"]):
            if ref is None:
                continue
            kind = ref["resource_kind"]
            for key in (kind + "/*", kind + "/" + ref["resource_id"]):
                if key in rules and reviewer not in rules[key]:
                    raise HTTPException(403, "Independent resource owner review required")


def require_owners(session, change, candidate, reviewer):
    rules = _rules(change.workspace_id)
    if any("/" in key for key in rules):
        before, _ = historical_tree(session, change.workspace_id, change.target_head)
        check_owners(rules, tree_diff(before, candidate), reviewer)
