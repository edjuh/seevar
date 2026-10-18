"""Bounded JSON-RPC sessions for PEM-authenticated diagnostics.

Filename: core/hardware/seestar_rpc.py
Version: 1.0.0
Objective: Authenticate read-only diagnostic sessions with a private runtime PEM.
"""

from __future__ import annotations

import base64
import json
import socket
import subprocess
import time
from pathlib import Path
from typing import Any


class SeestarRPC:
    """Authenticate a single connection; no movement or settings are implied."""

    def __init__(
        self, host: str, *, pem_path: Path, port: int = 4700, timeout: float = 5.0
    ):
        self.host = host
        self.port = port
        self.pem_path = Path(pem_path).expanduser()
        self.timeout = timeout
        self.sock = None
        self.stream = None
        self.request_id = 0

    def __enter__(self):
        if not self.pem_path.is_file():
            raise FileNotFoundError(f"PEM file missing: {self.pem_path}")
        if not 0 < self.timeout <= 60:
            raise ValueError("timeout must be between 0 and 60 seconds")
        try:
            self.sock = socket.create_connection(
                (self.host, self.port), timeout=self.timeout
            )
            self.stream = self.sock.makefile("rb")
            reply = self.call("get_verify_str", "verify")
            result = reply.get("result")
            challenge = result.get("str") if isinstance(result, dict) else result
            if (
                not isinstance(challenge, str)
                or not challenge
                or len(challenge) > 16384
            ):
                raise RuntimeError(
                    "scope did not return a valid authentication challenge"
                )
            try:
                signed = subprocess.run(
                    ["openssl", "dgst", "-sha1", "-sign", str(self.pem_path)],
                    input=challenge.encode("utf-8"),
                    capture_output=True,
                    check=True,
                    timeout=self.timeout,
                )
            except (subprocess.SubprocessError, OSError) as exc:
                # Never include OpenSSL stderr, challenge, signature or key data.
                raise RuntimeError("PEM challenge signing failed") from exc
            ack = self.call(
                "verify_client",
                {
                    "sign": base64.b64encode(signed.stdout).decode("ascii"),
                    "data": challenge,
                },
            )
            if ack.get("code") != 0:
                raise RuntimeError("scope did not confirm PEM authentication")
            return self
        except BaseException:
            self.close()
            raise

    def close(self):
        try:
            if self.stream is not None:
                self.stream.close()
        finally:
            if self.sock is not None:
                self.sock.close()
            self.stream = self.sock = None

    def __exit__(self, *_args):
        self.close()

    def call(self, method: str, params: Any = None) -> dict:
        if self.sock is None or self.stream is None:
            raise RuntimeError("RPC connection is closed")
        self.request_id += 1
        payload = {"id": self.request_id, "method": method}
        if params is not None:
            payload["params"] = params
        self.sock.settimeout(self.timeout)
        self.sock.sendall((json.dumps(payload) + "\r\n").encode("utf-8"))
        deadline = time.monotonic() + self.timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(f"{method}: response deadline exceeded")
            self.sock.settimeout(remaining)
            line = self.stream.readline(1_048_577)
            if not line:
                raise ConnectionError(f"{method}: scope closed the connection")
            if len(line) > 1_048_576 or not line.endswith(b"\n"):
                raise RuntimeError(f"{method}: invalid RPC response size")
            try:
                reply = json.loads(line)
            except (ValueError, UnicodeError) as exc:
                raise RuntimeError(f"{method}: invalid JSON response") from exc
            if not isinstance(reply, dict) or reply.get("id") != self.request_id:
                continue
            if reply.get("code", 0) != 0 or "error" in reply:
                raise RuntimeError(
                    f"{method}: RPC rejected (code {reply.get('code', 'unknown')})"
                )
            return reply


def probe_photometry(
    host: str, pem_path: Path, *, port: int = 4700, timeout: float = 5.0
) -> dict:
    """Read identity and photometry-related state; never start a view or exposure."""
    with SeestarRPC(host, pem_path=pem_path, port=port, timeout=timeout) as rpc:
        state = rpc.call("get_device_state", []).get("result", {})
        app = rpc.call("iscope_get_app_state").get("result", {})
    device = state.get("device", {}) if isinstance(state, dict) else {}
    photometry = (
        {
            str(key): value
            for key, value in app.items()
            if "photometr" in str(key).lower()
        }
        if isinstance(app, dict)
        else {}
    )
    return {
        "host": host,
        "authenticated": True,
        "model": device.get("product_model"),
        "firmware": device.get("firmware_ver_string"),
        "photometry_state": photometry,
        "native_capture_verified": False,
        "note": "state presence does not prove CSV capture or a supported start command",
    }
