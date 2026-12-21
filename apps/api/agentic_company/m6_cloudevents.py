"""Restricted CloudEvents 1.0 structured ingress profile.

This is only an authenticated source/type/id mapping to native occurrence
intents; event contents cannot select a routine, agent, or execution policy.
"""
from __future__ import annotations

import hashlib
import json
import math
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator


def strict_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON member")
        result[key] = value
    return result


def reject_constant(_):
    raise ValueError("Invalid JSON constant")


def strict_json(raw):
    # All interoperability documents/events are UTF-8 JSON. Python's default
    # decoder also accepts UTF-16, escaped lone surrogates and exponent
    # overflow; none have a safe canonical wire representation here.
    if isinstance(raw, (bytes, bytearray)):
        raw = bytes(raw).decode("utf-8")
    value = json.loads(raw, object_pairs_hook=strict_pairs, parse_constant=reject_constant)
    pending = [(value, 0)]
    count = 0
    while pending:
        item, depth = pending.pop()
        count += 1
        if depth > 32 or count > 8192:
            raise ValueError("JSON structure exceeds interoperability limit")
        if isinstance(item, str):
            item.encode("utf-8")
        elif isinstance(item, float) and not math.isfinite(item):
            raise ValueError("Non-finite JSON number")
        elif isinstance(item, dict):
            for key, child in item.items():
                key.encode("utf-8")
                pending.append((child, depth + 1))
        elif isinstance(item, list):
            pending.extend((child, depth + 1) for child in item)
    return value


def checked_source(value):
    if (not isinstance(value, str) or not 1 <= len(value) <= 500
            or not value.isascii() or "\\" in value or any(ord(char) <= 32 or ord(char) == 127 for char in value)):
        raise ValueError("Invalid CloudEvents source")
    parsed = urlsplit(value)
    if parsed.scheme not in {"https", "urn"} or parsed.fragment or parsed.username or parsed.password:
        raise ValueError("CloudEvents source must be an absolute HTTPS URI or URN")
    if parsed.scheme == "https" and not parsed.hostname or parsed.scheme == "urn" and not parsed.path:
        raise ValueError("Invalid CloudEvents source")
    return value


class CloudEvent(BaseModel):
    # No extension attributes, binary mode, schema fetching or arbitrary data.
    model_config = ConfigDict(extra="forbid", strict=True)
    specversion: Literal["1.0"]
    id: str = Field(pattern=r"^[A-Za-z0-9_.:-]{1,128}$")
    source: str
    type: str = Field(pattern=r"^[a-z][a-z0-9_.-]{0,63}$")
    datacontenttype: Literal["application/json"] | None = None
    data: dict | None = None

    @field_validator("source")
    @classmethod
    def validate_source(cls, value):
        return checked_source(value)


def parse_event(raw, expected_source, expected_type):
    event = CloudEvent.model_validate(strict_json(raw))
    if event.source != expected_source or event.type != expected_type:
        raise ValueError("CloudEvents source or type mismatch")
    # Keep one stable deduplication namespace per producer source, even if an
    # operator changes the route alias. The original signed body hash remains
    # the native occurrence's payload identity.
    source = "cloudevent:" + hashlib.sha256(event.source.encode("ascii")).hexdigest()
    return source, event.id
