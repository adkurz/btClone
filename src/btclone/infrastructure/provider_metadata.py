"""Bounded schema parsing; upstream help never carries current config values."""

import re
from typing import Any, cast

from btclone.domain.models import Issue, OperationError
from btclone.domain.remote_graph import SINGLE_TARGET
from btclone.domain.remotes import Option, Provider, safe_backend

_HIDE_CONFIGURATOR = 2


def text(value: Any, limit: int = 32768) -> str:
    if not isinstance(value, str) or len(value) > limit or "\0" in value:
        raise OperationError(Issue.REMOTE_METADATA)
    return value


def flag(raw: dict[str, Any], name: str) -> bool:
    value = raw.get(name, False)
    if type(value) is not bool:
        raise OperationError(Issue.REMOTE_METADATA)
    return value


def option(raw: Any, *, backend: str = "") -> Option:
    if not isinstance(raw, dict):
        raise OperationError(Issue.REMOTE_METADATA)
    raw = cast(dict[str, Any], raw)
    name = text(raw.get("Name"), 128)
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_]*", name):
        raise OperationError(Issue.REMOTE_METADATA)
    examples: Any = raw.get("Examples") or []
    if not isinstance(examples, list) or len(examples) > 512:
        raise OperationError(Issue.REMOTE_METADATA)
    pairs: list[tuple[str, str]] = []
    for example in examples:
        if not isinstance(example, dict):
            raise OperationError(Issue.REMOTE_METADATA)
        example = cast(dict[str, Any], example)
        pairs.append((text(example.get("Value")), text(example.get("Help", ""))))
    default = raw.get("DefaultStr")
    if default is None:
        value = raw.get("Default", "")
        if not isinstance(value, (str, bool, int, float)):
            raise OperationError(Issue.REMOTE_METADATA)
        default = str(value).lower() if isinstance(value, bool) else str(value)
    hide = raw.get("Hide", 0)
    if type(hide) is not int:
        raise OperationError(Issue.REMOTE_METADATA)
    return Option(
        name,
        text(raw.get("Help", "")),
        text(raw.get("Type", "string"), 64),
        text(default),
        flag(raw, "Required"),
        flag(raw, "IsPassword"),
        flag(raw, "Sensitive"),
        flag(raw, "Advanced"),
        flag(raw, "Exclusive"),
        tuple(pairs),
        text(raw.get("Provider", ""), 1024),
        bool(hide & _HIDE_CONFIGURATOR),
        # WebDAV accepts Authorization and Cookie here as ordinary CSV.
        private_input=backend == "webdav" and name == "headers",
        wrapper_target=backend in SINGLE_TARGET and name == "remote",
    )


def _internal_option(raw: Any) -> bool:
    """Keep configurator-hidden internal keys with rclone, such as _auth_session."""
    if not isinstance(raw, dict):
        return False
    hide = raw.get("Hide", 0)
    if type(hide) is not int or not hide & _HIDE_CONFIGURATOR:
        return False
    name = text(raw.get("Name"), 128)
    return re.fullmatch(r"_+[a-zA-Z0-9][a-zA-Z0-9_]*", name) is not None


def providers(raw: dict[str, Any]) -> tuple[Provider, ...]:
    values = raw.get("providers")
    if not isinstance(values, list) or not 1 <= len(values) <= 512:
        raise OperationError(Issue.REMOTE_METADATA)
    result: list[Provider] = []
    for value in values:
        if not isinstance(value, dict):
            raise OperationError(Issue.REMOTE_METADATA)
        value = cast(dict[str, Any], value)
        name = text(value.get("Name"), 128)
        # Actual names include spaces ("google cloud storage").
        if not safe_backend(name):
            raise OperationError(Issue.REMOTE_METADATA)
        fields: Any = value.get("Options") or []
        if not isinstance(fields, list) or len(fields) > 512:
            raise OperationError(Issue.REMOTE_METADATA)
        options = tuple(
            option(o, backend=name) for o in fields if not _internal_option(o)
        )
        # Some backends expose a key once per provider variant (Koofr's three
        # password prompts). Only indistinguishable duplicates are malformed.
        if len({(o.name, o.provider) for o in options}) != len(options):
            raise OperationError(Issue.REMOTE_METADATA)
        overview: Any = value.get("Overview") or {}
        if not isinstance(overview, dict):
            raise OperationError(Issue.REMOTE_METADATA)
        overview = cast(dict[str, Any], overview)
        virtual = overview.get("Virtual")
        if virtual is not None and type(virtual) is not bool:
            raise OperationError(Issue.REMOTE_METADATA)
        result.append(
            Provider(
                name,
                text(value.get("Description", name), 1024),
                options,
                text(value.get("Prefix", ""), 128),
                virtual,
            )
        )
    if len({p.name for p in result}) != len(result):
        raise OperationError(Issue.REMOTE_METADATA)
    return tuple(result)
