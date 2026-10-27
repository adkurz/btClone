"""Real read-only Windows time conversions; never alter the computer's timezone."""

import ctypes as c
from datetime import UTC, datetime
from unittest.mock import MagicMock

import pytest
from test_scheduling import ZoneClock
from test_scheduling import schedule as schedule

from btclone.domain.models import OperationError
from btclone.domain.scheduling import Trigger
from btclone.infrastructure.windows_clock import DynamicTimeZone, WindowsClock


@pytest.mark.parametrize("boundary", ["settings", "year", "convert", "fixed-convert"])
def test_native_api_failure_is_an_actionable_clock_error(monkeypatch, boundary):
    api = MagicMock()
    api.GetDynamicTimeZoneInformation.return_value = (
        0xFFFFFFFF if boundary == "settings" else 0
    )
    api.GetTimeZoneInformationForYear.return_value = 0
    api.SystemTimeToTzSpecificLocalTimeEx.return_value = 0
    api.SystemTimeToTzSpecificLocalTime.return_value = 0
    monkeypatch.setattr(
        "btclone.infrastructure.windows_clock.c.WinDLL", lambda *a, **k: api
    )
    with pytest.raises(OperationError, match="schedule_clock"):
        clock = WindowsClock()
        if boundary == "year":
            clock.candidates(datetime(2026, 1, 1, 9))
        else:
            clock.zone.daylight_disabled = boundary == "fixed-convert"
            clock.local(datetime(2026, 1, 1, tzinfo=UTC))


def named_clock(name):
    clock = WindowsClock()
    api = c.WinDLL("advapi32", use_last_error=True).EnumDynamicTimeZoneInformation
    api.argtypes = [c.c_ulong, c.POINTER(DynamicTimeZone)]
    api.restype = c.c_ulong
    for index in range(1024):
        zone = DynamicTimeZone()
        result = api(index, c.byref(zone))
        if result == 259:
            break
        assert result == 0
        if zone.key_name == name:
            clock.zone = zone
            return clock
    pytest.fail(f"Windows timezone missing: {name}")


@pytest.mark.integration
def test_current_windows_time_and_structure_layout():
    clock = WindowsClock()
    assert c.sizeof(clock.zone) == 432
    assert len(clock.key) == 64 and clock.key == WindowsClock().key
    assert abs((clock.local(datetime.now(UTC)) - datetime.now()).total_seconds()) < 3
    with pytest.raises(ValueError, match="aware"):
        clock.local(datetime.now())
    with pytest.raises(ValueError, match="naive"):
        clock.candidates(datetime.now(UTC))


@pytest.mark.integration
@pytest.mark.parametrize(
    "windows,iana",
    [
        ("W. Europe Standard Time", "Europe/Berlin"),
        ("Pacific Standard Time", "America/Los_Angeles"),
        ("AUS Eastern Standard Time", "Australia/Sydney"),
        ("India Standard Time", "Asia/Kolkata"),
        ("UTC", "UTC"),
    ],
)
def test_native_rules_match_dst_gaps_folds_and_year_boundaries(windows, iana):
    clock, oracle = named_clock(windows), ZoneClock(iana)
    for wall in (
        datetime(2026, 3, 29, 2, 30),
        datetime(2026, 10, 25, 2, 30),
        datetime(2026, 3, 8, 2, 30),
        datetime(2026, 11, 1, 1, 30),
        datetime(2026, 10, 4, 2, 30),
        datetime(2026, 4, 5, 2, 30),
        datetime(2026, 12, 31, 23, 30),
        datetime(2027, 1, 1, 0, 30),
    ):
        assert clock.candidates(wall) == oracle.candidates(wall)


@pytest.mark.integration
def test_windows_disabled_dst_and_daily_policy(schedule):
    from dataclasses import replace

    clock = named_clock("W. Europe Standard Time")
    daily = replace(schedule, trigger=Trigger.DAILY, local_time="02:30")
    assert (
        daily.following(datetime(2026, 3, 28, 23, tzinfo=UTC), clock)
        == "2026-03-30T00:30:00+00:00"
    )
    assert (
        daily.following(datetime(2026, 10, 25, 0, 31, tzinfo=UTC), clock)
        == "2026-10-26T01:30:00+00:00"
    )
    clock.zone.daylight_disabled = True
    # A private snapshot only: the real system settings remain unchanged.
    assert clock.candidates(datetime(2026, 7, 1, 9)) == (
        datetime(2026, 7, 1, 7, tzinfo=UTC),
    )
    clock.zone.standard_date.month = clock.zone.daylight_date.month = 0
    assert clock.candidates(datetime(2026, 7, 1, 9)) == (
        datetime(2026, 7, 1, 8, tzinfo=UTC),
    )
    assert (
        daily.following(datetime(2026, 3, 28, 23, tzinfo=UTC), clock)
        == "2026-03-29T01:30:00+00:00"
    )
