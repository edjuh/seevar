"""Read Seestar 3.4 photometry exports without claiming a standard passband.

Filename: core/postflight/seestar_photometry.py
Version: 1.0.0
Objective: Import native Seestar CSV measurements as auditable quicklooks.

The column names come from the S50 export published by Steve Knight at
https://britastro.org/forums/reply/643419 (October 2026). Model compatibility,
detector calibration and the firmware's photometric system need live validation.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

from astropy.coordinates import SkyCoord
from astropy import units as u


NATIVE_SYSTEM = "SEESTAR_NATIVE"
REQUIRED_COLUMNS = {
    "RA",
    "DEC",
    "Valid Reference Stars",
    "Mag(obs)",
    "Mag(err)",
    "EXP start(JD)",
    "EXP end(JD)",
    "SNR",
}


@dataclass(frozen=True)
class NativeMeasurement:
    """One matched star in one exposure; never a TG/V or AAVSO measurement."""

    target: str
    scope_id: str
    model: str
    jd_start: float
    jd_end: float
    jd: float
    ra_deg: float
    dec_deg: float
    mag: float
    err: float
    n_comps: int
    snr: float
    separation_arcsec: float
    source_csv: str
    source_row: int
    source_sha256: str
    photometric_system: str = NATIVE_SYSTEM
    reference_system: str = "UNVERIFIED"
    aavso_ready: bool = False


@dataclass
class NativeImport:
    """Import result, including exclusions needed to audit a quicklook."""

    measurements: list[NativeMeasurement]
    rejected: list[dict]
    ignored_stars: int
    sources: list[dict]


def _finite(value: str | None, column: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"invalid {column}") from exc
    if not math.isfinite(number):
        raise ValueError(f"non-finite {column}")
    return number


def import_photometry(
    paths: list[Path],
    *,
    target: str,
    ra_deg: float,
    dec_deg: float,
    scope_id: str,
    model: str,
    match_radius_arcsec: float = 5.0,
    min_comps: int = 3,
    min_snr: float = 5.0,
    max_error: float = 0.2,
    frame_starts_jd: list[float] | None = None,
    time_tolerance_sec: float = 1.0,
) -> NativeImport:
    """Select the target by sky position, apply QC, and reject ambiguous epochs.

    Files must belong to the supplied scope. Numeric JD exposure boundaries are
    authoritative; localised text timestamps, blank Name and Is Variable are
    never used for identity or timing. Header/schema errors fail explicitly.
    Optional frame starts restrict results to this run's raw exposures.
    """
    if not target.strip() or not scope_id.strip() or not model.strip():
        raise ValueError("target, scope_id and model are required")
    limits = (
        ra_deg,
        dec_deg,
        match_radius_arcsec,
        min_comps,
        min_snr,
        max_error,
        time_tolerance_sec,
    )
    if not all(math.isfinite(float(v)) for v in limits):
        raise ValueError("coordinates and QC limits must be finite")
    if not 0 <= ra_deg < 360 or not -90 <= dec_deg <= 90:
        raise ValueError("target coordinates must be RA/DEC in degrees")
    if (
        match_radius_arcsec <= 0
        or min_comps < 1
        or int(min_comps) != min_comps
        or min_snr <= 0
        or max_error <= 0
        or time_tolerance_sec < 0
    ):
        raise ValueError("invalid matching or QC limits")
    if frame_starts_jd is not None and (
        not frame_starts_jd or not all(math.isfinite(v) for v in frame_starts_jd)
    ):
        raise ValueError("frame_starts_jd must contain finite exposure starts")
    if not paths:
        raise ValueError("no Seestar photometry CSV files supplied")

    position = SkyCoord(ra_deg * u.deg, dec_deg * u.deg)
    candidates: list[NativeMeasurement] = []
    matched_epochs: Counter = Counter()
    epoch_keys: dict[float, float] = {}
    rejected: list[dict] = []
    sources: list[dict] = []
    ignored = 0
    for path in sorted({Path(p).expanduser().resolve() for p in paths}):
        raw = path.read_bytes()
        checksum = hashlib.sha256(raw).hexdigest()
        sources.append({"path": str(path), "sha256": checksum})
        reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""))
        fields = reader.fieldnames or []
        fields = [name.strip() for name in fields]
        if len(fields) != len(set(fields)) or not REQUIRED_COLUMNS <= set(fields):
            missing = ", ".join(sorted(REQUIRED_COLUMNS - set(fields)))
            raise ValueError(
                f"{path.name}: unsupported CSV header; missing {missing or 'unique columns'}"
            )
        reader.fieldnames = fields
        for row in reader:
            source = {"source_csv": str(path), "source_row": reader.line_num}
            try:
                if None in row or any(value is None for value in row.values()):
                    raise ValueError("malformed CSV row")
                ra, dec = _finite(row["RA"], "RA"), _finite(row["DEC"], "DEC")
                if not 0 <= ra < 360 or not -90 <= dec <= 90:
                    raise ValueError("invalid source coordinates")
                separation = float(
                    position.separation(SkyCoord(ra * u.deg, dec * u.deg)).arcsec
                )
                if separation > match_radius_arcsec:
                    ignored += 1
                    continue
                start = _finite(row["EXP start(JD)"], "EXP start(JD)")
                end = _finite(row["EXP end(JD)"], "EXP end(JD)")
                if not 2_000_000 < start < end < 3_000_000:
                    raise ValueError("invalid JD exposure boundaries")
                epoch_key = start
                if frame_starts_jd is not None:
                    matches = [
                        jd
                        for jd in set(frame_starts_jd)
                        if abs(start - jd) * 86400 <= time_tolerance_sec
                    ]
                    if not matches:
                        raise ValueError("exposure not in raw frame group")
                    if len(matches) != 1:
                        raise ValueError("ambiguous raw exposure association")
                    epoch_key = matches[0]
                epoch_keys[start] = epoch_key
                matched_epochs[epoch_key] += 1
                mag = _finite(row["Mag(obs)"], "Mag(obs)")
                error = _finite(row["Mag(err)"], "Mag(err)")
                comps = _finite(row["Valid Reference Stars"], "Valid Reference Stars")
                snr = _finite(row["SNR"], "SNR")
                if not 0 < error <= max_error:
                    raise ValueError("magnitude error outside QC limits")
                if int(comps) != comps or comps < min_comps:
                    raise ValueError("insufficient or invalid reference-star count")
                if snr < min_snr:
                    raise ValueError("SNR below QC limit")
                # Some firmware versions may add a saturation flag. Absence is
                # not evidence of linear response; all output remains quicklook.
                if row.get("Saturated", "").strip().lower() in {"1", "true", "yes"}:
                    raise ValueError("saturated source")
                candidates.append(
                    NativeMeasurement(
                        target=target,
                        scope_id=scope_id,
                        model=model,
                        jd_start=start,
                        jd_end=end,
                        jd=(start + end) / 2,
                        ra_deg=ra,
                        dec_deg=dec,
                        mag=mag,
                        err=error,
                        n_comps=int(comps),
                        snr=snr,
                        separation_arcsec=separation,
                        source_sha256=checksum,
                        **source,
                    )
                )
            except ValueError as exc:
                rejected.append({**source, "reason": str(exc)})

    # A second candidate at the same exposure could be a blend, overlapping
    # match, duplicated download or conflicting reduction. Reject that epoch;
    # selecting the first/brightest row would create a plausible wrong curve.
    measurements = []
    for item in candidates:
        if matched_epochs[epoch_keys[item.jd_start]] > 1:
            rejected.append(
                {
                    "source_csv": item.source_csv,
                    "source_row": item.source_row,
                    "reason": "ambiguous or duplicate exposure",
                }
            )
        else:
            measurements.append(item)
    measurements.sort(key=lambda item: item.jd)
    return NativeImport(measurements, rejected, ignored, sources)


def write_products(result: NativeImport, output_dir: Path) -> tuple[Path, Path]:
    """Write a light-curve CSV and audit JSON outside the science report path."""
    if not result.measurements:
        raise ValueError("no native measurements passed target matching and QC")
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = output_dir / "seestar_native_lightcurve.csv"
    summary_path = output_dir / "seestar_native_summary.json"
    source_paths = {Path(source["path"]).resolve() for source in result.sources}
    if csv_path.resolve() in source_paths or summary_path.resolve() in source_paths:
        raise ValueError("native output would overwrite source data")
    rows = [asdict(item) for item in result.measurements]
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    summary_path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "backend": "seestar_native",
                "aavso_ready": False,
                "photometric_system": NATIVE_SYSTEM,
                "reference_system": "UNVERIFIED",
                "target": rows[0]["target"],
                "scope_id": rows[0]["scope_id"],
                "model": rows[0]["model"],
                "time_basis": "numeric JD exposure midpoint; UTC interpretation requires live validation",
                "detector_calibration": "UNVERIFIED",
                "passband": "UNVERIFIED",
                "accepted_points": len(rows),
                "ignored_stars": result.ignored_stars,
                "rejected": result.rejected,
                "sources": result.sources,
                "lightcurve_csv": str(csv_path.resolve()),
                "measurements": rows,
            },
            indent=2,
            allow_nan=False,
        )
        + "\n",
        encoding="utf-8",
    )
    return csv_path, summary_path


def compare_lightcurves(
    native: NativeImport, reference_csv: Path, *, tolerance_sec: float = 1.0
) -> dict:
    """Compare matched epochs after an offset; this never certifies a passband.

    Reference columns are target, scope_id, jd, mag, err. JD must use the same
    exposure midpoint convention. Nearest matches must be unique both ways.
    """
    if not math.isfinite(tolerance_sec) or tolerance_sec < 0:
        raise ValueError("invalid comparison time tolerance")
    with Path(reference_csv).open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not {"target", "scope_id", "jd", "mag", "err"} <= set(
            reader.fieldnames or []
        ):
            raise ValueError("reference CSV requires target, scope_id, jd, mag, err")
        reference = list(reader)
    pairs = []
    for item in native.measurements:
        matching = [
            idx
            for idx, row in enumerate(reference)
            if row["target"] == item.target
            and row["scope_id"] == item.scope_id
            and abs(_finite(row["jd"], "reference jd") - item.jd) * 86400
            <= tolerance_sec
        ]
        if len(matching) == 1:
            pairs.append((item, matching[0]))
    used = Counter(idx for _, idx in pairs)
    deltas = []
    for item, idx in pairs:
        if used[idx] == 1:
            row = reference[idx]
            if _finite(row["err"], "reference err") <= 0:
                raise ValueError("reference errors must be positive")
            deltas.append(item.mag - _finite(row["mag"], "reference mag"))
    if len(deltas) < 3:
        raise ValueError("comparison requires at least three unique matching epochs")
    import statistics

    offset = statistics.median(deltas)
    return {
        "matched_points": len(deltas),
        "median_offset_mag": offset,
        "residual_rms_mag": math.sqrt(
            sum((d - offset) ** 2 for d in deltas) / len(deltas)
        ),
        "reference_csv": str(Path(reference_csv).resolve()),
        "reference_sha256": hashlib.sha256(
            Path(reference_csv).read_bytes()
        ).hexdigest(),
        "validation": "relative_curve_only",
        "aavso_ready": False,
    }
