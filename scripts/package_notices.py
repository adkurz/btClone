"""Write third-party notices for the verified installer payload."""

from collections.abc import Iterable
from importlib.metadata import Distribution
from pathlib import Path

ASYNCSSH_LICENSE = "EPL-2.0 OR GPL-2.0-or-later"


def write_third_party_notices(
    destination: Path, distributions: Iterable[Distribution]
) -> None:
    """Include build-tool notices and source links for bundled libraries."""
    notices = [
        "Build-environment notices include development tools as well as runtime dependencies."
    ]
    installed = {item.metadata["Name"].casefold(): item for item in distributions}
    if "asyncssh" not in installed:
        raise ValueError("Missing AsyncSSH distribution for third-party notices")
    installed.pop("paramiko", None)
    for key, distribution in sorted(installed.items()):
        name = distribution.metadata["Name"]
        license_name = distribution.metadata.get(
            "License-Expression"
        ) or distribution.metadata.get("License")
        notices.append(
            f"{name} {distribution.version}: {license_name or 'See upstream distribution'}"
        )
        if key == "asyncssh":
            notices.extend(_asyncssh_notices(distribution, license_name))
            continue
        if key == "certifi":
            notices.extend(_certifi_notices(distribution, license_name))
            continue
        for file in distribution.files or ():
            if "license" in file.name.casefold() or "copying" in file.name.casefold():
                source = Path(distribution.locate_file(file))
                if source.is_file() and source.stat().st_size < 1024 * 1024:
                    notices.append(source.read_text(encoding="utf-8", errors="replace"))
    destination.write_text("\n\n".join(notices), encoding="utf-8")


def _asyncssh_notices(
    distribution: Distribution, license_name: str | None
) -> tuple[str, str]:
    if license_name != ASYNCSSH_LICENSE:
        raise ValueError("Unexpected AsyncSSH licensing metadata")
    for file in distribution.files or ():
        if file.parts[-2:] == ("licenses", "LICENSE"):
            license_text = Path(distribution.locate_file(file)).read_text(
                encoding="utf-8"
            )
            if license_text.startswith("Eclipse Public License - v 2.0"):
                return (
                    "Copyright (c) 2013-2026 by Ron Frederick <ronf@timeheart.net> and others.\n"
                    "AsyncSSH is distributed with btClone under the Eclipse Public License 2.0.\n"
                    "The corresponding AsyncSSH source code is available under this license "
                    "as a source distribution at\n"
                    f"https://pypi.org/project/asyncssh/{distribution.version}/#files",
                    license_text,
                )
    raise ValueError("Missing AsyncSSH EPL-2.0 license text in the installed wheel")


def _certifi_notices(
    distribution: Distribution, license_name: str | None
) -> tuple[str, str]:
    if license_name != "MPL-2.0":
        raise ValueError("Unexpected certifi licensing metadata")
    for file in distribution.files or ():
        if file.parts[-2:] == ("licenses", "LICENSE"):
            source = Path(distribution.locate_file(file))
            if source.is_file():
                license_text = source.read_text(encoding="utf-8")
                if "Mozilla Public License" in license_text:
                    return (
                        "Certifi is distributed with btClone under the Mozilla Public License 2.0.\n"
                        "The corresponding certifi source code is available under this license "
                        "as a source distribution at\n"
                        f"https://pypi.org/project/certifi/{distribution.version}/#files",
                        license_text,
                    )
    raise ValueError("Missing certifi MPL-2.0 notice in the installed wheel")
