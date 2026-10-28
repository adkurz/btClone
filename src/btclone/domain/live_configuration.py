"""Session-only evidence for safe live reads, never a retained-cache recovery gate."""

import hashlib
import hmac
import json
import secrets
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, cast

from btclone.domain.configuration import ConfigBinding, Observation
from btclone.domain.models import Issue, OperationError


def _object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate token key")
        result[key] = value
    return result


def _token(value: str) -> object:
    """Only access-token/expiry renewal under the same refresh grant is benign.

    Unknown/malformed token formats stay opaque and require exact equality.
    Client settings, token type, refresh grant and unknown fields remain pinned.
    A rotating refresh grant therefore requires deliberate user review.
    """
    try:
        if len(value) > 32768:
            return value
        raw = json.loads(value, object_pairs_hook=_object)
        if not isinstance(raw, dict):
            return value
        data = cast(dict[str, Any], raw)
        for name in ("refresh_token", "access_token", "expiry"):
            if not isinstance(data.get(name), str) or not data[name]:
                return value
        if datetime.fromisoformat(data["expiry"]).tzinfo is None:
            return value
        data.pop("access_token")
        data.pop("expiry")
        # Reject NaN/Infinity even in unknown nested token fields.
        json.dumps(data, allow_nan=False)
        return data
    except ValueError, TypeError, RecursionError:
        return value


@dataclass
class LiveConfiguration:
    """Worker-owned evidence expires with the process or current transfer review.

    Store only a randomly keyed MAC of the mounted dependency chain, never raw
    definitions or a persistent token/definition fingerprint. A completed transfer
    preview retains evidence only for its short, single-use explicit review.
    A running scheduler may retain this comparison for approved dependencies;
    its durable file-revision gate must pass before a new session captures it.
    Never use it to recover retained writes after exit/restart or executable updates.
    """

    binding: ConfigBinding
    names: tuple[str, ...]
    _key: bytes = field(repr=False)
    _signature: bytes = field(repr=False)
    attempted: Observation | None = None
    issue: Issue = Issue.NONE

    @classmethod
    def capture(
        cls,
        binding: ConfigBinding,
        definitions: dict[str, dict[str, str]],
        names: tuple[str, ...],
    ) -> LiveConfiguration:
        value = cls(binding, names, secrets.token_bytes(32), b"")
        value._signature = value._sign(definitions)
        return value

    def _sign(self, definitions: dict[str, dict[str, str]]) -> bytes:
        try:
            selected = {
                name: {
                    key: _token(value) if key == "token" else value
                    for key, value in definitions[name].items()
                }
                for name in self.names
            }
            encoded = json.dumps(
                selected,
                sort_keys=True,
                separators=(",", ":"),
                allow_nan=False,
            ).encode("utf-8")
        except (KeyError, ValueError, TypeError, RecursionError) as exc:
            raise OperationError(Issue.CONFIG_CONFLICT) from exc
        return hmac.digest(self._key, encoded, hashlib.sha256)

    def require_compatible(self, definitions: dict[str, dict[str, str]]) -> None:
        """Do not silently change account grants, destinations, keys or options."""
        if not hmac.compare_digest(self._signature, self._sign(definitions)):
            raise OperationError(Issue.CONFIG_CONFLICT)
