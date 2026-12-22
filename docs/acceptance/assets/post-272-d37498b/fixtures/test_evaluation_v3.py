from uuid import uuid4

from agentic_company.agent_revision_codec import canonical_json
from agentic_company.config_publications import _review
from agentic_company.config_repository import RevisionRef, build_tree, digest
from agentic_company.m7_evaluation_engine import ENGINE, SuiteDefinition, canonical_definition, run_comparison
from agentic_company.version_control_models import PublishedContractRow
from test_model_connections import master_key
from test_run_capabilities import bundle


def test_both_published_contracts_are_exact_required_cases(bundle):
    wid = bundle["wid"]
    definitions = {
        "model_contract":{"model_sha256":"a"*64,"image_input":False,"tool_calling":False,
                          "structured_output":False,"timeout_seconds":12,"reasoning_sha256":"b"*64},
        "mcp_catalog":{"catalog_sha256":"c"*64,"tools":[{"name_sha256":"d"*64,"schema_sha256":"e"*64}]},
    }
    with bundle["factory"].begin() as session:
        refs=[]
        for kind, definition in definitions.items():
            resource=str(uuid4())
            ref=_review(wid,kind,resource,1,definition)["revision"]
            session.add(PublishedContractRow(id=ref["revision_id"],workspace_id=wid,kind=kind,
                resource_id=resource,version=1,author="local-operator",
                definition_json=canonical_json(definition).decode(),content_sha256=ref["content_sha256"]))
            refs.append(RevisionRef.model_validate(ref))
        session.flush()
        candidate=build_tree(session,wid,refs)
        empty=build_tree(session,wid,[])
        suite=SuiteDefinition()
        plan=run_comparison(session,wid,empty,candidate,suite,digest(canonical_definition(suite)),ENGINE)
        assert {"resource.model_contract","resource.mcp_catalog"}<=set(plan["selection"]["required"])
        assert plan["results"]["candidate"]["tree_sha256"]==digest(candidate)
        assert plan["gate_passed"] and not plan["model_quality_measured"]
        external=SuiteDefinition(required_external=["live_model_quality"])
        bounded=run_comparison(session,wid,empty,candidate,external,digest(canonical_definition(external)),ENGINE)
        assert not bounded["gate_passed"]
        assert "live_model_quality" in bounded["required_blockers"]
        assert bounded["results"]["candidate"]["provider_calls"]==0
