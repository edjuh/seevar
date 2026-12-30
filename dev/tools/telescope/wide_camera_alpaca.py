#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Filename: dev/tools/telescope/wide_camera_alpaca.py
Objective: Shared Alpaca helpers for one-off Seestar wide-camera captures.
"""

from __future__ import annotations

import logging
import struct
import time

import numpy as np
import requests

log = logging.getLogger("seevar.wide_camera_alpaca")

CLIENT_ID_DEFAULT = 42
PROBE_EXPOSURE_SEC = 0.0001


# Function: _next_txid
def _next_txid(camera) -> int:
    """Return the next per-camera Alpaca transaction id."""
    txid = int(getattr(camera, "_wide_txid", 0)) + 1
    camera._wide_txid = txid
    return txid


# Function: _parse_imagebytes
def _parse_imagebytes(raw: bytes) -> np.ndarray:
    """Parse Alpaca imagebytes into a two-dimensional integer array."""
    if len(raw) < 32:
        raise RuntimeError(f"ImageBytes too short: {len(raw)} bytes")

    error_num = struct.unpack_from("<i", raw, 4)[0]
    data_start = struct.unpack_from("<i", raw, 8)[0]
    img_element = struct.unpack_from("<i", raw, 12)[0]
    rank = struct.unpack_from("<i", raw, 20)[0]
    dim1 = struct.unpack_from("<i", raw, 24)[0]
    dim2 = struct.unpack_from("<i", raw, 28)[0]

    if error_num:
        raise RuntimeError(f"ImageBytes error: {error_num}")
    if rank != 2:
        raise RuntimeError(f"Unsupported ImageBytes rank: {rank}")

    dtype_map = {
        1: np.int16,
        2: np.int32,
        3: np.float64,
        6: np.uint16,
        8: np.uint32,
    }
    dtype = dtype_map.get(img_element, np.int32)
    pixel_data = raw[data_start:]
    return np.frombuffer(pixel_data, dtype=dtype).reshape((dim2, dim1)).astype(np.int32, copy=False)


# Function: download_image
def download_image(camera, camera_base_url: str, client_id: int, timeout: float = 20.0) -> np.ndarray:
    """Download the current Alpaca camera image, preferring imagebytes."""
    params = {
        "ClientID": client_id,
        "ClientTransactionID": _next_txid(camera),
    }

    try:
        response = requests.get(
            f"{camera_base_url}/imagearrayvariant",
            params=params,
            timeout=timeout,
            headers={"Accept": "application/imagebytes"},
        )
        content_type = response.headers.get("Content-Type", "")
        if response.status_code == 200 and "imagebytes" in content_type.lower():
            return _parse_imagebytes(response.content)
    except Exception as exc:
        log.debug("imagebytes download failed, falling back to JSON imagearray: %s", exc)

    response = requests.get(
        f"{camera_base_url}/imagearray",
        params=params,
        timeout=max(timeout, 60.0),
    )
    data = response.json()
    err = int(data.get("ErrorNumber", 0))
    if err:
        raise RuntimeError(f"imagearray: error {err} - {data.get('ErrorMessage', '')}")

    value = data.get("Value")
    if value is None:
        raise RuntimeError("imagearray returned no Value")
    return np.array(value, dtype=np.int32)


# Function: capture_image
def capture_image(
    camera,
    camera_base_url: str,
    client_id: int,
    exposure_sec: float,
    timeout: float = 20.0,
    download_timeout: float = 20.0,
) -> np.ndarray:
    """Start one light exposure and return the downloaded image array."""
    camera.StartExposure(exposure_sec, True)

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            if bool(camera.ImageReady):
                break
        except Exception:
            pass
        time.sleep(0.25)
    else:
        try:
            camera.AbortExposure()
        except Exception:
            pass
        raise RuntimeError(f"Image not ready after {timeout:.1f}s")

    return download_image(camera, camera_base_url, client_id, timeout=download_timeout)


# Function: configure_camera
def configure_camera(camera, gain: int = 0) -> None:
    """Set simple wide-camera capture defaults."""
    try:
        camera.Gain = int(gain)
    except Exception as exc:
        log.warning("Gain set failed: %s", exc)

    for attr, value in (("BinX", 1), ("BinY", 1), ("ReadoutMode", 0)):
        try:
            setattr(camera, attr, value)
        except Exception:
            pass


# Function: probe_camera
def probe_camera(camera, camera_base_url: str, client_id: int = CLIENT_ID_DEFAULT) -> bool:
    """Return true when a minimal wide-camera exposure can be captured."""
    try:
        image = capture_image(
            camera,
            camera_base_url,
            client_id,
            PROBE_EXPOSURE_SEC,
            timeout=10.0,
            download_timeout=15.0,
        )
        log.info("Wide camera probe OK: shape=%s mean=%.0f ADU", image.shape, float(np.mean(image)))
        return True
    except Exception as exc:
        log.error("Wide camera probe failed: %s", exc)
        return False


# Function: disconnect_safely
def disconnect_safely(*devices) -> None:
    """Best-effort Alpaca disconnect for camera/telescope handles."""
    for device in devices:
        if device is None:
            continue
        try:
            device.Connected = False
        except Exception:
            pass
