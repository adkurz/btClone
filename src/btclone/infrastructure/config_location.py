"""Open only the containing directory, never the configuration itself."""

import os
from pathlib import Path

from btclone.domain.models import Issue


def open_configuration_folder(path: str) -> Issue:
    """Ask Explorer to open an absolute source's parent, on the application worker.

    Missing configurations may still have an accessible parent. Never create a
    directory, read config contents, or expose a shell exception in diagnostics.
    """
    source = Path(path)
    try:
        if not source.is_absolute() or not source.parent.is_dir():
            return Issue.PATH
        os.startfile(str(source.parent), "explore")
    except OSError:
        return Issue.PATH
    return Issue.NONE
