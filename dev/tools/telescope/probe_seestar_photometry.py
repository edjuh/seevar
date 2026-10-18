#!/usr/bin/env python3
"""Read Seestar identity and native photometry state after PEM authentication.

Filename: dev/tools/telescope/probe_seestar_photometry.py
Version: 1.0.0
Objective: Probe authenticated native photometry state without moving the scope.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from core.hardware.seestar_rpc import probe_photometry


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", required=True)
    parser.add_argument("--pem", type=Path, default=os.environ.get("SEESTAR_PEM_PATH"))
    parser.add_argument("--port", type=int, default=4700)
    parser.add_argument("--timeout", type=float, default=5.0)
    args = parser.parse_args(argv)
    if args.pem is None:
        parser.error(
            "supply --pem or set SEESTAR_PEM_PATH to a private key outside the repository"
        )
    try:
        result = probe_photometry(
            args.host, args.pem, port=args.port, timeout=args.timeout
        )
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"Seestar photometry probe failed: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
