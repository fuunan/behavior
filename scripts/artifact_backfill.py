"""Apply a verified R4.3 health report to an explicit SQLite copy."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.services.artifact_backfill_service import (
    ArtifactBackfillError,
    apply_historical_artifact_backfill,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-copy", type=Path, required=True)
    parser.add_argument("--artifact-root-copy", type=Path, required=True)
    parser.add_argument("--health-report", type=Path, required=True)
    parser.add_argument("--expected-report-sha256", required=True)
    parser.add_argument("--result-path", type=Path, required=True)
    parser.add_argument("--apply-to-copy", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        result = apply_historical_artifact_backfill(
            database_copy=args.database_copy,
            artifact_root_copy=args.artifact_root_copy,
            health_report=args.health_report,
            expected_report_sha256=args.expected_report_sha256,
            result_path=args.result_path,
            apply_to_copy=args.apply_to_copy,
        )
    except ArtifactBackfillError as error:
        print(json.dumps({"ok": False, "error": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps({"ok": True, "schema": result["schema"], "result_path": str(args.result_path)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
