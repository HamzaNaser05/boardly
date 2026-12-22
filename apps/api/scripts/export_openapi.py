"""Print the API's OpenAPI schema as JSON, without starting a server.

Run it with:  uv run python -m scripts.export_openapi

The frontend types are generated from this output (npm run generate:api in apps/web), and
CI uses the same script to check that the committed types are up to date (NFR-MNT-03).
"""

import json
from typing import Any

from pydantic import BaseModel
from pydantic.json_schema import models_json_schema

from app.main import app
from app.schemas.event import BoardEvent, LiveControl

# Fixed indent, so the same API always gives exactly the same text.
JSON_INDENT = 2

# What the WebSocket sends. OpenAPI does not describe WebSockets, so we add these ourselves.
WEBSOCKET_MESSAGES: list[type[BaseModel]] = [BoardEvent, LiveControl]


def build_schema() -> dict[str, Any]:
    """The schema of the endpoints, plus the WebSocket messages."""
    schema = app.openapi()
    _, messages = models_json_schema(
        [(model, "serialization") for model in WEBSOCKET_MESSAGES],
        ref_template="#/components/schemas/{model}",
    )
    schema["components"]["schemas"].update(messages["$defs"])
    return schema


if __name__ == "__main__":
    print(json.dumps(build_schema(), indent=JSON_INDENT))
