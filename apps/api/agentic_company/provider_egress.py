"""Bounded public HTTPS transport for providers and approved reads.

It resolves all addresses, rejects mixed/private DNS answers, pins the selected
address for TLS, disables proxies and redirects, and never retries a request.
"""
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
import http.client
import ipaddress
import json
import logging
import math
import socket
import ssl
from threading import BoundedSemaphore, Timer
from time import monotonic
from urllib.parse import urlsplit

from agentic_company.model_connections import validate_url
from agentic_company.provider_sse import parse_completion_stream

_DNS_POOL = ThreadPoolExecutor(max_workers=4, thread_name_prefix="agentic-company-provider-dns")
_DNS_CAPACITY = BoundedSemaphore(4)
_MAX_DNS_WAIT_SECONDS = 12
_MAX_REQUEST = 1_000_000
_MAX_RESPONSE = 2_000_000
_LOG = logging.getLogger(__name__)
_TRANSLATION_NETWORKS = tuple(ipaddress.ip_network(network) for network in (
    "64:ff9b::/96", "64:ff9b:1::/48", "2002::/16", "2001::/32", "192.88.99.0/24"))


class ProviderEgressError(Exception):
    def __init__(self, code: str, *, outcome_unknown: bool = False, http_status: int | None = None,
                 response_diagnostic: str | None = None):
        self.code = code
        self.outcome_unknown = outcome_unknown
        self.http_status = http_status
        self.response_diagnostic = response_diagnostic
        super().__init__(code)


def _resolve(host: str, timeout: float) -> list[tuple[int, str]]:
    if not _DNS_CAPACITY.acquire(blocking=False):
        raise ProviderEgressError("DNS_CAPACITY_EXCEEDED")
    try:
        future = _DNS_POOL.submit(socket.getaddrinfo, host, 443, socket.AF_UNSPEC, socket.SOCK_STREAM)
    except BaseException:
        _DNS_CAPACITY.release()
        raise
    future.add_done_callback(lambda _: _DNS_CAPACITY.release())
    try:
        records = future.result(timeout=timeout)
    except FutureTimeout:
        raise ProviderEgressError("DNS_TIMEOUT") from None
    except (socket.gaierror, OSError):
        raise ProviderEgressError("DNS_FAILED") from None
    if len(records) > 128:
        raise ProviderEgressError("DNS_TOO_MANY_ADDRESSES")
    addresses = []
    for family, _, _, _, sockaddr in records:
        if family not in (socket.AF_INET, socket.AF_INET6):
            raise ProviderEgressError("DNS_ADDRESS_INVALID")
        if "%" in sockaddr[0] or (family == socket.AF_INET6 and len(sockaddr) > 3 and sockaddr[3] != 0):
            raise ProviderEgressError("DNS_ADDRESS_BLOCKED")
        try:
            address = ipaddress.ip_address(sockaddr[0])
        except ValueError:
            raise ProviderEgressError("DNS_ADDRESS_INVALID") from None
        if (not address.is_global or address.is_multicast or address.is_reserved or
                address.is_link_local or address.is_loopback or address.is_unspecified or
                getattr(address, "is_site_local", False) or getattr(address, "ipv4_mapped", None) is not None or
                any(address.version == network.version and address in network for network in _TRANSLATION_NETWORKS) or
                (family == socket.AF_INET and address.version != 4) or
                (family == socket.AF_INET6 and address.version != 6)):
            raise ProviderEgressError("DNS_ADDRESS_BLOCKED")
        entry = (family, str(address))
        if entry not in addresses:
            addresses.append(entry)
    if not addresses:
        raise ProviderEgressError("DNS_FAILED")
    return addresses


def post_provider_json(base_url: str, api_key: str, payload: dict, *, timeout_seconds: int,
                       image_input: bool = False, allow_sse_response: bool = False) -> dict:
    """Make one chat-completions request. Exceptions never include credential/body.

    outcome_unknown indicates that the request may have been sent; callers must
    reconcile rather than retry it.
    """
    return _request_provider_json(base_url, api_key, payload, 'POST', '/chat/completions', timeout_seconds,
                                  max_request_bytes=6 * 1024 * 1024 if image_input else _MAX_REQUEST,
                                  allow_sse_response=allow_sse_response and isinstance(payload, dict)
                                  and payload.get("stream") is False)


def get_provider_models_json(base_url: str, api_key: str, *, timeout_seconds: int = 10) -> dict:
    """Perform one explicit read-only model listing without redirects or retries."""
    return _request_provider_json(base_url, api_key, None, 'GET', '/models', timeout_seconds)


def read_public_https(url: str, *, timeout_seconds: int = 5) -> tuple[bytes, str]:
    """Transport for a previously approved exact URL, with no credentials."""
    try:
        validate_url(url)
        parts = urlsplit(url)
        hostname = parts.hostname.encode("idna").decode("ascii")
        if parts.path.startswith("//") or not (parts.path or "/").isascii():
            raise ValueError("Invalid request target")
    except (AttributeError, UnicodeError, ValueError):
        raise ProviderEgressError("REQUEST_INVALID") from None
    return _request_https(hostname, parts.path or "/", "GET", None, {
        "Accept": "text/plain, text/markdown, text/html, text/csv",
        "Accept-Encoding": "identity",
    }, timeout_seconds, 64 * 1024, frozenset({
        "text/plain", "text/markdown", "text/html", "text/csv",
    }))


class _InvalidProviderJson(ValueError):
    """Fixed diagnostic codes only; never carry provider-controlled content."""


def _unique_provider_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise _InvalidProviderJson("duplicate_member")
        result[key] = value
    return result


def _finite_provider_number(value):
    number = float(value)
    if not math.isfinite(number):
        raise _InvalidProviderJson("nonfinite_number")
    return number


def _invalid_provider_constant(_value):
    raise _InvalidProviderJson("nonfinite_number")


def _media_class(content_type):
    """Classify a header without recording the header or arbitrary string."""
    value = (content_type or "").split(";", 1)[0].strip().lower()
    if not value:
        return "missing"
    if value == "application/json" or value.endswith("+json"):
        return "json"
    if value == "text/event-stream":
        return "event_stream"
    if value == "text/html":
        return "html"
    if value == "text/plain":
        return "plain_text"
    return "other"


def _invalid_json_response(method, metadata, size, diagnostic):
    status = metadata.get("status")
    if type(status) is not int or not 100 <= status <= 599:
        status = None
    media = metadata.get("media_class", "missing")
    if media not in {"missing", "json", "event_stream", "html", "plain_text", "other"}:
        media = "other"
    # Local operator diagnostics, not provider evidence or permission to retry.
    # No URL, model, key, response text, header values, or upstream identifier.
    _LOG.warning("Provider JSON rejected: method=%s status=%s media=%s bytes=%d reason=%s",
                 method, status, media, size, diagnostic)
    return ProviderEgressError("RESPONSE_INVALID", outcome_unknown=True, http_status=status,
                               response_diagnostic=diagnostic)


def _load_provider_json(data):
    return json.loads(data, object_pairs_hook=_unique_provider_object,
                      parse_constant=_invalid_provider_constant, parse_float=_finite_provider_number)


def _request_provider_json(base_url: str, api_key: str, payload: dict | None,
                           method: str, suffix: str, timeout_seconds: int, *,
                           max_request_bytes: int = _MAX_REQUEST, allow_sse_response: bool = False) -> dict:
    if type(timeout_seconds) is not int or not 5 <= timeout_seconds <= 300:
        raise ProviderEgressError("INVALID_TIMEOUT")
    try:
        endpoint = validate_url(base_url)
        if endpoint != base_url:
            raise ValueError("Noncanonical endpoint")
        parts = urlsplit(endpoint)
        hostname = parts.hostname
        if not hostname:
            raise ValueError("Missing host")
        hostname = hostname.encode("idna").decode("ascii")
        body = None if payload is None else json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
        if not isinstance(api_key, str) or not api_key or any(ord(c) < 33 or ord(c) > 126 for c in api_key):
            raise ValueError("Invalid key")
        if body is not None and len(body) > max_request_bytes:
            raise ValueError("Request too large")
    except (ValueError, UnicodeError, TypeError, OverflowError):
        raise ProviderEgressError("REQUEST_INVALID") from None
    deadline = monotonic() + timeout_seconds
    metadata = {}
    data, _ = _request_https(hostname, (parts.path or "") + suffix, method, body, {
        "Authorization": "Bearer " + api_key, "Content-Type": "application/json",
        "Accept": "application/json", "Accept-Encoding": "identity",
    }, timeout_seconds, _MAX_RESPONSE, metadata=metadata)
    media = metadata.get("media_class", "missing")
    if media == "event_stream" and allow_sse_response:
        def check_deadline():
            if monotonic() >= deadline:
                raise ProviderEgressError("PROVIDER_TIMEOUT", outcome_unknown=True)
        try:
            return parse_completion_stream(data, _load_provider_json, check_deadline)
        except (ValueError, RecursionError, OverflowError):
            raise _invalid_json_response(method, metadata, len(data), "invalid_event_stream") from None
    try:
        result = _load_provider_json(data)
    except _InvalidProviderJson as exc:
        raise _invalid_json_response(method, metadata, len(data), str(exc)) from None
    except UnicodeError:
        raise _invalid_json_response(method, metadata, len(data), "invalid_encoding") from None
    except (ValueError, RecursionError, OverflowError):
        raise _invalid_json_response(method, metadata, len(data), "invalid_json" if data else "empty_body") from None
    if media not in {"json", "missing"}:
        raise _invalid_json_response(method, metadata, len(data), "unexpected_media")
    if not isinstance(result, dict):
        raise _invalid_json_response(method, metadata, len(data), "non_object")
    return result


def _request_https(hostname: str, path: str, method: str, body: bytes | None, headers: dict[str, str],
                   timeout_seconds: int, max_response: int,
                   accepted_types: frozenset[str] | None = None, *, metadata: dict | None = None) -> tuple[bytes, str]:
    if type(timeout_seconds) is not int or not 5 <= timeout_seconds <= 300:
        raise ProviderEgressError("INVALID_TIMEOUT")
    deadline = monotonic() + timeout_seconds
    addresses = _resolve(hostname, min(_MAX_DNS_WAIT_SECONDS, timeout_seconds))
    if monotonic() >= deadline:
        raise ProviderEgressError("PROVIDER_TIMEOUT")
    family, ip = addresses[0]
    raw = None
    wrapped = None
    connection = None
    watchdog = None
    sent = False
    try:
        raw = socket.socket(family, socket.SOCK_STREAM)
        raw.settimeout(max(0.001, deadline - monotonic()))
        raw.connect((ip, 443))
        if monotonic() >= deadline:
            raise ProviderEgressError("PROVIDER_TIMEOUT")
        raw.settimeout(max(0.001, deadline - monotonic()))
        context = ssl.create_default_context()
        wrapped = context.wrap_socket(raw, server_hostname=hostname)
        raw = None
        if monotonic() >= deadline:
            raise ProviderEgressError("PROVIDER_TIMEOUT")
        connection = http.client.HTTPSConnection(hostname, 443, timeout=max(0.001, deadline - monotonic()))
        connection.sock = wrapped
        def stop_at_deadline():
            try:
                wrapped.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        watchdog = Timer(max(0, deadline - monotonic()), stop_at_deadline)
        watchdog.daemon = True
        watchdog.start()
        # Once request() starts, even a write timeout has an ambiguous outcome.
        sent = True
        connection.request(method, path, body=body, headers=headers)
        wrapped.settimeout(max(0.001, deadline - monotonic()))
        response = connection.getresponse()
        if metadata is not None:
            metadata.update(status=response.status, session_id=response.getheader("Mcp-Session-Id", None),
                            media_class=_media_class(response.getheader("Content-Type", "")))
        if 300 <= response.status < 400:
            raise ProviderEgressError("REDIRECT_BLOCKED", outcome_unknown=True, http_status=response.status)
        if not 200 <= response.status < 300:
            raise ProviderEgressError("PROVIDER_REJECTED", outcome_unknown=True, http_status=response.status)
        if response.getheader("Content-Encoding", "identity").lower() not in ("", "identity"):
            raise ProviderEgressError("RESPONSE_ENCODING_UNSUPPORTED", outcome_unknown=True)
        media_type = ""
        if accepted_types is not None:
            media_type = response.getheader("Content-Type", "").split(";", 1)[0].strip().lower()
            if media_type not in accepted_types:
                raise ProviderEgressError("RESPONSE_MEDIA_UNSUPPORTED", outcome_unknown=True)
        chunks = []
        size = 0
        while True:
            if response.isclosed():
                break
            remaining = deadline - monotonic()
            if remaining <= 0:
                raise ProviderEgressError("PROVIDER_TIMEOUT", outcome_unknown=True)
            wrapped.settimeout(remaining)
            chunk = response.read1(min(65536, max_response + 1 - size))
            if not chunk:
                break
            chunks.append(chunk)
            size += len(chunk)
            if size > max_response:
                raise ProviderEgressError("RESPONSE_TOO_LARGE", outcome_unknown=True)
        if monotonic() >= deadline:
            raise ProviderEgressError("PROVIDER_TIMEOUT", outcome_unknown=True)
        if response.length is not None and response.length != 0:
            raise ProviderEgressError("RESPONSE_INCOMPLETE", outcome_unknown=True)
        return b"".join(chunks), media_type
    except ProviderEgressError:
        raise
    except TimeoutError:
        raise ProviderEgressError("PROVIDER_TIMEOUT", outcome_unknown=sent) from None
    except (OSError, ssl.SSLError, http.client.HTTPException, ValueError, UnicodeError):
        if monotonic() >= deadline:
            raise ProviderEgressError("PROVIDER_TIMEOUT", outcome_unknown=sent) from None
        raise ProviderEgressError("PROVIDER_UNAVAILABLE", outcome_unknown=sent) from None
    finally:
        if watchdog:
            watchdog.cancel()
        if connection:
            connection.close()
        elif wrapped:
            wrapped.close()
        if raw:
            raw.close()
