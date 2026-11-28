"""Collect typed startup errors from bounded foreground mount output."""

from btclone.domain.rclone_diagnostics import RcloneFailure
from btclone.infrastructure.rclone_diagnostics import (
    LOG_LINE_LIMIT,
    classify_rclone_failure,
    plain_log_error,
)


class MountStartupDiagnostics:
    """Assemble complete records across reads and discard oversized records."""

    def __init__(self) -> None:
        self._fragment = bytearray()
        self._overflow = False
        self.failure = RcloneFailure()
        self.cache_error = False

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
        if not self._overflow:
            message = plain_log_error(self._fragment.decode("utf-8", errors="replace"))
            if message is not None:
                failure = classify_rclone_failure(message)
                # These startup records describe local cache initialization.
                cache = message.lower().startswith("failed to create vfs cache")
                if failure != RcloneFailure() or (
                    cache and self.failure == RcloneFailure()
                ):
                    self.failure = failure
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
