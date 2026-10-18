# Native Seestar photometry

> **Version:** 1.0.0
> **Objective:** Use onboard measurements for quicklooks while preserving the validated science chain.

## What is implemented

The original `seevar` repository accepts native Seestar photometry CSV files
as an optional quicklook backend. Importing performs no local plate solve,
stacking or aperture measurement. Existing raw capture, detector calibration,
WCS, Bayer-green TG reduction, ledger and scientific reporting remain in force.

The schema was checked against the S50 sample attached to
[Steve Knight's October 2026 field report](https://britastro.org/forums/reply/643419).
[ZWO's Seestar 3.4 announcement](https://bbs.zwoastro.com/d/27324-seestar-v34-has-been-released)
confirms the feature but does not specify a scientific passband or an API contract.
S50 results do not establish S50-Pro/S30-Pro compatibility. Each import records
the supplied scope and model; that label is provenance, not a capability claim.

## Authenticate the S50 Pro

Use a private PEM already provisioned for the owned scope. Keep it outside
the repository and protect it with filesystem permissions. The probe accepts
`--pem` or the `SEESTAR_PEM_PATH` environment variable. It authenticates the
port-4700 diagnostic connection, reads model/firmware and photometry state,
then closes the connection. It does not raise the arm, move the mount, enable
photometry, update firmware, capture frames or change Alpaca settings.

```bash
python dev/tools/telescope/probe_seestar_photometry.py \
  --host SCOPE_IP --pem /private/seestar.pem
```

The host and key path must be supplied for the actual S50 Pro. No key is bundled
or extracted by this feature. Authentication uses the existing RSA/SHA1
challenge protocol through OpenSSL, with request IDs, bounded response sizes,
deadlines and cleanup on failure. Challenge/signature/key data are not logged.
Seeing `CheckPhotoMetry` in app state is not proof that native capture works.

## Capture and import

Enable Photometry using the updated Seestar app, retain raw FITS, and copy the
CSV exports from the scope into a dedicated directory. Automatic module
activation and CSV download are not implemented: their commands and paths
have not been verified. An authenticated diagnostic session is connection
specific; it does not unlock a subsequent connection automatically.

An example for a scope configured as `scope03`:

```bash
python dev/tools/reports/import_seestar_photometry.py \
  /mnt/seestar-exports/scope03 \
  --target 'T CrB' --ra-deg 239.876889 --dec-deg 25.921370 \
  --scope-id scope03 --model S50-Pro \
  --output-dir data/reports/seestar_native/first_light
```

Use target catalogue coordinates in degrees and the matching coordinate epoch.
The importer selects by angular separation, including RA wrap/polar fields;
blank names and the firmware's `Is Variable` flag are not target identifiers.
The default radius is 5 arcseconds. Mixed-scope input directories are unsupported;
the scope identity is supplied by the operator, not inferred from these CSVs.
The output directory must be outside the input directory tree.

Required headers, preserved exactly from the published export:

```text
RA, DEC, Valid Reference Stars, Mag(obs), Mag(err),
EXP start(JD), EXP end(JD), SNR
```

Comma-delimited UTF-8 with an optional BOM is supported. Unknown/missing headers
fail explicitly rather than guessing an instrument format. Extra columns are
allowed. Non-target stars are ignored. Matching rows with non-finite values,
invalid coordinates or JD boundaries, non-positive/large errors, fewer than
three reference stars, SNR below five, or an explicit saturation flag are
excluded. Ambiguous matches and duplicated exposure epochs are excluded,
including when one candidate fails measurement QC. The defaults are configurable
through the CLI. Absence of a saturation flag is not evidence of linear response.

`jd` is the midpoint of the numeric start/end JD values. Localised text times
are not interpreted: the published sample's text and numeric timestamps differ
by about an hour. UTC interpretation, readout overhead and consistency with FITS
timestamps must be checked on the actual firmware before scientific use.

Outputs are `seestar_native_lightcurve.csv` and `seestar_native_summary.json`.
They contain scope/model, matched coordinates, timing, magnitude/error, SNR,
reference count, input path/row and SHA256 source hashes. The summary includes
rejections and unverified detector/passband/timing metadata. Preserve the
source CSVs and raw FITS; an audit hash does not replace the source data.

## Add quicklooks to normal postflight

Configure, without moving output into the input tree:

```toml
[postflight.seestar_native]
enabled = true
csv_root = "data/seestar_exports"
match_radius_arcsec = 5.0
min_comps = 3
min_snr = 5.0
max_error = 0.2
time_tolerance_sec = 1.0
```

Place each scope's CSV files under `csv_root/scope01/`, `scope02/`, etc.
Scope IDs follow the order of existing `[[seestars]]` entries. Configure the
S50 Pro's actual model/host in the fleet before using it; this change does not
add or enable an observing scope automatically. Keep each scope directory
limited to the relevant session to avoid rescanning historical exports.

The accountant associates native rows with raw FITS `SCOPEID`, target position
and numeric exposure start, within the configured time tolerance. It rejects
mixed-scope raw groups, missing scope/model/timestamps and stale exposures.
Quicklook artifacts go below `data/reports/seestar_native/<run>/<scope>/<group>/`.
The normal summary row gains `seestar_native` metadata; native failures are
recorded as `unavailable` without masking or altering science success/failure.

## Compare before replacing local reduction

Supply an independent reduction as a CSV with columns
`target,scope_id,jd,mag,err`. Use the same exposure midpoint convention, scope
identity and target label. Add `--reference-csv /path/to/reference.csv` to the
import command. `--time-tolerance-sec` controls epoch matching, default one second.

At least three unique matches are required. The comparison writes
`seestar_native_comparison.json` containing the native-minus-reference median
offset and residual RMS after removing that offset. A different zero point or
passband can produce a constant offset; agreement of curve shape cannot
establish absolute calibration, colour response or report eligibility.

Before adopting native photometry for accepted science:

1. Verify native CSV and raw FITS capture on both Pro models after PEM authentication.
2. Confirm model, coordinate epoch, numeric JD timescale and exposure timing.
3. Check target identity, saturation/linearity, detector calibration, reference
   selection and the measured passband against independent reductions.
4. Compare stable stars and variables across nights, magnitude and colour.
5. Verify activation and export/download commands before automating them.
6. Define an explicit validated reporting contract before replacing TG reduction.

Current native products always have `photometric_system=SEESTAR_NATIVE`,
`reference_system=UNVERIFIED`, and `aavso_ready=false`. They never generate
accepted-observation rows or scientific success. The AAVSO/BAA exporters and
summary staging path explicitly reject native/unready records, including a
record missing its filter label. No switch currently promotes native results
into TG/V submissions.

## Verification

```bash
python -m pytest -q dev/tests/postflight/test_seestar_photometry.py \
  dev/tests/test_seestar_pem_rpc.py
```

Tests use synthetic measurements with the observed header schema, plus an
ephemeral RSA key for a real OpenSSL signing check. Live compatibility remains
unverified until the telescope and its private PEM are available.
