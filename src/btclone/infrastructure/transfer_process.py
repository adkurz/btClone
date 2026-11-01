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
from btclone.infrastructure.config_files import observe
from btclone.infrastructure.config_runtime import verified_executable
from btclone.infrastructure.preview_catalog import PreviewCatalog
from btclone.infrastructure.preview_report import directory_report, file_report
from btclone.infrastructure.process_tree import ProcessTree
from btclone.infrastructure.transfer_diagnostics import retain, retain_unstructured
from btclone.infrastructure.transfer_local import validate_trees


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


def arguments(
    run: TransferRun,
    source: str,
    destination: str,
    backup: str,
    *,
    source_backup: str = "",
) -> list[str]:
    """Only typed options; never accept a user-supplied command or backend override."""
    p = run.profile
    result = [
        p.kind.value,
        source,
        destination,
        "--use-json-log",
        "--stats",
        "1s",
        "--stats-log-level",
        "NOTICE",
        "--log-level",
        "NOTICE",
    ]
    if p.kind == TransferKind.BISYNC:
        result += p.bisync.arguments()
        if run.bisync_resync:
            result.append("--resync")
            if run.bisync_resync != "default":
                result += ["--resync-mode", run.bisync_resync]
        if source_backup:
            result += ["--backup-dir1", source_backup.rstrip("/\\") + "/" + run.run_id]
    else:
        result += ["--combined", "-", "--retries", "1"]
    # High-level replay duplicates combined reports and would bypass fresh review.
    # All tuning options are omitted unless the user explicitly saved a value.
    for flag, value in (("--transfers", p.transfers), ("--checkers", p.checkers)):
        if value is not None:
            result += [flag, str(value)]
    if p.kind == TransferKind.MOVE:
        # Whole-directory server moves bypass per-file combined reports. Keep
        # both preview and execution on rclone's observable per-file path.
        result += ["--disable", "DirMove"]
    if run.preview:
        result.append("--dry-run")
    if run.additions_only:
        # Skip observed existing files; exclusive destination access is required.
        result.append("--ignore-existing")
    if p.kind == TransferKind.SYNC and not run.preview and p.max_delete is not None:
        result += ["--max-delete", str(p.max_delete)]
    if p.bandwidth is not None:
        result += ["--bwlimit", str(p.bandwidth) + "B"]
    if p.checksum:
        result.append("--checksum")
    else:
        # A saved false remains false even if a future rclone changes its default.
        result.append("--checksum=false")
    if backup:
        # A distinct directory for every actual run retains previous versions.
        result += [
            "--backup-dir2" if p.kind == TransferKind.BISYNC else "--backup-dir",
            backup.rstrip("/\\") + "/" + run.run_id,
        ]
    for flag, patterns in (("--include", p.includes), ("--exclude", p.excludes)):
        for pattern in patterns:
            result += [flag, pattern]
    return result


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
        self.bisync_roots: tuple[str, ...] = ()
        self.process: subprocess.Popen[bytes] | None = None
        self.tree: ProcessTree | None = None
        self.lock = threading.Lock()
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
            validate_trees(self.local_roots, cancel)
            if (
                observe(Path(self.context.binding.path))
                != self.context.binding.observation
            ):
                raise OperationError(Issue.CONFIG_CONFLICT)
            if self.run.preview:
                self.catalog = (
                    BisyncPreview(self.run.run_id)
                    if self.run.profile.kind == TransferKind.BISYNC
                    else PreviewCatalog(
                        Path(self.context.state_directory), self.run.run_id
                    )
                )
            options = arguments(
                self.run, source, destination, backup, source_backup=source_backup
            )
            if self.run.profile.kind == TransferKind.BISYNC:
                work = work_directory(
                    Path(self.context.state_directory),
                    self.run,
                    source,
                    destination,
                    local_roots=self.bisync_roots,
                )
                if isinstance(self.catalog, BisyncPreview):
                    self.catalog.directory = work
                    self.catalog.baseline = baseline(work)
                    if self.run.profile.bisync.check_sync == "only":
                        work = self.catalog.isolate_check_only(
                            Path(self.context.state_directory), cancel
                        )
                    elif self.run.profile.bisync.recover:
                        recovery_copies(work, cancel)
                        if baseline(work) != self.catalog.baseline:
                            raise OperationError(Issue.TRANSFER_REVIEW)
                options += ["--workdir", str(work)]
            self.process = subprocess.Popen(  # noqa: S603 -- held executable, typed arguments
                [
                    str(executable),
                    *options,
                    *config_arguments(
                        Path(self.context.binding.path),
                        self.context.binding.credential,
                        directory=self.context.state_directory,
                    ),
                ],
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
                    # Continue draining while the worker stops the owned child.
                    continue
                with self.lock:
                    if report and self.run.profile.kind == TransferKind.BISYNC:
                        # Bisync has no stdout report. Drain unexpected output
                        # without interpreting it as one-way comparison evidence.
                        if line.strip():
                            self.issue = Issue.TRANSFER_FAILED
                    elif report:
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
                                        self.catalog, self.run.profile.kind, line
                                    )
                                except ValueError, OperationError:
                                    self.catalog.failed = True
                                    self.issue = Issue.OUTPUT_LIMIT
                    else:
                        try:
                            raw = json.loads(line)
                            if (
                                self.run.profile.kind == TransferKind.BISYNC
                                and not isinstance(raw, dict)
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
                                    self.catalog.add(entry)
                                elif self.catalog:
                                    try:
                                        directory_report(
                                            self.catalog, self.run.profile.kind, entry
                                        )
                                    except ValueError, OperationError:
                                        self.catalog.failed = True
                                        self.issue = Issue.OUTPUT_LIMIT
                                message = entry.get("msg")
                                if entry.get("level") in (
                                    "error",
                                    "fatal",
                                    "critical",
                                    "alert",
                                    "emergency",
                                ) and isinstance(message, str):
                                    obj = entry.get("object", "")
                                    self.run = retain(
                                        self.run,
                                        message,
                                        obj if isinstance(obj, str) else "",
                                    )
                        except ValueError, TypeError, OverflowError, RecursionError:
                            if self.run.profile.kind == TransferKind.BISYNC:
                                self.issue = Issue.TRANSFER_FAILED
                            # Early startup failures can precede JSON logging.
                            # Apply the same redaction; never store raw stderr.
                            self.run = retain_unstructured(
                                self.run, line.decode("utf-8", "replace")
                            )
        except OSError:
            self.issue = Issue.TRANSFER_FAILED

    def request_cancel(self) -> None:
        if self.process is not None and self.process.poll() is None:
            self.cancelled = True
            with self.lock:
                self.run = replace(self.run, state=TransferState.CANCELLING)
            if self.tree:
                self.tree.close()

    def inspect(self) -> TransferRun:
        process = self.process
        if process is None:
            raise OperationError(Issue.TRANSFER_FAILED)
        # Bisync keeps rclone's unlimited whole-job duration. Request timeouts,
        # bounded pipe reads and explicit cancellation still apply.
        expired = (
            self.run.profile.kind != TransferKind.BISYNC
            and time.monotonic() - self.started > 86400
        )
        if self.issue != Issue.NONE or expired:
            if self.issue == Issue.NONE:
                self.issue = Issue.TIMEOUT
            if self.tree:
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
            if self.catalog and not self.catalog.finalized:
                try:
                    self.catalog.finish(
                        code == 0
                        and self.issue == Issue.NONE
                        and not self.cancelled
                        and not self.run.report_errors
                        and not self.run.metrics.errors,
                        self.run,
                    )
                except OperationError as exc:
                    self.issue = exc.issue
            issue = self.issue
            if self.cancelled:
                state, issue = TransferState.CANCELLED, Issue.CANCELLED
            elif (
                code != 0
                or issue != Issue.NONE
                or self.run.report_errors
                or (self.run.metrics.errors or 0) > 0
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
