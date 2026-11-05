"""Use bounded local timing hints for ordering only, never for test selection."""

import json
import math
import xml.etree.ElementTree as ET
from pathlib import Path

MAX_REPORT_BYTES = 8 * 1024 * 1024


def read_durations(directory: Path) -> dict[str, float]:
    """Read pytest JUnit timings, including setup/teardown, without trusting IDs.

    The caller intersects these hints with a fresh collection. Missing, damaged
    or historical reports can affect scheduling quality only, never test results.
    """
    durations: dict[str, float] = {}
    try:
        for name in ("parallel.xml", "serial.xml"):
            path = directory / name
            if not path.exists():
                continue
            if path.stat().st_size > MAX_REPORT_BYTES:
                return {}
            tree = ET.fromstring(path.read_bytes())
            for case in tree.iter("testcase"):
                module = case.attrib["classname"].split(".")
                # pytest encodes classes after the module. Repository tests use
                # top-level functions; ignore other shapes rather than guess.
                if len(module) != 2 or module[0] != "tests":
                    continue
                node = "/".join(module) + ".py::" + case.attrib["name"]
                seconds = float(case.attrib["time"])
                if not math.isfinite(seconds) or not 0 <= seconds <= 86400:
                    return {}
                durations[node] = durations.get(node, 0.0) + seconds
    except OSError, ET.ParseError, ValueError, KeyError:
        return {}
    return durations


def recent_durations(root: Path) -> dict[str, float]:
    """Prefer the latest complete full run, then a complete standalone run."""
    for pattern in (
        "target/checks/*/full/complete.json",
        "target/test-runs/*/complete.json",
    ):
        try:
            reports = sorted(
                root.glob(pattern), key=lambda p: p.stat().st_mtime, reverse=True
            )
        except OSError:
            continue
        for report in reports[:10]:
            try:
                data = json.loads(report.read_text(encoding="utf-8"))
                if not isinstance(data, dict) or type(data.get("tests")) is not int:
                    continue
                if durations := read_durations(report.parent):
                    return durations
            except OSError, ValueError:
                continue
    return {}


def longest_first(nodes: list[str], durations: dict[str, float]) -> list[str]:
    """Leave unknown cases first so new slow tests cannot hide at the tail.

    Stable sorting preserves collection order on ties. Serial tests never use
    this ordering because their shared-resource and fixture order is retained.
    """
    return sorted(nodes, key=lambda node: durations.get(node, math.inf), reverse=True)
