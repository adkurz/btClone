"""Bounded wrapper graph and exact, case-sensitive reference rewriting.

Only single-target semantics verified against rclone are understood. Inline
backends, missing targets and unknown relationship fields retain uncertainty.
"""

import re
from dataclasses import dataclass

from btclone.domain.models import Issue, OperationError
from btclone.domain.remotes import Provider

SINGLE_TARGET = frozenset({"crypt", "alias", "chunker"})
RELATIONSHIPS = frozenset({"remote", "remotes", "upstream", "upstreams"})


@dataclass
class ReferenceBudget:
    """Shared per-graph work bound; excessive ambiguity blocks mutations."""

    remaining: int = 1048576

    def consume(self) -> None:
        self.remaining -= 1
        if self.remaining < 0:
            raise OperationError(Issue.REMOTE_DEPENDENCY)


def mentions_remote(
    value: str, names: set[str], budget: ReferenceBudget | None = None
) -> bool:
    """Recognize names with spaces behind unknown prefixes in bounded work.

    Scan literal colons linearly; consider at most 256 preceding characters.
    No untrusted repeated-prefix regex can backtrack quadratically. The shared
    work budget bounds marker/suffix checks across all configuration fields.
    """
    budget = budget or ReferenceBudget()
    for marker in re.finditer(":", value):
        budget.consume()
        end = marker.start()
        for start in range(max(0, end - 256), end):
            budget.consume()
            if start and (value[start - 1].isalnum() or value[start - 1] in "_.+@-"):
                continue
            if value[start:end] in names:
                return True
    return False


def target(value: str, names: set[str]) -> str | None:
    """Resolve a configured remote or an unambiguous absolute local path."""
    if not value or len(value) > 32768 or any(ord(c) < 32 for c in value):
        raise OperationError(Issue.REMOTE_DEPENDENCY)
    if re.match(r"^[A-Za-z]:[\\/]", value) or value.startswith(("/", "\\\\")):
        return None
    name, separator, _ = value.partition(":")
    if not separator or name not in names:
        raise OperationError(Issue.REMOTE_DEPENDENCY)
    return name


def _dependency(
    fields: dict[str, str],
    registry: dict[str, Provider],
    names: set[str],
    budget: ReferenceBudget,
) -> tuple[str | None, bool]:
    backend = fields.get("type", "")
    provider = registry.get(backend)
    if provider is None:
        return None, False
    relationships = {
        key
        for key in fields
        if key in RELATIONSHIPS or key.endswith(("_remote", "_remotes"))
    }
    edge = None
    if backend in SINGLE_TARGET:
        if relationships != {"remote"}:
            return None, False
        try:
            edge = target(fields["remote"], names)
        except OperationError:
            return None, False
    elif provider.virtual is not False or relationships:
        return None, False
    # Unrecognized fields containing remote expressions may be dependencies.
    safe = not any(
        mentions_remote(value, names, budget)
        for key, value in fields.items()
        if not (backend in SINGLE_TARGET and key == "remote")
    )
    return edge, safe


@dataclass(frozen=True)
class RemoteGraph:
    """Reference evidence without backend credentials."""

    edges: dict[str, str | None]
    uncertain: frozenset[str]

    @classmethod
    def build(
        cls,
        definitions: dict[str, dict[str, str]],
        providers: tuple[Provider, ...],
        *,
        root: str | None = None,
    ) -> RemoteGraph:
        """Read the complete graph for incoming references, or one outgoing chain."""
        if len(definitions) > 4096:
            raise OperationError(Issue.REMOTE_DEPENDENCY)
        registry = {p.name: p for p in providers}
        names = set(definitions)
        budget = ReferenceBudget()
        edges: dict[str, str | None] = {}
        uncertain: set[str] = set()

        def inspect(name: str) -> None:
            edge, safe = _dependency(definitions[name], registry, names, budget)
            edges[name] = edge
            if not safe:
                uncertain.add(name)

        if root is None:
            for name in definitions:
                inspect(name)
        else:
            current: str | None = root
            while current is not None and current in names and current not in edges:
                inspect(current)
                if current in uncertain:
                    break
                current = edges[current]
        return cls(edges, frozenset(uncertain))

    def require_safe(self) -> None:
        if self.uncertain:
            raise OperationError(Issue.REMOTE_DEPENDENCY)
        finished: set[str] = set()
        for start in self.edges:
            trail: set[str] = set()
            node: str | None = start
            while node is not None and node not in finished:
                if node in trail or node not in self.edges:
                    raise OperationError(Issue.REMOTE_DEPENDENCY)
                trail.add(node)
                node = self.edges[node]
            finished.update(trail)

    def dependents(self, name: str) -> tuple[str, ...]:
        self.require_safe()
        found: set[str] = set()
        frontier = {name}
        while frontier:
            next_level = {n for n, t in self.edges.items() if t in frontier} - found
            found.update(next_level)
            frontier = next_level
        return tuple(sorted(found))

    def renamed(
        self, definitions: dict[str, dict[str, str]], old: str, new: str
    ) -> dict[str, dict[str, str]]:
        self.require_safe()
        expected = {new if n == old else n: dict(v) for n, v in definitions.items()}
        for n, t in self.edges.items():
            if t == old:
                key = new if n == old else n
                expected[key]["remote"] = (
                    new + ":" + definitions[n]["remote"].split(":", 1)[1]
                )
        return expected

    def lineage(self, name: str) -> tuple[str, ...]:
        """Verify the selected dependency chain without unrelated uncertainty."""
        result: list[str] = []
        visited: set[str] = set()
        node: str | None = name
        while node is not None:
            if node in visited or node not in self.edges or node in self.uncertain:
                raise OperationError(Issue.REMOTE_DEPENDENCY)
            visited.add(node)
            result.append(node)
            node = self.edges[node]
        return tuple(result)
