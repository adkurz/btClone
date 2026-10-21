import json

import pytest

from btclone.domain.models import Issue
from btclone.infrastructure.activity import activity_logger, history, record
from btclone.infrastructure.paths import prepare_directory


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


def test_rotated_history_validates_records_and_excludes_arbitrary_fields(workspace):
    prepare_directory(workspace)
    canary = "private-activity-field"
    (workspace / "activity.jsonl.2").write_text(
        json.dumps(
            {
                "time": "2026-10-20T08:00:00Z",
                "code": "login",
                "issue": "none",
                "secret": canary,
            }
        ),
        encoding="utf-8",
    )
    (workspace / "activity.jsonl.1").write_text(
        json.dumps({"time": "2026-10-20T08:00:00Z", "code": canary, "issue": "none"}),
        encoding="utf-8",
    )
    (workspace / "activity.jsonl").write_text(
        "\n".join(
            json.dumps(item)
            for item in [
                [],
                {},
                {"time": "2026-10-20T00:00:00", "code": "startup", "issue": "none"},
                {"time": "2026-10-20T00:00:00Z", "code": "startup", "issue": "bad"},
                {"time": "2026-10-20T09:00:00Z", "code": "startup", "issue": "none"},
            ]
        ),
        encoding="utf-8",
    )
    events = history(workspace)
    assert [event.code for event in events] == ["login", "startup"]
    assert events[0].timestamp < events[1].timestamp
    assert canary not in repr(events)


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
