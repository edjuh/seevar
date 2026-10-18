# 🔭 SeeVar

![SeeVar Mascot](SeeVar.jpg)

Transform a consumer smart telescope into a fully autonomous scientific instrument for variable star photometry.

SeeVar is an autonomous observing and data pipeline for the ZWO Seestar S30-Pro.
Its purpose is simple:

- plan scientifically useful observations
- capture trustworthy raw science frames
- reduce them into defensible photometry
- prepare results for AAVSO submission

This project no longer treats the telescope as a consumer imaging toy.
It treats it as a small robotic observatory.

---

## Mission

SeeVar is built for long-term monitoring of variable stars, with current emphasis on:

- Long Period Variables: Mira and Semi-Regular stars
- Cataclysmic Variables during outburst and follow-up

The guiding goal is not pretty pictures.
It is repeatable, honest measurement.

Observation cadence follows AAVSO-style scientific needs rather than casual imaging habits.

When the photometric run is finished, SeeVar may optionally use remaining safe dark time for
secondary imaging catalogs such as Caldwell. These frames are filler products only: they are not
submitted as photometry and should be archived separately for later stacking/gallery tooling.

---

## Current Status

SeeVar is in active beta and scientific hardening.

As of April 2026, the project has already confirmed:

- direct hardware control via ZWO's built-in ASCOM Alpaca driver on port `32323`
- autonomous nightly planning
- sovereign flight execution with a canonical `A1-A12` sequence
- Bayer-aware raw FITS capture
- simulator support for end-to-end workflow testing
- split-fleet planning and scoped execution for multiple Seestars
- dashboard ABORT / RESET controls
- a postflight architecture now frozen around a canonical `P1-P8` chain

The current chapter is **v1.9.x: scientific hardening and fleet execution**.

That means the next priority is not discovering more hardware control.
It is making the science chain more defensible and operationally safer:

- solved WCS and honest photometric rejection in postflight
- dark-calibrated working frames, with bias / flat plumbing added
- sigma-clipped comparison-star ensembles
- deterministic AAVSO report staging
- BAA-modified AAVSO Extended and richer CCD/CMOS test-file export
- multi-scope execution without shared-file collisions
- optional post-photometry secondary imaging queue for Caldwell/Messier-style targets

---

## Why This Exists

Small telescopes can do real science if they are operated consistently.

The Seestar S30-Pro is affordable and capable hardware, but its consumer workflow is not designed for disciplined photometry. SeeVar exists to bridge that gap by adding:

- deterministic mission planning
- scientific cadence awareness
- raw FITS custody
- postflight quality control
- observatory-style logging and state tracking

The result is a telescope that can work unattended while still producing scientifically meaningful output.

---

## System Overview

SeeVar is organized as a sovereign observing pipeline:

1. **Preflight**
   Builds the nightly plan, applies cadence and horizon logic, checks weather and hardware, and decides whether the mission is allowed to start.

2. **Flight**
   Executes one canonical target sequence per object using the `A1-A12` flight chain:
   target lock, safety gate, session init, slew, verify, settle, exposure planning, acquire, quality gate, and commit.
   Each target writes a proof ledger in `data/flight_runs/`; success requires
   the full connect, prepare, solve, track, expose, accept, and complete chain.
   Partial target success is disabled by default.

3. **Postflight**
   Processes captured frames using the `P1-P8` science chain:
   ingest, calibration matching, calibration application, astrometric solve, source measurement, ensemble calibration, quality verdict, and commit/report.

4. **Secondary Imaging**
   Optional filler phase after photometry/reporting. It uses configured catalogs, respects weather,
   horizon, daylight, and battery guards, and moves captured frames directly into secondary storage.

5. **Oversight**
   Dashboard, logs, notifier, and ledger state remain available throughout the entire mission.

---

## Hardware Interface

SeeVar communicates with the Seestar through the official Alpaca REST interface exposed by the telescope firmware.
The default control path remains firmware Alpaca. A dormant `seestar_alp`
adapter can be enabled with `[seestar_alp].enabled = true` and
`mode = "controlled"`; otherwise it is diagnostics-only.

Confirmed device access includes:

- Telescope
- Telephoto camera
- Wide-angle camera
- Filter wheel
- Focuser
- Dew-heater switch

Developer SSH access is optional but useful for diagnostics. When enabled on owned scopes,
`dev/tools/telescope/seestar_ssh_probe.py` can collect OS version, network identity,
storage status, ZWO plan state, and onboard Astrometry.net index inventory without steering
the telescope.

This means:

- no phone app required
- no session master lock
- no middleware required for the core control path

The telescope is treated as a directly controlled instrument.

---

## Scientific Direction

### Raw-first custody

SeeVar captures and preserves raw science FITS.
Flight ends when a trustworthy raw frame has been captured and committed.

### Native Seestar photometry quicklooks

Seestar 3.4 CSV exports can now provide immediate light curves without local
plate solving or source extraction. Import them with
`dev/tools/reports/import_seestar_photometry.py`, or enable the optional
`[postflight.seestar_native]` sidecar. Model identity is retained for S30-Pro
and S50-Pro runs; compatibility must be checked on each scope.

Native results remain `SEESTAR_NATIVE` with an unverified passband. They cannot
be relabelled TG/V or enter AAVSO/BAA reports. Standard Bayer-green reduction
continues to determine science success. See
[native photometry setup and validation](dev/logic/SEESTAR_NATIVE_PHOTOMETRY.MD)
for CSV import, relative comparisons, and the PEM-authenticated S50 Pro probe.

### Bayer-aware science reduction

SeeVar does not rely on naive debayering for production photometry.
Its scientific direction is Bayer-aware source measurement directly on the sensor mosaic.

Current reporting direction:

- science channel: `G`
- reporting code: `TG`
- morning triage artifact: `data/reports/postflight_summary_*.txt` and `.json`
- manual submission staging: `python3 dev/tools/reports/stage_reports_from_summary.py`
- WebObs submit probe/upload: `python3 dev/tools/reports/submit_aavso_webobs.py --probe-only`
- light-curve quicklooks: `python3 dev/tools/reports/lightcurve_plots.py`

### Astrometric and detector truth matter

A magnitude is only trustworthy if the pipeline can justify:

- detector truth
- astrometric truth
- photometric truth

That is why postflight is now being hardened aggressively.

### Secondary imaging

Secondary imaging is enabled in `[planner]`:

```toml
secondary_catalogs = ["caldwell"]
secondary_after_photometry = true
secondary_duration_sec = 900
secondary_output_dir = ""
```

If `secondary_output_dir` is empty, output goes to `[storage].primary_dir/secondary_catalogs`.
For AstroCat or similar gallery software, run the gallery on NAS/RAID and mount this directory
read-only. Do not index `data/local_buffer`.

---

## Storage Philosophy

Scientific data should not depend on SD-card luck.

Recommended deployment:

- Raspberry Pi running Debian Bookworm
- external USB storage
- mirrored RAID1 data storage for observation products
- live volatile state in RAM where appropriate

The operating system lives on the SD card.
Observation data, caches, and science products should live on more reliable storage.

---

## Installation

Install on a fresh Raspberry Pi OS Lite 64-bit system:

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/edjuh/seevar/main/bootstrap.sh)
```

The bootstrap process is intended to:

- install dependencies
- create the Python environment
- collect site and telescope configuration
- prepare system services
- bring the observatory into a runnable state

For full instructions, see `INSTALL.md`.

For upgrading an existing checkout, see `UPGRADE.MD` or run:

```bash
cd ~/seevar
curl -fsSL https://raw.githubusercontent.com/edjuh/seevar/main/upgrade.sh | bash
```

## Practical Notes

### Starter Catalog

SeeVar ships with a starter `catalogs/campaign_targets.json` so a new install has a usable target set immediately.

Runtime-generated catalog products remain local:

- `catalogs/federation_catalog.json`
- `catalogs/reference_stars/`

### Fleet Mode

`fleet_mode` lives in `[planner]`:

- `single` = one shared queue
- `split` = divide work across active scopes
- `auto` = choose based on live scope availability

Split planning writes both combined and per-scope artifacts under `data/fleet_plans/` and `data/fleet_payloads/`.

### Dashboard Controls

The dashboard now exposes operator controls for:

- `ABORT`
- `RESET`

`ABORTED` is treated as a hard stop. `RESET` returns the orchestrator to `IDLE` so the system can be re-armed cleanly.

### Horizon Scanning

The active scanner is `core/preflight/horizon_scanner_v2.py`.
It produces:

- `data/horizon_mask.json`
- `data/horizon_mask.csv`
- `data/horizon_mask.png`
- `data/horizon_frames/` debug artifacts

The scanned profile is advisory geometry, not the last word. SeeVar always
applies `[location].horizon_limit` and manual obstruction boxes as hard safety
floors on top of `data/horizon_mask.json`. Use manual boxes for known roofs,
trees, balcony rails, or any sector where a scanner result is questionable:

```toml
[[location.obstructions]]
label    = "west_house_roof"
az_start = 225.0
az_end   = 355.0
min_alt  = 70.0
```

Wrap-around sectors are supported, for example `az_start = 330` and
`az_end = 20`.

For manual cleanup of `data/horizon_mask.json`, run the local Flask editor:

```bash
cd ~/seevar
/home/ed/seevar/.venv/bin/python dev/tools/horizon/horizon_profile_editor.py \
  --host 0.0.0.0 \
  --port 5060
```

Open `http://<pi-address>:5060/`. The editor writes timestamped backups before
saving and can export a simple `horizon.txt` for inspection.

If postflight appears stuck on a bad field, check `logs/accountant.log`.
Plate solving is capped by `[postflight]`:

```toml
[postflight]
max_plate_solve_candidates = 3
plate_solve_timeout_sec    = 90
plate_solve_cpulimit_sec   = 75
```

For multi-frame targets, the accountant now requires a stacked product by
default. Singles are not promoted to successful object previews unless
`require_stacked_products = false` or the target only has one calibrated frame.
Successful postflight should publish one accepted stacked FITS/JPEG/report per
object.

A7 in-flight pointing verification is separate from postflight. It is governed
by `[flight]` and should fail fast:

```toml
[flight]
pointing_plate_solve_timeout_sec  = 35
pointing_plate_solve_cpulimit_sec = 30
pointing_plate_solve_radius_deg   = 5
pointing_plate_solve_fallback_radius_deg = 60
pointing_max_retries              = 2
pointing_gross_error_arcmin       = 180
pointing_gross_max_retries        = 1
pointing_accept_target_in_frame   = true
pointing_edge_margin_px           = 250
verify_retention_sets            = 40
frame_retry_limit                 = 0
allow_partial_target_success      = false
strict_target_proof_chain         = true
```

When `pointing_accept_target_in_frame` is enabled, A7 accepts a solved frame if
the target coordinate lands inside the image with the configured edge margin,
even when the solved frame center is outside the nominal pointing tolerance.
That avoids over-correcting Seestar EQ runs where the target is usable for
photometry but not perfectly centered.

If `solve-field` returns success but writes no WCS, A7 retries the same verify
frame once with `pointing_plate_solve_fallback_radius_deg`. Corrective recenter
commands only run from a valid WCS solve; unsolved frames never update pointing.

`verify_retention_sets` caps how many recent A7 verification bundles are kept
in `data/verify_buffer`. Each bundle includes the verify FITS plus its
`solve-field` sidecars, which prevents that directory from growing without
bound while still leaving recent frames available on the dashboard.

The latest verification frame can be viewed through the dashboard endpoint
`/preview/verify.jpg`.

It can export two different Stellarium artifacts:

- a polygonal horizon package for mathematically correct obstruction geometry
- a spherical panorama package for visual context

The polygonal package contains:

- `horizon.txt`
- `landscape.ini`
- `location.json`
- `readme.txt`

The spherical panorama package contains:

- `panorama.png`
- `horizon.txt`
- `landscape.ini`
- `location.json`
- `readme.txt`

For the visual package, prefer real RGB photos or videos over scanner luma frames.
See `core/preflight/stellarium_panorama_from_media.py` for building a panorama zip
from normal JPEG/MP4 inputs, or `core/preflight/stellarium_panorama_capture.py`
for a guided capture flow that can switch the Seestar into `scenery` mode and
pull newly saved JPEGs from a mounted Seestar media share (default mount:
`~/seevar/s30_storage`) or directly from an `smb://...` Seestar share URI.
The capture flow now watches for a newly written scenery file by default and
supports a fixed azimuth correction for mounts whose reported headings are offset.

Example:

```bash
cd ~/seevar
/home/ed/seevar/.venv/bin/python core/preflight/horizon_scanner_v2.py \
  --ip 192.168.8.11 \
  --output /home/ed/seevar/data/horizon_mask.json \
  --stellarium-zip /home/ed/seevar/data/stellarium/SeeVar_JO22hj.zip \
  --stellarium-name "SeeVar JO22hj Polygon" \
  --stellarium-panorama-zip /home/ed/seevar/data/stellarium/SeeVar_JO22hj_panorama.zip \
  --stellarium-panorama-name "SeeVar JO22hj Panorama"
```

## Documentation

Project doctrine and architecture live in `dev/logic/`.

Good starting points:

- `CORE.MD`
- `ARCHITECTURE_OVERVIEW.MD`
- `STATE_MACHINE.MD`
- `FLIGHT.MD`
- `POSTFLIGHT.MD`
- `PHOTOMETRICS.MD`
- `ROADMAP.md`

## Astropy

SeeVar contains some custom implementations that grew out of the project's early phases, before the full breadth of Astropy was properly appreciated.

Current direction:

- use Astropy more where it improves correctness, maintainability, and scientific trust
- keep custom code where the problem is genuinely SeeVar-specific, especially:
- Bayer-aware photometry
- Seestar-specific hardware behavior
- mission-state orchestration
- custody and observatory workflow

This is an area of active review, not a philosophical rejection of Astropy.

## Beta Expectations

SeeVar is not pretending to be finished.

What is already real:

- Alpaca control
- nightly planning
- simulator-supported mission flow
- raw FITS capture
- split fleet planning and scoped execution
- postflight scientific doctrine
- deterministic postflight summary artifacts

What is still under active hardening:

- solved WCS as a hard postflight dependency
- final flat / bias capture workflow and full application policy
- ensemble sigma clipping
- richer automatic publication policy and BAA transport

That is the honest state of the project.

## Contributing

Testers and technically minded contributors are welcome.

Please open an issue first if the change affects:

- mission sequencing
- protocol assumptions
- scientific validity
- ledger semantics
- observatory doctrine

For contribution standards, see `CONTRIBUTING.md`.

## Philosophy

Good hardware deserves serious use.

A small telescope, careful automation, and scientific discipline can produce real observations night after night. SeeVar exists to make that possible without pretending that autonomy is the same thing as trust.

The project's rule is simple:

If a frame is not proven, it is not accepted.
