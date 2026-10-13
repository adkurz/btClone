"""Immutable reviewed download records; no runtime lookup of a latest release."""

import json
import re
from importlib.resources import files
from typing import cast
from urllib.parse import urlsplit

from rclone_manager.domain.installation import Artifact, Dependency
from rclone_manager.domain.models import Issue, OperationError


def approved_artifacts() -> dict[Dependency, Artifact]:
    """Reject malformed packaged policy rather than choosing a weaker source."""
    try:
        resource = files("rclone_manager") / "resources" / "dependency_sources.json"
        data = cast(dict[str, object], json.loads(resource.read_text(encoding="utf-8")))
        if (
            type(data.get("schema_version")) is not int
            or data.get("schema_version") != 1
        ):
            raise ValueError("manifest version")
        entries = cast(list[dict[str, object]], data["artifacts"])
        result: dict[Dependency, Artifact] = {}
        for item in entries:
            dependency = Dependency(cast(str, item["dependency"]))
            artifact = Artifact(
                dependency,
                cast(str, item["version"]),
                cast(str, item["url"]),
                cast(str, item["sha256"]),
                cast(int, item["size"]),
                tuple(cast(list[str], item.get("archive_members", []))),
                cast(str, item.get("publisher", "")),
                cast(str, item.get("certificate_sha256", "")),
            )
            if type(artifact.size) is not int or not all(
                type(name) is str for name in artifact.archive_members
            ):
                raise ValueError("manifest types")
            url = urlsplit(artifact.url)
            if (
                url.scheme != "https"
                or url.username
                or url.password
                or url.fragment
                or url.port not in (None, 443)
                or artifact.size <= 0
                or artifact.size > 128 * 1024 * 1024
                or not re.fullmatch(r"[0-9a-f]{64}", artifact.sha256)
                or not re.fullmatch(r"\d+\.\d+\.\d+", artifact.version)
                or dependency in result
            ):
                raise ValueError("manifest policy")
            if dependency == Dependency.RCLONE:
                expected = f"https://downloads.rclone.org/v{artifact.version}/rclone-v{artifact.version}-windows-amd64.zip"
                if artifact.url != expected or not artifact.archive_members:
                    raise ValueError("rclone source")
            elif (
                url.hostname != "github.com"
                or not url.path.startswith("/winfsp/winfsp/releases/download/")
                or not url.path.endswith(f"/winfsp-{artifact.version}.msi")
                or not artifact.publisher
                or not re.fullmatch(r"[0-9a-f]{64}", artifact.certificate_sha256)
            ):
                raise ValueError("winfsp source")
            result[dependency] = artifact
        if set(result) != set(Dependency):
            raise ValueError("manifest coverage")
        return result
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        raise OperationError(Issue.HASH) from exc
