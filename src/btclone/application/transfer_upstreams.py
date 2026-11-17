"""Map aggregate rclone roots to the upstream paths a transfer can reach."""

import posixpath
import re
from collections.abc import Iterator
from pathlib import PureWindowsPath

from btclone.domain.models import Issue, OperationError

AGGREGATE_BACKENDS = frozenset({"combine", "union"})

# rclone's SpaceSepList uses CSV quoting (double quotes and doubled escapes)
# with a literal space as the separator. Backslashes are ordinary characters.
_FIELD = re.compile(r'(?:"((?:[^"]|"")*+)"|([^ "\r\n]*+))(?: |\r?\n|$)')
# Characters rclone's Standard and configurable Local encoders can translate,
# including the quote rune, control pictures and fullwidth punctuation.
_STANDARD_ESCAPE = r"[‛␀-␟␡／]|(?:^|/)．{1,2}(?:/|$)"
_WINDOWS_ENCODING = re.compile(
    _STANDARD_ESCAPE + r'|[<>:"?*|＜＞：＂？＊｜＼\x00-\x1f]|[ .␠．](?:/|$)'
)
_CUSTOM_ENCODING = re.compile(
    _STANDARD_ESCAPE
    + r"""|[<>"'`$:?*|#%\[\];!\x00-\x1f\x7f\u2400-\u2421\uff01-\uff0f"""
    r"\uff1a-\uff20\uff3b-\uff40\uff5b-\uff5e]|(?:^|/)[ .~]|[ .](?:/|$)"
)


def require_unambiguous_local_root(value: str, encoding: str = "") -> None:
    """Reject aggregate roots that rclone's Local encoder could reinterpret."""
    path = PureWindowsPath(value)
    parts = path.parts[1:] if path.anchor else path.parts
    pattern = _CUSTOM_ENCODING if encoding else _WINDOWS_ENCODING
    if pattern.search("/".join(parts)):
        # Local decodes the root passed to NewFs before cleaning it, so even
        # the configured upstream can contain encoded path separators or '..'.
        raise OperationError(Issue.TRANSFER_INPUT)


def _upstreams(value: str) -> Iterator[str]:
    value = value.lstrip("\r\n")
    if not value:
        return
    start = 0
    while True:
        match = _FIELD.match(value, start)
        if match is None:
            raise OperationError(Issue.TRANSFER_INPUT)
        quoted, unquoted = match.groups()
        if quoted is not None:
            yield quoted.replace('""', '"').replace("\r\n", "\n")
        else:
            yield unquoted
        # SpaceSepList reads the first CSV record, including a final empty field.
        start = match.end()
        if match.start() == start or value[start - 1] != " ":
            return


def aggregate_targets(
    backend: str, fields: dict[str, str], suffix: str
) -> Iterator[tuple[str, str]]:
    """Yield upstream connection strings and their effective child directories."""
    # Union's JoinRootPath keeps the suffix under each upstream, even if it
    # starts with a slash. Combine addresses a branch by its virtual directory.
    root = posixpath.normpath("/" + suffix.replace("\\", "/").lstrip("/"))[1:]
    if backend == "union":
        if value := fields.get("upstreams"):
            for target in _upstreams(value):
                yield target, root
            return
        # Older Union definitions use 'remotes'; rclone marks all but the
        # final entry read-only before parsing their connection strings.
        remotes = tuple(_upstreams(fields.get("remotes", "")))
        for index, target in enumerate(remotes):
            if index < len(remotes) - 1:
                target += ":ro"
            yield target, root
        return
    branch, _, child = root.partition("/")
    if _CUSTOM_ENCODING.search(child):
        # Combine opens each base filesystem and passes the child path to its
        # operations. A local encoder can map that path to a different child,
        # so apply the local guard to the entire selected upstream in this case.
        child = ""
    for entry in _upstreams(fields.get("upstreams", "")):
        mountpoint, separator, target = entry.partition("=")
        if not separator or not mountpoint or not target or "/" in mountpoint:
            raise OperationError(Issue.TRANSFER_INPUT)
        if not branch or mountpoint == branch:
            yield target, child
