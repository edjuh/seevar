#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Filename: dev/utils/mount_guard.py
Version: 1.1.1
Objective: Check if the specified target is mounted and the required data directory exists.
"""

import os
import sys
import argparse

def check_mount(mount_point, required_dir):
    # Check that the selected filesystem is mounted
    if not os.path.ismount(mount_point):
        return False
    # Check if the data subdirectory exists
    if not os.path.isdir(required_dir):
        return False
    return True

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="SeeVar Mount Guard")
    parser.add_argument("--base", required=True, help="Mount point to verify")
    parser.add_argument("--data", help="Required data directory (defaults to data under the mount)")
    args = parser.parse_args()

    data = args.data or os.path.join(args.base, "data")
    if check_mount(args.base, data):
        print(f"✅ SeeVar: Mount confirmed and data folder present at {args.base}.")
        sys.exit(0)
    else:
        print(f"❌ SeeVar: CRITICAL - Mount {args.base} not mounted or {data} missing.")
        sys.exit(1)
