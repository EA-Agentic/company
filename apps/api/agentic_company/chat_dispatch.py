"""One-shot dispatch of an already authorized and reserved private chat run.

This service does not create runs or establish token bounds. A committed claim
is never replayed, including after a process crash or an ambiguous response.
"""
from dataclasses import dataclass, replace
import json
import time
from typing import Callable

from sqlalchemy.orm import sessionmaker

from agentic_company.assistant_images import load_admitted_image_parts
from agentic_company.chat_run_preparation import claim_linked_chat_dispatch
from agentic_company.chat_transcript import ChatTranscriptError, reauthorize_and_build_chat_transcript
from agentic_company.conversation_context import ConversationContextError
from agentic_company.db import ConversationRow, ConversationTurnRow, ModelRunRow
from agentic_company.grounded_response import GroundedResponse, parse_grounded_response
from agentic_company.model_run_calls import (ModelCallError, record_model_tool_invocation,
                                             record_model_tool_proposal, run_call_limit, start_model_call,
                                             tool_proposal_digest)
from agentic_company.model_run_results import finalize_conversation_run, record_partial_model_usage, stop_chat_dispatch
from agentic_company.model_budgets import lock_workspace_budget
from agentic_company.task_native_admission import require_task_native_run_current, task_native_run_bound
from agentic_company.native_decisions import (
    NATIVE_DECISION_SYSTEM_PROMPT, TASK_TEXT_DECISION_SUFFIX, NativeDecisionError, parse_native_decision,
)
from agentic_company.native_continuations import ResumeBoundaryError, resume_context_message
from agentic_company.model_runs import (ModelRunError, cancel_unstarted_model_run, mark_model_outcome_unknown,
                                 mark_model_pre_send_failure)
from agentic_company.model_tool_step import execute_read_tool_step, tool_invocation_for_call
from agentic_company.chat_tool_grant import require_active_chat_grant
from agentic_company.model_runtime_config import ModelResolutionError, resolve_agent_model, run_selection_preset
from agentic_company.oidc import SecuritySettings
from agentic_company.provider_egress import ProviderEgressError, post_provider_json
from agentic_company.provider_results import parse_read_tool_proposal, parse_text_result
from agentic_company.run_references import checked_preview, selected_messages
from agentic_company.runtime_prompt_skills import checked_run_prompt_skills
from agentic_company.tool_invocation import completed_read_context_is_current
from agentic_company.tool_registry import TOOLS, function_name, function_schema
from agentic_company.project_scope import ProjectScopeError, validate_project_run, visible_project_scope
from agentic_company.native_work_policy import checked_native_work_policy
from agentic_company.run_capabilities import eligible_tool_keys


@dataclass(frozen=True)
class ChatDispatchOutcome:
    state: str
    run_id: str
    reason: str = ""
    http_status: int | None = None


def frame_chat_text_messages(session, run, messages, per_call_input, *, project_id, skills=None):
    """Build the same first-call text framing for dispatch and inspection."""
    from agentic_company.native_dependency_inputs import synthesis_messages
    messages = [*messages, *synthesis_messages(session, run)]
    if run.resume_from_run_id:
        try:
            messages.insert(0, resume_context_message(session, run, project_id=project_id))
        except ResumeBoundaryError:
            raise ModelRunError("RESUME_REVIEW_REQUIRED") from None
    if skills is None:
        skills = checked_run_prompt_skills(session, run)
    from agentic_company.task_native_admission import task_text_delivery_enabled
    decision_prompt = NATIVE_DECISION_SYSTEM_PROMPT
    if task_text_delivery_enabled(session, run):
        decision_prompt += TASK_TEXT_DECISION_SUFFIX
    prompt_reserve = max(128, (len(decision_prompt.encode("utf-8")) + 3) // 4)
    messages = list(skills.messages(messages, max(1, per_call_input - prompt_reserve)))
    system_index = next((index for index, item in enumerate(messages)
                         if item.get("role") != "system"), len(messages))
    messages.insert(system_index, {"role": "system", "content": decision_prompt})
    request_size = len(json.dumps(messages, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    if request_size > max(0, per_call_input * 4 - 512):
        raise ModelRunError("NATIVE_DECISION_CONTEXT_TOO_LARGE")
    return messages


def dispatch_reserved_chat_run(factory: sessionmaker, settings: SecuritySettings,
                               workspace_id: str, run_id: str, *,
                               send: Callable[..., dict] = post_provider_json,
                               sse_connection_ids: frozenset[str] = frozenset()) -> ChatDispatchOutcome:
    """Commit one claim before network I/O; never expose credential or content in output.

    Explicit admission pins operator-attested limits and an administrator-declared
    rate before this service is called. The claim is committed before network I/O.
    """
    try:
        with factory.begin() as session:
            claimed, _, _ = claim_linked_chat_dispatch(session, settings, workspace_id, run_id)
            if not claimed:
                return ChatDispatchOutcome("not_claimed", run_id)
            run = session.get(ModelRunRow, run_id)
            turn = session.query(ConversationTurnRow).filter_by(
                workspace_id=workspace_id, run_id=run_id).one()
            if (run.capacity_revision_id is None or run.input_token_bound is None or run.output_token_bound is None or
                    run.input_token_bound < 1 or run.output_token_bound < 1):
                raise ModelRunError("TOKEN_BOUND_INVALID")
            input_bound, output_bound, turn_id = run.input_token_bound, run.output_token_bound, turn.id
            call_limit = run_call_limit(run)
            has_references = run.reference_claims_json is not None
            tool_grant_id = run.tool_grant_id
    except ProjectScopeError as error:
        with factory.begin() as session:
            cancelled = cancel_unstarted_model_run(session, workspace_id, run_id, project_scope_revoked=True)
        return ChatDispatchOutcome("blocked" if cancelled else "not_claimed", run_id, error.code)
    except ModelRunError as error:
        if error.code not in {"RESUME_REVIEW_REQUIRED", "TASK_NATIVE_CHANGED"}:
            raise
        # The failed claim transaction has rolled back before any transport.
        # Only the still-unclaimed exact reservation may be released.
        with factory.begin() as session:
            withheld = cancel_unstarted_model_run(session, workspace_id, run_id, reason=error.code)
        return ChatDispatchOutcome("blocked" if withheld else "not_claimed",
                                   run_id, error.code if withheld else "")
    except (ConversationContextError, ChatTranscriptError, ModelResolutionError):
        # A Task-native claim can fail at membership/model reauthorization
        # before the explicit Task fence. Retain the same durable reason.
        with factory.begin() as session:
            if not task_native_run_bound(session, workspace_id, run_id):
                raise
            withheld = cancel_unstarted_model_run(session, workspace_id, run_id, reason="TASK_NATIVE_CHANGED")
        return ChatDispatchOutcome("blocked" if withheld else "not_claimed", run_id,
                                   "TASK_NATIVE_CHANGED" if withheld else "")
    # Recheck access from a new transaction after the dispatch claim commits.
    tool_key = None
    bundle_policy = None
    offered_keys = ()
    grant_ids = {}
    image_input = False
    task_native = False
    allow_task_text = False
    try:
        with factory.begin() as session:
            task_native = task_native_run_bound(session, workspace_id, run_id)
            if task_native:
                lock_workspace_budget(session, workspace_id)
            run = session.get(ModelRunRow, run_id)
            turn = session.get(ConversationTurnRow, turn_id)
            conversation = session.get(ConversationRow, turn.conversation_id) if turn else None
            if (not run or run.workspace_id != workspace_id or run.state != "dispatching" or
                    not turn or turn.workspace_id != workspace_id or turn.run_id != run_id or
                    turn.state != "queued" or not conversation or
                    conversation.workspace_id != workspace_id or conversation.agent_id != run.agent_id):
                raise ModelRunError("CHAT_RUN_NOT_READY")
            current = reauthorize_and_build_chat_transcript(session, settings,
                conversation.owner_principal_id, workspace_id, conversation.id, turn.message_id)
            session.refresh(run, with_for_update=True)
            if run.state != "dispatching" or current.sha256 != run.context_sha256:
                raise ModelRunError("CHAT_CONTEXT_CHANGED")
            if run.stop_requested:
                raise ModelRunError(run.stop_reason or "RUN_CANCELLED")
            from agentic_company.routine_admission import require_routine_run_current
            require_routine_run_current(session, settings, run, turn, conversation)
            task_native = require_task_native_run_current(session, settings, run, turn, conversation)
            if task_native:
                from agentic_company.task_native_admission import task_text_delivery_enabled
                allow_task_text = task_text_delivery_enabled(session, run)
            actor, conversation_id, message_id = conversation.owner_principal_id, conversation.id, turn.message_id
            grant = None
            bundle_policy = checked_native_work_policy(run, turn=turn, require_current=True)
            if bundle_policy is not None:
                offered_keys = eligible_tool_keys(session, run, bundle_policy.manifest, require_initial=True)
                if not offered_keys and not (run.resume_from_run_id and call_limit == 1):
                    raise ModelRunError("TOOL_BUNDLE_EXHAUSTED")
                grant_ids = {pin.tool_key: str(pin.grant_id) for pin in bundle_policy.manifest.capabilities}
            elif tool_grant_id:
                grant = require_active_chat_grant(session, workspace_id, run.agent_id, tool_grant_id)
                tool_key = grant.tool_key
            scope = validate_project_run(session, workspace_id, run_id, conversation_id, actor, grant=grant)
            project_id = scope.project_id if scope else None
            if has_references:
                preview = checked_preview(session, workspace_id, conversation.owner_principal_id,
                    run.reference_claims_json, run.reference_preview_sha256,
                    agent_id=run.agent_id, project_id=project_id)
                messages = selected_messages(current, preview, input_bound)
                reference_owner = conversation.owner_principal_id
            else:
                messages = [{"role": item.role, "content": item.content} for item in current.items]
            per_call_input = input_bound // call_limit
            messages = frame_chat_text_messages(session, run, messages, per_call_input, project_id=project_id)
            config = resolve_agent_model(session, workspace_id, run.agent_id, selection_preset=run_selection_preset(run))
            if json.dumps(config.public_snapshot(), sort_keys=True,
                          separators=(",", ":")) != run.config_snapshot_json:
                raise ModelResolutionError("RUN_CONFIG_CHANGED")
            if run.attachment_manifest_sha256:
                images = load_admitted_image_parts(session, run, conversation, turn, config)
                messages[-1] = {"role": "user", "content": [
                    {"type": "text", "text": messages[-1]["content"]}, *images]}
                image_input = True
            if bundle_policy is not None and bundle_policy.remaining_seconds() < 5:
                raise ModelRunError("NATIVE_POLICY_EXPIRED")
            per_call_output = output_bound // call_limit
            payload = {"model": config.model_id, "messages": messages,
                       "max_completion_tokens": per_call_output, "stream": False}
            if config.reasoning_effort != "none":
                payload["reasoning_effort"] = config.reasoning_effort
            if offered_keys or tool_key:
                payload["tools"] = [function_schema(key) for key in offered_keys] if bundle_policy is not None else [function_schema(tool_key)]
                payload["tool_choice"] = "auto"
                payload["parallel_tool_calls"] = False
            context_kind = "conversation"
            if run.prompt_skill_pins_json is not None:
                context_kind = json.loads(run.prompt_skill_pins_json)["scope"]
            start_model_call(session, workspace_id, run_id, 1,
                             context_payload=payload, context_kind=context_kind)
    except (ModelRunError, ConversationContextError, ChatTranscriptError, ModelResolutionError,
            ProjectScopeError, ModelCallError) as error:
        if getattr(error, "code", None) in {"RUN_PAUSED", "RUN_CANCELLED"}:
            reason = error.code
        elif (getattr(error, "code", None) in {"RESUME_REVIEW_REQUIRED", "RESUME_CHECKPOINT_CHANGED",
                                               "RESUME_CONTEXT_CHANGED", "RESUME_AUTHORITY_CHANGED"} or
              (getattr(error, "code", None) in {"NATIVE_POLICY_CHANGED", "NATIVE_POLICY_EXPIRED"} and
               run is not None and run.resume_from_run_id)):
            reason = "RESUME_REVIEW_REQUIRED"
        elif getattr(error, "code", None) == "TASK_NATIVE_CHANGED" or (
                task_native and isinstance(error, (ConversationContextError, ChatTranscriptError, ProjectScopeError))):
            reason = "TASK_NATIVE_CHANGED"
        elif getattr(error, "code", None) in {"ATTACHMENT_INVALID", "SKILL_CONTEXT_TOO_LARGE",
                                             "RUN_PROMPT_SKILLS_CHANGED", "ACTIVE_SKILL_INTEGRITY_FAILED",
                                             "NATIVE_DECISION_CONTEXT_TOO_LARGE"}:
            reason = error.code
        elif isinstance(error, ProjectScopeError):
            reason = "PROJECT_SCOPE_INVALID"
        else:
            reason = ("REFERENCE_INVALID" if has_references and not isinstance(error, ModelResolutionError)
                      else "PROVIDER_NOT_SENT")
        with factory.begin() as session:
            released = mark_model_pre_send_failure(
                session, workspace_id, run_id, blocked_reason=reason,
                terminal_state="paused" if reason == "RUN_PAUSED" else "cancelled")
        return ChatDispatchOutcome("blocked" if released else "unknown", run_id, released or reason)
    sending_call = 1
    response_received = False
    deadline = time.monotonic() + config.timeout_seconds * 2 + 5
    if bundle_policy is not None:
        deadline = time.monotonic() + min(bundle_policy.max_wall_seconds, bundle_policy.remaining_seconds())
    timeout = config.timeout_seconds
    try:
        usage = []
        read_results = []
        signatures = set()
        call_ids = set()
        while True:
            input_options = {"image_input": True} if image_input else {}
            if config.connection_id in sse_connection_ids:
                input_options["allow_sse_response"] = True
            if bundle_policy is not None:
                remaining = min(deadline - time.monotonic(), bundle_policy.remaining_seconds())
                if remaining < 5:
                    # No outbound request for this already committed send fence.
                    raise ProviderEgressError("NATIVE_POLICY_EXPIRED", outcome_unknown=False)
                timeout = min(timeout, int(remaining))
            response = send(config.base_url, config.api_key, payload, timeout_seconds=timeout, **input_options)
            response_received = True
            if (payload.get("tool_choice") != "auto" or not isinstance(response, dict) or
                    not response.get("choices") or response["choices"][0].get("finish_reason") != "tool_calls"):
                result = parse_text_result(response, config.model_id, response_model_id=config.response_model_id)
                if result.input_tokens > per_call_input or result.output_tokens > per_call_output:
                    raise ModelRunError("USAGE_EXCEEDS_BOUND")
                usage.append((result.input_tokens, result.output_tokens))
                break

            proposal = parse_read_tool_proposal(response, config.model_id,
                                                response_model_id=config.response_model_id, tool_key=tool_key,
                                                allowed_tool_keys=offered_keys if bundle_policy is not None else None)
            proposal_sha256 = tool_proposal_digest(proposal.tool_key, proposal.arguments)
            with factory.begin() as session:
                record_partial_model_usage(session, workspace_id, run_id,
                    proposal.input_tokens, proposal.output_tokens, sequence=sending_call)
                record_model_tool_proposal(
                    session, workspace_id, run_id, sending_call,
                    proposal.call_id, proposal.tool_key, proposal_sha256,
                )
            usage.append((proposal.input_tokens, proposal.output_tokens))
            with factory() as session:
                current_run = session.get(ModelRunRow, run_id)
                stop_reason = current_run.stop_reason if current_run and current_run.stop_requested else None
            if stop_reason:
                with factory.begin() as session:
                    stopped = stop_chat_dispatch(session, workspace_id, run_id, reason=stop_reason)
                if stopped:
                    return ChatDispatchOutcome("blocked", run_id, stopped)
                with factory.begin() as session:
                    mark_model_outcome_unknown(session, workspace_id, run_id)
                return ChatDispatchOutcome("unknown", run_id, stop_reason)
            arguments = json.dumps(proposal.arguments, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            signature = (proposal.tool_key, arguments)
            if signature in signatures or proposal.call_id in call_ids:
                raise ModelRunError("TOOL_CALL_REPEATED")
            signatures.add(signature)
            call_ids.add(proposal.call_id)
            selected_grant_id = grant_ids[proposal.tool_key] if bundle_policy is not None else tool_grant_id
            with factory.begin() as session:
                if bundle_policy is not None:
                    # The prior send's membership check does not authorize a new tool read.
                    current = reauthorize_and_build_chat_transcript(session, settings, actor,
                        workspace_id, conversation_id, message_id)
                    run = session.get(ModelRunRow, run_id, populate_existing=True, with_for_update=True)
                    if not run or run.workspace_id != workspace_id or run.state != "dispatching":
                        raise ModelRunError("TOOL_CONTINUATION_INVALID")
                    policy = checked_native_work_policy(run, require_current=True)
                    if (policy is None or policy.sha256 != bundle_policy.sha256 or
                            current.sha256 != run.context_sha256 or
                            json.dumps(resolve_agent_model(session, workspace_id, run.agent_id, selection_preset=run_selection_preset(run)).public_snapshot(),
                                       sort_keys=True, separators=(",", ":")) != run.config_snapshot_json):
                        raise ModelRunError("TOOL_CONTINUATION_CHANGED")
                    checked_run_prompt_skills(session, run)
                    if proposal.tool_key not in eligible_tool_keys(session, run, policy.manifest):
                        raise ModelRunError("TOOL_BUNDLE_EXHAUSTED")
                    if min(deadline - time.monotonic(), policy.remaining_seconds()) < TOOLS[proposal.tool_key].timeout_seconds + 5:
                        raise ModelRunError("TOOL_DEADLINE_EXCEEDED")
                tool_message = execute_read_tool_step(session, workspace_id, run_id, selected_grant_id, proposal)
                invocation = tool_invocation_for_call(session, workspace_id, run_id, proposal.call_id)
                if invocation is None:
                    raise ModelRunError("TOOL_RECEIPT_MISSING")
                record_model_tool_invocation(
                    session, workspace_id, run_id, sending_call,
                    proposal.call_id, invocation.id,
                )
            read_results.append((selected_grant_id, proposal, tool_message))
            assistant_call = {"role": "assistant", "content": None, "tool_calls": [{
                "id": proposal.call_id, "type": "function", "function": {
                    "name": function_name(proposal.tool_key), "arguments": arguments}}]}
            messages = [*messages, assistant_call, tool_message]
            if len(json.dumps(messages, ensure_ascii=False,
                              separators=(",", ":")).encode("utf-8")) > per_call_input - 512:
                raise ModelRunError("TOOL_CONTEXT_TOO_LARGE")

            with factory.begin() as session:
                run = session.get(ModelRunRow, run_id)
                if not run or run.workspace_id != workspace_id or run.state != "dispatching":
                    raise ModelRunError("TOOL_CONTINUATION_INVALID")
                turn = session.get(ConversationTurnRow, turn_id)
                conversation = session.get(ConversationRow, turn.conversation_id) if turn else None
                if not turn or not conversation or conversation.workspace_id != workspace_id:
                    raise ModelRunError("TOOL_CONTINUATION_INVALID")
                current = reauthorize_and_build_chat_transcript(session, settings,
                    conversation.owner_principal_id, workspace_id, conversation.id, turn.message_id)
                session.refresh(run, with_for_update=True)
                grant = None
                if bundle_policy is not None:
                    policy = checked_native_work_policy(run, turn=turn, require_current=True)
                    if policy is None or policy.sha256 != bundle_policy.sha256:
                        raise ModelRunError("TOOL_CONTINUATION_CHANGED")
                else:
                    grant = require_active_chat_grant(session, workspace_id, run.agent_id,
                                                     tool_grant_id, allow_exhausted=True)
                if current.sha256 != run.context_sha256 or json.dumps(
                        resolve_agent_model(session, workspace_id, run.agent_id, selection_preset=run_selection_preset(run)).public_snapshot(),
                        sort_keys=True, separators=(",", ":")) != run.config_snapshot_json:
                    raise ModelRunError("TOOL_CONTINUATION_CHANGED")
                checked_run_prompt_skills(session, run)
                for prior_grant_id, prior_proposal, prior_message in read_results:
                    if execute_read_tool_step(session, workspace_id, run_id, prior_grant_id,
                                              prior_proposal) != prior_message:
                        raise ModelRunError("TOOL_RESULT_CHANGED")
                remaining = deadline - time.monotonic()
                if bundle_policy is not None:
                    remaining = min(remaining, bundle_policy.remaining_seconds())
                if remaining < 5:
                    raise ModelRunError("TOOL_DEADLINE_EXCEEDED")
                next_call = sending_call + 1
                if bundle_policy is not None:
                    offered_keys = eligible_tool_keys(session, run, bundle_policy.manifest)
                    next_tool = "auto" if next_call < call_limit and offered_keys else "none"
                else:
                    next_tool = "auto" if next_call < call_limit and grant.used_calls < grant.max_calls else "none"
                payload = {**payload, "messages": messages, "tool_choice": next_tool}
                if bundle_policy is not None and (next_tool == "auto" or run.resume_from_run_id):
                    if offered_keys:
                        payload["tools"] = [function_schema(key) for key in offered_keys]
                    else:
                        for field in ("tools", "tool_choice", "parallel_tool_calls"):
                            payload.pop(field, None)
                start_model_call(session, workspace_id, run_id, next_call,
                                 context_payload=payload, context_kind=context_kind)
            sending_call, response_received = next_call, False
            timeout = min(config.timeout_seconds, int(remaining))

        usage_steps = tuple(usage) if tool_grant_id else None
        result = replace(result, input_tokens=sum(step[0] for step in usage),
                         output_tokens=sum(step[1] for step in usage))
        if result.input_tokens > input_bound or result.output_tokens > output_bound:
            raise ModelRunError("USAGE_EXCEEDS_BOUND")
        grounding = parse_grounded_response(result.content, preview) if has_references else None
        native_decision = None
        native_decision_invalid = False
        if not has_references:
            try:
                native_decision = parse_native_decision(result.content, allow_task_text=allow_task_text)
            except NativeDecisionError:
                native_decision_invalid = True
        with factory.begin() as session:
            withheld = None
            if task_native:
                # The provider call is known; settle actual usage even if the
                # current Task/parent authority changed before publication.
                lock_workspace_budget(session, workspace_id)
                run = session.get(ModelRunRow, run_id, populate_existing=True)
                turn = session.get(ConversationTurnRow, turn_id, populate_existing=True)
                conversation = session.get(ConversationRow, conversation_id, populate_existing=True)
                try:
                    if not run or not turn or not conversation:
                        raise ModelRunError("TASK_NATIVE_CHANGED")
                    current = reauthorize_and_build_chat_transcript(
                        session, settings, actor, workspace_id, conversation_id, message_id)
                    if current.sha256 != run.context_sha256 or not require_task_native_run_current(
                            session, settings, run, turn, conversation):
                        raise ModelRunError("TASK_NATIVE_CHANGED")
                    if allow_task_text and not task_text_delivery_enabled(session, run):
                        raise ModelRunError("TASK_NATIVE_CHANGED")
                except (ModelRunError, ProjectScopeError, ConversationContextError, ChatTranscriptError):
                    withheld = "TASK_NATIVE_CHANGED"
            if withheld is None and visible_project_scope(session, workspace_id, conversation_id):
                try:
                    validate_project_run(session, workspace_id, run_id, conversation_id, actor)
                    reauthorize_and_build_chat_transcript(session, settings, actor, workspace_id, conversation_id, message_id)
                except (ProjectScopeError, ConversationContextError, ChatTranscriptError, ModelRunError):
                    withheld = "PROJECT_SCOPE_INVALID"
            if grounding is not None:
                run = session.get(ModelRunRow, run_id)
                if not run or run.workspace_id != workspace_id:
                    raise ModelRunError("REFERENCE_DISPATCH_INVALID")
                try:
                    checked_preview(session, workspace_id, reference_owner,
                        run.reference_claims_json, run.reference_preview_sha256,
                        agent_id=run.agent_id, project_id=project_id)
                except ModelRunError:
                    grounding = GroundedResponse("", "unverified", "[]")
                    withheld = "REFERENCE_INVALID"
            elif not withheld and tool_grant_id and usage_steps and len(usage_steps) > 1:
                run = session.get(ModelRunRow, run_id)
                try:
                    if bundle_policy is not None:
                        reauthorize_and_build_chat_transcript(session, settings, actor,
                            workspace_id, conversation_id, message_id)
                        policy = checked_native_work_policy(run)
                        if policy is None or policy.sha256 != bundle_policy.sha256:
                            raise ModelRunError("TOOL_CONTINUATION_CHANGED")
                    else:
                        require_active_chat_grant(session, workspace_id, run.agent_id, tool_grant_id,
                                                  allow_exhausted=True)
                except (ModelRunError, ConversationContextError, ChatTranscriptError, ProjectScopeError):
                    withheld = "TOOL_SOURCE_INVALID"
                if not completed_read_context_is_current(session, workspace_id, run_id, tool_grant_id,
                                                         json.dumps(usage_steps, separators=(",", ":")),
                                                         project_id=project_id):
                    withheld = "TOOL_SOURCE_INVALID"
            if withheld is None:
                run = session.get(ModelRunRow, run_id)
                if run and run.resume_from_run_id:
                    try:
                        reauthorize_and_build_chat_transcript(session, settings, actor,
                            workspace_id, conversation_id, message_id)
                        resume_context_message(session, run, project_id=project_id)
                    except (ResumeBoundaryError, ModelRunError, ConversationContextError,
                            ChatTranscriptError, ProjectScopeError):
                        withheld = "TOOL_SOURCE_INVALID"
            if native_decision_invalid and withheld is None:
                withheld = "NATIVE_DECISION_INVALID"
            response_text = (
                None if withheld else
                native_decision.display_text if native_decision is not None else
                grounding.text if grounding is not None else result.content
            )
            finalize_conversation_run(session, workspace_id, run_id, turn_id,
                                      response_text,
                                      result.input_tokens, result.output_tokens,
                                      grounding=grounding,
                                      decision=native_decision if withheld is None else None,
                                      withheld=withheld, usage_steps=usage_steps,
                                      received_call=sending_call)
        return ChatDispatchOutcome("completed", run_id)
    except ProviderEgressError as error:
        if not error.outcome_unknown and not response_received:
            with factory() as session:
                current_run = session.get(ModelRunRow, run_id)
                stop_reason = current_run.stop_reason if current_run and current_run.stop_requested else None
            with factory.begin() as session:
                if sending_call == 1:
                    reason = stop_reason or "PROVIDER_NOT_SENT"
                    released = mark_model_pre_send_failure(
                        session, workspace_id, run_id, blocked_reason=reason,
                        proved_unsent_call=True,
                        terminal_state="paused" if reason == "RUN_PAUSED" else "cancelled")
                else:
                    released = stop_chat_dispatch(session, workspace_id, run_id,
                        reason=stop_reason or "TOOL_CONTINUATION_STOPPED", continuation_proved_unsent=True)
                if released:
                    detail = released if released in {"RUN_PAUSED", "RUN_CANCELLED", "RESUME_REVIEW_REQUIRED"} else error.code
                    return ChatDispatchOutcome("blocked", run_id, detail, error.http_status)
        with factory.begin() as session:
            mark_model_outcome_unknown(session, workspace_id, run_id)
        return ChatDispatchOutcome("unknown", run_id, error.code, error.http_status)
    except Exception as error:
        reason = getattr(error, "code", "DISPATCH_FAILED")
        with factory.begin() as session:
            stop_reason = reason if reason in {"RUN_PAUSED", "RUN_CANCELLED"} else (
                "TOOL_CALL_REPEATED" if reason == "TOOL_CALL_REPEATED" else "TOOL_CONTINUATION_STOPPED")
            stopped = stop_chat_dispatch(session, workspace_id, run_id, reason=stop_reason)
            if stopped:
                return ChatDispatchOutcome("blocked", run_id, stopped)
            run = session.get(ModelRunRow, run_id)
            if run and run.workspace_id == workspace_id and run.state in {"cancelled", "paused", "completed"}:
                return ChatDispatchOutcome("blocked", run_id, getattr(error, "code", "DISPATCH_STOPPED"))
            mark_model_outcome_unknown(session, workspace_id, run_id, reason=(
                "USAGE_EXCEEDS_BOUND" if reason == "USAGE_EXCEEDS_BOUND" else "PROVIDER_OUTCOME_UNKNOWN"))
        return ChatDispatchOutcome("unknown", run_id, reason)
