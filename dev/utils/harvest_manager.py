#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Filename: dev/utils/harvest_manager.py
Version: 1.3.1
Objective: SeeVar Harvester - Supports simulation data (.fit) and real FITS.
"""

import argparse
import shutil
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]

# The 'Source' is now dynamically pointing to the active project buffer
SIM_SOURCE = PROJECT_ROOT / "data" / "local_buffer"

def execute_harvest(archive: Path):
    if not SIM_SOURCE.exists():
        print(f"⚠️ Harvest halted: Source buffer at {SIM_SOURCE} inaccessible.")
        return

    if not archive.exists():
        print(f"⚠️ Harvest halted: archive at {archive} inaccessible.")
        return

    (archive / "raw").mkdir(parents=True, exist_ok=True)

    count = 0
    # Look for both .fit (sim) and .fits (real)
    for ext in ["*.fit", "*.fits"]:
        for f in SIM_SOURCE.glob(ext):
            try:
                # We use copy instead of move for simulation data 
                # so the 'Buffer of Plenty' stays full for re-runs.
                shutil.copy2(str(f), archive / "raw" / f.name)
                count += 1
            except Exception as e:
                print(f"❌ Fail for {f.name}: {e}")

    print(f"✅ Harvest: {count} simulation files mirrored to archive.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Copy buffered FITS to an existing archive.")
    parser.add_argument("--archive", required=True, type=Path)
    execute_harvest(parser.parse_args().archive.expanduser())
