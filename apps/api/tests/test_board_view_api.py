"""Tests for loading a whole board in one call, and its copy in Redis (NFR-PERF-04, ADR 0016)."""

import uuid
from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient
from redis.exceptions import RedisError
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.builtin_groups import (
    AUDITOR_GROUP_KEY,
    BOARD_EDITOR_GROUP_KEY,
    BUILTIN_GROUPS,
    SUPER_ADMIN_GROUP_KEY,
    USER_GROUP_KEY,
)
from app.core.redis import get_redis
from app.models.board import Board
from app.models.card import Card
from app.models.list import List
from app.models.user import User
from app.repositories import board_view_cache
from app.schemas.board_view import SharedBoardView
from app.services import board_view as board_view_service
from tests.helpers import make_card, make_list
from tests.test_boards_api import (
    BOARD_GROUPS,
    BOARDS_URL,
    PERMISSIONS_OF,
    auth,
    board_owned_by,
    give,
    make_user,
)

pytestmark = pytest.mark.anyio

PARTS = ("lists", "cards", "members")


class Scene:
    """Ada's board with two lists and two cards. Eve is an Editor, and root a Super Admin."""

    ada: User
    eve: User
    root: User
    board: Board
    todo: List
    done: List
    first: Card
    second: Card

    @property
    def url(self) -> str:
        return f"{BOARDS_URL}/{self.board.id}"


@pytest.fixture
async def scene(db_session: AsyncSession) -> Scene:
    scene = Scene()
    scene.ada = await make_user(db_session, "ada")
    scene.eve = await make_user(db_session, "eve")
    scene.root = await make_user(db_session, "root", system_group=SUPER_ADMIN_GROUP_KEY)
    scene.board = await board_owned_by(db_session, scene.ada)
    await give(db_session, scene.eve, BOARD_EDITOR_GROUP_KEY, scene.board)
    scene.todo = await make_list(db_session, scene.board, "To do", Decimal(1))
    scene.done = await make_list(db_session, scene.board, "Done", Decimal(2))
    scene.first = await make_card(db_session, scene.todo, "First", Decimal(1))
    scene.second = await make_card(db_session, scene.todo, "Second", Decimal(2))
    await db_session.commit()
    return scene


async def read(client: AsyncClient, url: str, user: User) -> Any:
    response = await client.get(url, headers=auth(user))
    assert response.status_code == 200, response.text
    return response.json()


async def read_in_parts(client: AsyncClient, scene: Scene, user: User) -> dict[str, Any]:
    """The same board from the four separate endpoints. They never use the copy."""
    parts = {part: await read(client, f"{scene.url}/{part}", user) for part in PARTS}
    return {"board": await read(client, scene.url, user), **parts}


async def rename_behind_the_back(session: AsyncSession, scene: Scene) -> None:
    """Change the title in the database only, so nothing tells the cache."""
    await session.execute(
        update(Board).where(Board.id == scene.board.id).values(title="Changed in secret")
    )
    await session.commit()


# --- What it answers ---


async def test_it_is_the_same_as_the_four_separate_calls(client: AsyncClient, scene: Scene) -> None:
    url = f"{scene.url}/cards/{scene.first.id}/assignees/{scene.eve.id}"
    assert (await client.put(url, headers=auth(scene.ada))).is_success
    expected = await read_in_parts(client, scene, scene.eve)
    assert [card["title"] for card in expected["cards"]] == ["First", "Second"]
    assert [person["id"] for person in expected["cards"][0]["assignees"]] == [str(scene.eve.id)]

    # The first answer comes from PostgreSQL, the second one from Redis.
    assert await read(client, f"{scene.url}/view", scene.eve) == expected
    assert await read(client, f"{scene.url}/view", scene.eve) == expected


@pytest.mark.parametrize("group_key", [group.key for group in BUILTIN_GROUPS])
async def test_who_may_read_it_also_when_there_is_a_copy(
    client: AsyncClient, db_session: AsyncSession, scene: Scene, group_key: str
) -> None:
    if group_key in BOARD_GROUPS:
        actor = await make_user(db_session, "actor")
        await give(db_session, actor, group_key, scene.board)
    else:
        actor = await make_user(db_session, "actor", system_group=group_key)
    # Somebody else opened the board before, so there is a copy.
    await read(client, f"{scene.url}/view", scene.ada)

    response = await client.get(f"{scene.url}/view", headers=auth(actor))

    if group_key in {*BOARD_GROUPS, SUPER_ADMIN_GROUP_KEY, AUDITOR_GROUP_KEY}:
        assert response.status_code == 200
        # Their own permissions, and not the ones of Ada.
        allowed = PERMISSIONS_OF[group_key]
        if group_key in BOARD_GROUPS:
            # Every normal account also has the User group.
            allowed = allowed | PERMISSIONS_OF[USER_GROUP_KEY]
        assert set(response.json()["board"]["permissions"]) == set(allowed)
    else:
        assert response.status_code == 404


async def test_it_needs_a_log_in(client: AsyncClient, scene: Scene) -> None:
    assert (await client.get(f"{scene.url}/view")).status_code == 401


async def test_a_board_that_does_not_exist_is_404(client: AsyncClient, scene: Scene) -> None:
    response = await client.get(f"{BOARDS_URL}/{uuid.uuid4()}/view", headers=auth(scene.root))
    assert response.status_code == 404


# --- The copy ---


async def test_the_second_time_it_comes_from_redis(
    client: AsyncClient, db_session: AsyncSession, scene: Scene
) -> None:
    before = await read(client, f"{scene.url}/view", scene.ada)
    await rename_behind_the_back(db_session, scene)

    # Still the old title, for somebody else too: the database was not asked.
    after = await read(client, f"{scene.url}/view", scene.eve)
    assert after["board"]["title"] == before["board"]["title"] == "Roadmap"


async def test_the_copy_disappears_by_itself_but_the_version_stays(
    client: AsyncClient, scene: Scene
) -> None:
    await client.patch(scene.url, json={"title": "New"}, headers=auth(scene.ada))
    await read(client, f"{scene.url}/view", scene.ada)

    redis = get_redis()
    [copy_key] = await redis.keys(f"{board_view_cache.COPY_PREFIX}*")
    lifetime = board_view_cache.COPY_LIFETIME.total_seconds()
    assert 0 < await redis.ttl(copy_key) <= lifetime
    # -1: this key never expires.
    assert await redis.ttl(f"{board_view_cache.VERSION_PREFIX}{scene.board.id}") == -1


CHANGES: dict[str, tuple[str, str, dict[str, Any] | None]] = {
    "edit the board": ("PATCH", "", {"title": "New"}),
    "add a list": ("POST", "/lists", {"title": "New"}),
    "rename a list": ("PATCH", "/lists/{todo}", {"title": "New"}),
    "move a list": ("POST", "/lists/{todo}/move", {"after_list_id": "{done}"}),
    "delete a list": ("DELETE", "/lists/{todo}", None),
    "add a card": ("POST", "/lists/{todo}/cards", {"title": "New"}),
    "edit a card": ("PATCH", "/cards/{first}", {"title": "New", "version": 1}),
    "move a card": (
        "POST",
        "/cards/{first}/move",
        {"version": 1, "list_id": "{done}", "after_card_id": None},
    ),
    "delete a card": ("DELETE", "/cards/{first}", None),
    "assign somebody": ("PUT", "/cards/{first}/assignees/{eve}", None),
    "change a role": ("PATCH", "/members/{eve}", {"role": "viewer"}),
    "remove a member": ("DELETE", "/members/{eve}", None),
}


@pytest.mark.parametrize("change", CHANGES)
async def test_after_a_change_nobody_gets_the_old_board(
    client: AsyncClient, scene: Scene, change: str
) -> None:
    ids = {
        name: str(getattr(scene, name).id) for name in ("todo", "done", "first", "second", "eve")
    }
    method, path, body = CHANGES[change]
    if body is not None:
        body = {k: v.format(**ids) if isinstance(v, str) else v for k, v in body.items()}
    old = await read(client, f"{scene.url}/view", scene.root)

    response = await client.request(
        method, scene.url + path.format(**ids), json=body, headers=auth(scene.ada)
    )
    assert response.is_success, response.text

    new = await read(client, f"{scene.url}/view", scene.root)
    assert new != old
    assert new == await read_in_parts(client, scene, scene.root)


async def test_unassigning_and_deleting_the_board(client: AsyncClient, scene: Scene) -> None:
    url = f"{scene.url}/cards/{scene.first.id}/assignees/{scene.eve.id}"
    await client.put(url, headers=auth(scene.ada))
    assert (await read(client, f"{scene.url}/view", scene.root))["cards"][0]["assignees"]
    await client.delete(url, headers=auth(scene.ada))
    assert not (await read(client, f"{scene.url}/view", scene.root))["cards"][0]["assignees"]

    await client.delete(scene.url, headers=auth(scene.ada))
    response = await client.get(f"{scene.url}/view", headers=auth(scene.root))
    assert response.status_code == 404


@pytest.mark.parametrize("by_an_admin", [False, True])
async def test_a_new_name_is_on_every_board_of_the_user(
    client: AsyncClient, db_session: AsyncSession, scene: Scene, by_an_admin: bool
) -> None:
    other = await board_owned_by(db_session, scene.eve, "Other")
    urls = [f"{scene.url}/view", f"{BOARDS_URL}/{other.id}/view"]
    for url in urls:
        await read(client, url, scene.root)

    if by_an_admin:
        url, actor = f"/api/v1/admin/users/{scene.eve.id}", scene.root
    else:
        url, actor = "/api/v1/users/me", scene.eve
    response = await client.patch(url, json={"display_name": "Evelyn"}, headers=auth(actor))
    assert response.is_success, response.text

    for url in urls:
        members = (await read(client, url, scene.root))["members"]
        names = {member["id"]: member["display_name"] for member in members}
        assert names[str(scene.eve.id)] == "Evelyn"


async def test_a_change_on_another_board_and_a_comment_keep_the_copy(
    client: AsyncClient, db_session: AsyncSession, scene: Scene
) -> None:
    other = await board_owned_by(db_session, scene.ada, "Other")
    await read(client, f"{scene.url}/view", scene.ada)
    await rename_behind_the_back(db_session, scene)

    headers = auth(scene.ada)
    comments = f"{scene.url}/cards/{scene.first.id}/comments"
    assert (await client.post(comments, json={"body": "Hi"}, headers=headers)).is_success
    url = f"{BOARDS_URL}/{other.id}"
    assert (await client.patch(url, json={"title": "New"}, headers=headers)).is_success

    view = await read(client, f"{scene.url}/view", scene.ada)
    assert view["board"]["title"] == "Roadmap"


# --- At the same moment ---


async def test_a_board_read_before_a_change_is_not_saved_for_after_it(
    client: AsyncClient, scene: Scene, monkeypatch: pytest.MonkeyPatch
) -> None:
    load = board_view_service._load

    async def load_then_change(*args: Any) -> SharedBoardView:
        view = await load(*args)
        # Ada changes the board after we read it, and before we save our copy.
        response = await client.patch(scene.url, json={"title": "New"}, headers=auth(scene.ada))
        assert response.is_success
        return view

    monkeypatch.setattr(board_view_service, "_load", load_then_change)
    old = await read(client, f"{scene.url}/view", scene.eve)
    assert old["board"]["title"] == "Roadmap"
    monkeypatch.setattr(board_view_service, "_load", load)

    new = await read(client, f"{scene.url}/view", scene.eve)
    assert new["board"]["title"] == "New"


async def test_the_old_copy_is_gone_before_the_event_is_sent(
    client: AsyncClient, scene: Scene, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Whoever gets the event loads the board again at once.
    versions: list[int] = []

    async def publish(*_: Any) -> None:
        versions.append(await board_view_cache.get_version(get_redis(), scene.board.id))

    monkeypatch.setattr(get_redis(), "publish", publish)
    await client.patch(scene.url, json={"title": "New"}, headers=auth(scene.ada))
    assert versions == [1]


async def test_the_name_of_the_logged_in_user_is_read_again(
    client: AsyncClient, db_session: AsyncSession, scene: Scene
) -> None:
    # Changed in another request, just after this one checked the log-in: the session still
    # holds the user with the old name.
    await db_session.execute(
        update(User)
        .where(User.id == scene.eve.id)
        .values(display_name="Evelyn")
        .execution_options(synchronize_session=False)
    )
    assert scene.eve.display_name == "eve"

    members = (await read(client, f"{scene.url}/view", scene.eve))["members"]
    assert {member["display_name"] for member in members} == {"ada", "Evelyn"}


# --- When something is wrong with the copy ---


@pytest.mark.parametrize("broken", ["get_version", "get_copy", "save_copy"])
async def test_the_board_opens_without_the_cache(
    client: AsyncClient, scene: Scene, monkeypatch: pytest.MonkeyPatch, broken: str
) -> None:
    async def fail(*args: Any) -> None:
        raise RedisError("Redis is down")

    monkeypatch.setattr(board_view_cache, broken, fail)
    view = await read(client, f"{scene.url}/view", scene.ada)
    assert view == await read_in_parts(client, scene, scene.ada)


async def test_a_new_name_is_saved_even_if_redis_fails(
    client: AsyncClient, scene: Scene, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fail(*args: Any) -> None:
        raise RedisError("Redis is down")

    monkeypatch.setattr(board_view_cache, "raise_versions", fail)
    response = await client.patch(
        "/api/v1/users/me", json={"display_name": "Evelyn"}, headers=auth(scene.eve)
    )
    assert response.status_code == 200
    assert response.json()["display_name"] == "Evelyn"


async def test_a_copy_of_an_older_app_version_is_replaced(
    client: AsyncClient, scene: Scene
) -> None:
    redis = get_redis()
    await board_view_cache.save_copy(redis, scene.board.id, 0, '{"board": {}}')

    view = await read(client, f"{scene.url}/view", scene.ada)

    assert view["board"]["title"] == "Roadmap"
    saved = await board_view_cache.get_copy(redis, scene.board.id, 0)
    assert saved is not None and "Roadmap" in str(saved)
