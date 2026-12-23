"""Tests for the comment endpoints (FR-CMT-01 to FR-CMT-04, FR-ADM-02, FR-ADM-05).

Every built-in group is tried on every endpoint, as the Definition of Done asks.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.builtin_groups import (
    AUDITOR_GROUP_KEY,
    BOARD_ADMIN_GROUP_KEY,
    BOARD_EDITOR_GROUP_KEY,
    BOARD_OWNER_GROUP_KEY,
    BOARD_VIEWER_GROUP_KEY,
    SUPER_ADMIN_GROUP_KEY,
    USER_GROUP_KEY,
)
from app.models.board import Board
from app.models.card import Card
from app.models.comment import Comment
from app.models.list import List
from app.models.user import User
from app.repositories import comments as comments_repo
from app.schemas.comment import COMMENT_BODY_MAX_LENGTH
from app.services.comments import COMMENTS_PER_PAGE
from tests.helpers import make_card, make_comment
from tests.test_boards_api import auth, board_owned_by, give, make_user
from tests.test_card_assignees_api import count_queries_on
from tests.test_cards_api import board_with_list, card_url

pytestmark = pytest.mark.anyio

SYSTEM_GROUPS = [SUPER_ADMIN_GROUP_KEY, AUDITOR_GROUP_KEY, USER_GROUP_KEY]
NOON = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)
METHODS = ["GET", "POST", "PATCH", "DELETE"]


@dataclass
class Scene:
    """A board with one card."""

    owner: User
    board: Board
    card: Card

    @property
    def url(self) -> str:
        return comments_url(self.board.id, self.card.id)


def comments_url(board_id: uuid.UUID, card_id: uuid.UUID) -> str:
    return f"{card_url(board_id, card_id)}/comments"


@pytest.fixture
async def scene(db_session: AsyncSession) -> Scene:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)
    return Scene(owner, board, await make_card(db_session, list_))


async def person(session: AsyncSession, scene: Scene, group_key: str) -> User:
    """A new user with this group: a system group, or a group on the board of the scene."""
    if group_key in SYSTEM_GROUPS:
        return await make_user(session, "person", system_group=group_key)
    user = await make_user(session, "person")
    await give(session, user, group_key, scene.board)
    return user


async def count_comments(session: AsyncSession) -> int:
    return await session.scalar(select(func.count()).select_from(Comment)) or 0


def bodies(page: dict[str, Any]) -> list[str]:
    return [comment["body"] for comment in page["comments"]]


# --- What each group may do ---


@pytest.mark.parametrize(
    ("group_key", "expected"),
    [
        (BOARD_OWNER_GROUP_KEY, 201),
        (BOARD_ADMIN_GROUP_KEY, 201),
        (BOARD_EDITOR_GROUP_KEY, 201),
        (BOARD_VIEWER_GROUP_KEY, 403),
        (SUPER_ADMIN_GROUP_KEY, 201),
        (AUDITOR_GROUP_KEY, 403),
        (USER_GROUP_KEY, 404),  # not a member of the board
    ],
)
async def test_who_can_add_a_comment(
    client: AsyncClient, db_session: AsyncSession, scene: Scene, group_key: str, expected: int
) -> None:
    user = await person(db_session, scene, group_key)

    response = await client.post(scene.url, json={"body": "Hello"}, headers=auth(user))

    assert response.status_code == expected
    assert await count_comments(db_session) == (1 if expected == 201 else 0)


@pytest.mark.parametrize(
    ("group_key", "expected"),
    [
        (BOARD_OWNER_GROUP_KEY, 200),
        (BOARD_ADMIN_GROUP_KEY, 200),
        (BOARD_EDITOR_GROUP_KEY, 200),
        (BOARD_VIEWER_GROUP_KEY, 200),
        (SUPER_ADMIN_GROUP_KEY, 200),
        (AUDITOR_GROUP_KEY, 200),
        (USER_GROUP_KEY, 404),
    ],
)
async def test_who_can_read_the_comments(
    client: AsyncClient, db_session: AsyncSession, scene: Scene, group_key: str, expected: int
) -> None:
    user = await person(db_session, scene, group_key)

    response = await client.get(scene.url, headers=auth(user))

    assert response.status_code == expected


@pytest.mark.parametrize(
    ("group_key", "own", "of_others"),
    [
        (BOARD_OWNER_GROUP_KEY, 200, 403),
        (BOARD_ADMIN_GROUP_KEY, 200, 403),
        (BOARD_EDITOR_GROUP_KEY, 200, 403),
        # A Viewer can have a comment from before, when they were an Editor.
        (BOARD_VIEWER_GROUP_KEY, 403, 403),
        # Not even a Super Admin changes the words of someone else.
        (SUPER_ADMIN_GROUP_KEY, 200, 403),
        (AUDITOR_GROUP_KEY, 403, 403),
        (USER_GROUP_KEY, 404, 404),
    ],
)
async def test_who_can_edit_a_comment(
    client: AsyncClient,
    db_session: AsyncSession,
    scene: Scene,
    group_key: str,
    own: int,
    of_others: int,
) -> None:
    user = await person(db_session, scene, group_key)
    mine = await make_comment(db_session, scene.card.id, user, body="Old")
    other = await make_comment(db_session, scene.card.id, scene.owner, body="Old")

    for comment, expected in ((mine, own), (other, of_others)):
        response = await client.patch(
            f"{scene.url}/{comment.id}", json={"body": "New"}, headers=auth(user)
        )
        assert response.status_code == expected
        await db_session.refresh(comment)
        assert comment.body == ("New" if expected == 200 else "Old")


@pytest.mark.parametrize(
    ("group_key", "own", "of_others"),
    [
        (BOARD_OWNER_GROUP_KEY, 204, 204),
        (BOARD_ADMIN_GROUP_KEY, 204, 204),
        (BOARD_EDITOR_GROUP_KEY, 204, 403),
        (BOARD_VIEWER_GROUP_KEY, 403, 403),
        (SUPER_ADMIN_GROUP_KEY, 204, 204),
        (AUDITOR_GROUP_KEY, 403, 403),
        (USER_GROUP_KEY, 404, 404),
    ],
)
async def test_who_can_delete_a_comment(
    client: AsyncClient,
    db_session: AsyncSession,
    scene: Scene,
    group_key: str,
    own: int,
    of_others: int,
) -> None:
    user = await person(db_session, scene, group_key)
    mine = await make_comment(db_session, scene.card.id, user)
    other = await make_comment(db_session, scene.card.id, scene.owner)

    for comment_id, expected in ((mine.id, own), (other.id, of_others)):
        response = await client.delete(f"{scene.url}/{comment_id}", headers=auth(user))
        assert response.status_code == expected
        found = await db_session.scalar(select(Comment.id).where(Comment.id == comment_id))
        assert (found is None) == (expected == 204)


@pytest.mark.parametrize("method", METHODS)
async def test_without_a_token_every_endpoint_answers_401(
    client: AsyncClient, scene: Scene, method: str
) -> None:
    url = scene.url if method in ("GET", "POST") else f"{scene.url}/{uuid.uuid4()}"

    response = await client.request(method, url)

    assert response.status_code == 401


# --- Adding a comment (FR-CMT-01) ---


async def test_a_new_comment_shows_its_author_and_no_email(
    client: AsyncClient, scene: Scene
) -> None:
    response = await client.post(
        scene.url, json={"body": "  First line\nSecond line  "}, headers=auth(scene.owner)
    )

    comment = response.json()
    assert set(comment) == {"id", "card_id", "author", "body", "created_at", "edited_at"}
    assert comment["card_id"] == str(scene.card.id)
    assert comment["author"] == {"id": str(scene.owner.id), "display_name": "owner"}
    assert comment["body"] == "First line\nSecond line"
    assert comment["edited_at"] is None


@pytest.mark.parametrize("method", ["POST", "PATCH"])
@pytest.mark.parametrize(
    "body",
    [
        {},
        {"body": ""},
        {"body": " \n "},
        {"body": None},
        {"body": "x" * (COMMENT_BODY_MAX_LENGTH + 1)},
        {"body": "Hello", "author_id": str(uuid.uuid4())},
    ],
)
async def test_a_wrong_body_gets_422(
    client: AsyncClient, db_session: AsyncSession, scene: Scene, method: str, body: dict[str, Any]
) -> None:
    comment = await make_comment(db_session, scene.card.id, scene.owner)
    url = scene.url if method == "POST" else f"{scene.url}/{comment.id}"

    response = await client.request(method, url, json=body, headers=auth(scene.owner))

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


async def test_the_longest_allowed_comment_is_saved(client: AsyncClient, scene: Scene) -> None:
    body = "x" * COMMENT_BODY_MAX_LENGTH

    response = await client.post(scene.url, json={"body": body}, headers=auth(scene.owner))

    assert response.status_code == 201
    assert response.json()["body"] == body


# --- Editing a comment (FR-CMT-02, FR-CMT-03) ---


async def test_an_edited_comment_says_when(
    client: AsyncClient, db_session: AsyncSession, scene: Scene
) -> None:
    comment = await make_comment(db_session, scene.card.id, scene.owner, created_at=NOON)

    response = await client.patch(
        f"{scene.url}/{comment.id}", json={"body": "Better words"}, headers=auth(scene.owner)
    )

    edited = response.json()
    assert edited["body"] == "Better words"
    assert edited["edited_at"] is not None
    # Its place in the thread stays the same.
    assert datetime.fromisoformat(edited["created_at"]) == NOON
    assert edited["author"]["id"] == str(scene.owner.id)


async def test_editing_a_comment_that_was_just_deleted_gets_404(
    client: AsyncClient,
    db_session: AsyncSession,
    scene: Scene,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    comment = await make_comment(db_session, scene.card.id, scene.owner)
    real_update = comments_repo.update_body

    async def delete_first(
        session: AsyncSession, comment_id: uuid.UUID, body: str
    ) -> Comment | None:
        # Someone else deletes it after our checks and just before we save.
        await session.execute(delete(Comment).where(Comment.id == comment_id))
        return await real_update(session, comment_id, body)

    monkeypatch.setattr(comments_repo, "update_body", delete_first)

    response = await client.patch(
        f"{scene.url}/{comment.id}", json={"body": "Late"}, headers=auth(scene.owner)
    )

    assert response.status_code == 404


# --- The right board, card and comment ---


@pytest.mark.parametrize("method", METHODS)
async def test_a_card_or_a_comment_from_elsewhere_gets_404(
    client: AsyncClient, db_session: AsyncSession, scene: Scene, method: str
) -> None:
    """Even for a Super Admin, who may use every board: the parts of the URL must match."""
    root = await make_user(db_session, "root", system_group=SUPER_ADMIN_GROUP_KEY)
    comment = await make_comment(db_session, scene.card.id, root)
    other_board = await board_owned_by(db_session, scene.owner, "Other")
    list_ = await db_session.get_one(List, scene.card.list_id)
    other_card = await make_card(db_session, list_)

    wrong_board = comments_url(other_board.id, scene.card.id)
    wrong_card = comments_url(scene.board.id, uuid.uuid4())
    urls = [wrong_board, wrong_card]
    if method in ("PATCH", "DELETE"):
        urls = [f"{url}/{comment.id}" for url in urls]
        urls += [
            f"{comments_url(scene.board.id, other_card.id)}/{comment.id}",
            f"{scene.url}/{uuid.uuid4()}",
        ]
    body = {"body": "Hello"} if method in ("POST", "PATCH") else None

    for url in urls:
        response = await client.request(method, url, json=body, headers=auth(root))
        assert response.status_code == 404, url
    assert await count_comments(db_session) == 1


# --- Reading the comments (FR-CMT-02, FR-CMT-04) ---


async def test_the_newest_comment_comes_first(
    client: AsyncClient, db_session: AsyncSession, scene: Scene
) -> None:
    for minute, body in ((1, "Second"), (0, "First"), (2, "Third")):
        await make_comment(
            db_session, scene.card.id, scene.owner, body, NOON + timedelta(minutes=minute)
        )

    page = (await client.get(scene.url, headers=auth(scene.owner))).json()

    assert bodies(page) == ["Third", "Second", "First"]
    assert page["has_more"] is False


async def test_a_card_without_comments_has_an_empty_page(client: AsyncClient, scene: Scene) -> None:
    response = await client.get(scene.url, headers=auth(scene.owner))

    assert response.json() == {"comments": [], "has_more": False}


@pytest.mark.parametrize("same_moment", [False, True])
async def test_long_threads_come_in_pages_that_never_repeat_or_skip(
    client: AsyncClient, db_session: AsyncSession, scene: Scene, same_moment: bool
) -> None:
    total = COMMENTS_PER_PAGE + 5
    step = timedelta(0) if same_moment else timedelta(minutes=1)
    for number in range(total):
        await make_comment(
            db_session, scene.card.id, scene.owner, str(number), NOON + step * number
        )
    headers = auth(scene.owner)

    first = (await client.get(scene.url, headers=headers)).json()
    # A new comment arrives before the user asks for the older ones.
    await make_comment(db_session, scene.card.id, scene.owner, "new", NOON + timedelta(days=1))
    last_id = first["comments"][-1]["id"]
    second = (await client.get(scene.url, params={"before": last_id}, headers=headers)).json()

    assert (len(first["comments"]), first["has_more"]) == (COMMENTS_PER_PAGE, True)
    assert (len(second["comments"]), second["has_more"]) == (5, False)
    found = bodies(first) + bodies(second)
    assert sorted(found, key=int) == [str(number) for number in range(total)]
    if not same_moment:
        assert found == [str(number) for number in reversed(range(total))]


async def test_exactly_one_full_page_has_no_more(
    client: AsyncClient, db_session: AsyncSession, scene: Scene
) -> None:
    for _ in range(COMMENTS_PER_PAGE):
        await make_comment(db_session, scene.card.id, scene.owner)

    page = (await client.get(scene.url, headers=auth(scene.owner))).json()

    assert len(page["comments"]) == COMMENTS_PER_PAGE
    assert page["has_more"] is False


async def test_before_must_be_a_comment_of_this_card(
    client: AsyncClient, db_session: AsyncSession, scene: Scene
) -> None:
    headers = auth(scene.owner)

    unknown = await client.get(scene.url, params={"before": str(uuid.uuid4())}, headers=headers)
    not_an_id = await client.get(scene.url, params={"before": "2"}, headers=headers)

    assert (unknown.status_code, not_an_id.status_code) == (404, 422)


async def test_a_deleted_author_is_null(
    client: AsyncClient, db_session: AsyncSession, scene: Scene
) -> None:
    sara = await make_user(db_session, "sara")
    await make_comment(db_session, scene.card.id, sara)
    await db_session.execute(delete(User).where(User.id == sara.id))
    url, headers = scene.url, auth(scene.owner)
    # Forget what we just made, so the comment is really read again.
    db_session.expunge_all()

    page = (await client.get(url, headers=headers)).json()

    assert page["comments"][0]["author"] is None


async def test_the_comments_of_someone_who_left_the_board_stay(
    client: AsyncClient, db_session: AsyncSession, scene: Scene
) -> None:
    sara = await person(db_session, scene, BOARD_EDITOR_GROUP_KEY)
    await make_comment(db_session, scene.card.id, sara)

    left = await client.delete(f"/api/v1/boards/{scene.board.id}/members/me", headers=auth(sara))
    page = (await client.get(scene.url, headers=auth(scene.owner))).json()

    assert left.status_code == 204
    assert page["comments"][0]["author"]["display_name"] == "person"


async def test_all_the_authors_are_loaded_in_one_query(
    client: AsyncClient, db_session: AsyncSession, scene: Scene
) -> None:
    for number in range(3):
        author = await make_user(db_session, f"author{number}")
        await make_comment(db_session, scene.card.id, author)
    url, headers = scene.url, auth(scene.owner)
    # Forget the users we just made, so they really have to be loaded.
    db_session.expunge_all()

    with count_queries_on("users.display_name") as queries:
        page = (await client.get(url, headers=headers)).json()

    assert {c["author"]["display_name"] for c in page["comments"]} == {
        "author0",
        "author1",
        "author2",
    }
    # The logged-in user, the people assigned to the card, and all the authors together.
    assert len(queries) == 3
