# The API in a container. Used by docker-compose.yml with `--profile app`.
FROM python:3.12-slim

# uv installs the libraries. We only copy the program out of its own image.
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /bin/uv

WORKDIR /app

# The libraries first, the code after. Docker keeps each step, so a change in the code does
# not install all the libraries again. --locked: exactly the versions of uv.lock.
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --locked --no-dev --compile-bytecode

COPY alembic.ini ./
COPY app ./app
COPY migrations ./migrations
COPY scripts ./scripts

# Use the installed libraries without "uv run".
ENV PATH="/app/.venv/bin:$PATH"
# Show every log line at once instead of keeping some back.
ENV PYTHONUNBUFFERED=1

# Not as root: a bug in the app then cannot change the rest of the container.
RUN useradd --no-create-home boardly
USER boardly

EXPOSE 8000
# 0.0.0.0: also reachable from other containers, not only from inside this one.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
