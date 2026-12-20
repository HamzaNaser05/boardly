"""Print the API's OpenAPI schema as JSON, without starting a server.

Run it with:  uv run python -m scripts.export_openapi

The frontend types are generated from this output (npm run generate:api in apps/web), and
CI uses the same script to check that the committed types are up to date (NFR-MNT-03).
"""

import json

from app.main import app

# Fixed indent, so the same API always gives exactly the same text.
JSON_INDENT = 2

if __name__ == "__main__":
    print(json.dumps(app.openapi(), indent=JSON_INDENT))
