"""Initialize the application database."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.db.session import init_db


def main() -> None:
    """Create the configured database schema."""
    init_db()
    print("Database initialized.")


if __name__ == "__main__":
    main()
