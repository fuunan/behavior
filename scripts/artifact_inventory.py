"""Generate a read-only artifact health report from explicit local copies."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

# Running ``python scripts/artifact_inventory.py`` sets sys.path to scripts/.
# Add only the repository root so this explicit operator command works without
# requiring callers to export PYTHONPATH.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.services.artifact_inventory_service import (
    ArtifactInventoryError,
    build_artifact_health_report,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-copy", required=True, type=Path)
    parser.add_argument("--expected-database-sha256", required=True)
    parser.add_argument("--artifact-root-copy", required=True, type=Path)
    parser.add_argument("--report-path", required=True, type=Path)
    parser.add_argument("--legacy-root-prefix", type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        report = build_artifact_health_report(
            database_copy=args.database_copy,
            expected_database_sha256=args.expected_database_sha256,
            artifact_root_copy=args.artifact_root_copy,
            report_path=args.report_path,
            legacy_root_prefix=args.legacy_root_prefix,
        )
    except ArtifactInventoryError as error:
        print(json.dumps({"ok": False, "error": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps({"ok": True, "schema": report["schema"], "report_path": str(args.report_path)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
