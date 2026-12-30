"""Observe real in-flight rclone ETA in both configuration protection modes."""

import time
from dataclasses import replace
from pathlib import Path

import pytest
from test_crypt_remotes_integration import ready
from test_transfers_integration import wait

from btclone.application.transfers import TransferService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.transfers import Endpoint, TransferProfile, TransferState


@pytest.mark.integration
@pytest.mark.parametrize(
    "source,mode",
    [
        (ConfigSourceMode.RCLONE_DEFAULT, ConfigProtectionMode.PLAINTEXT),
        (ConfigSourceMode.EXPLICIT_PATH, ConfigProtectionMode.ENCRYPTED),
    ],
)
def test_real_transfer_reports_positive_eta_before_completion(
    configs, monkeypatch, source, mode
):
    config, _, root = ready(configs, mode, source, monkeypatch)
    binding = config.verified_active()
    original = Path(binding.path).read_bytes()
    src, dst = root / "eta-source", root / "eta-destination"
    src.mkdir()
    # rclone reports integer seconds and transfers in bursts. With a short
    # payload it can legitimately report 2 twice, then jump straight to 0.
    # Leave enough measured transfer time for distinct positive estimates.
    payload = b"measured ETA regression\n" * 150_000
    (src / "content.bin").write_bytes(payload)
    service = TransferService(config)
    profile = replace(
        TransferProfile.new(
            binding.config_id, "measured ETA", Endpoint(str(src)), Endpoint(str(dst))
        ),
        bandwidth=128 * 1024,
    )
    service.save(profile)
    service.preview(profile.profile_id)
    review = wait(service)
    assert review.state == TransferState.REVIEW and not dst.exists()
    service.execute(review.run_id, confirmed=True)
    observed = []
    deadline = time.monotonic() + 60
    try:
        while time.monotonic() < deadline:
            result = service.poll()
            assert result is not None
            if result.state == TransferState.RUNNING and result.metrics.eta:
                observed.append(result.metrics)
            if not result.state.active:
                break
            time.sleep(0.1)
        else:
            pytest.fail("Real ETA transfer exceeded its test deadline")
        assert result.state == TransferState.SUCCEEDED
        assert observed, "No positive ETA was observed during the real transfer"
        assert any(m.eta < observed[0].eta for m in observed)
        assert all(0 < m.bytes < m.total and m.speed > 0 for m in observed)
        assert result.metrics.bytes == len(payload)
        assert result.metrics.eta == 0
        assert (dst / "content.bin").read_bytes() == payload
        assert Path(binding.path).read_bytes() == original
        assert config.repository.active() == binding
        assert service.history()[0] == result
    finally:
        if service.active():
            service.cancel.set()
            wait(service)
