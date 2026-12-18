"""Write the API's OpenAPI file to frontend/openapi.json without a running server."""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

from backend.app.main import app

logger = logging.getLogger("export_openapi")

OUT = Path(__file__).resolve().parent.parent / "frontend" / "openapi.json"


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    OUT.write_text(json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    logger.info("wrote %s", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
