"""TLS-only bounded streaming downloads into exclusive private staging files."""

import hashlib
import os
import threading
import time
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import httpx

from rclone_manager.domain.installation import Artifact, Progress, ProgressSink, Stage
from rclone_manager.domain.models import Issue, OperationError


def approved_redirect(artifact: Artifact, url: str) -> bool:
    parts = urlsplit(url)
    if (
        parts.scheme != "https"
        or parts.username
        or parts.password
        or parts.port not in (None, 443)
        or parts.fragment
    ):
        return False
    if url == artifact.url:
        return True
    return (
        urlsplit(artifact.url).hostname == "github.com"
        and parts.hostname == "release-assets.githubusercontent.com"
        and parts.path.startswith("/github-production-release-asset/")
    )


class Downloader:
    def __init__(self, cancel: threading.Event) -> None:
        self.cancel = cancel

    def download(
        self, artifact: Artifact, destination: Path, progress: ProgressSink
    ) -> None:
        deadline = time.monotonic() + 180
        digest = hashlib.sha256()
        received = 0
        url = artifact.url
        try:
            # Never import proxy credentials or TLS-disable settings from the
            # application's environment. Redirects are individually constrained.
            with httpx.Client(
                timeout=httpx.Timeout(5, connect=5),
                trust_env=False,
                follow_redirects=False,
            ) as client:
                for _ in range(4):
                    if not approved_redirect(artifact, url):
                        raise OperationError(Issue.DOWNLOAD)
                    self._check(deadline)
                    with client.stream(
                        "GET", url, headers={"Accept-Encoding": "identity"}
                    ) as response:
                        if response.is_redirect:
                            url = urljoin(url, response.headers["location"])
                            continue
                        response.raise_for_status()
                        if (
                            response.status_code != 200
                            or response.headers.get("content-encoding", "identity")
                            != "identity"
                        ):
                            raise OperationError(Issue.DOWNLOAD)
                        length = response.headers.get("content-length")
                        total = int(length) if length is not None else None
                        if total is not None and total != artifact.size:
                            raise OperationError(Issue.DOWNLOAD)
                        with destination.open("xb") as stream:
                            for chunk in response.iter_raw(65536):
                                self._check(deadline)
                                received += len(chunk)
                                if received > artifact.size:
                                    raise OperationError(Issue.DOWNLOAD)
                                stream.write(chunk)
                                digest.update(chunk)
                                progress(
                                    Progress(
                                        artifact.dependency,
                                        Stage.DOWNLOADING,
                                        received,
                                        total,
                                    )
                                )
                            stream.flush()
                            os.fsync(stream.fileno())
                        if (
                            received != artifact.size
                            or digest.hexdigest() != artifact.sha256
                        ):
                            raise OperationError(Issue.HASH)
                        self._check(deadline)
                        return
                raise OperationError(Issue.DOWNLOAD)
        except OperationError:
            raise
        except (httpx.HTTPError, OSError, ValueError, KeyError) as exc:
            raise OperationError(Issue.DOWNLOAD) from exc

    def _check(self, deadline: float) -> None:
        if self.cancel.is_set():
            raise OperationError(Issue.CANCELLED)
        if time.monotonic() >= deadline:
            raise OperationError(Issue.TIMEOUT)
