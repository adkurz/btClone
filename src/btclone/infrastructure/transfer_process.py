"""One owned rclone CLI job, bounded report parsing and private JSON statistics."""

import json
import math
import subprocess
import threading
import time
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from btclone.domain.configuration import LaunchContext
from btclone.domain.models import Issue, OperationError
from btclone.domain.transfers import (
    TransferFailureStage,
    TransferKind,
    TransferMetrics,
    TransferRun,
    TransferState,
)
from btclone.infrastructure.bisync_runtime import (
    BisyncPreview,
    baseline,
    recovery_copies,
    work_directory,
)
from btclone.infrastructure.config_environment import (
    config_arguments,
    operation_environment,
)
from btclone.infrastructure.config_runtime import verified_executable
from btclone.infrastructure.preview_catalog import PreviewCatalog
from btclone.infrastructure.preview_report import directory_report, file_report
from btclone.infrastructure.process import checked_command
from btclone.infrastructure.process_tree import ProcessTree
from btclone.infrastructure.transfer_arguments import arguments as arguments
from btclone.infrastructure.transfer_diagnostics import (
    TransferErrorOutput,
    retain_log,
    retain_unstructured,
)
from btclone.infrastructure.transfer_local import protect_mount_caches


def metrics(raw: dict[str, Any]) -> TransferMetrics:
    """Absent or hostile counters remain unknown; names and error strings disappear."""

    def number(key: str, integer: bool = True) -> Any:
        value = raw.get(key)
        if (
            not isinstance(value, (int, float))
            or type(value) not in ((int,) if integer else (int, float))
            or not 0 <= value <= 2**63 - 1
            or not math.isfinite(value)
        ):
            return None
        return value

    return TransferMetrics(
        bytes=number("bytes"),
        total=number("totalBytes"),
        speed=number("speed", False),
        eta=number("eta", False),
        errors=number("errors"),
        transfers=number("transfers"),
        checks=number("checks"),
        deletes=number("deletes"),
        retries=number("retryError"),
    )


class TransferProcess:
    """The worker owns lifecycle; bounded drainers publish counters and safe errors.

    Cancellation closes only this child's Windows Job, then awaits observed exit.
    It cannot undo already committed remote writes. Durable history retains only
    redacted errors; preview paths belong to the disposable session catalog.
    """

    def __init__(
        self,
        context: LaunchContext,
        run: TransferRun,
        local_roots: tuple[str, ...] = (),
    ) -> None:
        self.context, self.run = context, run
        self.local_roots = local_roots
        self.bandwidth = run.profile.bandwidth
        self.process: subprocess.Popen[bytes] | None = None
        self.tree: ProcessTree | None = None
        self.lock = threading.Lock()
        self.error_output = TransferErrorOutput()
        self.readers: list[threading.Thread] = []
        self.issue = Issue.NONE
        self.cancelled = False
        self.started = time.monotonic()
        self.catalog: PreviewCatalog | BisyncPreview | None = None

    def start(
        self,
        source: str,
        destination: str,
        backup: str,
        cancel: threading.Event,
        *,
        source_backup: str = "",
    ) -> None:
        with verified_executable(self.context, cancel) as executable:
            if cancel.is_set():
                raise OperationError(Issue.CANCELLED)
            if self.local_roots:
                protect_mount_caches(
                    Path(self.context.state_directory), self.local_roots, cancel
                )
            if self.run.preview:
                self.catalog = (
                    BisyncPreview(Path(self.context.state_directory), self.run.run_id)
                    if self.run.profile.kind == TransferKind.BISYNC
                    else PreviewCatalog(
                        Path(self.context.state_directory), self.run.run_id
                    )
                )
            options = arguments(
                self.run,
                source,
                destination,
                backup,
                source_backup=source_backup,
                bandwidth=self.bandwidth,
            )
            if self.run.profile.kind == TransferKind.BISYNC:
                work = work_directory(
                    Path(self.context.state_directory),
                    self.run,
                    source,
                    destination,
                )
                if isinstance(self.catalog, BisyncPreview):
                    self.catalog.directory = work
                    self.catalog.baseline = baseline(work, cancel)
                    if self.run.profile.bisync.check_sync == "only":
                        work = self.catalog.isolate_check_only(
                            Path(self.context.state_directory), cancel
                        )
                    elif self.run.profile.bisync.recover:
                        recovery_copies(work, cancel)
                        if baseline(work, cancel) != self.catalog.baseline:
                            raise OperationError(Issue.TRANSFER_REVIEW)
                options += ["--workdir", str(work)]
            if cancel.is_set():
                raise OperationError(Issue.CANCELLED)
            self.process = subprocess.Popen(  # noqa: S603 -- held executable, typed arguments
                checked_command(
                    [
                        str(executable),
                        *options,
                        *config_arguments(
                            Path(self.context.binding.path),
                            self.context.binding.credential,
                            directory=self.context.state_directory,
                        ),
                    ]
                ),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                shell=False,
                cwd=self.context.binding.cwd,
                env=operation_environment(self.context.binding.location_context),
                creationflags=subprocess.CREATE_NO_WINDOW | 0x00000004,
            )
            try:
                self.tree = ProcessTree(self.process.pid)
            except Exception:
                self.process.kill()
                self.process.wait(timeout=3)
                for stream in (self.process.stdout, self.process.stderr):
                    if stream:
                        stream.close()
                raise
        for stream, report in (
            (self.process.stdout, True),
            (self.process.stderr, False),
        ):
            if stream is None:
                raise OperationError(Issue.TRANSFER_FAILED)
            thread = threading.Thread(
                target=self._read,
                args=(stream, report),
                name="transfer-report" if report else "transfer-stats",
                daemon=True,
            )
            self.readers.append(thread)
            thread.start()

    def _read(self, stream: Any, report: bool) -> None:
        discarding = False
        try:
            while line := stream.readline(65538):
                if discarding:
                    discarding = not line.endswith(b"\n")
                    continue
                if len(line) > 65536:
                    self.issue = Issue.OUTPUT_LIMIT
                    discarding = not line.endswith(b"\n")
                    with self.lock:
                        self.run = replace(self.run, diagnostics_truncated=True)
                        if not report:
                            self.error_output.incomplete = True
                    # Continue draining while the worker stops the owned child.
                    continue
                with self.lock:
                    if report:
                        self._read_report(line)
                    else:
                        self._read_log(line)
        except OSError:
            self.issue = Issue.TRANSFER_FAILED

    def _read_report(self, line: bytes) -> None:
        """Consume a bounded combined-report line under the caller's run lock."""
        if not self.run.preview or self.run.profile.kind == TransferKind.BISYNC:
            # Real operations use the exit code and JSON log for status.
            return
        key = {
            b"+ ": "added",
            b"* ": "changed",
            b"- ": "removed",
            b"= ": "matched",
            b"! ": "report_errors",
        }.get(line[:2])
        if key is None:
            self.issue = Issue.TRANSFER_FAILED
        else:
            self.run = replace(
                self.run,
                **{key: min(getattr(self.run, key) + 1, 2**63 - 1)},
            )
            if isinstance(self.catalog, PreviewCatalog):
                try:
                    file_report(
                        self.catalog,
                        self.run.profile.kind,
                        line,
                        preview=self.run.preview,
                    )
                except ValueError, OperationError:
                    self.catalog.failed = True
                    self.issue = Issue.OUTPUT_LIMIT

    def _read_log(self, line: bytes) -> None:
        """Consume bounded JSON diagnostics under the same lock as run counters."""
        try:
            raw = json.loads(line)
            if self.run.profile.kind == TransferKind.BISYNC and not isinstance(
                raw, dict
            ):
                self.issue = Issue.TRANSFER_FAILED
            if isinstance(raw, dict) and isinstance(
                cast(dict[str, Any], raw).get("stats"), dict
            ):
                self.run = replace(
                    self.run,
                    metrics=metrics(cast(dict[str, Any], raw)["stats"]),
                )
            if isinstance(raw, dict):
                entry = cast(dict[str, Any], raw)
                if isinstance(self.catalog, BisyncPreview):
                    try:
                        self.catalog.add(entry)
                    except OperationError as exc:
                        self.issue = exc.issue
                elif self.catalog and self.run.preview:
                    try:
                        directory_report(self.catalog, self.run.profile.kind, entry)
                    except ValueError, OperationError:
                        self.catalog.failed = True
                        self.issue = Issue.OUTPUT_LIMIT
                self.run = retain_log(self.run, entry, self.error_output)
        except ValueError, TypeError, OverflowError, RecursionError:
            if self.run.profile.kind == TransferKind.BISYNC:
                self.issue = Issue.TRANSFER_FAILED
            # Early startup failures can precede JSON logging.
            self.run = retain_unstructured(
                self.run, line.decode("utf-8", "replace"), self.error_output
            )

    def stop_after_failed_start(self, issue: Issue) -> None:
        """Preserve the launch failure while releasing the owned process tree."""
        with self.lock:
            self.run = replace(
                self.run, issue=issue, failure_stage=TransferFailureStage.START
            )
        if self.tree:
            self.tree.close()

    def request_cancel(self) -> None:
        if self.process is not None and self.process.poll() is None:
            self.cancelled = True
            with self.lock:
                self.run = replace(self.run, state=TransferState.CANCELLING)
            if self.tree:
                self.tree.close()

    def _finish_catalog(self, code: int) -> None:
        """Finalize only drained evidence; keep real and ambiguous errors blocking."""
        if self.catalog is None or self.catalog.finalized:
            return
        clean_exit = (
            code == 0
            and self.issue == Issue.NONE
            and not self.cancelled
            and self.run.failure_stage != TransferFailureStage.START
        )
        try:
            if (
                clean_exit
                and self.run.profile.kind == TransferKind.MOVE
                and isinstance(self.catalog, PreviewCatalog)
                and self.run.report_errors
                and self.run.metrics.errors == 0
                and not self.run.diagnostics
                and not self.run.diagnostics_truncated
            ):
                explained = self.catalog.explained_move_errors(preview=self.run.preview)
                if not self.run.preview and (
                    self.run.metrics.deletes is None
                    or explained > self.run.metrics.deletes
                ):
                    explained = 0
                if explained > self.run.report_errors:
                    raise OperationError(Issue.OUTPUT_LIMIT)
                self.run = replace(
                    self.run, report_errors=self.run.report_errors - explained
                )
        except OperationError as exc:
            self.issue = exc.issue
        try:
            self.catalog.finish(
                clean_exit
                and self.issue == Issue.NONE
                and not self.run.report_errors
                and not self.run.metrics.errors,
                self.run if self.run.preview else None,
            )
        except OperationError as exc:
            self.issue = exc.issue
        finally:
            if not self.run.preview:
                self.catalog.close()
                self.catalog = None

    def inspect(self) -> TransferRun:
        process = self.process
        if process is None:
            raise OperationError(Issue.TRANSFER_FAILED)
        if self.issue != Issue.NONE and self.tree:
            self.tree.close()
        code = process.poll()
        if code is not None and self.tree:
            self.tree.close()
            self.tree = None
        if code is None or any(t.is_alive() for t in self.readers):
            with self.lock:
                return self.run
        for stream in (process.stdout, process.stderr):
            if stream:
                stream.close()
        with self.lock:
            self._finish_catalog(code)
            issue = self.issue
            if self.run.failure_stage == TransferFailureStage.START:
                issue = self.run.issue
                state = (
                    TransferState.CANCELLED
                    if issue == Issue.CANCELLED
                    else TransferState.FAILED
                )
            elif self.cancelled:
                state, issue = TransferState.CANCELLED, Issue.CANCELLED
            elif (
                code != 0
                or issue != Issue.NONE
                or (
                    self.run.preview
                    and (self.run.report_errors or (self.run.metrics.errors or 0) > 0)
                )
            ):
                state, issue = (
                    TransferState.FAILED,
                    issue if issue != Issue.NONE else Issue.TRANSFER_FAILED,
                )
            else:
                state = (
                    TransferState.REVIEW
                    if self.run.preview
                    else TransferState.SUCCEEDED
                )
            self.run = replace(
                self.run,
                state=state,
                exit_code=code,
                issue=issue,
                finished_at=datetime.now(UTC).isoformat(),
            )
            return self.run
