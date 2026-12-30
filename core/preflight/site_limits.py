"""
Filename: core/preflight/site_limits.py
Version: 1.0.0
Objective: Apply configured minimum altitudes for planning and pointing.
"""

from functools import lru_cache

from core.utils.env_loader import load_config


@lru_cache(maxsize=1)
def horizon_summary():
    config = load_config()
    location = config.get("location", {})
    legacy = config.get("horizon", {})
    floors = [15.0]
    for value in (location.get("horizon_limit"), legacy.get("floor_deg"), legacy.get("safety_floor_deg")):
        try:
            floors.append(float(value))
        except (TypeError, ValueError):
            continue

    configured = (
        location.get("obstructions") or config.get("site", {}).get("obstructions")
        or legacy.get("obstructions") or []
    )
    obstructions = []
    for index, box in enumerate(configured, start=1):
        try:
            obstructions.append({
                "label": box.get("label", f"obstruction_{index}"),
                "az_start": float(box["az_start"]) % 360,
                "az_end": float(box["az_end"]) % 360,
                "min_alt": float(box["min_alt"]),
            })
        except (KeyError, TypeError, ValueError):
            continue
    return {"science_floor_deg": max(floors), "obstruction_count": len(obstructions), "obstructions": obstructions}


def horizon_altitude(az: float) -> float:
    limits = horizon_summary()
    altitude = limits["science_floor_deg"]
    az = az % 360
    for box in limits["obstructions"]:
        start, end = box["az_start"], box["az_end"]
        in_sector = start <= az <= end if start <= end else az >= start or az <= end
        if in_sector:
            altitude = max(altitude, box["min_alt"])
    return altitude


def required_altitude(az: float, clearance_margin_deg: float = 0.0) -> float:
    return horizon_altitude(az) + max(0.0, float(clearance_margin_deg))


def clearance_margin(az: float, alt: float, clearance_margin_deg: float = 0.0) -> float:
    return float(alt) - required_altitude(az, clearance_margin_deg)
