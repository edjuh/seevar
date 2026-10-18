#!/usr/bin/env python3
"""Import native Seestar photometry without running a local solve or extraction.

Filename: dev/tools/reports/import_seestar_photometry.py
Version: 1.0.0
Objective: Export native light curves and optional relative-curve comparisons.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PROJECT_ROOT))

from core.postflight.seestar_photometry import (  # noqa: E402
    compare_lightcurves,
    import_photometry,
    write_products,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "input", type=Path, help="One scope's CSV file or exported CSV directory"
    )
    parser.add_argument("--target", required=True)
    parser.add_argument("--ra-deg", required=True, type=float)
    parser.add_argument("--dec-deg", required=True, type=float)
    parser.add_argument("--scope-id", required=True)
    parser.add_argument(
        "--model", required=True, help="Recorded identity, e.g. S30-Pro or S50-Pro"
    )
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--match-radius-arcsec", type=float, default=5.0)
    parser.add_argument("--min-comps", type=int, default=3)
    parser.add_argument("--min-snr", type=float, default=5.0)
    parser.add_argument("--max-error", type=float, default=0.2)
    parser.add_argument("--reference-csv", type=Path)
    parser.add_argument("--time-tolerance-sec", type=float, default=1.0)
    args = parser.parse_args(argv)
    try:
        source = args.input.expanduser().resolve()
        paths = sorted(source.rglob("*.csv")) if source.is_dir() else [source]
        destination = args.output_dir.expanduser().resolve()
        if source.is_dir() and (destination == source or source in destination.parents):
            raise ValueError("output directory must be outside the CSV input tree")
        result = import_photometry(
            paths,
            target=args.target,
            ra_deg=args.ra_deg,
            dec_deg=args.dec_deg,
            scope_id=args.scope_id,
            model=args.model,
            match_radius_arcsec=args.match_radius_arcsec,
            min_comps=args.min_comps,
            min_snr=args.min_snr,
            max_error=args.max_error,
        )
        comparison = (
            compare_lightcurves(
                result, args.reference_csv, tolerance_sec=args.time_tolerance_sec
            )
            if args.reference_csv
            else None
        )
        csv_path, summary_path = write_products(result, destination)
        if comparison:
            (destination / "seestar_native_comparison.json").write_text(
                json.dumps(comparison, indent=2, allow_nan=False) + "\n",
                encoding="utf-8",
            )
        else:
            (destination / "seestar_native_comparison.json").unlink(missing_ok=True)
        print(
            json.dumps(
                {
                    "points": len(result.measurements),
                    "rejected": len(result.rejected),
                    "csv": str(csv_path),
                    "summary": str(summary_path),
                    "aavso_ready": False,
                }
            )
        )
        return 0
    except (OSError, ValueError, UnicodeError, csv.Error) as exc:
        print(f"Native photometry import failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
