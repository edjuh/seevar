# 🚀 PREFLIGHT

> **Version:** 2.0.0
> **Path:** `dev/logic/PREFLIGHT.MD`

Preflight is Phase 1 of the pipeline. Full phase diagram: `WORKFLOW.md`.

## Two Sub-Phases

### 1a — Data Pipeline (weekly / on-demand)

| Script | Action | Output |
|--------|--------|--------|
| `core/preflight/aavso_fetcher.py` | Pull targets from AAVSO TargetTool | `catalogs/campaign_targets.json` |
| `core/preflight/chart_fetcher.py` | Fetch VSP comp star sequences (FOV: ~300') | `catalogs/reference_stars/*.json` |
| `core/preflight/librarian.py` | Validate and cross-reference | `catalogs/federation_catalog.json` |
| `core/preflight/audit.py` | Apply cadence rules per type | `catalogs/federation_catalog.json` (annotated) |

### 1b — Nightly Planning (default timer at 15:00 local)

| Script | Action | Output |
|--------|--------|--------|
| `core/preflight/state_flusher.py` | Reset `system_state.json` to IDLE | `data/system_state.json` |
| `core/ledger_manager.py` | Filter to targets due tonight by cadence | (in-memory) |
| `core/preflight/nightly_planner.py` | Apply configured site limits and the astronomical dark window | `data/tonights_plan.json` |

## Readiness checks

Check configured storage with `python3 -m core.preflight.disk_monitor` from the SeeVar checkout. It reads free space without changing system state. Red means a configured path is unavailable or has less than 5% free space. Orange means less than 20% is free. Storage checks use configured paths regardless of Maidenhead.

Fixed-site planning uses the configured coordinates and the host clock. Maidenhead identifies the observing site.

| Pillar | Script | Check |
|--------|--------|-------|
| 1 — Storage | `core/preflight/disk_monitor.py` | Read-only check of configured primary storage, the local buffer, and any configured source |
| 2 — Hardware | [Hardware protocol](API_PROTOCOL.MD) | Check the device on the interface used by the deployment |
| 3 — Time | Host clock | Fixed-site operation uses the host clock; GPS is optional |
| 4 — Weather | `core/preflight/weather.py` | Tri-source consensus, imaging_go flag |
| 5 — Fog | `core/preflight/fog_monitor.py` | MLX90614 IR sky temperature |

## Cadence Rules

| Type | Window |
|------|--------|
| M / LPV | 7 days |
| SR | 4 days |
| SRC | 5 days |
| CV / UG / RR | 1 day |
