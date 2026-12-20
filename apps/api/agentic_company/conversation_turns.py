"""Persist private response requests and expose their admission readiness."""
import json
from uuid import UUID
from fastapi import FastAPI, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from agentic_company.agent_test_policy import agent_test_quote
from agentic_company.assistant_images import DEFAULT_IMAGE_OUTPUT_TOKENS, quote_assistant_images
from agentic_company.conversations import principal
from agentic_company.chat_admission import MAX_REQUEST_OUTPUT_TOKENS, admission_for_agent
from agentic_company.chat_transcript import ChatTranscriptError, build_chat_transcript
from agentic_company.conversation_context import ConversationContextError
from agentic_company.context_preview import suggested_knowledge
from agentic_company.db import (ASSISTANT_PROJECT_CLARIFICATION, AgentModelBindingRow, AgentProfileRow, ConversationMessageRow, ConversationRow,
                         ConversationTurnRow, MissionTaskRow, ModelBudgetRow, ModelConnectionRow, ModelProfileRow,
                         ModelRunRow, NativeDecisionRow)
from agentic_company.model_capacity import confirmed_capacity
from agentic_company.model_budgets import ModelBudgetError, budget_remaining
from agentic_company.model_budget_units import budget_unit
from agentic_company.model_prices import confirmed_price
from agentic_company.model_runs import ModelRunError
from agentic_company.model_runtime_config import ModelResolutionError
from agentic_company.knowledge_search import KnowledgeSearchError
from agentic_company.chat_tool_grant import require_active_chat_grant
from agentic_company.run_capabilities import MAX_CAPABILITIES, resolve_turn_capabilities
from agentic_company.native_work_policy import checked_native_work_policy, native_quote_sha256, skill_pin_digest
from agentic_company.harness_profiles import HarnessName
from agentic_company.runtime_prompt_skills import prompt_skills_for_agent
from agentic_company.project_scope import ProjectScopeError, validate_project_conversation
from agentic_company.native_decisions import (
    NativeDecisionError, parse_persisted_decision, resolve_output_references, task_decision_binding,
)


class TurnCreate(BaseModel):
    model_config = ConfigDict(extra='forbid')
    request_id: UUID
    message_id: UUID


def view(row, *, session=None, actor: str | None = None):
    result = {
        'id': row.id,
        'conversation_id': row.conversation_id,
        'message_id': row.message_id,
        'state': row.state,
        'blocked_reason': row.blocked_reason,
        'run_id': row.run_id,
        'response_available': row.state == 'completed' and row.response_text is not None,
        'response_text': row.response_text if row.state == 'completed' else None,
        'grounding_state': row.grounding_state if row.state == 'completed' else None,
        **({'response_origin': 'workspace'} if row.state == 'completed' and row.run_id is None and
           row.blocked_reason == ASSISTANT_PROJECT_CLARIFICATION else {}),
        'response_evidence': json.loads(row.response_evidence_json)
            if row.state == 'completed' and row.response_evidence_json else [],
        'created_at': row.created_at,
    }
    if session is None:
        return result
    run = session.get(ModelRunRow, row.run_id) if row.run_id else None
    binding = None
    if run is not None and actor is not None:
        try:
            binding = task_decision_binding(session, run, row)
            if binding is not None and binding.actor == actor:
                result['task_native_target'] = {
                    'mission_id': binding.mission_id, 'task_id': binding.task_id,
                    'task_version': binding.task_version,
                }
            elif binding is not None:
                raise NativeDecisionError()
        except NativeDecisionError:
            result['response_available'] = False
            result['response_text'] = None
            result['blocked_reason'] = 'TASK_NATIVE_CHANGED'
            return result
    if row.state != 'completed':
        return result
    from agentic_company.conversation_compaction import derived_reply_is_current
    if not derived_reply_is_current(session, row, run, actor):
        result.update(response_available=False, response_text=None, response_evidence=[],
                      grounding_state=None, blocked_reason="COMPACTION_SOURCE_CHANGED")
        return result
    decision_row = session.get(NativeDecisionRow, (row.workspace_id, row.id))
    if decision_row is None:
        return result
    try:
        if run is None or actor is None:
            raise NativeDecisionError()
        decision = parse_persisted_decision(decision_row, run, row, session=session)
        if decision.kind == 'final':
            output_refs = resolve_output_references(
                session, row.workspace_id, actor, row.conversation_id, decision.output_refs,
            )
            result['decision'] = {
                'schema_version': 1,
                'kind': 'final',
                'output_refs': output_refs,
                **({'text_delivery': decision.text_delivery_identity()} if decision.is_task_text else {}),
                'origin': decision.origin,
            }
        else:
            result['decision'] = {
                'schema_version': 1,
                'kind': 'input_required',
                'question': decision.display_text,
                'answer_schema': decision.provider_payload['answer_schema'],
                'origin': decision.origin,
            }
            result['waiting_reason'] = {'code': 'INPUT_REQUIRED', 'resumable': True}
            if binding is not None:
                # A Task question belongs to its Work detail. The ordinary
                # conversation start route cannot admit another Task Run.
                result['waiting_reason']['resumable'] = False
                result['task_input_target'] = {
                    'mission_id': binding.mission_id, 'task_id': binding.task_id,
                    'task_version': binding.task_version,
                }
    except (NativeDecisionError, UnicodeError) as error:
        result['response_available'] = False
        result['response_text'] = None
        result['blocked_reason'] = (
            error.code if isinstance(error, NativeDecisionError) and
            error.code == 'NATIVE_OUTPUT_UNAVAILABLE' else 'NATIVE_DECISION_INVALID'
        )
        result['decision'] = None
    return result

def register_conversation_turn_routes(app: FastAPI, factory: sessionmaker):
    route='/api/workspaces/{workspace_id}/conversations/{conversation_id}/turns'
    def conversation(session, wid, cid, owner):
        row=session.get(ConversationRow,cid)
        if not row or row.workspace_id!=wid or row.owner_principal_id!=owner:
            raise HTTPException(404,'Conversation not found')
        return row

    @app.get('/api/workspaces/{workspace_id}/conversations/{conversation_id}/readiness')
    def readiness(workspace_id: str, conversation_id: str, request: Request,
                  tool_grant_id: UUID | None = None, turn_id: UUID | None = None,
                  tool_grant_ids: list[UUID] | None = Query(default=None, min_length=1, max_length=MAX_CAPABILITIES),
                  output_tokens: int | None = Query(default=None, ge=1, le=MAX_REQUEST_OUTPUT_TOKENS),
                  model_preset: str = "default", harness_profile: HarnessName | None = None):
        """Explain setup without returning credentials or authorizing execution."""
        if tool_grant_id is not None and tool_grant_ids is not None:
            raise HTTPException(422, "Select a single grant or a capability bundle")
        if harness_profile is not None and tool_grant_ids is None:
            raise HTTPException(422, "A harness profile requires an explicit read capability bundle")
        if tool_grant_ids is not None and turn_id is None:
            raise HTTPException(422, "A saved turn is required to quote a capability bundle")
        owner=principal(request)
        with factory() as session:
            conv=conversation(session,workspace_id,conversation_id,owner)
            if conv.test_agent_version is not None:
                profile = session.get(AgentProfileRow, conv.agent_id, populate_existing=True)
                if (not profile or not profile.enabled or profile.version != conv.test_agent_version or
                        tool_grant_id or tool_grant_ids or model_preset != "default" or
                        output_tokens is None or output_tokens > 256):
                    return {"details_available": False, "execution_available": False, "ready": False,
                            "setup_blocker": "AGENT_TEST_SCOPE_CHANGED"}
            security=request.app.state.security
            role=security.role(workspace_id,request.state.principal) if security.enabled else 'admin'
            turn = session.get(ConversationTurnRow, str(turn_id)) if turn_id is not None else None
            if turn_id is not None and (not turn or turn.workspace_id != workspace_id or
                                        turn.conversation_id != conversation_id):
                raise HTTPException(404, 'Conversation turn not found')
            from agentic_company.task_native_admission import task_native_conversation_bound
            if task_native_conversation_bound(session, workspace_id, conversation_id):
                return {"details_available": False, "execution_available": False, "ready": False,
                        "setup_blocker": "TASK_NATIVE_CHANGED"}
            admission=None
            capabilities = None
            project_blocker = {}
            setup_blocker = {}
            if conv.agent_id and role in {'admin','editor'}:
                try:
                    grant = require_active_chat_grant(session, workspace_id, conv.agent_id, str(tool_grant_id)) if tool_grant_id else None
                    scope, _ = validate_project_conversation(session, workspace_id, conv.id, owner, grant=grant)
                    if tool_grant_ids is not None:
                        capabilities = resolve_turn_capabilities(session, turn, workspace_id, conv.agent_id,
                            conv.id, owner, [str(item) for item in tool_grant_ids], lock=False,
                            harness_name=harness_profile)
                    admission=admission_for_agent(session,workspace_id,conv.agent_id,
                        tool_grant_id=str(tool_grant_id) if tool_grant_id else None,
                        project_id=scope.project_id if scope else None, output_tokens=output_tokens,
                        capabilities=capabilities, model_preset=model_preset)
                except ProjectScopeError as error:
                    project_blocker = {'project_blocker': error.code}
                except ModelRunError as error:
                    if error.code.startswith("PROJECT_BUDGET_"):
                        project_blocker = {'project_blocker': error.code}
                    elif error.code.startswith(("TOOL_BUNDLE_", "HARNESS_", "RESUME_", "NATIVE_POLICY_")):
                        setup_blocker = {'setup_blocker': error.code}
                    elif error.code.endswith("_MODEL_QUOTA_EXCEEDED") or error.code in {
                            'BUDGET_EXCEEDED', 'BUDGET_NOT_CONFIGURED', 'CAPACITY_NOT_CONFIGURED',
                            'PRICE_NOT_CONFIGURED', 'OUTPUT_LIMIT_INVALID', 'TOOL_GRANT_UNAVAILABLE',
                            'MODEL_TOOLS_UNSUPPORTED', 'MODEL_VISION_UNSUPPORTED',
                            'MODEL_STRUCTURED_OUTPUT_UNSUPPORTED', 'MODEL_PRESET_NOT_CONFIGURED',
                            'MODEL_PRESET_DISABLED', 'MODEL_PRESET_CHANGED'}:
                        setup_blocker = {'setup_blocker': error.code}
                except ModelResolutionError as error:
                    if (conv.test_agent_version is not None and error.code == "MODEL_NOT_CONFIGURED") or error.code.startswith("MODEL_PRESET") or error.code in {
                        "MODEL_DISABLED", "MODEL_TOOLS_UNSUPPORTED", "MODEL_VISION_UNSUPPORTED",
                        "MODEL_STRUCTURED_OUTPUT_UNSUPPORTED", "TRANSPORT_UNSUPPORTED",
                    }:
                        setup_blocker = {"setup_blocker": error.code}
                except ModelBudgetError:
                    pass
            context_summary = {}
            if turn_id is not None:
                resume_ready = turn.state == 'blocked' and turn.blocked_reason == 'RUN_PAUSED'
                if admission:
                    try:
                        transcript = build_chat_transcript(session, workspace_id, conversation_id,
                                                           owner, turn.message_id)
                        context_summary = {'history_state': 'available', 'context_sha256': transcript.sha256,
                                           'omitted_prior_replies': transcript.omitted_assistant_count}
                        if transcript.compaction_sha256:
                            context_summary["compaction_sha256"] = transcript.compaction_sha256
                    except (ChatTranscriptError, ConversationContextError) as error:
                        context_summary = {'history_state': 'unavailable'}
                        if error.code == 'PRIOR_TURN_UNRESOLVED' or error.code.startswith("COMPACTION_"):
                            context_summary['history_blocker'] = error.code
                        if error.code.startswith("COMPACTION_"):
                            admission = None
                    if context_summary.get('history_state') == 'available' and (not turn.run_id or resume_ready):
                        try:
                            image_quote = quote_assistant_images(session, conv, turn)
                            if image_quote:
                                context_summary['image_input'] = image_quote
                                if grant or capabilities is not None:
                                    admission = None
                                    context_summary['attachment_blocker'] = 'ATTACHMENT_TOOL_BUNDLE_UNSUPPORTED'
                                else:
                                    admission = admission_for_agent(
                                        session, workspace_id, conv.agent_id, project_id=scope.project_id if scope else None,
                                        output_tokens=output_tokens, default_output_tokens=DEFAULT_IMAGE_OUTPUT_TOKENS,
                                        model_preset=model_preset, requires_vision=True,
                                    )
                            elif not grant and capabilities is None:
                                hits = suggested_knowledge(session, workspace_id, owner, conv.agent_id,
                                                           scope.project_id if scope else None,
                                                           transcript.items[-1].content)
                                if hits:
                                    context_summary['suggested_knowledge'] = hits
                        except KnowledgeSearchError:
                            context_summary['knowledge_suggestions_unavailable'] = True
                        except ModelRunError as error:
                            if error.code.startswith('ATTACHMENT_'):
                                context_summary['attachment_blocker'] = error.code
                            else:
                                admission = None
                                if error.code.endswith("_MODEL_QUOTA_EXCEEDED"):
                                    setup_blocker = {"setup_blocker": error.code}
                        except (ModelBudgetError, ModelResolutionError):
                            admission = None
            if capabilities is not None:
                if admission and context_summary.get('history_state') == 'available' and (not turn.run_id or resume_ready):
                    try:
                        skills = prompt_skills_for_agent(session, workspace_id, conv.agent_id, "conversation")
                        if capabilities.resume_checkpoint_sha256 is not None:
                            parent = session.get(ModelRunRow, turn.run_id, populate_existing=True)
                            prior = checked_native_work_policy(parent, turn=turn) if parent else None
                            steps = admission.model_call_limit
                            if (prior is None or prior.context_sha256 != context_summary['context_sha256'] or
                                    prior.config_sha256 != admission.config_sha256 or
                                    str(prior.price_revision_id) != admission.price_revision_id or
                                    str(prior.capacity_revision_id) != admission.capacity_revision_id or
                                    prior.prompt_skill_pins_sha256 != skill_pin_digest(skills.pin if skills.revisions else None) or
                                    prior.reservation_unit != admission.currency or
                                    admission.input_token_bound != prior.input_token_bound // prior.model_call_limit * steps or
                                    admission.output_token_bound != prior.output_token_bound // prior.model_call_limit * steps or
                                    admission.reservation_amount != max(1, prior.reservation_amount // prior.model_call_limit * steps)):
                                raise ModelRunError("RESUME_REVIEW_REQUIRED")
                        quote_sha = native_quote_sha256(capabilities, turn.id, context_summary['context_sha256'],
                            admission.config_sha256, admission.price_revision_id, admission.capacity_revision_id,
                            admission.input_token_bound, admission.output_token_bound, admission.currency,
                            admission.reservation_amount, skill_pin_digest(skills.pin if skills.revisions else None))
                        context_summary['capability_bundle'] = {
                            'sha256': capabilities.sha256, 'quote_sha256': quote_sha,
                            'model_call_limit': capabilities.model_call_limit,
                            'harness_profile': capabilities.harness_profile.model_dump(mode="json") if capabilities.harness_profile else None,
                            'tools': [{'grant_id': str(pin.grant_id), 'tool_key': pin.tool_key,
                                       'grant_version': pin.grant_version, 'expires_at': pin.expires_at,
                                       'remaining_calls': pin.remaining_calls} for pin in capabilities.capabilities],
                        }
                    except ModelRunError as error:
                        admission = None
                        setup_blocker = {'setup_blocker': error.code}
                else:
                    admission = None
            if conv.test_agent_version is not None and admission:
                if not turn or turn.run_id or not context_summary.get("context_sha256") or admission.model_call_limit != 1:
                    admission = None
                    setup_blocker = {"setup_blocker": "AGENT_TEST_SCOPE_CHANGED"}
                else:
                    try:
                        skills = prompt_skills_for_agent(session, workspace_id, conv.agent_id, "conversation")
                        context_summary["test_quote_sha256"] = agent_test_quote(
                            turn.id, context_summary["context_sha256"], admission.config_sha256,
                            admission.price_revision_id, admission.capacity_revision_id,
                            skills.pin if skills.revisions else None, admission.output_token_bound,
                            admission.currency, admission.reservation_amount)
                    except ModelRunError as error:
                        admission = None
                        setup_blocker = {"setup_blocker": error.code}
            if role!='admin':
                if not admission:
                    return {'details_available':False,'execution_available':False,'ready':False,
                            **project_blocker, **setup_blocker}
                recipient = session.scalar(select(ModelConnectionRow.name).join(
                    ModelProfileRow, ModelProfileRow.connection_id == ModelConnectionRow.id).where(
                        ModelProfileRow.workspace_id == workspace_id, ModelProfileRow.id == admission.profile_id,
                        ModelConnectionRow.workspace_id == workspace_id))
                return {'details_available':False,'execution_available':True,'ready':True,
                    'recipient_name':recipient,
                    'model_call_limit':admission.model_call_limit,
                    **admission.reservation_confirmation,
                    'capacity_revision':admission.capacity_revision,
                    'price_revision':admission.price_revision,'token_bound_verified':False, **context_summary}
            agent=session.get(AgentProfileRow,conv.agent_id) if conv.agent_id else None
            if agent and agent.workspace_id!=workspace_id:agent=None
            agent_state='not_selected' if not conv.agent_id else 'unavailable' if not agent else 'enabled' if agent.enabled else 'disabled'
            binding=session.get(AgentModelBindingRow,agent.id) if agent else None
            if binding and binding.workspace_id!=workspace_id:binding=None
            selected_profile_id = admission.profile_id if admission else (binding.model_id if binding else None)
            model=session.get(ModelProfileRow,selected_profile_id) if selected_profile_id else None
            if model and model.workspace_id!=workspace_id:model=None
            provider=session.get(ModelConnectionRow,model.connection_id) if model else None
            if provider and provider.workspace_id!=workspace_id:provider=None
            price=confirmed_price(session,workspace_id,model.id) if model else None
            capacity=confirmed_capacity(session,workspace_id,model.id) if model else None
            unit = budget_unit(price.input_microcredits_per_million if price else None)
            try:
                remaining = budget_remaining(session.get(ModelBudgetRow,workspace_id), unit)
            except ModelBudgetError:
                remaining = None
            return {'details_available':True, 'agent':agent_state,
                    **({'recipient_name': provider.name} if provider else {}),
                    **({'test_model_id': model.model_id} if model and admission and conv.test_agent_version is not None else {}),
                    'model':'missing' if not model else 'enabled' if model.enabled else 'disabled',
                    'connection':'missing' if not provider else 'enabled' if provider.enabled else 'disabled',
                    'connection_verified':False, 'declared_pricing':bool(price),
                    'budget':'missing' if remaining is None else 'has_remaining_balance' if remaining > 0 else 'exhausted',
                    'operator_attested_limits':bool(capacity), 'token_bound_verified':False,
                    'model_call_limit':admission.model_call_limit if admission else None,
                    'model_preset': model_preset,
                    'model_preset_version': admission.model_preset_version if admission else None,
                    **(admission.reservation_confirmation if admission else {'max_reservation_microusd': None}),
                    'capacity_revision':admission.capacity_revision if admission else None,
                    'price_revision':admission.price_revision if admission else None,
                    'execution_available':bool(admission), 'ready':bool(admission), **context_summary,
                    **project_blocker, **setup_blocker}

    @app.get(route)
    def list_turns(workspace_id: str, conversation_id: str, request: Request,
                   limit: int=Query(default=50,ge=1,le=100), after: str | None=Query(default=None,max_length=36)):
        owner=principal(request)
        with factory() as session:
            conversation(session,workspace_id,conversation_id,owner)
            query=select(ConversationTurnRow).where(ConversationTurnRow.workspace_id==workspace_id,
                ConversationTurnRow.conversation_id==conversation_id).order_by(ConversationTurnRow.id).limit(limit+1)
            if after:
                try: query=query.where(ConversationTurnRow.id > str(UUID(after)))
                except ValueError: raise HTTPException(422,'Invalid cursor') from None
            saved_task_id = (select(MissionTaskRow.id).where(
                MissionTaskRow.workspace_id == workspace_id, MissionTaskRow.mission_id.is_(None),
                MissionTaskRow.origin_turn_id == ConversationTurnRow.id, ConversationTurnRow.state == 'completed',
            ).order_by(MissionTaskRow.created_at.desc(), MissionTaskRow.id).limit(1).scalar_subquery())
            rows=session.execute(query.add_columns(saved_task_id)).all()
            return {'items':[{**view(turn, session=session, actor=owner), **({'saved_task_id': task_id} if task_id else {})}
                             for turn, task_id in rows[:limit]],
                    'next_cursor':rows[limit-1][0].id if len(rows)>limit else None}

    @app.post(route,status_code=201)
    def create_turn(workspace_id: str, conversation_id: str, request: Request, payload: TurnCreate):
        owner=principal(request); message_id=str(payload.message_id); key=str(payload.request_id)
        with factory() as session:
            conv=conversation(session,workspace_id,conversation_id,owner)
            message=session.get(ConversationMessageRow,message_id)
            if (not message or message.workspace_id!=workspace_id or message.conversation_id!=conversation_id or
                    message.author_principal_id!=owner):
                raise HTTPException(404,'Message not found')
            def existing():
                by_key=session.scalar(select(ConversationTurnRow).where(ConversationTurnRow.conversation_id==conversation_id,
                                                                          ConversationTurnRow.request_key==key))
                if by_key and by_key.message_id!=message_id:
                    raise HTTPException(409,'Request ID already used for another turn')
                if by_key:return by_key
                by_message=session.scalar(select(ConversationTurnRow).where(ConversationTurnRow.conversation_id==conversation_id,
                                                                            ConversationTurnRow.message_id==message_id))
                if by_message:
                    raise HTTPException(409,'A turn already exists for this message')
                return None
            row=existing()
            if row:return view(row, session=session, actor=owner)
            from agentic_company.task_native_admission import task_native_conversation_bound
            if task_native_conversation_bound(session, workspace_id, conversation_id):
                raise HTTPException(409, "Task-native Turns require the exact Task admission")
            agent=session.get(AgentProfileRow,conv.agent_id) if conv.agent_id else None
            reason=('AGENT_NOT_SELECTED' if not conv.agent_id else 'AGENT_UNAVAILABLE' if not agent or
                    agent.workspace_id!=workspace_id or not agent.enabled else 'MODEL_EXECUTION_UNAVAILABLE')
            row=ConversationTurnRow(workspace_id=workspace_id,conversation_id=conversation_id,message_id=message_id,
                                    request_key=key,state='blocked',blocked_reason=reason)
            session.add(row)
            try:session.commit()
            except IntegrityError:
                session.rollback();row=existing()
                if not row:raise HTTPException(409,'Concurrent turn creation') from None
            return view(row, session=session, actor=owner)
