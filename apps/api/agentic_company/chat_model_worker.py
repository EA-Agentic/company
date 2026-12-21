"""Single-owner model worker for explicitly admitted private conversation turns."""
import logging
import os
import re
import time
from uuid import UUID

from sqlalchemy import select

from agentic_company.advisory_model_bridge import process_advisory_model, recover_advisory_model
from agentic_company.chat_dispatch import dispatch_reserved_chat_run
from agentic_company.conversation_context import ConversationAuthoritySettings
from agentic_company.db import ConversationTurnRow, ModelRunRow, make_session_factory
from agentic_company.model_run_results import stop_chat_dispatch
from agentic_company.model_runs import cancel_unstarted_model_run, mark_model_outcome_unknown
from agentic_company.provider_egress import post_provider_json
from agentic_company.secrets import database_url
from agentic_company.worker_observation import observed_worker

LOG = logging.getLogger("agentic_company.chat_model_worker")
_LOCK_KEY = 68441032019


class ChatModelWorker:
    def __init__(self, url: str, authority: ConversationAuthoritySettings, *, send=post_provider_json):
        authority.validate()
        configured = os.getenv("AGENTIC_COMPANY_OPENAI_SSE_CONNECTION_IDS", "").strip()
        try:
            connection_ids = configured.split(",") if configured else []
            self.sse_connection_ids = frozenset(str(UUID(value.strip())) for value in connection_ids)
        except ValueError:
            raise ValueError("Invalid AGENTIC_COMPANY_OPENAI_SSE_CONNECTION_IDS") from None
        self.engine, self.factory = make_session_factory(url, expected_role=os.getenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE"))
        self.authority = authority
        self.send = send
        self.last_workspace_id = None

    def recover_interrupted(self) -> int:
        """After exclusive ownership, mark old in-flight calls unknown, never replay."""
        recovered = 0
        while True:
            with self.factory.begin() as session:
                rows = session.execute(select(ModelRunRow.workspace_id, ModelRunRow.id)
                    .join(ConversationTurnRow, ConversationTurnRow.run_id == ModelRunRow.id)
                    .where(ModelRunRow.state == "dispatching")
                    .order_by(ModelRunRow.created_at).limit(100)).all()
                for workspace_id, run_id in rows:
                    run = session.get(ModelRunRow, run_id)
                    reason = run.stop_reason if run and run.stop_requested else "TOOL_CONTINUATION_STOPPED"
                    stopped = stop_chat_dispatch(session, workspace_id, run_id, reason=reason)
                    recovered += int(bool(stopped) or mark_model_outcome_unknown(session, workspace_id, run_id))
            if len(rows) < 100:
                return recovered

    def run_once(self) -> bool:
        with self.factory() as session:
            # Single-owner worker: visit eligible workspaces in cyclic key order,
            # preserving FIFO within each workspace. The cursor is a scheduling
            # hint only, not a claim or permission to send; restart is safe.
            query = (select(ModelRunRow.workspace_id, ModelRunRow.id)
                .join(ConversationTurnRow, (ConversationTurnRow.run_id == ModelRunRow.id) &
                      (ConversationTurnRow.workspace_id == ModelRunRow.workspace_id))
                .where(ModelRunRow.state == "queued", ModelRunRow.capacity_revision_id.is_not(None),
                       ConversationTurnRow.state == "queued")
                .order_by(ModelRunRow.workspace_id, ModelRunRow.created_at, ModelRunRow.id).limit(1))
            candidate = None
            if self.last_workspace_id is not None:
                candidate = session.execute(query.where(
                    ModelRunRow.workspace_id > self.last_workspace_id)).first()
            if candidate is None:
                candidate = session.execute(query).first()
        if not candidate:
            return False
        workspace_id, run_id = candidate
        self.last_workspace_id = workspace_id
        try:
            outcome = dispatch_reserved_chat_run(self.factory, self.authority, workspace_id, run_id,
                                                 send=self.send, sse_connection_ids=self.sse_connection_ids)
            reason = outcome.reason if isinstance(outcome.reason, str) and re.fullmatch(
                r"[A-Z][A-Z0-9_]{0,63}", outcome.reason) else "-"
            LOG.info("Chat run %s state %s reason %s HTTP %s", run_id, outcome.state, reason,
                     outcome.http_status if outcome.http_status is not None else "-")
        except Exception:
            LOG.error("Chat run %s could not dispatch; details withheld", run_id)
            try:
                with self.factory.begin() as session:
                    run = session.get(ModelRunRow, run_id)
                    if run and run.workspace_id == workspace_id:
                        if run.state == "queued":
                            cancel_unstarted_model_run(session, workspace_id, run_id)
                        elif run.state == "dispatching":
                            reason = run.stop_reason if run.stop_requested else "TOOL_CONTINUATION_STOPPED"
                            if not stop_chat_dispatch(session, workspace_id, run_id, reason=reason):
                                mark_model_outcome_unknown(session, workspace_id, run_id)
            except Exception:
                LOG.error("Chat run %s recovery requires operator inspection", run_id)
        return True

    def serve(self):
        if self.engine.dialect.name != "postgresql":
            raise RuntimeError("Chat model worker requires PostgreSQL")
        with self.engine.connect() as owner:
            if not owner.exec_driver_sql("SELECT pg_try_advisory_lock(%s)", (_LOCK_KEY,)).scalar():
                raise RuntimeError("Another chat model worker owns dispatch")
            owner.commit()
            try:
                recovered = self.recover_interrupted() + recover_advisory_model(self.factory)
                LOG.info("Chat model worker started; interrupted runs reconciled: %d", recovered)
                while True:
                    chat_worked = self.run_once()
                    try:
                        advisory_worked = process_advisory_model(self.factory, send=self.send,
                                                                secured=self.authority.mode == "oidc")
                    except Exception:
                        LOG.error("Consultation dispatch halted. Reconcile any claimed Run before restarting.")
                        raise
                    if not (chat_worked or advisory_worked):
                        time.sleep(1)
            finally:
                owner.exec_driver_sql("SELECT pg_advisory_unlock(%s)", (_LOCK_KEY,))
                owner.commit()


@observed_worker("chat_model", None)
def main():
    logging.basicConfig(level=logging.INFO)
    os.umask(0o077)
    worker = ChatModelWorker(database_url(), ConversationAuthoritySettings.from_env())
    try:
        worker.serve()
    finally:
        worker.engine.dispose()


if __name__ == "__main__":
    main()
