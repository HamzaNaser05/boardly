"""Response body of the call that loads a whole board (NFR-PERF-04)."""

from pydantic import BaseModel

from app.schemas.board import BoardDetail, BoardRead
from app.schemas.card import CardRead
from app.schemas.list import ListRead
from app.schemas.member import MemberRead


class SharedBoardView(BaseModel):
    """What is the same for everyone who sees the board. This is what we keep in Redis.

    Never add something here that only one user may see, like their permissions.
    """

    board: BoardRead
    # Lists and cards come in order. The client groups the cards by `list_id`.
    lists: list[ListRead]
    cards: list[CardRead]
    members: list[MemberRead]


class BoardView(SharedBoardView):
    """The whole board, with the permissions of the user who asks."""

    board: BoardDetail
