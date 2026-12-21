"""Restored history must stay connected, scoped, and exact before reactivation."""
from types import SimpleNamespace as Row

import pytest

from agentic_company.agent_revision_codec import canonical_json
from agentic_company.config_repository import digest
from agentic_company.restore_integrity import repository_graph, verify_ref_history, verify_selection_history


def commit(id_, parent=None, merge_parent=None, workspace="w"):
    return Row(workspace_id=workspace, id=id_, parent_id=parent, merge_parent_id=merge_parent)


def event(branch, generation, previous, head, kind, workspace="w"):
    return Row(workspace_id=workspace, branch_name=branch, generation=generation,
               previous_commit_id=previous, head_commit_id=head, kind=kind)


def branch(name, generation, head, workspace="w"):
    return Row(workspace_id=workspace, name=name, generation=generation, head_commit_id=head)


def test_validate_complete_history_and_first_merge_from_empty_main():
    graph = repository_graph([commit("feature"), commit("merged", "feature"),
                              commit("new", "merged"), commit("merge2", "merged", "new")])
    branches = [branch("main", 3, "merge2"), branch("feature", 2, "feature"),
                branch("new", 2, "new")]
    events = [
        event("feature", 1, None, None, "branch"), event("feature", 2, None, "feature", "commit"),
        event("main", 1, None, None, "initialize"), event("main", 2, None, "merged", "merge"),
        event("main", 3, "merged", "merge2", "merge"),
        event("new", 1, None, "merged", "branch"), event("new", 2, "merged", "new", "commit"),
    ]
    verify_ref_history(graph, branches, events)
    # Checking only the current head of main would miss this removed event.
    with pytest.raises(ValueError, match="discontinuity"):
        verify_ref_history(graph, branches, events[:3] + events[4:])
    events[4].previous_commit_id = "feature"
    with pytest.raises(ValueError, match="discontinuity"):
        verify_ref_history(graph, branches, events)


@pytest.mark.parametrize("commits", [
    [commit("1", "1")],
    [commit("1", "2"), commit("2", "1")],
    [commit("1", "missing")],
    [commit("1", "foreign"), commit("foreign", workspace="other")],
    [commit("a"), commit("b", "a", "a")],
])
def test_restore_rejects_cyclic_missing_or_cross_workspace_parent(commits):
    with pytest.raises(ValueError):
        repository_graph(commits)


def activation(generation, release, previous):
    preview = {"workspace_id": "w", "generation": generation - 1, "release_id": release,
               "previous_release_id": previous, "skills": [{"slug": "one"}]}
    return Row(workspace_id="w", generation=generation, release_id=release, actor="actor", request_id="request",
               preview_json=canonical_json(preview).decode(), preview_sha256=digest(preview))


def test_restore_selection_requires_contiguous_generations_and_exact_predecessor():
    channels = [Row(workspace_id="w", channel="staging", generation=1, release_id="a"),
                Row(workspace_id="w", channel="staging", generation=2, release_id="b")]
    verify_selection_history(channels)
    with pytest.raises(ValueError, match="discontinuity"):
        verify_selection_history(channels[1:])
    activations = [activation(1, "a", None), activation(2, "b", "a"), activation(3, "a", "b")]
    verify_selection_history(activations, activation=True)
    with pytest.raises(ValueError, match="predecessor"):
        verify_selection_history([activations[0], activation(2, "b", None)], activation=True)
    activations[-1].preview_sha256 = "0" * 64
    with pytest.raises(Exception, match="Runtime activation receipt integrity failed"):
        verify_selection_history(activations, activation=True)
