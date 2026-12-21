"""Fail-closed API identity, workspace authorization, CSRF and security audit."""

from dataclasses import dataclass
import base64
import hashlib
import json
import secrets
import time
from typing import Annotated, Literal
from urllib.parse import urlencode
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import and_, delete, or_, select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from agentic_company.db import WorkspaceRow
from agentic_company.authorized_routes import ROLES, WORKSPACE_ROUTE_POLICY, workspace_route_key
from agentic_company.oidc import InvalidIdentity, OIDCProvider, OIDCUnavailable, SecuritySettings
from agentic_company.oidc_backchannel import PATH as BACKCHANNEL_PATH, login_session_binding, register_backchannel_logout
from agentic_company.security_models import (LoginFlowRow, SecurityAuditRow, SecurityRateRow,
                                      SessionRow, WorkspaceMemberRow)
from agentic_company.security_logging import install_access_log_filter
from agentic_company.managed_identity import (managed_workspace_ids, reconcile_verified_login,
    register_managed_identity_routes, block_managed_membership)
from agentic_company.managed_identity_models import ManagedMembershipRow
from agentic_company.service_identity import authenticate_service_request, register_service_identity_routes
from agentic_company.workspace_invitations import (ACCEPT_ROUTE, invalidate_member_invitations,
    lock_membership_workspace, register_workspace_invitations, require_membership_admin)

SESSION_COOKIE = "__Host-agentic_company_session"
FLOW_COOKIE = "__Host-agentic_company_login"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
PUBLIC_PATHS = {"/api/health", "/api/auth/session", "/api/auth/login", "/api/auth/callback", BACKCHANNEL_PATH}
BROWSER_SESSION_PATHS = {"/api/auth/sessions", "/api/auth/sessions/{session_id}"}
BROWSER_SESSION_PAGE_SIZE = 25
AUDIT_ACTION_PATTERN = r"^[a-z][a-z0-9_]*$"
AUDIT_EXPORT_LIMIT = 500


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def principal_id(issuer: str, subject: str) -> str:
    return digest(issuer + "\0" + subject)


def request_principal(request: Request) -> str:
    if not request.app.state.security.enabled:
        return "local-operator"
    who = getattr(request.state, "principal", None)
    if who is None:
        raise HTTPException(401, "Authentication required")
    return who.id


@dataclass(frozen=True)
class Principal:
    id: str
    subject: str
    display_name: str
    csrf_token: str | None = None
    session_hash: str | None = None


class MemberGrant(BaseModel):
    subject: str = Field(min_length=1, max_length=255)
    role: Literal["viewer", "editor", "reviewer", "admin"]


class AuditExport(BaseModel):
    after: UUID | None = None
    action: str | None = Field(default=None, max_length=32, pattern=AUDIT_ACTION_PATTERN)
    redacted: bool = False


class BrowserSession(BaseModel):
    id: UUID
    created_at: int | None
    expires_at: int


class BrowserSessionPage(BaseModel):
    current: BrowserSession
    other_sessions: list[BrowserSession]
    next_cursor: UUID | None


def allowed(role: str | None, method: str, route: str) -> bool:
    """Intersect the platform route registry with the live workspace role."""
    from agentic_company.company_constitution import POLICY_VERSION, PolicyLayer, evaluate_policy

    key = workspace_route_key(method, route)
    if key not in WORKSPACE_ROUTE_POLICY:
        return False
    action = f"{key[0]} {key[1]}"
    platform = PolicyLayer(
        level="platform", version=POLICY_VERSION,
        allow_actions=frozenset(f"{verb} {path}" for verb, path in WORKSPACE_ROUTE_POLICY),
    )
    workspace = PolicyLayer(
        level="workspace", version="workspace-role-map/v1",
        allow_actions=frozenset(
            f"{verb} {path}" for (verb, path), required in WORKSPACE_ROUTE_POLICY.items()
            if role in ROLES[required]
        ),
    )
    return evaluate_policy((platform, workspace), action).allowed


def serialize_audit_event(row: SecurityAuditRow) -> dict:
    return {
        "id": row.id, "request_id": row.request_id, "principal_id": row.principal_id,
        "target_principal_id": row.target_principal_id, "target_role": row.target_role,
        "bindings": json.loads(row.bindings_json), "action": row.action, "route": row.route,
        "method": row.method, "status_code": row.status_code, "created_at": row.created_at,
    }


def workspace_audit_query(workspace_id: str, action: str | None = None):
    query = select(SecurityAuditRow).where(SecurityAuditRow.workspace_id == workspace_id)
    if action is not None:
        query = query.where(SecurityAuditRow.action == action)
    return query.order_by(SecurityAuditRow.created_at.desc(), SecurityAuditRow.id)


def audit_page_after(session, scoped, after):
    if after is not None:
        anchor = session.scalar(scoped.where(SecurityAuditRow.id == str(after)))
        if anchor is None:
            raise HTTPException(422, "Invalid audit cursor for this workspace and filter")
        scoped = scoped.where(or_(SecurityAuditRow.created_at < anchor.created_at, and_(
            SecurityAuditRow.created_at == anchor.created_at, SecurityAuditRow.id > anchor.id,
        )))
    return scoped


class Security:
    def __init__(self, settings: SecuritySettings, factory, *, transport=None):
        settings.validate()
        self.settings, self.factory = settings, factory
        self.provider = OIDCProvider(settings, transport=transport) if settings.mode == "oidc" else None
        if self.enabled:
            install_access_log_filter()

    @property
    def enabled(self) -> bool:
        return self.settings.mode == "oidc"

    def is_platform_admin(self, who: Principal) -> bool:
        return who.subject in self.settings.admin_subjects

    def audit(self, request: Request, action: str, status_code: int, *, target_id=None, target_role=None) -> None:
        who = getattr(request.state, "principal", None)
        route = getattr(request.scope.get("route"), "path", "/api/auth")
        bindings = {}
        for name, value in request.path_params.items():
            if name.endswith("_id") or name in {"wid", "mid", "tid", "rid", "pid", "oid", "cid"}:
                try:
                    bindings[name] = str(UUID(str(value)))
                except ValueError:
                    pass
        workspace_id = getattr(request.state, "audit_workspace_id", None) or bindings.get("workspace_id") or bindings.get("wid")
        try:
            with self.factory() as session:
                session.add(SecurityAuditRow(
                    request_id=getattr(request.state, "request_id", str(uuid4())),
                    principal_id=who.id if who else None,
                    target_principal_id=target_id, target_role=target_role,
                    workspace_id=workspace_id, bindings_json=json.dumps(bindings, sort_keys=True),
                    action=action, route=route[:240], method=request.method,
                    status_code=status_code, created_at=int(time.time()),
                ))
                session.commit()
        except SQLAlchemyError:
            raise HTTPException(503, "Security audit unavailable") from None

    def rate_limit(self, identity: str, scope: str, limit: int) -> None:
        bucket = int(time.time()) // 60
        key = digest(identity + "\0" + scope + "\0" + str(bucket))
        try:
            with self.factory() as session:
                count = session.scalar(update(SecurityRateRow).where(SecurityRateRow.key == key)
                                       .values(count=SecurityRateRow.count + 1).returning(SecurityRateRow.count))
                if count is None:
                    session.add(SecurityRateRow(key=key, bucket=bucket, count=1))
                    try:
                        session.commit()
                        count = 1
                    except IntegrityError:
                        session.rollback()
                        count = session.scalar(update(SecurityRateRow).where(SecurityRateRow.key == key)
                                               .values(count=SecurityRateRow.count + 1).returning(SecurityRateRow.count))
                session.execute(delete(SecurityRateRow).where(SecurityRateRow.bucket < bucket - 2))
                session.commit()
            if count is None or count > limit:
                raise HTTPException(429, "Request rate exceeded", headers={"Retry-After": "60"})
        except SQLAlchemyError:
            raise HTTPException(503, "Security storage unavailable") from None

    def resolve(self, request: Request) -> Principal | None:
        header = request.headers.get("authorization")
        raw_session = request.cookies.get(SESSION_COOKIE)
        if header and raw_session:
            raise HTTPException(401, "Use one authentication method")
        if header:
            scheme, separator, token = header.partition(" ")
            if scheme.lower() != "bearer" or not separator or not token:
                raise HTTPException(401, "Invalid credentials")
            try:
                claims = self.provider.verify(token, audience=self.settings.audience)
            except OIDCUnavailable:
                raise HTTPException(503, "Identity provider unavailable") from None
            except InvalidIdentity:
                raise HTTPException(401, "Invalid credentials", headers={"WWW-Authenticate": "Bearer"}) from None
            if (claims.get("agentic_principal_type") == "service" or
                    (self.settings.service_audience and claims.get("azp") != self.settings.client_id)):
                raise HTTPException(401, "Human API requires a human-client token")
            return Principal(principal_id(self.settings.issuer, claims["sub"]), claims["sub"],
                             str(claims.get("name", claims["sub"]))[:120])
        if raw_session:
            if len(raw_session) > 128:
                raise HTTPException(401, "Invalid session")
            with self.factory() as session:
                row = session.get(SessionRow, digest(raw_session))
                if (not row or row.expires_at <= int(time.time()) or row.issuer != self.settings.issuer or
                        (self.settings.backchannel_logout and
                         (row.provider_sid_sha256 is None or row.identity_issued_at is None))):
                    raise HTTPException(401, "Session expired")
                return Principal(principal_id(row.issuer, row.subject), row.subject, row.display_name,
                                 row.csrf_token, row.token_hash)
        return None

    def check_csrf(self, request: Request, who: Principal) -> None:
        if request.method in SAFE_METHODS or who.session_hash is None:
            return
        token = request.headers.get("x-csrf-token", "")
        if (request.headers.get("origin") != self.settings.public_url or not token
                or len(token) > 128 or not token.isascii()
                or not secrets.compare_digest(token, who.csrf_token)):
            raise HTTPException(403, "Invalid CSRF token or origin")

    def role_source(self, workspace_id: str, who: Principal) -> tuple[str | None, str | None]:
        if self.is_platform_admin(who):
            return "admin", "platform"
        with self.factory() as session:
            member = session.get(WorkspaceMemberRow, (workspace_id, who.id))
            if member:
                return member.role, "manual"
            if who.session_hash and session.scalar(managed_workspace_ids(self.settings.issuer, who).where(
                    WorkspaceRow.id == workspace_id)):
                return "viewer", "managed"
        return None, None

    def role(self, workspace_id: str, who: Principal) -> str | None:
        return self.role_source(workspace_id, who)[0]

    def authorize(self, request: Request) -> None:
        # Only this exact POST is authenticated by the signed event ingress itself.
        if request.method == "POST" and request.scope["route"].path == "/api/routine-events/{source}":
            return
        from agentic_company.m6_mcp_oauth import METADATA_ROUTES, add_discovery_challenge
        if request.method == "GET" and request.scope["route"].path in METADATA_ROUTES:
            return
        if request.scope["route"].path.startswith("/api/service/"):
            try:
                who = authenticate_service_request(self, request)
            except HTTPException as exc:
                add_discovery_challenge(self, request, exc)
                raise
            self.rate_limit(who.id, "service-read", 120)
            request.state.service_principal = who
            return
        if not self.enabled:
            route = request.scope["route"].path
            if route.startswith("/api/workspaces/") and not allowed("admin", request.method, route):
                raise HTTPException(403, "No access policy for this resource")
            return
        if request.url.path in PUBLIC_PATHS:
            return
        try:
            who = self.resolve(request)
            if who is None:
                raise HTTPException(401, "Authentication required", headers={"WWW-Authenticate": "Bearer"})
            request.state.principal = who
            self.rate_limit(who.id, "read" if request.method in SAFE_METHODS else "write",
                            600 if request.method in SAFE_METHODS else 60)
            self.check_csrf(request, who)
            route = request.scope["route"].path
            wid = request.path_params.get("workspace_id") or request.path_params.get("wid")
            if wid:
                role, source = self.role_source(wid, who)
                if (source == "managed" and request.method != "GET") or not allowed(role, request.method, route):
                    raise HTTPException(403, "Workspace permission denied")
                if source == "managed":
                    request.state.managed_read_scope = (str(wid), route, who.id, who.session_hash)
            elif route == "/api/workspaces":
                if request.method not in SAFE_METHODS and not self.is_platform_admin(who):
                    raise HTTPException(403, "Platform administrator required")
            elif route in BROWSER_SESSION_PATHS:
                if who.session_hash is None:
                    raise HTTPException(403, "Browser sign-in required")
            elif route == ACCEPT_ROUTE and request.method == "POST":
                # Nonmembers may redeem only their exact authenticated invitation.
                pass
            elif route not in {"/api/blueprints", "/api/auth/logout"}:
                raise HTTPException(403, "No access policy for this resource")
            if request.method not in SAFE_METHODS:
                self.audit(request, "authorized_mutation", 0)
                request.state.security_mutation = True
        except SQLAlchemyError:
            raise HTTPException(503, "Security storage unavailable") from None
        except HTTPException as exc:
            self.audit(request, "access_denied", exc.status_code)
            raise

    def check_managed_read_delivery(self, request: Request) -> None:
        """Reauthorize the exact managed browser lease at the response boundary.

        Admission alone is not sufficient for a slow response. A changed
        membership source also requires a fresh request, rather than inheriting
        another grant midway through delivery.
        """
        scope = getattr(request.state, "managed_read_scope", None)
        if scope is None:
            return
        wid, route, pid, session_hash = scope
        try:
            who = self.resolve(request)
            if who is None or who.id != pid or who.session_hash != session_hash:
                raise HTTPException(401, "Session expired")
            role, source = self.role_source(wid, who)
            if source != "managed" or request.method != "GET" or not allowed(role, "GET", route):
                raise HTTPException(403, "Managed access changed; refresh access")
        except SQLAlchemyError:
            raise HTTPException(503, "Security storage unavailable") from None

    def visible_workspaces(self, statement, who: Principal | None):
        if not self.enabled or self.is_platform_admin(who):
            return statement
        manual = select(WorkspaceMemberRow.workspace_id).where(WorkspaceMemberRow.principal_id == who.id)
        managed = managed_workspace_ids(self.settings.issuer, who)
        return statement.where(or_(WorkspaceRow.id.in_(manual), WorkspaceRow.id.in_(managed)))

    def authorize_git_profile(self, request: Request, profile: str | None) -> None:
        # Profiles are host/path scoped, not workspace scoped. Only the global
        # administrator may use them until explicit credential grants exist.
        if self.enabled and profile and not self.is_platform_admin(request.state.principal):
            self.audit(request, "credential_profile_denied", 403)
            raise HTTPException(403, "Private Git credential profiles require a platform administrator")

    def active_browser_session_scope(self, request: Request):
        if not self.enabled:
            raise HTTPException(404, "Browser sessions are available in OIDC mode")
        who = request.state.principal
        return (
            SessionRow.issuer == self.settings.issuer,
            SessionRow.subject == who.subject,
            SessionRow.expires_at > int(time.time()),
        )

    def register(self, app: FastAPI) -> None:
        register_workspace_invitations(app, self)
        from agentic_company.identity_mapping_preview import register_identity_mapping_preview
        register_identity_mapping_preview(app)
        register_managed_identity_routes(app, self)
        register_service_identity_routes(app, self)
        from agentic_company.m6_service_mcp import register_service_mcp_routes
        register_service_mcp_routes(app, self)
        from agentic_company.m6_a2a_server import register_service_a2a_routes
        register_service_a2a_routes(app, self)
        from agentic_company.m6_virtual_mcp import register_virtual_mcp_routes
        register_virtual_mcp_routes(app, self)
        from agentic_company.m6_mcp_oauth import register_mcp_discovery
        register_mcp_discovery(app, self)
        register_backchannel_logout(app, self)

        @app.middleware("http")
        async def security_headers(request, call_next):
            from time import perf_counter_ns
            from agentic_company.telemetry import observe_http
            started_ns = perf_counter_ns()
            request.state.request_id = str(uuid4())
            try:
                response = await call_next(request)
                if self.enabled and getattr(request.state, "security_mutation", False):
                    await run_in_threadpool(self.audit, request, "mutation_response", response.status_code)
            except HTTPException:
                response = JSONResponse({"detail": "Security audit unavailable"}, status_code=503)
            if getattr(request.state, "managed_read_scope", None) is not None and response.status_code < 400:
                try:
                    await run_in_threadpool(self.check_managed_read_delivery, request)
                except HTTPException as exc:
                    response = JSONResponse({"detail": exc.detail}, status_code=exc.status_code)
                else:
                    # BaseHTTPMiddleware returns a streaming response even for
                    # ordinary JSON. Recheck each outgoing chunk; never resume
                    # or replay a body after a lease expires or is revoked.
                    iterator = getattr(response, "body_iterator", None)
                    if iterator is not None:
                        async def guarded_body():
                            try:
                                async for chunk in iterator:
                                    try:
                                        await run_in_threadpool(self.check_managed_read_delivery, request)
                                    except HTTPException:
                                        # Headers may already have been sent.
                                        # Terminate delivery, not a second response.
                                        return
                                    yield chunk
                            finally:
                                close = getattr(iterator, "aclose", None)
                                if close is not None:
                                    await close()
                        response.body_iterator = guarded_body()
            response.headers["X-Request-ID"] = request.state.request_id
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["Referrer-Policy"] = "no-referrer"
            if self.enabled:
                response.headers["Cache-Control"] = "no-store"
                response.headers["Strict-Transport-Security"] = "max-age=31536000"
            observe_http(request, response.status_code, started_ns)
            return response

        @app.get("/api/auth/session")
        def auth_session(request: Request):
            if not self.enabled:
                return {"mode": "local", "authenticated": True, "platform_admin": True,
                        "display_name": "Local operator", "csrf_token": None}
            try:
                who = self.resolve(request)
            except HTTPException as exc:
                if exc.status_code != 401 or request.headers.get("authorization"):
                    raise
                response = JSONResponse({"mode": "oidc", "authenticated": False,
                                         "login_url": "/api/auth/login"})
                response.delete_cookie(SESSION_COOKIE, secure=True, httponly=True, samesite="lax")
                return response
            if who is None:
                return {"mode": "oidc", "authenticated": False, "login_url": "/api/auth/login"}
            return {"mode": "oidc", "authenticated": True, "platform_admin": self.is_platform_admin(who),
                    "display_name": who.display_name, "csrf_token": who.csrf_token, "identity_id": who.id}

        @app.get("/api/auth/login")
        def login(request: Request):
            if not self.enabled:
                raise HTTPException(404, "OIDC is not configured")
            self.rate_limit(request.client.host, "login", 10)
            try:
                endpoint = self.provider.metadata()["authorization_endpoint"]
            except OIDCUnavailable:
                raise HTTPException(503, "Identity provider unavailable") from None
            state, browser, nonce, verifier = (secrets.token_urlsafe(32) for _ in range(4))
            now = int(time.time())
            with self.factory() as session:
                session.execute(delete(LoginFlowRow).where(LoginFlowRow.expires_at <= now))
                session.execute(delete(SessionRow).where(SessionRow.expires_at <= now))
                session.add(LoginFlowRow(state_hash=digest(state), browser_hash=digest(browser),
                                         nonce=nonce, verifier=verifier, expires_at=now + 300))
                session.commit()
            challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
            query = urlencode({"client_id": self.settings.client_id, "response_type": "code",
                               "scope": "openid profile", "state": state, "nonce": nonce,
                               "redirect_uri": self.settings.public_url + "/api/auth/callback",
                               "code_challenge": challenge, "code_challenge_method": "S256"})
            self.audit(request, "login_started", 302)
            response = RedirectResponse(endpoint + "?" + query, status_code=302)
            response.set_cookie(FLOW_COOKIE, browser, max_age=300, httponly=True,
                                secure=True, samesite="lax", path="/")
            return response

        @app.get("/api/auth/callback")
        def callback(request: Request, state: str = "", code: str = ""):
            if not self.enabled:
                raise HTTPException(404, "OIDC is not configured")
            self.rate_limit(request.client.host, "callback", 30)
            browser = request.cookies.get(FLOW_COOKIE, "")
            if not state or len(state) > 128 or not code or len(code) > 4096 or not browser or len(browser) > 128:
                raise HTTPException(400, "Invalid login callback")
            with self.factory() as session:
                flow = session.scalar(delete(LoginFlowRow).where(
                    LoginFlowRow.state_hash == digest(state), LoginFlowRow.browser_hash == digest(browser),
                    LoginFlowRow.expires_at > int(time.time())).returning(LoginFlowRow))
                session.commit()
            if flow is None:
                raise HTTPException(400, "Login state expired or already used")
            try:
                tokens = self.provider.exchange(code, flow.verifier)
                claims = self.provider.verify(tokens.get("id_token", ""), audience=self.settings.client_id,
                                              nonce=flow.nonce)
                if claims.get("agentic_principal_type") == "service":
                    raise InvalidIdentity()
            except OIDCUnavailable:
                self.audit(request, "login_failed", 503)
                raise HTTPException(503, "Identity provider unavailable") from None
            except InvalidIdentity:
                self.audit(request, "login_failed", 401)
                raise HTTPException(401, "Invalid identity response") from None
            token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
            now = int(time.time())
            expires = min(now + self.settings.session_seconds, int(claims["exp"]))
            if expires <= now:
                raise HTTPException(401, "Expired identity response")
            name = str(claims.get("name", claims["sub"]))[:120]
            with self.factory() as session:
                sid_hash, issued_at = login_session_binding(session, self.settings, claims)
                previous = request.cookies.get(SESSION_COOKIE)
                if previous:
                    session.execute(delete(SessionRow).where(SessionRow.token_hash == digest(previous)))
                session.add(SessionRow(token_hash=digest(token), issuer=self.settings.issuer,
                                       subject=claims["sub"], display_name=name, csrf_token=csrf,
                                       created_at=now, expires_at=expires,
                                       provider_sid_sha256=sid_hash, identity_issued_at=issued_at))
                reconcile_verified_login(session, self.settings.issuer,
                    principal_id(self.settings.issuer, claims["sub"]), digest(token), claims, now)
                session.commit()
            request.state.principal = Principal(principal_id(self.settings.issuer, claims["sub"]), claims["sub"], name)
            self.audit(request, "login_succeeded", 302)
            response = RedirectResponse(self.settings.public_url + "/", status_code=302)
            response.delete_cookie(FLOW_COOKIE, secure=True, httponly=True, samesite="lax")
            response.set_cookie(SESSION_COOKIE, token, max_age=expires - now, httponly=True,
                                secure=True, samesite="lax", path="/")
            return response

        @app.post("/api/auth/logout", status_code=204)
        def logout(request: Request):
            if self.enabled:
                who = request.state.principal
                if who.session_hash:
                    with self.factory() as session:
                        session.execute(delete(SessionRow).where(SessionRow.token_hash == who.session_hash))
                        session.commit()
            from fastapi import Response
            response = Response(status_code=204)
            response.delete_cookie(SESSION_COOKIE, secure=True, httponly=True, samesite="lax")
            return response

        @app.get("/api/auth/sessions")
        def browser_sessions(request: Request, after: UUID | None = None) -> BrowserSessionPage:
            scope = self.active_browser_session_scope(request)
            current_hash = request.state.principal.session_hash
            records = select(
                SessionRow.public_id.label("id"), SessionRow.created_at, SessionRow.expires_at,
            ).where(*scope)
            with self.factory() as session:
                current = session.execute(records.where(SessionRow.token_hash == current_hash)).mappings().one_or_none()
                if current is None:
                    raise HTTPException(401, "Session expired")
                others = records.where(SessionRow.token_hash != current_hash)
                if after is not None:
                    others = others.where(SessionRow.public_id > str(after))
                rows = session.execute(
                    others.order_by(SessionRow.public_id).limit(BROWSER_SESSION_PAGE_SIZE + 1),
                ).mappings().all()
            page = rows[:BROWSER_SESSION_PAGE_SIZE]
            return BrowserSessionPage(
                current=BrowserSession.model_validate(current),
                other_sessions=[BrowserSession.model_validate(row) for row in page],
                next_cursor=page[-1]["id"] if len(rows) > BROWSER_SESSION_PAGE_SIZE else None,
            )

        @app.delete("/api/auth/sessions/{session_id}", status_code=204)
        def revoke_browser_session(session_id: UUID, request: Request) -> None:
            scope = self.active_browser_session_scope(request)
            current_hash = request.state.principal.session_hash
            with self.factory() as session:
                target = (*scope, SessionRow.public_id == str(session_id))
                if session.scalar(select(SessionRow.public_id).where(*target, SessionRow.token_hash == current_hash)):
                    raise HTTPException(409, "Sign out to revoke the current session")
                session.execute(delete(SessionRow).where(*target, SessionRow.token_hash != current_hash))
                session.commit()

        @app.get("/api/workspaces/{workspace_id}/capabilities")
        def capabilities(workspace_id: str, request: Request):
            with self.factory() as session:
                if session.get(WorkspaceRow, workspace_id) is None:
                    raise HTTPException(404, "Workspace not found")
            role, source = self.role_source(workspace_id, request.state.principal) if self.enabled else ("admin", "local")
            operations = [{"method": method, "route": route.path} for route in app.routes
                if getattr(route, "path", "").startswith(("/api/workspaces/{workspace_id}", "/api/workspaces/{wid}"))
                for method in sorted(getattr(route, "methods", set())) if allowed(role, method, route.path)
                and (source != "managed" or method == "GET")]
            freshness = None
            if source == "managed":
                now = int(time.time())
                with self.factory() as session:
                    expiry = session.scalar(managed_workspace_ids(self.settings.issuer, request.state.principal, now)
                        .where(WorkspaceRow.id == workspace_id)
                        .with_only_columns(ManagedMembershipRow.expires_at, maintain_column_froms=True))
                if expiry is None or expiry <= now:
                    raise HTTPException(403, "Managed access expired; sign in again")
                freshness = expiry - now
            return {"mode": self.settings.mode, "role": role, "role_source": source, "managed_fresh_for": freshness, "operations": operations,
                "edit": allowed(role, "POST", "/api/workspaces/{workspace_id}/missions"),
                "review": allowed(role, "POST", "/api/workspaces/{workspace_id}/missions/{mission_id}/approve"),
                "manage": allowed(role, "POST", "/api/workspaces/{workspace_id}/organization/agents")}

        @app.get("/api/workspaces/{workspace_id}/members")
        def list_members(workspace_id: str):
            with self.factory() as session:
                return [{"principal_id": r.principal_id, "subject": r.subject, "role": r.role}
                        for r in session.scalars(select(WorkspaceMemberRow).where(
                            WorkspaceMemberRow.workspace_id == workspace_id))]

        @app.put("/api/workspaces/{workspace_id}/members")
        def grant_member(workspace_id: str, payload: MemberGrant, request: Request):
            if not self.enabled:
                raise HTTPException(409, "Workspace permissions require OIDC mode")
            pid = principal_id(self.settings.issuer, payload.subject)
            self.audit(request, "membership_grant", 0, target_id=pid, target_role=payload.role)
            with self.factory() as session:
                lock_membership_workspace(session, workspace_id)
                require_membership_admin(session, self, workspace_id, request)
                row = session.get(WorkspaceMemberRow, (workspace_id, pid))
                if row:
                    row.role = payload.role
                else:
                    session.add(WorkspaceMemberRow(workspace_id=workspace_id, principal_id=pid,
                                                   subject=payload.subject, role=payload.role))
                invalidate_member_invitations(session, workspace_id, pid, issuer=payload.role != "admin")
                session.commit()
            return {"principal_id": pid, "role": payload.role}

        @app.delete("/api/workspaces/{workspace_id}/members/{member_id}", status_code=204)
        def revoke_member(workspace_id: str, member_id: str, request: Request):
            if not self.enabled:
                raise HTTPException(409, "Workspace permissions require OIDC mode")
            if len(member_id) != 64 or any(c not in "0123456789abcdef" for c in member_id):
                raise HTTPException(422, "Invalid member ID")
            self.audit(request, "membership_revoke", 0, target_id=member_id)
            with self.factory() as session:
                lock_membership_workspace(session, workspace_id, active=False)
                require_membership_admin(session, self, workspace_id, request)
                invalidate_member_invitations(session, workspace_id, member_id, issuer=True)
                block_managed_membership(session, workspace_id, member_id, request.state.principal.id)
                session.execute(delete(WorkspaceMemberRow).where(
                    WorkspaceMemberRow.workspace_id == workspace_id, WorkspaceMemberRow.principal_id == member_id))
                session.commit()

        @app.get("/api/workspaces/{workspace_id}/security-audit")
        def audit_events(workspace_id: str):
            with self.factory() as session:
                rows = session.scalars(workspace_audit_query(workspace_id).limit(200))
                return [serialize_audit_event(row) for row in rows]

        @app.get("/api/workspaces/{workspace_id}/security-audit/events")
        def paginated_audit_events(
            workspace_id: str,
            limit: Annotated[int, Query(ge=1, le=100)] = 50,
            after: UUID | None = None,
            action: Annotated[str | None, Query(max_length=32, pattern=AUDIT_ACTION_PATTERN)] = None,
        ):
            if not self.enabled:
                raise HTTPException(409, "Security audit history requires OIDC mode")
            scoped = workspace_audit_query(workspace_id, action)
            with self.factory() as session:
                scoped = audit_page_after(session, scoped, after)
                rows = session.scalars(scoped.limit(limit + 1)).all()
                return {
                    "items": [serialize_audit_event(row) for row in rows[:limit]],
                    "next_cursor": rows[limit - 1].id if len(rows) > limit else None,
                }

        @app.post("/api/workspaces/{workspace_id}/security-audit/export")
        def export_audit_events(workspace_id: str, payload: AuditExport, request: Request):
            if not self.enabled:
                raise HTTPException(409, "Security audit export requires OIDC mode")
            with self.factory() as session:
                if session.get(WorkspaceRow, workspace_id) is None:
                    raise HTTPException(404, "Workspace not found")
                query = audit_page_after(session, workspace_audit_query(workspace_id, payload.action), payload.after)
                rows = session.scalars(query.limit(AUDIT_EXPORT_LIMIT + 1)).all()
                if payload.redacted:
                    from agentic_company.audit_sink import redacted_event
                    items = [redacted_event(row) for row in rows[:AUDIT_EXPORT_LIMIT]]
                else:
                    items = [serialize_audit_event(row) for row in rows[:AUDIT_EXPORT_LIMIT]]
            self.audit(request, "audit_export", 200)
            result = {
                "workspace_id": workspace_id,
                "request_id": request.state.request_id,
                "exported_at": int(time.time()),
                "action": payload.action,
                "limit": AUDIT_EXPORT_LIMIT,
                "truncated": len(rows) > AUDIT_EXPORT_LIMIT,
                "items": items,
            }
            if payload.redacted:
                from agentic_company.audit_sink import seal_export
                # Bind the actual requested continuation and its result to the
                # same immutable envelope as the events. Historical v1 pages
                # remain verifiable by the local sink.
                return seal_export({
                    **result,
                    "after": str(payload.after) if payload.after is not None else None,
                    "next_cursor": items[-1]["id"] if result["truncated"] else None,
                }, cursor_bound=True)
            return result
