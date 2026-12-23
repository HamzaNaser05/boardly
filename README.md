# Boardly

[![API CI](https://github.com/HamzaNaser05/boardly/actions/workflows/api-ci.yml/badge.svg)](https://github.com/HamzaNaser05/boardly/actions/workflows/api-ci.yml)
[![Web CI](https://github.com/HamzaNaser05/boardly/actions/workflows/web-ci.yml/badge.svg)](https://github.com/HamzaNaser05/boardly/actions/workflows/web-ci.yml)
[![Docker CI](https://github.com/HamzaNaser05/boardly/actions/workflows/docker-ci.yml/badge.svg)](https://github.com/HamzaNaser05/boardly/actions/workflows/docker-ci.yml)
[![Secret scan](https://github.com/HamzaNaser05/boardly/actions/workflows/gitleaks.yml/badge.svg)](https://github.com/HamzaNaser05/boardly/actions/workflows/gitleaks.yml)

A Trello-style Kanban app where teams share boards, lists and cards, and every change appears live for everyone on the board.

![A board with four lists, cards with due dates, and the people assigned to them](docs/images/screenshots/board.png)

Internship capstone project (Reconess).

**Version 1.0.1.** What it can do:

- Boards, lists and cards, with drag-and-drop, due dates, assigned people and comments
- Every change appears live for everyone on the board
- Invitations by email, and four board roles: Owner, Admin, Editor and Viewer
- Admin pages for users, permission groups, boards and the activity log
- The whole app runs with one command, with two API containers behind nginx

What is not built or not measured yet is listed in the [requirements](docs/requirements.md#what-is-not-built-or-not-checked-in-version-100). To try the app step by step, follow the [demo](docs/demo.md).

| A card | The activity log |
|---|---|
| ![The card window with description, due date, people and comments](docs/images/screenshots/card.png) | ![The admin page that lists every change](docs/images/screenshots/admin-activity.png) |

## How it is built

```mermaid
flowchart LR
  B[Browsers] -->|pages, API calls, WebSocket| N[nginx]
  N --> A1[API container 1]
  N --> A2[API container 2]
  A1 & A2 --> P[(PostgreSQL)]
  A1 & A2 <-->|cache, rate limits, live events| R[(Redis)]
  A1 & A2 -->|emails| M[Mailpit or Gmail]
```

| Part | Built with |
|---|---|
| Backend | Python, FastAPI, SQLAlchemy, Alembic, Pydantic |
| Data | PostgreSQL 16, Redis 7 |
| Frontend | React, TypeScript, Vite, TanStack Query, Zustand, Tailwind CSS, shadcn/ui, dnd-kit |
| Tests and checks | pytest, Vitest, ruff, mypy, ESLint, Prettier, GitHub Actions |
| Running it | Docker Compose, nginx |

Some choices behind it:

- **Permissions, not roles.** An endpoint asks "may this user edit cards on this board?" and never "is this user an Editor?". So a Super Admin can create new groups without a change in the code ([permissions](docs/permissions.md)).
- **Live updates between containers.** Each API container sends its events through Redis, so two people see the same board even when they are connected to different containers ([ADR 0017](docs/adr/0017-app-in-docker-nginx.md)).
- **Nobody's work is overwritten.** Every card has a version number. If two people edit the same card, the second one is told that it has changed.
- **Tested.** More than 1,100 API tests against a real PostgreSQL and Redis, and almost 500 tests of the web app.

The [data model](docs/data-model.md) shows all 13 tables, and the [ADRs](docs/adr/) explain the big decisions.

## Run locally

You need [Docker](https://docs.docker.com/get-docker/) (version 25 or newer) with Docker Compose.

### The whole app with one command

```bash
cp .env.example .env                             # first time only
docker compose --profile app up -d --build       # build and start everything
```

Open **http://localhost:8080** and create an account. The emails arrive in Mailpit: http://localhost:8025.

This starts nginx, which serves the web pages and shares the API calls between two API containers ([ADR 0017](docs/adr/0017-app-in-docker-nginx.md)). To make your account a Super Admin:

```bash
docker compose --profile app exec api python -m scripts.create_super_admin you@example.com
```

To see which API container answers each call: `docker compose --profile app logs -f web`. Stop everything with `docker compose --profile app down`.

### For developing

Docker runs only PostgreSQL, Redis and Mailpit. You run the API and the web app yourself, so every change in the code shows at once. Both ways use the same database.

```bash
cp .env.example .env      # first time only
docker compose up -d      # start PostgreSQL, Redis and Mailpit
docker compose ps         # all services should be "running" / "healthy"
```

| Service | Address |
|---|---|
| PostgreSQL | `localhost:5432` (user, password and database from `.env`) |
| Redis | `localhost:6379` |
| Mailpit inbox | http://localhost:8025 |

Stop with `docker compose down`. Add `-v` to also delete the database data.

### Backend API

You need [uv](https://docs.astral.sh/uv/). With the services above running:

```bash
cd apps/api
uv sync                                  # install the libraries
uv run alembic upgrade head              # apply database migrations
uv run uvicorn app.main:app --reload     # start the API
```

- http://localhost:8000/health/live — is the API running?
- http://localhost:8000/health/ready — can it reach PostgreSQL and Redis?
- http://localhost:8000/docs — interactive API documentation

Run the checks with `uv run pytest`, `uv run ruff check .` and `uv run mypy app tests migrations`.

The tests use the real PostgreSQL and Redis, so start them first with `docker compose up -d`. They use their own database, `boardly_test`, which is created fresh on every run: your `boardly` data is never touched. To use other connection details, set `TEST_DATABASE_URL`.

### Frontend

You need [Node.js](https://nodejs.org/) 22 or newer.

```bash
cd apps/web
npm ci          # install the libraries
npm run dev     # start the app on http://localhost:5173
```

Run the checks with `npm run lint`, `npm run typecheck`, `npm run format:check`, `npm test` (Vitest) and `npm run build`.

The app calls the API at `/api/...` on its own address, and the dev server forwards it to the API on http://localhost:8000. So start the API too, as described above.

The TypeScript types for the API are generated from its OpenAPI schema into `src/lib/api-types.ts`. After you change an endpoint or a schema in the API, run this in `apps/web` (the API does not need to run):

```bash
npm run generate:api
```

Commit the changed file with the API change.

### Emails

By default every email goes to **Mailpit** and stays on your computer: open http://localhost:8025 to read it. To send real emails through Gmail, follow the comments in `.env` (you need a Gmail App Password). After a change in `.env`, stop the API and start it again; for the app in Docker, run `docker compose --profile app up -d` (`restart` keeps the old values). Docker prefers a value that is already set in your terminal to the one in `.env`, so if a change has no effect, open a new terminal. See [ADR 0014](docs/adr/0014-email-mailpit-and-gmail.md).

## Documentation

- [Demo: try the app in 10 minutes](docs/demo.md)
- [Requirements](docs/requirements.md)
- [Data model](docs/data-model.md)
- [Permissions](docs/permissions.md)
- [API](docs/api.md)
- [UI kit](docs/ui-kit.md)
- [Roadmap](docs/roadmap.md)
- [Architecture decisions](docs/adr/)
