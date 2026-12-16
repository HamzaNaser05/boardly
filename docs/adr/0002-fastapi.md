# ADR 0002: Use FastAPI instead of Flask

- Status: Accepted
- Date: 2026-12-14

## Context

The capstone description mentions Flask, but the backend section asks for FastAPI with Pydantic schemas, SQLAlchemy and Alembic. The mentor confirmed FastAPI.

## Decision

Build the backend with FastAPI and Pydantic v2.

## Consequences

Request validation, OpenAPI docs and async support come built in. The OpenAPI schema is used to generate frontend types.
