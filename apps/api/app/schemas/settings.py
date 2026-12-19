"""The user's settings: the allowed keys, values and defaults (FR-SET-01 to FR-SET-03).

The settings are stored as one JSON object in `users.settings`. Only the keys a user
has changed are stored: for every other key the default below applies (FR-SET-03).

These settings are for the app screens only. Emails never read them: they always use
UTC (see app/core/email_templates.py).
"""

from enum import StrEnum
from typing import Annotated
from zoneinfo import ZoneInfo

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

# The longest name in the time zone database is about 30 characters.
TIME_ZONE_MAX_LENGTH = 64
DEFAULT_TIME_ZONE = "UTC"


class Theme(StrEnum):
    LIGHT = "light"
    DARK = "dark"
    SYSTEM = "system"


class DateFormat(StrEnum):
    DAY_MONTH_YEAR = "DD/MM/YYYY"
    MONTH_DAY_YEAR = "MM/DD/YYYY"
    YEAR_MONTH_DAY = "YYYY-MM-DD"


class DashboardSort(StrEnum):
    LAST_ACTIVITY = "last_activity"
    NAME = "name"
    CREATED = "created"


def check_time_zone(value: str) -> str:
    """Accept only a real time zone name, like "Asia/Amman" or "UTC"."""
    try:
        ZoneInfo(value)
    except (KeyError, ValueError, OSError):
        # KeyError: no such zone. ValueError: not a valid name (e.g. empty, or "../x").
        raise ValueError("Unknown time zone. Use a name like Asia/Amman or UTC.") from None
    return value


TimeZone = Annotated[str, Field(max_length=TIME_ZONE_MAX_LENGTH), AfterValidator(check_time_zone)]


class UserSettings(BaseModel):
    """All settings, with their defaults. Also the response of GET /users/me/settings."""

    # An unknown key is an error, not silently ignored (FR-SET-03).
    model_config = ConfigDict(extra="forbid")

    theme: Theme = Theme.SYSTEM
    time_zone: TimeZone = DEFAULT_TIME_ZONE
    date_format: DateFormat = DateFormat.DAY_MONTH_YEAR
    dashboard_sort: DashboardSort = DashboardSort.LAST_ACTIVITY


class UserSettingsUpdate(UserSettings):
    """The body of PATCH /users/me/settings: the same keys, but the client sends only
    the ones it wants to change. A key that is sent as null is invalid, like any wrong value.
    """
