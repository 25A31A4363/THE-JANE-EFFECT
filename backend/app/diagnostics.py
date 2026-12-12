"""Pre-demonstration readiness CLI: python -m app.diagnostics"""

from __future__ import annotations

import json
import sys

from app.config import get_settings
from app.database.connection import SessionLocal, init_db
from app.services.diagnostics_service import run_system_diagnostics


def main() -> int:
    get_settings().validate_startup()
    init_db()
    db = SessionLocal()
    try:
        report = run_system_diagnostics(db)
    finally:
        db.close()

    print(json.dumps(report, indent=2, default=str))
    return 0 if report["status"] in {"ready", "degraded"} else 1


if __name__ == "__main__":
    sys.exit(main())
