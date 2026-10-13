import json

import pytest

from rclone_manager.domain.models import Issue
from rclone_manager.infrastructure.activity import activity_logger, history, record
from rclone_manager.infrastructure.paths import prepare_directory


def test_activity_persists_only_codes_and_rejects_untrusted_text(workspace):
    prepare_directory(workspace)
    logger = activity_logger(workspace)
    try:
        event = record(logger, "error", Issue.VERSION)
        with pytest.raises(ValueError):
            record(logger, "password=secret-canary")
        assert history(workspace) == (event,)
        content = (workspace / "activity.jsonl").read_text(encoding="utf-8")
        assert "secret-canary" not in content
        assert json.loads(content)["issue"] == "version"
    finally:
        for handler in logger.handlers:
            handler.close()


def test_invalid_log_records_and_retention(workspace):
    prepare_directory(workspace)
    path = workspace / "activity.jsonl"
    valid = json.dumps(
        {"time": "2026-10-13T10:00:00+00:00", "code": "startup", "issue": "none"}
    )
    path.write_text("not-json\n{}\n[]\n" + (valid + "\n") * 210, encoding="utf-8")
    assert len(history(workspace)) == 200


def test_log_write_failure_is_not_silently_reported_as_success(workspace, monkeypatch):
    prepare_directory(workspace)
    logger = activity_logger(workspace)
    try:

        class FailingStream:
            def write(self, *args):
                raise OSError("sensitive-canary")

            def flush(self):
                pass

            def close(self):
                pass

        handler = logger.handlers[0]
        handler.stream.close()
        handler.stream = FailingStream()
        with pytest.raises(OSError, match="Activity persistence failed"):
            record(logger, "startup")
    finally:
        for handler in logger.handlers:
            handler.close()
