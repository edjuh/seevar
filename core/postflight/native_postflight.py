"""Optional per-scope native quicklooks alongside the standard science chain.

Filename: core/postflight/native_postflight.py
Version: 1.0.0
Objective: Associate native CSV quicklooks with each raw postflight group.
"""

from __future__ import annotations

import csv
from pathlib import Path

from astropy.io import fits
from astropy.time import Time

from core.postflight.seestar_photometry import import_photometry, write_products


def collect_native_photometry(
    items: list[dict],
    *,
    target: str,
    ra_deg: float,
    dec_deg: float,
    scope_id: str | None,
    config: dict,
    project_root: Path,
    output_dir: Path,
) -> dict:
    """Restrict one scope's exports to the target and raw exposure start times.

    Missing/invalid native data is recorded separately. It cannot change science
    success, comparison stars, cadence, ledger magnitudes or report eligibility.
    """
    cfg = config.get("postflight", {}).get("seestar_native", {})
    if cfg.get("enabled") is not True:
        return {"status": "disabled", "aavso_ready": False}
    try:
        if not scope_id or Path(scope_id).name != scope_id or scope_id in {".", ".."}:
            raise ValueError("native import requires a valid raw-frame SCOPEID")
        root_value = str(cfg.get("csv_root", "")).strip()
        if not root_value:
            raise ValueError("postflight.seestar_native.csv_root is required")
        root = Path(root_value).expanduser()
        if not root.is_absolute():
            root = project_root / root
        source = root / scope_id
        if not source.is_dir():
            raise ValueError(f"native CSV directory missing for {scope_id}")
        scope = next(
            (
                entry
                for idx, entry in enumerate(config.get("seestars", []), 1)
                if f"scope{idx:02d}" == scope_id
            ),
            None,
        )
        if scope is None or not scope.get("model"):
            raise ValueError(f"no configured model for {scope_id}")
        starts = []
        for item in items:
            header = fits.getheader(item["path"])
            if str(header.get("SCOPEID", "")).strip() != scope_id:
                raise ValueError("raw group mixes scope identities")
            timestamp = header.get("DATE-OBS")
            if not timestamp:
                raise ValueError("raw frame missing DATE-OBS")
            starts.append(float(Time(str(timestamp).removesuffix("Z"), scale="utc").jd))
        result = import_photometry(
            sorted(source.rglob("*.csv")),
            target=target,
            ra_deg=ra_deg,
            dec_deg=dec_deg,
            scope_id=scope_id,
            model=str(scope["model"]),
            match_radius_arcsec=float(cfg.get("match_radius_arcsec", 5.0)),
            min_comps=int(cfg.get("min_comps", 3)),
            min_snr=float(cfg.get("min_snr", 5.0)),
            max_error=float(cfg.get("max_error", 0.2)),
            frame_starts_jd=starts,
            time_tolerance_sec=float(cfg.get("time_tolerance_sec", 1.0)),
        )
        csv_path, summary_path = write_products(result, output_dir)
        return {
            "status": "quicklook",
            "points": len(result.measurements),
            "rejected": len(result.rejected),
            "csv": str(csv_path),
            "summary": str(summary_path),
            "aavso_ready": False,
        }
    except (OSError, ValueError, UnicodeError, csv.Error) as exc:
        return {"status": "unavailable", "reason": str(exc), "aavso_ready": False}
