"""Reviewed parallel policy and pytest evidence for the local test runner.

Reviewed tests may run independently or in a worker dedicated to one resource.
Unreviewed tests and tests using more than one shared resource run in isolation.
"""

import json
import re
from collections import Counter
from pathlib import Path

import pytest

from scripts.test_resources import parallel_safe
from scripts.test_windows_resources import (
    COMBINED_DRIVE_GROUPS,
    DRIVES,
    DRIVES_PER_POOL,
    pool_compatible,
    shared_resource,
)

DRIVE_POOLS: pytest.StashKey[dict[str, tuple[str, ...]]] = pytest.StashKey()


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption("--gate-plan", metavar="PATH")
    parser.addoption("--gate-results", metavar="PATH")
    parser.addoption("--gate-resources", metavar="PATH")


def pytest_collection_modifyitems(
    config: pytest.Config, items: list[pytest.Item]
) -> None:
    path = config.getoption("--gate-resources")
    if not path:
        return
    schedule = json.loads(Path(path).read_text(encoding="utf-8"))
    assignments = schedule["groups"]
    pools = {
        group: tuple(letters) for group, letters in schedule["drive_pools"].items()
    }
    drive_letters = [letter for letters in pools.values() for letter in letters]
    if (
        len(drive_letters) != len(set(drive_letters))
        or any(re.fullmatch(r"[D-Z]:", letter) is None for letter in drive_letters)
        or any(len(letters) != DRIVES_PER_POOL for letters in pools.values())
        or (pools and DRIVES in assignments.values())
    ):
        raise pytest.UsageError("Windows drive pools must be valid and disjoint")
    pooled_cases = {}
    observed = {}
    for item in items:
        if item.get_closest_marker("xdist_group") is not None:
            raise pytest.UsageError(f"Unexpected xdist_group on {item.nodeid}")
        resource = shared_resource(
            item.nodeid,
            integration=item.get_closest_marker("integration") is not None,
            native=item.get_closest_marker("native") is not None,
        )
        group = assignments.get(item.nodeid)
        if group in pools and (
            COMBINED_DRIVE_GROUPS.get(resource) == group
            or (
                group not in COMBINED_DRIVE_GROUPS.values()
                and resource == DRIVES
                and pool_compatible(item.nodeid)
            )
        ):
            pooled_cases[item.nodeid] = pools[group]
        elif resource != group:
            raise pytest.UsageError(
                f"Unexpected Windows resource group on {item.nodeid}"
            )
        if group is not None:
            observed[item.nodeid] = group
            item.add_marker(pytest.mark.xdist_group(group))
        elif not parallel_safe(
            item.nodeid,
            integration=item.get_closest_marker("integration") is not None,
            native=item.get_closest_marker("native") is not None,
        ):
            raise pytest.UsageError(f"Unreviewed parallel test {item.nodeid}")
    if observed != assignments:
        raise pytest.UsageError(
            "Windows resource assignments differ from the test plan"
        )

    config.stash[DRIVE_POOLS] = pooled_cases


@pytest.fixture(autouse=True)
def limit_test_drive_candidates(request: pytest.FixtureRequest):
    letters = request.config.stash.get(DRIVE_POOLS, {}).get(request.node.nodeid)
    if letters:
        from btclone.infrastructure import mount_targets

        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(mount_targets, "automatic_drive_candidates", lambda: letters)
            yield
    else:
        yield


def stop_signal(config: pytest.Config) -> Path | None:
    assignments = config.getoption("--gate-resources")
    return Path(assignments).with_name("parallel-stop") if assignments else None


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_protocol(
    item: pytest.Item, nextitem: pytest.Item | None
) -> bool | None:
    signal = stop_signal(item.config)
    if signal is not None and signal.exists():
        # loadgroup queues a whole resource group. Leave already running tests
        # to their teardown, and stop before the next queued case starts.
        item.session.shouldstop = "A parallel test or worker failed"
        return True
    return None


class Evidence:
    """Collect worker completions and signal pending resource work to stop."""

    def __init__(self, config: pytest.Config) -> None:
        self.completed: Counter[str] = Counter()
        self.signal = stop_signal(config)
        self.fail_fast = bool(config.getoption("maxfail"))

    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        if report.when == "teardown":
            self.completed[report.nodeid] += 1
        if report.failed and self.fail_fast and self.signal is not None:
            self.signal.touch()

    @pytest.hookimpl(optionalhook=True)
    def pytest_testnodedown(self, node: object, error: object) -> None:
        if error is not None and self.signal is not None:
            self.signal.touch()


def pytest_configure(config: pytest.Config) -> None:
    if config.getoption("--gate-results") and not hasattr(config, "workerinput"):
        config.pluginmanager.register(Evidence(config), "gate-evidence")


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    config = session.config
    if hasattr(config, "workerinput"):
        return
    plan = config.getoption("--gate-plan")
    if plan and exitstatus == 0:
        all_tests = []
        parallel = []
        resources = {}
        for item in session.items:
            nodeid = item.nodeid
            all_tests.append(nodeid)
            markers = {
                "integration": item.get_closest_marker("integration") is not None,
                "native": item.get_closest_marker("native") is not None,
            }
            if resource := shared_resource(nodeid, **markers):
                resources[nodeid] = resource
            elif parallel_safe(nodeid, **markers):
                parallel.append(nodeid)
        data = {"all": all_tests, "parallel": parallel, "resources": resources}
        Path(plan).write_text(json.dumps(data, indent=2), encoding="utf-8")
    results = config.getoption("--gate-results")
    if results:
        evidence = config.pluginmanager.get_plugin("gate-evidence")
        Path(results).write_text(
            json.dumps(dict(evidence.completed), indent=2), encoding="utf-8"
        )
