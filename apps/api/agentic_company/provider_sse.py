"""Decode a bounded OpenAI chat completion returned as an event stream."""

_MAX_EVENTS = 4096


class InvalidCompletionStream(ValueError):
    """The stream did not contain one complete, unambiguous text result."""


def _events(data):
    # The HTTPS reader has already bounded the body. Split only on SSE line breaks.
    frames = data.replace(b"\r\n", b"\n").replace(b"\r", b"\n").split(b"\n\n", _MAX_EVENTS + 1)
    if len(frames) > _MAX_EVENTS + 1 or frames[-1].strip(b"\n"):
        raise InvalidCompletionStream
    for frame in frames[:-1]:
        fields = []
        for line in frame.split(b"\n"):
            if not line or line.startswith(b":"):
                continue
            field, sep, value = line.partition(b":")
            if field != b"data" or not sep:
                raise InvalidCompletionStream
            fields.append(value.removeprefix(b" "))
        if fields:
            yield b"\n".join(fields)


def _identity(event):
    identity = event.get("id"), event.get("model")
    if any(not isinstance(value, str) or not 1 <= len(value) <= 256 or not value.isprintable()
           for value in identity):
        raise InvalidCompletionStream
    return identity


def _choice(choices):
    if (not isinstance(choices, list) or len(choices) != 1 or not isinstance(choices[0], dict)
            or type(choices[0].get("index")) is not int or choices[0]["index"] != 0):
        raise InvalidCompletionStream
    return choices[0]


def parse_completion_stream(data, load_json, check_deadline):
    """Accept one text completion, optional final usage frame and one [DONE]."""
    data.decode("utf-8", errors="strict")
    identity = None
    content = []
    content_length = 0
    usage = None
    finished = False
    done = False
    completion = None
    for payload in _events(data):
        check_deadline()
        if done:
            raise InvalidCompletionStream
        if payload == b"[DONE]":
            done = True
            continue
        if completion is not None:
            raise InvalidCompletionStream
        event = load_json(payload)
        if not isinstance(event, dict) or "error" in event:
            raise InvalidCompletionStream
        current = _identity(event)
        if identity is not None and current != identity:
            raise InvalidCompletionStream
        if event.get("object") == "chat.completion" and identity is None:
            choice = _choice(event.get("choices"))
            message = choice.get("message")
            if not isinstance(message, dict) or message.get("refusal") is not None:
                raise InvalidCompletionStream
            identity = current
            completion = event
            continue
        if event.get("object") != "chat.completion.chunk":
            raise InvalidCompletionStream
        identity = current
        choices = event.get("choices")
        event_usage = event.get("usage")
        if choices == []:
            if not finished or usage is not None or not isinstance(event_usage, dict):
                raise InvalidCompletionStream
            usage = event_usage
            continue
        if finished:
            raise InvalidCompletionStream
        choice = _choice(choices)
        delta = choice.get("delta")
        if (not isinstance(delta, dict) or set(delta) - {"role", "content", "refusal"}
                or delta.get("role", "assistant") != "assistant" or delta.get("refusal") is not None):
            raise InvalidCompletionStream
        part = delta.get("content")
        if part is not None:
            if not isinstance(part, str):
                raise InvalidCompletionStream
            content_length += len(part)
            if content_length > 12000:
                raise InvalidCompletionStream
            content.append(part)
        finish = choice.get("finish_reason")
        if finish not in (None, "stop") or (event_usage is not None and finish != "stop"):
            raise InvalidCompletionStream
        finished = finish == "stop"
        if finished:
            usage = event_usage
    check_deadline()
    if not done or identity is None or (completion is None and not finished):
        raise InvalidCompletionStream
    if completion is None:
        completion = {"id": identity[0], "model": identity[1], "object": "chat.completion",
                      "choices": [{"index": 0, "finish_reason": "stop",
                                   "message": {"role": "assistant", "content": "".join(content)}}],
                      "usage": usage}
    # Import at validation time because the tool registry also uses HTTPS egress.
    # Dispatch still checks the model binding and the admitted token bounds.
    from agentic_company.provider_results import ProviderResultError, parse_text_result

    try:
        parse_text_result(completion, identity[1])
    except ProviderResultError:
        raise InvalidCompletionStream from None
    return completion
