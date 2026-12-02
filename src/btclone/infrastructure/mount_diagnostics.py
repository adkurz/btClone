"""Collect bounded mount error records from the owned rclone process."""

import json

from btclone.domain.rclone_diagnostics import RcloneFailure
from btclone.infrastructure.rclone_diagnostics import (
    LOG_LINE_LIMIT,
    classify_rclone_failure,
    plain_log_error,
)

# An optional native polling capability probe can finish while unmounting.
_POLL_INTERVAL_UNSUPPORTED = (
    'rc: "vfs/poll-interval": error: poll-interval is not supported by this remote'
)


class MountStartupDiagnostics:
    """Assemble complete records across reads and discard oversized records."""

    def __init__(self) -> None:
        self.message = ""
        self.failure_message = ""
        self._fragment = bytearray()
        self._overflow = False
        self.failure = RcloneFailure()
        self.cache_error = False
        self.error_generation = 0

    def feed(self, chunk: bytes) -> None:
        while chunk:
            record, separator, chunk = chunk.partition(b"\n")
            if len(self._fragment) + len(record) > LOG_LINE_LIMIT:
                self._fragment.clear()
                self._overflow = True
            if not self._overflow:
                self._fragment.extend(record)
            if separator:
                self._complete()

    def _complete(self) -> None:
        if self._overflow:
            # A stop cannot use the output as clear evidence if a record was lost.
            self.error_generation += 1
        else:
            message = _error_message(self._fragment)
            if message is not None and message != _POLL_INTERVAL_UNSUPPORTED:
                self.error_generation += 1
                self.message = message
                failure = classify_rclone_failure(message)
                # These startup records describe local cache initialization.
                cache = message.lower().startswith("failed to create vfs cache")
                if failure != RcloneFailure() or (
                    cache and self.failure == RcloneFailure()
                ):
                    self.failure = failure
                    self.failure_message = message
                    self.cache_error = cache and failure.provider_status is None
        self._fragment.clear()
        self._overflow = False

    def finish(self) -> None:
        """Process the final record after the child has closed its output."""
        self._complete()

    def clear(self) -> None:
        self._fragment.clear()
        self._overflow = False
        self.failure = RcloneFailure()
        self.cache_error = False
        self.message = ""
        self.failure_message = ""


def _error_message(record: bytearray) -> str | None:
    line = record.decode("utf-8", errors="replace")
    if not line.startswith("{"):
        return plain_log_error(line)
    try:
        entry = json.loads(line)
    except ValueError, RecursionError:
        return None
    if isinstance(entry, dict) and entry.get("level") in (
        "error",
        "fatal",
        "critical",
        "alert",
        "emergency",
    ):
        message = entry.get("msg")
        if isinstance(message, str):
            return message
    return None
