"""Write the REST API's OpenAPI document to ``ui/api/openapi.json`` (input of the TS type generator)."""

from __future__ import annotations

import json
from pathlib import Path

from typetrace.api.app import create_app

OUT = Path(__file__).resolve().parents[1] / "ui" / "api" / "openapi.json"

if __name__ == "__main__":
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(create_app().openapi(), indent=1, sort_keys=True) + "\n")
    print(f"wrote {OUT}")
