"""Tests for the one error format (see docs/api.md).

We build a small test app with routes that fail on purpose, set up exactly like
the real app (same handlers, same middleware). One test also checks the real app.
"""

import uuid
from collections.abc import AsyncIterator

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel, Field
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.errors import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
    register_error_handlers,
)
from app.core.middleware import request_context_middleware

pytestmark = pytest.mark.anyio


class SignUpForm(BaseModel):
    email: str
    password: str = Field(max_length=10)
    age: int


def build_test_app() -> FastAPI:
    test_app = FastAPI()
    register_error_handlers(test_app)
    test_app.add_middleware(BaseHTTPMiddleware, dispatch=request_context_middleware)

    @test_app.get("/not-found")
    async def not_found() -> None:
        raise NotFoundError("Board not found.")

    @test_app.get("/forbidden")
    async def forbidden() -> None:
        raise ForbiddenError("You cannot edit this board.")

    @test_app.get("/unauthorized")
    async def unauthorized() -> None:
        raise UnauthorizedError("Please log in.")

    @test_app.get("/conflict")
    async def conflict() -> None:
        raise ConflictError("Email already in use.", details={"field": "email"})

    @test_app.post("/sign-up")
    async def sign_up(form: SignUpForm) -> None:
        return None

    @test_app.get("/bug")
    async def bug() -> None:
        raise RuntimeError("secret internal detail")

    return test_app


@pytest.fixture
async def test_client() -> AsyncIterator[AsyncClient]:
    """A client for the small test app. It needs no database."""
    transport = ASGITransport(app=build_test_app())
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


def assert_error_shape(body: dict[str, object]) -> dict[str, object]:
    """Check the body has exactly our error shape, and return the inner "error" part."""
    assert set(body) == {"error"}
    error = body["error"]
    assert isinstance(error, dict)
    assert set(error) == {"code", "message", "details", "request_id"}
    return error


@pytest.mark.parametrize(
    ("path", "status", "code", "message"),
    [
        ("/not-found", 404, "not_found", "Board not found."),
        ("/forbidden", 403, "forbidden", "You cannot edit this board."),
        ("/unauthorized", 401, "unauthorized", "Please log in."),
        ("/conflict", 409, "conflict", "Email already in use."),
    ],
)
async def test_app_errors_use_the_error_format(
    test_client: AsyncClient, path: str, status: int, code: str, message: str
) -> None:
    response = await test_client.get(path)

    assert response.status_code == status
    error = assert_error_shape(response.json())
    assert error["code"] == code
    assert error["message"] == message


async def test_error_details_are_returned(test_client: AsyncClient) -> None:
    error = assert_error_shape((await test_client.get("/conflict")).json())

    assert error["details"] == {"field": "email"}


async def test_error_body_has_the_same_request_id_as_the_header(test_client: AsyncClient) -> None:
    response = await test_client.get("/not-found")

    error = assert_error_shape(response.json())
    assert error["request_id"] == response.headers["X-Request-ID"]
    uuid.UUID(str(error["request_id"]))  # fails if it is not a valid UUID


async def test_invalid_input_lists_each_wrong_field(test_client: AsyncClient) -> None:
    response = await test_client.post(
        "/sign-up", json={"email": "a@b.c", "password": "ok", "age": "old"}
    )

    assert response.status_code == 422
    error = assert_error_shape(response.json())
    assert error["code"] == "validation_error"
    details = error["details"]
    assert isinstance(details, list)
    assert [item["field"] for item in details] == ["body.age"]
    assert isinstance(details[0]["message"], str)


async def test_invalid_input_never_echoes_the_values(test_client: AsyncClient) -> None:
    # The password is too long, so the password field itself is the error.
    # Pydantic knows the value, but it must not come back in the response (NFR-OBS-02).
    response = await test_client.post(
        "/sign-up", json={"email": "a@b.c", "password": "hunter2-secret", "age": 30}
    )

    assert response.status_code == 422
    error = assert_error_shape(response.json())
    details = error["details"]
    assert isinstance(details, list)
    assert [item["field"] for item in details] == ["body.password"]
    assert "hunter2-secret" not in response.text


async def test_unknown_url_on_the_real_app(client: AsyncClient) -> None:
    response = await client.get("/does-not-exist")

    assert response.status_code == 404
    error = assert_error_shape(response.json())
    assert error["code"] == "not_found"
    assert "X-Request-ID" in response.headers


async def test_wrong_method_keeps_the_allow_header(client: AsyncClient) -> None:
    response = await client.post("/health/live")

    assert response.status_code == 405
    assert assert_error_shape(response.json())["code"] == "method_not_allowed"
    assert response.headers["Allow"] == "GET"


async def test_unexpected_bug_returns_500_without_details(test_client: AsyncClient) -> None:
    response = await test_client.get("/bug")

    assert response.status_code == 500
    error = assert_error_shape(response.json())
    assert error["code"] == "internal_error"
    assert "secret internal detail" not in response.text
    assert "X-Request-ID" in response.headers
