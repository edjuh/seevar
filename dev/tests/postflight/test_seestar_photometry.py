"""Native photometry identity, timing, QC and science-boundary regressions.

Filename: dev/tests/postflight/test_seestar_photometry.py
Version: 1.0.0
Objective: Verify native data cannot silently become standard science output.
"""

import csv
import hashlib
import json
import sys
from dataclasses import asdict
from pathlib import Path

import pytest
from astropy.io import fits
from astropy.time import Time

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from core.postflight.native_postflight import collect_native_photometry
from core.postflight.seestar_photometry import (
    NATIVE_SYSTEM,
    REQUIRED_COLUMNS,
    compare_lightcurves,
    import_photometry,
    write_products,
)
from dev.tools.reports.import_seestar_photometry import main


def native_row(**changes):
    # Synthetic measurements with the public S50 export's real column names.
    row = {
        "Name": "",
        "Type": "Non-reference star",
        "RA": "239.876889",
        "DEC": "25.921370",
        "Valid Reference Stars": "15",
        "Reference magnitude": "/",
        "Mag(obs)": "9.744253",
        "Mag(err)": "0.036636",
        "EXP": "10.0s",
        "EXP start": "2026.10.16 21:14:39",
        "EXP start(JD)": "2461330.343511",
        "EXP end": "2026.10.16 21:14:50",
        "EXP end(JD)": "2461330.343638",
        "Is Variable": "1",
        "SNR": "141.411148",
    }
    return row | changes


def write_csv(path, rows, *, bom=False):
    with path.open("w", encoding="utf-8-sig" if bom else "utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return path


def read_native(paths, **kwargs):
    return import_photometry(
        paths,
        **(
            {
                "target": "T CrB",
                "ra_deg": 239.876889,
                "dec_deg": 25.921370,
                "scope_id": "scope03",
                "model": "S50-Pro",
            }
            | kwargs
        ),
    )


def test_blank_names_match_coordinates_and_numeric_jd(tmp_path):
    path = write_csv(
        tmp_path / "frame.csv", [native_row(RA="240.0"), native_row()], bom=True
    )
    result = read_native([path])
    assert len(result.measurements) == 1
    item = result.measurements[0]
    assert item.jd == pytest.approx((2461330.343511 + 2461330.343638) / 2, abs=1e-9)
    assert abs(item.jd_start - Time("2026-10-16T21:14:39").jd) * 86400 > 3500
    assert item.source_sha256 == hashlib.sha256(path.read_bytes()).hexdigest()
    assert item.source_row == 3
    assert result.ignored_stars == 1
    assert item.photometric_system == NATIVE_SYSTEM
    assert item.reference_system == "UNVERIFIED"
    assert item.model == "S50-Pro" and not item.aavso_ready


@pytest.mark.parametrize(
    "changes,reason",
    [
        ({"Mag(obs)": "NaN"}, "non-finite"),
        ({"Mag(err)": "-0.1"}, "error outside"),
        ({"Mag(err)": "0"}, "error outside"),
        ({"Mag(err)": "0.21"}, "error outside"),
        ({"Mag(err)": "inf"}, "non-finite"),
        ({"Valid Reference Stars": "2"}, "reference-star"),
        ({"Valid Reference Stars": "3.5"}, "reference-star"),
        ({"SNR": "4.9"}, "SNR below"),
        ({"EXP end(JD)": "2461330.0"}, "exposure boundaries"),
        ({"EXP start(JD)": "61330.0"}, "exposure boundaries"),
        ({"Saturated": "true"}, "saturated"),
    ],
)
def test_qc_rejects_bad_points(tmp_path, changes, reason):
    path = write_csv(tmp_path / "frame.csv", [native_row(**changes)])
    result = read_native([path], frame_starts_jd=[2461330.343511])
    assert not result.measurements
    assert reason in result.rejected[0]["reason"]
    with pytest.raises(ValueError, match="no native measurements"):
        write_products(result, tmp_path / "out")


def test_missing_or_changed_headers_fail_explicitly(tmp_path):
    row = native_row()
    row["magnitude"] = row.pop("Mag(obs)")
    path = write_csv(tmp_path / "frame.csv", [row])
    with pytest.raises(ValueError, match=r"unsupported CSV header.*Mag\(obs\)"):
        read_native([path])


def test_ambiguous_match_rejects_even_when_one_candidate_fails_qc(tmp_path):
    path = write_csv(
        tmp_path / "frame.csv", [native_row(), native_row(**{"Mag(err)": "-1"})]
    )
    result = read_native([path])
    assert not result.measurements
    assert any("ambiguous" in row["reason"] for row in result.rejected)


def test_duplicate_downloads_do_not_inflate_cadence(tmp_path):
    paths = [write_csv(tmp_path / name, [native_row()]) for name in ["a.csv", "b.csv"]]
    result = read_native(paths)
    assert not result.measurements
    assert len(result.rejected) == 2


def test_differently_rounded_exports_cannot_match_one_raw_exposure_twice(tmp_path):
    start = 2461330.343511
    path = write_csv(
        tmp_path / "frame.csv",
        [
            native_row(),
            native_row(
                **{
                    "EXP start(JD)": str(start + 0.1 / 86400),
                    "EXP end(JD)": str(start + 11 / 86400),
                }
            ),
        ],
    )
    result = read_native([path], frame_starts_jd=[start])
    assert not result.measurements
    assert len(result.rejected) == 2


def test_matching_handles_ra_wrap_and_poles(tmp_path):
    path = write_csv(tmp_path / "frame.csv", [native_row(RA="359.9999", DEC="89.9")])
    result = read_native([path], ra_deg=0.0001, dec_deg=89.9, match_radius_arcsec=0.01)
    assert len(result.measurements) == 1


def test_products_never_create_science_report_or_success_rows(tmp_path):
    path = write_csv(tmp_path / "frame.csv", [native_row()])
    csv_path, summary_path = write_products(read_native([path]), tmp_path / "out")
    summary = json.loads(summary_path.read_text())
    assert csv_path.exists()
    assert summary["aavso_ready"] is False
    assert "accepted_observations" not in summary
    assert not list(tmp_path.rglob("*aavso*"))
    assert not list(tmp_path.rglob("postflight_summary*"))
    assert summary["measurements"][0]["photometric_system"] == "SEESTAR_NATIVE"


@pytest.mark.parametrize(
    "reporter_type", ["AAVSOReporter", "BAAModifiedExtendedReporter", "BAACCDReporter"]
)
@pytest.mark.parametrize("validate", [True, False])
def test_report_exporters_block_native_data_even_without_filter(
    tmp_path, reporter_type, validate
):
    from core.postflight import aavso_reporter

    path = write_csv(tmp_path / "frame.csv", [native_row()])
    item = asdict(read_native([path]).measurements[0])
    reporter = object.__new__(getattr(aavso_reporter, reporter_type))
    with pytest.raises(ValueError, match="unverified native photometry"):
        reporter.render_report_text([item], validate=validate)


def test_existing_standard_observations_remain_reportable():
    from core.postflight.aavso_reporter import AAVSOReporter

    reporter = object.__new__(AAVSOReporter)
    obs = {
        "target": "T CrB",
        "jd": 2461330.3,
        "mag": 9.7,
        "err": 0.03,
        "filter": "TG",
        "comp": "ENSEMBLE",
        "cmag": "na",
    }
    assert reporter.validate_observation(obs)["filter"] == "TG"
    assert (
        reporter.validate_observation(obs | {"seestar_native": {"aavso_ready": False}})[
            "filter"
        ]
        == "TG"
    )
    with pytest.raises(ValueError, match="unverified native photometry"):
        reporter.validate_observation(obs | {"aavso_ready": "False"})


@pytest.mark.parametrize(
    "marker",
    [
        {"aavso_ready": False},
        {"aavso_ready": "False"},
        {"photometric_system": "SEESTAR_NATIVE"},
        {"backend": "seestar_native"},
    ],
)
def test_staging_cannot_drop_native_markers(marker):
    from dev.tools.reports.stage_reports_from_summary import _observation_from_summary

    with pytest.raises(ValueError, match="unverified native photometry"):
        _observation_from_summary(marker)


def test_cli_fails_without_overwriting_input(tmp_path, capsys):
    path = write_csv(tmp_path / "frame.csv", [native_row()])
    arguments = [
        str(path),
        "--target",
        "T CrB",
        "--ra-deg",
        "239.876889",
        "--dec-deg",
        "25.92137",
        "--scope-id",
        "scope03",
        "--model",
        "S50-Pro",
        "--output-dir",
        str(tmp_path / "out"),
    ]
    (tmp_path / "out").mkdir()
    stale_comparison = tmp_path / "out" / "seestar_native_comparison.json"
    stale_comparison.write_text('{"stale":true}')
    assert main(arguments) == 0
    assert not stale_comparison.exists()
    assert json.loads(capsys.readouterr().out)["points"] == 1
    assert main([str(tmp_path / "missing.csv"), *arguments[1:]]) == 1
    assert "failed" in capsys.readouterr().err
    assert REQUIRED_COLUMNS <= set(next(csv.reader(path.read_text().splitlines())))


def test_relative_comparison_preserves_unknown_passband(tmp_path):
    paths, reference = [], []
    for idx, value in enumerate([9.7, 9.8, 9.6]):
        start = 2461330.34 + idx * 0.001
        end = start + 10 / 86400
        paths.append(
            write_csv(
                tmp_path / f"{idx}.csv",
                [
                    native_row(
                        **{
                            "EXP start(JD)": str(start),
                            "EXP end(JD)": str(end),
                            "Mag(obs)": str(value),
                        }
                    )
                ],
            )
        )
        reference.append(
            {
                "target": "T CrB",
                "scope_id": "scope03",
                "jd": (start + end) / 2,
                "mag": value + 0.25,
                "err": 0.02,
            }
        )
    result = read_native(paths)
    compared = compare_lightcurves(
        result, write_csv(tmp_path / "reference.csv", reference)
    )
    assert compared["matched_points"] == 3
    assert compared["median_offset_mag"] == pytest.approx(-0.25)
    assert compared["residual_rms_mag"] < 1e-9
    assert compared["aavso_ready"] is False
    reference[1]["scope_id"] = "scope01"
    with pytest.raises(ValueError, match="three unique"):
        compare_lightcurves(result, write_csv(tmp_path / "reference.csv", reference))


def test_postflight_sidecar_is_scope_and_exposure_specific(tmp_path):
    source = tmp_path / "exports" / "scope03"
    source.mkdir(parents=True)
    write_csv(source / "frame.csv", [native_row()])
    raw = tmp_path / "raw.fits"
    header = fits.Header()
    header["SCOPEID"] = "scope03"
    header["DATE-OBS"] = Time(2461330.343511, format="jd").isot
    fits.PrimaryHDU(header=header).writeto(raw)
    cfg = {
        "seestars": [{"model": "S30-Pro"}, {"model": "S30-Pro"}, {"model": "S50-Pro"}],
        "postflight": {"seestar_native": {"enabled": True, "csv_root": "exports"}},
    }
    args = dict(
        items=[{"path": raw}],
        target="T CrB",
        ra_deg=239.876889,
        dec_deg=25.92137,
        scope_id="scope03",
        config=cfg,
        project_root=tmp_path,
        output_dir=tmp_path / "out",
    )
    result = collect_native_photometry(**args)
    assert result["status"] == "quicklook" and result["points"] == 1
    assert not result["aavso_ready"]
    assert (
        collect_native_photometry(**(args | {"scope_id": "scope01"}))["status"]
        == "unavailable"
    )
    with fits.open(raw, mode="update") as hdul:
        hdul[0].header["DATE-OBS"] = "2026-10-17T00:00:00"
    assert collect_native_photometry(**args)["status"] == "unavailable"
    cfg["postflight"]["seestar_native"]["enabled"] = False
    assert collect_native_photometry(**args)["status"] == "disabled"
