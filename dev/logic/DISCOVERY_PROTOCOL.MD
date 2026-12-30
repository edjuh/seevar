# 🛰️ DISCOVERY PROTOCOL

> **Objective:** Network discovery and hardware identification for Seestar telescopes.
> **Version:** 2.0.0 (Alpaca)
> **Path:** `dev/logic/DISCOVERY_PROTOCOL.MD`

## 1. Network Discovery

Use the discovery method for your [hardware interface](API_PROTOCOL.MD).

### Method A — Native Alpaca HTTP probe

When the telescope exposes native Alpaca, probe its configured IP on port 32323:

```bash
curl http://<telescope_ip>:32323/management/v1/configureddevices
```

A successful response lists the native Alpaca devices. On DEV, use `GET /api/v1/devices` on Seestar_alp v2 port `5433` to check the Alp connection independently.

### Method B — UDP broadcast (fallback for other models)

Standard Alpaca discovery on UDP port 32227. Works on S50, may work
on future firmware. See `core/hardware/hardware_loader.py`.

## 2. Hardware Fingerprinting

After discovery, identify the model via the Alpaca camera endpoint:

```bash
curl http://<ip>:32323/api/v1/camera/0/cameraxsize?ClientID=42&ClientTransactionID=1
```

| cameraxsize | Model | Instrument |
|-------------|-------|-----------|
| 3840 | S30-Pro | IMX585 |
| 1920 | S30 or S50 | IMX662 or IMX462 |

For 1920px models, disambiguate via camera/0/description.

## 3. Fixed-site operation

Use the configured coordinates and a synchronized host clock. Maidenhead identifies the observing site. The storage monitor checks the configured paths regardless of Maidenhead.
