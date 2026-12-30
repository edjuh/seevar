#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Filename: core/preflight/disk_monitor.py
Version: 1.2.0
Objective: Report free space on the configured primary storage and local buffer.
"""

import shutil
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from core.utils.env_loader import DATA_DIR, load_config


class DiskMonitor:
    def __init__(self):
        storage = load_config().get("storage", {})
        default_buffer = DATA_DIR / "local_buffer"
        self.buffer_dir = Path(storage.get("lifeboat_dir") or default_buffer).expanduser()
        self.primary_dir = Path(storage.get("primary_dir") or self.buffer_dir).expanduser()
        source_dir = storage.get("source_dir")
        self.source_dir = Path(source_dir).expanduser() if source_dir else None

    @staticmethod
    def _check_space(path: Path) -> float | None:
        if not path.is_dir():
            return None
        try:
            usage = shutil.disk_usage(path)
        except OSError:
            return None
        return 100 * usage.free / usage.total if usage.total else None

    def check_vitals(self) -> dict[str, str]:
        status = []
        severity = 0
        paths = {
            self.buffer_dir: "BUFFER",
            self.primary_dir: "STORAGE" if self.primary_dir == self.buffer_dir else "PRIMARY",
        }
        if self.source_dir is not None:
            paths.setdefault(self.source_dir, "SOURCE")

        for path, label in paths.items():
            free = self._check_space(path)
            if free is None:
                severity = 2
                status.append(f"{label}: ERR")
            elif free < 5:
                severity = 2
                status.append(f"{label}: {int(free)}%!")
            else:
                if free < 20:
                    severity = max(severity, 1)
                status.append(f"{label}: {int(free)}%")
        return {"status": " | ".join(status), "led": ("led-green", "led-orange", "led-red")[severity]}


if __name__ == "__main__":
    print(DiskMonitor().check_vitals())
