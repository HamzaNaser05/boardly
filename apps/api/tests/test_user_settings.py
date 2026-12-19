"""Tests for the settings and display name endpoints (FR-SET-01 to FR-SET-03, FR-AUTH-12)."""

from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.tokens import create_access_token
from app.models.user import DISPLAY_NAME_MAX_LENGTH, User
from app.repositories.users import create_user

pytestmark = pytest.mark.anyio

ME_URL = "/api/v1/users/me"
SETTINGS_URL = "/api/v1/users/me/settings"

DEFAULT_SETTINGS = {
    "theme": "system",
    "time_zone": "UTC",
    "date_format": "DD/MM/YYYY",
    "dashboard_sort": "last_activity",
}


async def make_user(session: AsyncSession, email: str = "hamza@example.com") -> User:
    return await create_user(
        session, email=email, password_hash="not-a-real-hash", display_name="Hamza"
    )


@pytest.fixture
async def user(db_session: AsyncSession) -> User:
    return await make_user(db_session)


def auth(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user.id)}"}


async def get_settings(client: AsyncClient, user: User) -> dict[str, Any]:
    response = await client.get(SETTINGS_URL, headers=auth(user))
    assert response.status_code == 200
    body: dict[str, Any] = response.json()
    return body


# --- Reading and defaults (FR-SET-01, FR-SET-03) -------------------------------


async def test_a_new_user_gets_the_defaults(client: AsyncClient, user: User) -> None:
    assert await get_settings(client, user) == DEFAULT_SETTINGS


# --- Changing: only the keys that are sent (FR-SET-02) -------------------------


async def test_a_patch_changes_only_the_keys_it_sends(client: AsyncClient, user: User) -> None:
    response = await client.patch(SETTINGS_URL, json={"theme": "dark"}, headers=auth(user))

    assert response.status_code == 200
    assert response.json() == DEFAULT_SETTINGS | {"theme": "dark"}
    assert await get_settings(client, user) == DEFAULT_SETTINGS | {"theme": "dark"}


async def test_a_later_patch_keeps_the_earlier_changes(client: AsyncClient, user: User) -> None:
    await client.patch(SETTINGS_URL, json={"theme": "dark"}, headers=auth(user))
    await client.patch(SETTINGS_URL, json={"time_zone": "Asia/Amman"}, headers=auth(user))

    assert await get_settings(client, user) == DEFAULT_SETTINGS | {
        "theme": "dark",
        "time_zone": "Asia/Amman",
    }


async def test_only_the_changed_keys_are_stored(client: AsyncClient, user: User) -> None:
    """Defaults are not copied into the database, so a new default reaches everyone later."""
    await client.patch(SETTINGS_URL, json={"theme": "dark"}, headers=auth(user))

    assert user.settings == {"theme": "dark"}


async def test_an_empty_patch_changes_nothing(client: AsyncClient, user: User) -> None:
    response = await client.patch(SETTINGS_URL, json={}, headers=auth(user))

    assert response.status_code == 200
    assert response.json() == DEFAULT_SETTINGS
    assert user.settings == {}


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("theme", "light"),
        ("theme", "system"),
        ("time_zone", "UTC"),
        ("time_zone", "Europe/London"),
        ("date_format", "DD/MM/YYYY"),
        ("date_format", "MM/DD/YYYY"),
        ("date_format", "YYYY-MM-DD"),
        ("dashboard_sort", "last_activity"),
        ("dashboard_sort", "name"),
        ("dashboard_sort", "created"),
    ],
)
async def test_every_allowed_value_is_accepted(
    client: AsyncClient, user: User, key: str, value: str
) -> None:
    response = await client.patch(SETTINGS_URL, json={key: value}, headers=auth(user))

    assert response.status_code == 200
    assert response.json()[key] == value


# --- Invalid input is rejected (FR-SET-03, NFR-SEC-07) -------------------------


@pytest.mark.parametrize(
    "body",
    [
        {"theme": "purple"},
        {"theme": "DARK"},
        {"date_format": "DD-MM-YYYY"},
        {"dashboard_sort": "random"},
        {"time_zone": "Mars/Base"},
        {"time_zone": "utc"},
        {"time_zone": ""},
        {"time_zone": "../etc/passwd"},
        {"time_zone": "Asia/" + "x" * 200},
        {"theme": None},
        {"theme": 5},
        {"language": "ar"},
    ],
)
async def test_invalid_settings_are_rejected(
    client: AsyncClient, user: User, body: dict[str, Any]
) -> None:
    response = await client.patch(SETTINGS_URL, json=body, headers=auth(user))

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert user.settings == {}


async def test_one_bad_key_means_nothing_is_saved(client: AsyncClient, user: User) -> None:
    body = {"theme": "dark", "date_format": "nonsense"}
    response = await client.patch(SETTINGS_URL, json=body, headers=auth(user))

    assert response.status_code == 422
    assert await get_settings(client, user) == DEFAULT_SETTINGS


# --- Who can use it -------------------------------------------------------------


async def test_settings_need_a_logged_in_user(client: AsyncClient) -> None:
    assert (await client.get(SETTINGS_URL)).status_code == 401
    assert (await client.patch(SETTINGS_URL, json={"theme": "dark"})).status_code == 401
    assert (await client.patch(ME_URL, json={"display_name": "New"})).status_code == 401


async def test_every_user_has_their_own_settings(
    client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    other = await make_user(db_session, email="other@example.com")

    await client.patch(SETTINGS_URL, json={"theme": "dark"}, headers=auth(user))

    assert (await get_settings(client, user))["theme"] == "dark"
    assert (await get_settings(client, other))["theme"] == "system"


# --- Display name (FR-AUTH-12) ---------------------------------------------------


async def test_a_user_can_change_their_display_name(client: AsyncClient, user: User) -> None:
    response = await client.patch(ME_URL, json={"display_name": "  Hamza N.  "}, headers=auth(user))

    assert response.status_code == 200
    # Spaces at the start and end are removed.
    assert response.json()["display_name"] == "Hamza N."
    me = await client.get(ME_URL, headers=auth(user))
    assert me.json()["display_name"] == "Hamza N."


@pytest.mark.parametrize(
    "display_name", ["", "   ", "x" * (DISPLAY_NAME_MAX_LENGTH + 1), None, 123]
)
async def test_a_bad_display_name_is_rejected(
    client: AsyncClient, user: User, display_name: Any
) -> None:
    response = await client.patch(ME_URL, json={"display_name": display_name}, headers=auth(user))

    assert response.status_code == 422
    assert user.display_name == "Hamza"


async def test_the_name_endpoint_cannot_change_other_fields(
    client: AsyncClient, user: User
) -> None:
    body = {"display_name": "New", "email": "evil@example.com", "is_verified": True}
    response = await client.patch(ME_URL, json=body, headers=auth(user))

    assert response.status_code == 422
    assert user.email == "hamza@example.com"
    assert user.is_verified is False
    assert user.display_name == "Hamza"


# --- Saving ------------------------------------------------------------------------


async def test_changes_are_committed(
    client: AsyncClient, db_session: AsyncSession, user: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The test session never really saves, so check that the code asks it to commit."""
    commits = 0
    real_commit = db_session.commit

    async def counting_commit() -> None:
        nonlocal commits
        commits += 1
        await real_commit()

    monkeypatch.setattr(db_session, "commit", counting_commit)

    await client.patch(SETTINGS_URL, json={"theme": "dark"}, headers=auth(user))
    assert commits == 1
    await client.patch(ME_URL, json={"display_name": "New"}, headers=auth(user))
    assert commits == 2
