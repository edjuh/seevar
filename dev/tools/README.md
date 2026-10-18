# SeeVar Dev Tools

- `reports/`: AAVSO/BAA staging, submission probes, and campaign pulls.
- `horizon/`: Horizon-mask audits, editor, installers, and panorama packaging.
- `telescope/`: Live telescope diagnostics, PEM-auth probes, SSH probes, pre-alignment, RPC, SSC schedule injection, and widefield solve helpers.
- `ops/`: Cleanup and session triage tools that do not steer hardware.

Native Seestar photometry:
`python dev/tools/reports/import_seestar_photometry.py --help`

PEM-authenticated read-only probe:
`python dev/tools/telescope/probe_seestar_photometry.py --host SCOPE_IP --pem /private/seestar.pem`

See [native photometry setup](../logic/SEESTAR_NATIVE_PHOTOMETRY.MD) for the
required CSV schema, per-scope directories, QC and science-report boundary.

SSC schedule injection:
`python dev/tools/telescope/inject_ssc_schedule.py --device 1 --payload data/ssc_payload.json --dry-run`
Remove `--dry-run` to replace the target scope scheduler; add `--start` only when ready to run.

Seestar app view-plan export:
`python dev/tools/telescope/build_seestar_view_plan.py --payload data/ssc_payload.json --output /tmp/view_plan.json`

The confirmed firmware file is `/home/pi/.ZWO/view_plan.json`; it is current/history state for Seestar app Plan mode. Firmware logs also reference `/home/pi/.ZWO/plan.json`, but no ground-truth sample has been captured yet. The exporter defaults to JNOW coordinates because ASIAIR/Seestar plan execution appears to operate in current epoch, while SeeVar/AAVSO inputs are J2000.

seestarpy plan export:
`python dev/tools/telescope/build_seestarpy_plan.py --input data/tonights_plan.json --output data/seestarpy_plan.json --name SeeVar`

This produces the documented `seestarpy.plan.set_view_plan()` dictionary. Add `--submit` only from an environment where `seestarpy` is configured and connected.

SeeVar Lite run/monitor:
`python dev/tools/telescope/run_seevar_lite.py --plan data/seestarpy_plan.json --submit --monitor`

The Lite monitor writes `data/system_state_lite.json` plus a JSONL proof file in `data/flight_runs/`.
