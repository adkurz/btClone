"""Dependency failures retain uncertain evidence and never repeat external mutations."""

from dataclasses import replace
from pathlib import Path

import pytest
from test_installations import local_msi, setup

from rclone_manager.domain.installation import Dependency, InstallRecord, Stage
from rclone_manager.domain.models import Assessment, Issue, OperationError, State
from rclone_manager.infrastructure import dependency_installer as installers


@pytest.mark.parametrize(
    "fault", ["changed_offer", "destination", "cancel", "initial_journal"]
)
def test_install_preconditions_prevent_download_and_preserve_existing_files(
    workspace, monkeypatch, fault
):
    backend, probe, store = setup(workspace)
    offer = backend.offer(Dependency.RCLONE)
    expected = Issue.HASH
    if fault == "changed_offer":
        offer = replace(offer, destination=offer.destination + ".changed")
    elif fault == "destination":
        target = Path(offer.destination).parent
        target.mkdir(parents=True)
        (target / "user-file").write_bytes(b"retained")
        expected = Issue.DESTINATION
    elif fault == "cancel":
        backend.cancel.set()
        expected = Issue.CANCELLED
    else:

        def failed(*args):
            raise OperationError(Issue.STATE_STORAGE)

        monkeypatch.setattr(store, "save_run", failed)
        expected = Issue.STATE_STORAGE
    monkeypatch.setattr(
        backend.downloader,
        "download",
        lambda *args: pytest.fail("No download without verified preconditions"),
    )
    with pytest.raises(OperationError) as failure:
        backend.install(offer, lambda value: None)
    assert failure.value.issue == expected
    assert store.runs() == ()
    if fault == "destination":
        assert (target / "user-file").read_bytes() == b"retained"
    if fault == "initial_journal":
        assert list(backend.files.staging.iterdir()) == []


def test_changed_winfsp_presence_after_download_prevents_launch(workspace, monkeypatch):
    backend, probe, store = setup(workspace)
    local_msi(backend, monkeypatch)

    def verified(*args):
        probe.current = Assessment(State.READY)

    monkeypatch.setattr(installers, "verify_msi", verified)
    monkeypatch.setattr(
        installers,
        "run_installer",
        lambda *args: pytest.fail("New external presence must not be overwritten"),
    )
    with pytest.raises(OperationError) as failure:
        backend.install(backend.offer(Dependency.WINFSP), lambda value: None)
    assert failure.value.issue == Issue.ALREADY_INSTALLED
    assert store.runs() == () and store.records() == ()


def test_unreadable_journal_after_failure_retains_staging(workspace, monkeypatch):
    backend, probe, store = setup(workspace)
    original = store.runs

    def download(*args):
        def failed():
            raise OperationError(Issue.STATE_STORAGE)

        monkeypatch.setattr(store, "runs", failed)
        raise OperationError(Issue.DOWNLOAD)

    monkeypatch.setattr(backend.downloader, "download", download)
    with pytest.raises(OperationError) as failure:
        backend.install(backend.offer(Dependency.RCLONE), lambda value: None)
    assert failure.value.issue == Issue.OUTCOME_UNKNOWN
    monkeypatch.setattr(store, "runs", original)
    assert len(store.runs()) == 1
    assert Path(store.runs()[0].directory).is_dir()


@pytest.mark.parametrize(
    "fault", ["existing_candidate", "wrong_version", "failed_final_probe"]
)
def test_rclone_commit_rejects_unverified_candidate_or_postcommit_state(
    workspace, monkeypatch, fault
):
    backend, probe, store = setup(workspace)
    artifact = backend.artifacts[Dependency.RCLONE]
    run = backend.files.prepare(backend.offer(Dependency.RCLONE))
    store.save_run(run)
    if fault == "existing_candidate":
        Path(run.candidate).mkdir()
    else:
        monkeypatch.setattr(
            installers,
            "extract_rclone",
            lambda artifact, archive, directory, cancel: (
                directory / "rclone.exe"
            ).write_bytes(b"test-only non-executable"),
        )
        calls = []

        def assessment(path):
            calls.append(path)
            return Assessment(
                State.INVALID
                if fault == "wrong_version" or len(calls) > 1
                else State.READY,
                path=path,
                version=artifact.version,
                sha256="a" * 64,
            )

        monkeypatch.setattr(probe, "rclone", assessment)
    with pytest.raises(OperationError) as failure:
        backend._rclone(artifact, workspace / "fixture.zip", run, lambda value: None)
    expected = (
        Issue.DESTINATION
        if fault == "existing_candidate"
        else Issue.VERSION
        if fault == "wrong_version"
        else Issue.OUTCOME_UNKNOWN
    )
    assert failure.value.issue == expected
    assert Path(run.destination).exists() == (fault == "failed_final_probe")
    assert store.runs()


@pytest.mark.parametrize(
    "outcome", ["running", "missing_after_restart", "check_failed", "no_boot"]
)
def test_unknown_msi_reconciliation_preserves_or_resolves_only_observed_state(
    workspace, monkeypatch, outcome
):
    backend, probe, store = setup(workspace)
    run = backend.files.prepare(backend.offer(Dependency.WINFSP))
    run = replace(
        run,
        stage=Stage.UNKNOWN,
        boot="" if outcome == "no_boot" else "old-boot",
        pid=77,
        process_created="observed-created",
    )
    store.save_run(run)
    marker = Path(run.directory) / "artifact.bin"
    marker.write_bytes(b"retained-installer-evidence")
    monkeypatch.setattr(
        installers, "installer_running", lambda *args: outcome == "running"
    )
    monkeypatch.setattr(installers, "boot_identity", lambda *args: "new-boot")
    if outcome == "check_failed":
        probe.current = Assessment(State.FAILED)
    events = []
    backend.reconcile(events.append)
    assert events[-1].stage == (
        Stage.FAILED if outcome == "missing_after_restart" else Stage.UNKNOWN
    )
    assert marker.exists() == (outcome != "missing_after_restart")
    assert bool(store.runs()) == (outcome != "missing_after_restart")
    assert store.records() == ()


def test_changed_rclone_reconciliation_destination_is_not_cleanup_authority(
    workspace, monkeypatch
):
    backend, probe, store = setup(workspace)
    run = backend.files.prepare(backend.offer(Dependency.RCLONE))
    run = replace(
        run,
        stage=Stage.UNKNOWN,
        executable_sha256="a" * 64,
        destination=str(workspace / "external.exe"),
    )
    store.save_run(run)
    marker = Path(run.directory) / "artifact.bin"
    marker.write_bytes(b"retained")
    monkeypatch.setattr(
        probe,
        "rclone",
        lambda path: Assessment(State.READY, path=path, sha256="a" * 64),
    )
    with pytest.raises(OperationError) as failure:
        backend.reconcile(lambda value: None)
    assert failure.value.issue == Issue.OUTCOME_UNKNOWN
    assert marker.read_bytes() == b"retained"
    assert store.runs() == (run,)


@pytest.mark.parametrize("restarted", [False, True])
def test_restart_record_requires_observed_boot_change_and_runtime(
    workspace, monkeypatch, restarted
):
    backend, probe, store = setup(workspace)
    run = backend.files.prepare(backend.offer(Dependency.WINFSP))
    store.save_run(run)
    record = InstallRecord(
        Dependency.WINFSP,
        "2.1.25156",
        "C:/fixture/runtime.dll",
        "shared_external",
        "a" * 64,
        "old-boot",
    )
    store.finish(replace(run, stage=Stage.RESTART_REQUIRED), record)
    probe.current = Assessment(State.READY)
    monkeypatch.setattr(
        installers,
        "boot_identity",
        lambda *args: "new-boot" if restarted else "old-boot",
    )
    events = []
    backend.reconcile(events.append)
    assert events[-1].stage == (Stage.READY if restarted else Stage.RESTART_REQUIRED)


def test_installation_path_validation_rejects_existing_destination_and_bad_candidate(
    workspace, monkeypatch
):
    backend, probe, store = setup(workspace)
    offer = backend.offer(Dependency.RCLONE)
    with pytest.raises(OperationError):
        backend.files.prepare(
            replace(offer, destination=str(workspace / "elsewhere/rclone.exe"))
        )
    run = backend.files.prepare(offer)
    with pytest.raises(OperationError):
        backend.files.validate_run(replace(run, id="invalid"))
    with pytest.raises(OperationError):
        backend.files.validate_run(replace(run, candidate=str(workspace)))
    original = Path.exists
    with monkeypatch.context() as patch:
        patch.setattr(
            Path,
            "exists",
            lambda path: False if path == Path("C:/") else original(path),
        )
        with pytest.raises(OperationError) as failure:
            backend.files._create(Path("C:/"))
        assert failure.value.issue == Issue.DESTINATION
    assert Path(run.directory).is_dir()
