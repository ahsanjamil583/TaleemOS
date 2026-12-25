"""Export or verify the FastAPI OpenAPI snapshot without requiring live secrets."""

import argparse
import json
import sys
from pathlib import Path

API_ROOT = Path(__file__).resolve().parents[1]
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from app.core.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402

SNAPSHOT_PATH = API_ROOT / "openapi.json"


def render_openapi_json() -> str:
    settings = Settings(
        _env_file=None,
        app_name="TaleemOS",
        app_env="openapi-export",
        app_secret_key="openapi-export-placeholder-key",
        database_url="postgresql+psycopg://taleemos:placeholder@localhost:5432/taleemos",
        cors_origins="http://localhost:5173",
    )
    app = create_app(settings)
    schema = app.openapi()
    return json.dumps(schema, indent=2, sort_keys=True) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Export or check OpenAPI snapshot.")
    parser.add_argument(
        "--check",
        action="store_true",
        help="Fail with non-zero exit code if openapi.json differs from the FastAPI app.",
    )
    args = parser.parse_args()

    rendered = render_openapi_json()

    if args.check:
        if not SNAPSHOT_PATH.exists():
            print(f"OpenAPI snapshot missing: {SNAPSHOT_PATH}", file=sys.stderr)
            return 1
        current = SNAPSHOT_PATH.read_text(encoding="utf-8")
        if current != rendered:
            print(
                "OpenAPI snapshot drift detected. Run `python scripts/export_openapi.py` in apps/api.",
                file=sys.stderr,
            )
            return 1
        print("OpenAPI snapshot is up to date.")
        return 0

    SNAPSHOT_PATH.write_text(rendered, encoding="utf-8")
    print(f"Wrote OpenAPI snapshot to {SNAPSHOT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
