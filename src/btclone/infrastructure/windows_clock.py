"""Read-only Windows local time rules, including disabled DST and yearly changes."""

import ctypes as c
import hashlib
from ctypes import wintypes as w
from datetime import UTC, datetime, timedelta

from btclone.domain.models import Issue, OperationError


class SystemTime(c.Structure):
    _fields_ = [
        (name, w.WORD)
        for name in (
            "year",
            "month",
            "weekday",
            "day",
            "hour",
            "minute",
            "second",
            "millisecond",
        )
    ]


class TimeZone(c.Structure):
    _fields_ = [
        ("bias", w.LONG),
        ("standard_name", w.WCHAR * 32),
        ("standard_date", SystemTime),
        ("standard_bias", w.LONG),
        ("daylight_name", w.WCHAR * 32),
        ("daylight_date", SystemTime),
        ("daylight_bias", w.LONG),
    ]


class DynamicTimeZone(c.Structure):
    _fields_ = [
        *TimeZone._fields_,
        ("key_name", w.WCHAR * 128),
        ("daylight_disabled", w.BOOLEAN),
    ]


def system_time(value: datetime) -> SystemTime:
    return SystemTime(
        value.year,
        value.month,
        0,
        value.day,
        value.hour,
        value.minute,
        value.second,
        value.microsecond // 1000,
    )


class WindowsClock:
    """Snapshot Windows settings on each idle dispatch; never change OS settings.

    Try both yearly biases and round-trip through the native UTC conversion.
    This avoids the ambiguous inverse API's choice during a repeated clock hour.
    No environment TZ override, IANA mapping or current fixed UTC offset is used.
    """

    def __init__(self) -> None:
        self.api = c.WinDLL("kernel32", use_last_error=True)
        self.api.GetDynamicTimeZoneInformation.argtypes = [c.POINTER(DynamicTimeZone)]
        self.api.GetDynamicTimeZoneInformation.restype = w.DWORD
        self.api.GetTimeZoneInformationForYear.argtypes = [
            w.WORD,
            c.POINTER(DynamicTimeZone),
            c.POINTER(TimeZone),
        ]
        self.api.GetTimeZoneInformationForYear.restype = w.BOOL
        self.api.SystemTimeToTzSpecificLocalTimeEx.argtypes = [
            c.POINTER(DynamicTimeZone),
            c.POINTER(SystemTime),
            c.POINTER(SystemTime),
        ]
        self.api.SystemTimeToTzSpecificLocalTimeEx.restype = w.BOOL
        self.api.SystemTimeToTzSpecificLocalTime.argtypes = [
            c.POINTER(TimeZone),
            c.POINTER(SystemTime),
            c.POINTER(SystemTime),
        ]
        self.api.SystemTimeToTzSpecificLocalTime.restype = w.BOOL
        self.zone = DynamicTimeZone()
        if self.api.GetDynamicTimeZoneInformation(c.byref(self.zone)) == 0xFFFFFFFF:
            raise OperationError(Issue.SCHEDULE_CLOCK)
        self.key = hashlib.sha256(bytes(self.zone)).hexdigest()

    def local(self, value: datetime) -> datetime:
        """Convert using Windows' dynamic rules rather than Python's TZ cache."""
        if value.tzinfo is None:
            raise ValueError("Expected aware time")
        source, result = system_time(value.astimezone(UTC)), SystemTime()
        if self.zone.daylight_disabled:
            # Disabled dynamic rules can mean fixed transition dates OR no DST.
            # Use the supplied dates, not the registry's dynamic yearly rules.
            rules = TimeZone.from_buffer_copy(self.zone)
            success = self.api.SystemTimeToTzSpecificLocalTime(
                c.byref(rules), c.byref(source), c.byref(result)
            )
        else:
            success = self.api.SystemTimeToTzSpecificLocalTimeEx(
                c.byref(self.zone), c.byref(source), c.byref(result)
            )
        if not success:
            raise OperationError(Issue.SCHEDULE_CLOCK)
        return datetime(
            result.year,
            result.month,
            result.day,
            result.hour,
            result.minute,
            result.second,
            result.millisecond * 1000,
        )

    def candidates(self, wall: datetime) -> tuple[datetime, ...]:
        """Validate possible instants against the exact native local wall time."""
        if wall.tzinfo is not None:
            raise ValueError("Expected naive wall time")
        rules = TimeZone.from_buffer_copy(self.zone)
        if (
            not self.zone.daylight_disabled
            and not self.api.GetTimeZoneInformationForYear(
                wall.year, c.byref(self.zone), c.byref(rules)
            )
        ):
            raise OperationError(Issue.SCHEDULE_CLOCK)
        biases = (
            {rules.bias + rules.standard_bias, rules.bias + rules.daylight_bias}
            if rules.standard_date.month
            else {rules.bias}
        )
        possible = (wall.replace(tzinfo=UTC) + timedelta(minutes=b) for b in biases)
        return tuple(sorted(t for t in possible if self.local(t) == wall))
