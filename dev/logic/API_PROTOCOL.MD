# SEESTAR HARDWARE PROTOCOL

SeeVar plans observations and verifies science products. The device interface depends on the deployment.

| Endpoint | Host | Purpose |
| --- | --- | --- |
| TCP `32323` | Telescope | ZWO’s native ASCOM Alpaca HTTP endpoint, when available. The direct SeeVar pilot uses this path. |
| UDP `32227` | Local network | Standard Alpaca discovery. Availability varies by device and firmware. |
| TCP `5555` | DEV host | Seestar_alp backend API. |
| TCP `5433` | DEV host | Seestar_alp v2 UI, device telemetry, and schedule API. |
| TCP `5432` | DEV host | Classic Seestar_alp UI. |
| TCP `4700` | Telescope | Seestar device protocol and event stream. On DEV, Seestar_alp handles firmware communication. |

## Read-only checks

- **Native Alpaca:** request `http://<telescope-ip>:32323/management/v1/configureddevices`.
- **DEV fleet:** request `http://<dev-host>:5433/api/v1/devices` and check the intended device’s `is_connected` flag.
- **DEV queue:** request `http://<dev-host>:5433/api/v1/devices/<device-number>/schedule` for queue contents and state. A disconnected device can make queue readback unavailable.

Direct port `32323` worked in earlier Wilhelmina tests. Recent DEV probes to Wilhelmina and Henrietta have failed. That only establishes that their native endpoints were unavailable during those checks. Seestar_alp can manage a telescope through a separate connection, so check that connection independently. The cause of the native endpoint change has not been established.

The DEV schedule workflow uses Seestar_alp to stage and read back SeeVar-generated queues in a stopped state. Verify any DEV-specific staging or observing-window capability on the installed backend before relying on it. A stopped queue import does not demonstrate live capture or parking.

See [the native driver device map](ALPACA_BRIDGE.MD) and [the Seestar_alp action reference](SEESTAR_ALP_API.MD).
