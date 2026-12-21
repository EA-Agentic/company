import socket
import pytest
from agentic_company import provider_egress as egress


def answer(*addresses):
    return [(socket.AF_INET6 if ':' in address else socket.AF_INET, socket.SOCK_STREAM, 6, '', (address, 443)) for address in addresses]


def test_dns_requires_all_answers_to_be_public(monkeypatch):
    monkeypatch.setattr(socket, 'getaddrinfo', lambda *args: answer('8.8.8.8', '1.1.1.1'))
    assert egress._resolve('provider.example', 1) == [(socket.AF_INET, '8.8.8.8'), (socket.AF_INET, '1.1.1.1')]
    for blocked in ['127.0.0.1', '10.0.0.1', '169.254.169.254', '224.0.0.1', '::1', '::ffff:8.8.8.8',
                    '64:ff9b::a00:1', '64:ff9b:1::1', '2002:0808:0808::1', '2001::1', '192.88.99.1']:
        monkeypatch.setattr(socket, 'getaddrinfo', lambda *args, blocked=blocked: answer('8.8.8.8', blocked))
        with pytest.raises(egress.ProviderEgressError, match='DNS_ADDRESS_BLOCKED'):
            egress._resolve('provider.example', 1)
    monkeypatch.setattr(socket, 'getaddrinfo', lambda *args: answer(*(['8.8.8.8'] * 129)))
    with pytest.raises(egress.ProviderEgressError, match='DNS_TOO_MANY_ADDRESSES'):
        egress._resolve('provider.example', 1)
    monkeypatch.setattr(socket, 'getaddrinfo', lambda *args: [(socket.AF_INET6, socket.SOCK_STREAM, 6, '', ('2606:4700:4700::1111', 443, 0, 1))])
    with pytest.raises(egress.ProviderEgressError, match='DNS_ADDRESS_BLOCKED'):
        egress._resolve('provider.example', 1)


def test_dns_timeout_fails_closed(monkeypatch):
    from threading import Event
    release, finished = Event(), Event()
    def slow_lookup(*args):
        release.wait(2)
        finished.set()
        return answer('8.8.8.8')
    monkeypatch.setattr(socket, 'getaddrinfo', slow_lookup)
    try:
        with pytest.raises(egress.ProviderEgressError, match='DNS_TIMEOUT') as error:
            egress._resolve('provider.example', .02)
        assert not error.value.outcome_unknown
    finally:
        release.set()
        assert finished.wait(1)


class FakeSocket:
    def __init__(self, calls, connect_error=False): self.calls, self.connect_error = calls, connect_error
    def settimeout(self, timeout): assert timeout > 0
    def connect(self, address):
        self.calls.append(('connect', address))
        if self.connect_error: raise OSError('secret must not escape')
    def close(self): self.calls.append(('socket_close',))


class FakeResponse:
    def __init__(self, status=200, content=b'{"choices":[]}'):
        self.status, self.content = status, content
        self.length = None
    def getheader(self, name, default): return default
    def isclosed(self): return not self.content
    def read1(self, size):
        chunk, self.content = self.content[:size], self.content[size:]
        return chunk


def install_transport(monkeypatch, *, status=200, content=b'{"choices":[]}', connect_error=False, write_error=False):
    calls = []
    monkeypatch.setattr(egress, '_resolve', lambda host, timeout: [(socket.AF_INET, '8.8.8.8')])
    monkeypatch.setattr(egress.socket, 'socket', lambda *args: FakeSocket(calls, connect_error))
    class Context:
        def wrap_socket(self, raw, *, server_hostname):
            calls.append(('tls_name', server_hostname)); return raw
    monkeypatch.setattr(egress.ssl, 'create_default_context', lambda: Context())
    class Connection:
        def __init__(self, host, port, timeout): self.sock = None; calls.append(('http_host',host,port))
        def request(self, method, path, body, headers):
            calls.append(('request',method,path,headers,body))
            if write_error: raise OSError('test-secret-123')
        def getresponse(self): return FakeResponse(status, content)
        def close(self): calls.append(('connection_close',))
    monkeypatch.setattr(egress.http.client, 'HTTPSConnection', Connection)
    return calls


def test_pinned_tls_single_post_and_no_proxy(monkeypatch):
    monkeypatch.setenv('HTTPS_PROXY', 'http://127.0.0.1:1234')
    calls = install_transport(monkeypatch)
    result = egress.post_provider_json('https://provider.example/v1', 'test-secret-123', {'model':'test'}, timeout_seconds=5)
    assert result == {'choices':[]}
    assert ('connect', ('8.8.8.8',443)) in calls
    assert ('tls_name','provider.example') in calls
    requests = [call for call in calls if call[0] == 'request']
    assert len(requests) == 1 and requests[0][1:3] == ('POST','/v1/chat/completions')
    assert requests[0][3]['Authorization'] == 'Bearer test-secret-123'


@pytest.mark.parametrize(("deadline", "resolution_limit"), [(5, 5), (60, 12)])
def test_pre_send_dns_wait_respects_request_budget(monkeypatch, deadline, resolution_limit):
    calls = install_transport(monkeypatch)
    lookups = []

    def resolver(host, timeout):
        lookups.append((host, timeout))
        raise egress.ProviderEgressError("DNS_TIMEOUT")

    monkeypatch.setattr(egress, "_resolve", resolver)
    with pytest.raises(egress.ProviderEgressError, match="DNS_TIMEOUT") as error:
        egress.post_provider_json("https://provider.example/v1", "fixture-key", {}, timeout_seconds=deadline)
    assert lookups == [("provider.example", resolution_limit)]
    assert error.value.outcome_unknown is False
    assert calls == []


def test_model_listing_uses_single_get_without_request_body(monkeypatch):
    calls = install_transport(monkeypatch,content=b'{"data":[]}')
    assert egress.get_provider_models_json('https://provider.example/v1','fixture-key') == {'data':[]}
    requests=[call for call in calls if call[0]=='request']
    assert len(requests)==1 and requests[0][1:3]==('GET','/v1/models')
    assert requests[0][4] is None


def test_redirect_is_not_followed_and_unknown_outcome_is_retained(monkeypatch):
    calls = install_transport(monkeypatch, status=302)
    with pytest.raises(egress.ProviderEgressError, match='REDIRECT_BLOCKED') as error:
        egress.post_provider_json('https://provider.example/v1', 'test-secret-123', {'model':'test'}, timeout_seconds=5)
    assert error.value.outcome_unknown and error.value.http_status == 302
    assert len([call for call in calls if call[0] == 'request']) == 1


def test_rejected_status_is_observable_without_response_body_or_key(monkeypatch):
    install_transport(monkeypatch, status=400, content=b'{"error":"test-secret-123"}')
    with pytest.raises(egress.ProviderEgressError, match='PROVIDER_REJECTED') as error:
        egress.post_provider_json('https://provider.example/v1', 'test-secret-123', {'model':'test'}, timeout_seconds=5)
    assert error.value.http_status == 400 and error.value.outcome_unknown
    assert 'test-secret-123' not in str(error.value)


def test_discovery_redirect_is_not_followed(monkeypatch):
    calls = install_transport(monkeypatch,status=302)
    with pytest.raises(egress.ProviderEgressError,match='REDIRECT_BLOCKED'):
        egress.get_provider_models_json('https://provider.example/v1','fixture-key')
    requests=[call for call in calls if call[0]=='request']
    assert len(requests)==1 and requests[0][1]=='GET'


def test_network_failures_never_echo_credential_or_silently_retry(monkeypatch):
    calls = install_transport(monkeypatch, connect_error=True)
    with pytest.raises(egress.ProviderEgressError) as error:
        egress.post_provider_json('https://provider.example/v1', 'test-secret-123', {}, timeout_seconds=5)
    assert not error.value.outcome_unknown and 'test-secret-123' not in str(error.value)
    assert not any(call[0] == 'request' for call in calls)
    calls = install_transport(monkeypatch, write_error=True)
    with pytest.raises(egress.ProviderEgressError) as error:
        egress.post_provider_json('https://provider.example/v1', 'test-secret-123', {}, timeout_seconds=5)
    assert error.value.outcome_unknown and 'test-secret-123' not in str(error.value)
    assert len([call for call in calls if call[0] == 'request']) == 1


def test_invalid_endpoints_and_oversized_or_bad_responses_are_rejected(monkeypatch):
    calls = install_transport(monkeypatch, content=b'x' * (egress._MAX_RESPONSE + 1))
    for endpoint in ['http://provider.example/v1', 'https://127.0.0.1/v1', 'https://provider.example/v1?key=secret']:
        with pytest.raises(egress.ProviderEgressError, match='REQUEST_INVALID'):
            egress.post_provider_json(endpoint, 'test-secret-123', {}, timeout_seconds=5)
    with pytest.raises(egress.ProviderEgressError, match='RESPONSE_TOO_LARGE') as error:
        egress.post_provider_json('https://provider.example/v1', 'test-secret-123', {}, timeout_seconds=5)
    assert error.value.outcome_unknown
    assert len([call for call in calls if call[0] == 'request']) == 1


def test_truncated_response_is_not_accepted(monkeypatch):
    install_transport(monkeypatch)
    class Truncated(FakeResponse):
        def __init__(self):
            super().__init__(content=b'{"choices":[]}')
            self.length = 1
    monkeypatch.setattr(egress.http.client.HTTPSConnection, 'getresponse', lambda self: Truncated())
    with pytest.raises(egress.ProviderEgressError, match='RESPONSE_INCOMPLETE') as error:
        egress.post_provider_json('https://provider.example/v1', 'fixture-key', {}, timeout_seconds=5)
    assert error.value.outcome_unknown


def test_transport_uses_real_tls_hostname_and_single_http_request(tmp_path, monkeypatch):
    import datetime
    import json
    import ssl
    import threading
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'provider.example')])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
        .serial_number(x509.random_serial_number()).not_valid_before(now-datetime.timedelta(minutes=1))
        .not_valid_after(now+datetime.timedelta(days=1))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName('provider.example')]), critical=False)
        .sign(key, hashes.SHA256()))
    cert_path, key_path = tmp_path / 'cert.pem', tmp_path / 'key.pem'
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_context.load_cert_chain(str(cert_path), str(key_path))
    original_socket = socket.socket
    listener = original_socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(('127.0.0.1', 0)); listener.listen(1)
    port = listener.getsockname()[1]
    observed = []
    def serve():
        conn, _ = listener.accept()
        with server_context.wrap_socket(conn, server_side=True) as tls:
            data = b''
            while b'\r\n\r\n' not in data: data += tls.recv(65536)
            head, body = data.split(b'\r\n\r\n', 1)
            length = int(next(line.split(b':', 1)[1] for line in head.split(b'\r\n') if line.lower().startswith(b'content-length:')))
            while len(body) < length: body += tls.recv(65536)
            observed.append((head, json.loads(body)))
            tls.sendall(b'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 14\r\nConnection: close\r\n\r\n{"choices":[]}')
        listener.close()
    thread = threading.Thread(target=serve, daemon=True); thread.start()
    class RedirectedSocket(original_socket):
        def connect(self, address):
            assert address == ('8.8.8.8', 443)
            return super().connect(('127.0.0.1', port))
    monkeypatch.setattr(egress, '_resolve', lambda host, timeout: [(socket.AF_INET, '8.8.8.8')])
    monkeypatch.setattr(egress.socket, 'socket', RedirectedSocket)
    default_context = ssl.create_default_context
    monkeypatch.setattr(egress.ssl, 'create_default_context', lambda: default_context(cafile=str(cert_path)))
    result = egress.post_provider_json('https://provider.example/v1', 'fixture-key', {'model':'fixture'}, timeout_seconds=5)
    thread.join(timeout=5)
    assert not thread.is_alive()
    assert result == {'choices':[]}
    assert len(observed) == 1 and observed[0][1] == {'model':'fixture'}
    assert observed[0][0].startswith(b'POST /v1/chat/completions HTTP/1.1')


@pytest.mark.parametrize(("data", "media", "diagnostic", "media_class"), [
    (b'<html>provider-private-body</html>', 'text/html; private=secret', 'invalid_json', 'html'),
    (b'data: provider-private-body\n\n', 'text/event-stream', 'invalid_json', 'event_stream'),
    (b'{"choices": [], "choices": ["provider-private-body"]}', 'application/json', 'duplicate_member', 'json'),
    (b'{"usage": {"cost": NaN}}', 'application/json', 'nonfinite_number', 'json'),
    (b'{"usage": {"cost": 1e9999}}', 'application/json', 'nonfinite_number', 'json'),
    (b'["provider-private-body"]', 'application/json', 'non_object', 'json'),
    (b'', 'application/json', 'empty_body', 'json'),
])
def test_invalid_response_records_bounded_diagnostic_without_retry(monkeypatch, caplog, data, media, diagnostic, media_class):
    calls = install_transport(monkeypatch)
    class Response(FakeResponse):
        def getheader(self, name, default=None):
            return media if name == 'Content-Type' else default
    monkeypatch.setattr(egress.http.client.HTTPSConnection, 'getresponse', lambda self: Response(200, data))
    with pytest.raises(egress.ProviderEgressError, match='RESPONSE_INVALID') as error:
        egress.post_provider_json('https://provider.example/v1','test-secret-123',{'model':'private-model'},timeout_seconds=5)
    assert error.value.outcome_unknown and error.value.http_status == 200
    assert error.value.response_diagnostic == diagnostic
    assert len([call for call in calls if call[0]=='request']) == 1
    assert f'media={media_class}' in caplog.text and f'reason={diagnostic}' in caplog.text
    for private in ('provider-private-body','test-secret-123','private-model','provider.example','private=secret'):
        assert private not in caplog.text and private not in str(error.value)
