"""PEM handshake, event framing, resource cleanup and read-only probe tests.

Filename: dev/tests/test_seestar_pem_rpc.py
Version: 1.0.0
Objective: Verify PEM signing, authenticated framing and bounded diagnostics.
"""

import base64
import io
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from core.hardware.seestar_rpc import SeestarRPC, probe_photometry


class FakeSocket:
    def __init__(self, replies):
        self.stream = io.BytesIO(
            b"".join(json.dumps(row).encode() + b"\r\n" for row in replies)
        )
        self.sent = []
        self.closed = False

    def makefile(self, *_args):
        return self.stream

    def sendall(self, payload):
        self.sent.append(json.loads(payload))

    def settimeout(self, _value):
        pass

    def close(self):
        self.closed = True


def setup_rpc(tmp_path, monkeypatch, *, code=0):
    key = tmp_path / "private.pem"
    key.write_text("test key placeholder")
    sock = FakeSocket(
        [
            {"Event": "DeviceState", "result": {}},
            {"id": 1, "code": 0, "result": {"str": "test-challenge"}},
            {"id": 2, "code": code, "result": {}},
            {
                "id": 3,
                "code": 0,
                "result": {
                    "device": {
                        "product_model": "Seestar S50 Pro",
                        "firmware_ver_string": "test-firmware",
                    }
                },
            },
            {
                "id": 4,
                "code": 0,
                "result": {"CheckPhotoMetry": {"state": "idle"}, "View": {}},
            },
        ]
    )
    monkeypatch.setattr("socket.create_connection", lambda *a, **k: sock)
    monkeypatch.setattr(
        "core.hardware.seestar_rpc.subprocess.run",
        lambda *a, **k: SimpleNamespace(stdout=b"test-signature"),
    )
    return key, sock


def test_probe_authenticates_and_issues_only_read_queries(tmp_path, monkeypatch):
    key, sock = setup_rpc(tmp_path, monkeypatch)
    result = probe_photometry("192.0.2.3", key)
    assert result["authenticated"] is True
    assert result["model"] == "Seestar S50 Pro"
    assert result["native_capture_verified"] is False
    assert result["photometry_state"] == {"CheckPhotoMetry": {"state": "idle"}}
    assert [row["method"] for row in sock.sent] == [
        "get_verify_str",
        "verify_client",
        "get_device_state",
        "iscope_get_app_state",
    ]
    assert (
        sock.sent[1]["params"]["sign"] == base64.b64encode(b"test-signature").decode()
    )
    assert sock.closed and sock.stream.closed


def test_authentication_rejection_closes_session(tmp_path, monkeypatch):
    key, sock = setup_rpc(tmp_path, monkeypatch, code=401)
    with pytest.raises(RuntimeError, match="RPC rejected"):
        probe_photometry("192.0.2.3", key)
    assert len(sock.sent) == 2
    assert sock.closed and sock.stream.closed


def test_signing_error_does_not_expose_key_or_challenge(tmp_path, monkeypatch):
    key, sock = setup_rpc(tmp_path, monkeypatch)

    def fail(*_args, **_kwargs):
        raise subprocess.CalledProcessError(
            1, "openssl", stderr=b"PRIVATE KEY test-challenge"
        )

    monkeypatch.setattr("core.hardware.seestar_rpc.subprocess.run", fail)
    with pytest.raises(RuntimeError, match="PEM challenge signing failed") as error:
        probe_photometry("192.0.2.3", key)
    assert "PRIVATE KEY" not in str(error.value) and "test-challenge" not in str(
        error.value
    )
    assert sock.closed and sock.stream.closed


def test_event_flood_cannot_extend_deadline(tmp_path, monkeypatch):
    key = tmp_path / "key.pem"
    rpc = SeestarRPC("192.0.2.3", pem_path=key, timeout=1)
    rpc.sock = FakeSocket([{"Event": "DeviceState"}])
    rpc.stream = rpc.sock.stream
    times = iter([0, 0.5, 1.5])
    monkeypatch.setattr("core.hardware.seestar_rpc.time.monotonic", lambda: next(times))
    with pytest.raises(TimeoutError, match="deadline"):
        rpc.call("get_device_state")
    rpc.close()


def test_real_openssl_signature_matches_challenge(tmp_path, monkeypatch):
    key = tmp_path / "test-key.pem"
    public = tmp_path / "test-public.pem"
    subprocess.run(
        [
            "openssl",
            "genpkey",
            "-algorithm",
            "RSA",
            "-pkeyopt",
            "rsa_keygen_bits:2048",
            "-out",
            str(key),
        ],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["openssl", "pkey", "-in", str(key), "-pubout", "-out", str(public)],
        check=True,
        capture_output=True,
    )
    sock = FakeSocket(
        [{"id": 1, "code": 0, "result": "test-challenge"}, {"id": 2, "code": 0}]
    )
    monkeypatch.setattr("socket.create_connection", lambda *a, **k: sock)
    with SeestarRPC("192.0.2.3", pem_path=key):
        pass
    signature = tmp_path / "signature.bin"
    signature.write_bytes(base64.b64decode(sock.sent[1]["params"]["sign"]))
    verified = subprocess.run(
        [
            "openssl",
            "dgst",
            "-sha1",
            "-verify",
            str(public),
            "-signature",
            str(signature),
        ],
        input=b"test-challenge",
        capture_output=True,
    )
    assert verified.returncode == 0


def test_missing_key_does_not_connect(tmp_path, monkeypatch):
    def unexpected_connection(*_args, **_kwargs):
        pytest.fail("connection attempted without PEM")

    monkeypatch.setattr("socket.create_connection", unexpected_connection)
    with pytest.raises(FileNotFoundError, match="PEM file missing"):
        with SeestarRPC("192.0.2.3", pem_path=tmp_path / "absent.pem"):
            pass
