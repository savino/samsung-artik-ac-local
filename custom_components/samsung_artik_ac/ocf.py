"""Local OCF (Open Connectivity Foundation) client for Samsung ARTIK051 ACs.

These air conditioners expose two local transports:

* plain CoAP/UDP on port 49154, where only the public resources
  (/oic/res, /oic/d, /oic/p) are reachable;
* CoAP over TLS/TCP on a port advertised in /oic/res under
  ``x.org.iotivity.tls`` (it is kernel-assigned and can change after a
  power cycle or an OCF stack restart).  Protected resources such as
  /power/vs/0 and /temperature/desired/0 are only reachable here.

Authentication is a client certificate whose Subject DN contains the
appliance owner's UUID (``devowneruuid``), readable from
/oic/sec/doxm.  The certificate key must be ECDSA P-256; this firmware
rejects RSA client certificates during the DTLS handshake, and the TLS
endpoint follows the same rule in practice.

The class below is deliberately small: one serialized TLS connection,
CoAP-over-TCP framing from the ``smartthings-local`` package, and the
handful of resource helpers the bridge needs.
"""

from __future__ import annotations

import contextlib
import os
import shutil
import socket
import ssl
import tempfile
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any, Self

import cbor2
from smartthings_local.protocol.coap_tcp import (
    CoapTcpStreamDecoder,
    build_coap_tcp_csm,
    build_coap_tcp_get,
    build_coap_tcp_post,
)
from smartthings_local.protocol.ocf_discovery import (
    read_plaintext_ocf_resource,
)

# Ports where this firmware has been observed to answer plaintext CoAP.
# 49154 is the one used by the ARTIK051_PRAC_20K; the others are kept as
# fallbacks for close firmware variants.
PLAINTEXT_PORTS = (49154, 5683, 49153, 49152)

# CoAP codes returned by the appliance.
COAP_2_04_CHANGED = 0x44
COAP_2_05_CONTENT = 0x45
COAP_4_00_BAD_REQUEST = 0x80
COAP_4_01_UNAUTHORIZED = 0x81
COAP_4_03_FORBIDDEN = 0x83
COAP_4_04_NOT_FOUND = 0x84


class OcfError(RuntimeError):
    """The appliance could not be reached or answered with an error."""


class OcfTimeout(OcfError):
    """The appliance did not answer within the request deadline."""


@contextlib.contextmanager
def _pem_files(cert_pem: str, key_pem: str) -> Iterator[tuple[str, str]]:
    """Write PEM credentials to private temporary files for ssl.load_cert_chain.

    ``ssl`` only accepts file paths.  The files live for the duration of one
    ``load_cert_chain`` call and are removed immediately; the key is never
    persisted by this integration.
    """
    directory = tempfile.mkdtemp(prefix="samsung-artik-")
    cert_path = os.path.join(directory, "cert.pem")
    key_path = os.path.join(directory, "key.pem")
    try:
        for path, content in ((cert_path, cert_pem), (key_path, key_pem)):
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(content)
            os.chmod(path, 0o600)
        yield cert_path, key_path
    finally:
        shutil.rmtree(directory, ignore_errors=True)


@dataclass(frozen=True)
class PortInfo:
    tls_port: int
    di: str | None
    resources: tuple[dict[str, Any], ...]


def discover(host: str, timeout: float = 5.0) -> PortInfo:
    """Read /oic/res over plaintext CoAP and return the advertised TLS port.

    The plaintext port is fixed on this model.  ``/oic/res`` is a public
    resource, so no certificate is needed for this step.
    """
    last_error: Exception | None = None
    for port in PLAINTEXT_PORTS:
        try:
            result = read_plaintext_ocf_resource(
                host,
                "/oic/res",
                port=port,
                timeout=timeout,
                retries=1,
            )
        except Exception as exc:  # noqa: BLE001 - fall through to next port
            last_error = exc
            continue
        if not result.payload or result.code != COAP_2_05_CONTENT:
            continue
        try:
            payload = cbor2.loads(result.payload)
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            continue
        if not isinstance(payload, list):
            continue
        for responder in payload:
            if not isinstance(responder, dict):
                continue
            di = responder.get("di")
            for link in responder.get("links", ()):
                if not isinstance(link, dict):
                    continue
                advertised = (link.get("p") or {}).get("x.org.iotivity.tls")
                if isinstance(advertised, int) and advertised > 0:
                    return PortInfo(
                        tls_port=advertised,
                        di=di,
                        resources=tuple(payload),
                    )
    raise OcfError(
        f"no OCF directory response from {host} on ports {PLAINTEXT_PORTS}"
        + (f": {last_error}" if last_error else "")
    )


class OcfTcpClient:
    """One serialized CoAP-over-TLS connection to an appliance."""

    def __init__(
        self,
        host: str,
        *,
        certfile: str | None = None,
        keyfile: str | None = None,
        cert_pem: str | None = None,
        key_pem: str | None = None,
        connect_timeout: float = 5.0,
        request_timeout: float = 4.0,
    ) -> None:
        file_supplied = certfile is not None or keyfile is not None
        pem_supplied = cert_pem is not None or key_pem is not None
        if file_supplied and pem_supplied:
            raise ValueError(
                "pass either certfile/keyfile or cert_pem/key_pem, not both"
            )
        if pem_supplied and (cert_pem is None or key_pem is None):
            raise ValueError("cert_pem and key_pem must be passed together")
        if not file_supplied and not pem_supplied:
            raise ValueError("a client certificate and key are required")
        self.host = host
        self.certfile = certfile
        self.keyfile = keyfile
        self.cert_pem = cert_pem
        self.key_pem = key_pem
        self.connect_timeout = connect_timeout
        self.request_timeout = request_timeout
        self.port_info: PortInfo | None = None
        self._sock: ssl.SSLSocket | None = None
        self._decoder = CoapTcpStreamDecoder()
        self._lock = threading.RLock()
        self._shutdown = False

    # ---------------------------------------------------------------- state
    @property
    def connected(self) -> bool:
        return self._sock is not None

    def connect(self, *, refresh_port: bool = True) -> PortInfo:
        """Open the TLS connection, discovering the advertised port first."""
        if self._shutdown:
            raise OcfError("client is shut down")
        self.close()
        info = (
            discover(self.host)
            if refresh_port or self.port_info is None
            else self.port_info
        )
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        try:
            # Samsung's chain uses SHA-1 in places; the endpoint itself is
            # not verified (the certificate authenticates us, not it).
            context.set_ciphers("DEFAULT@SECLEVEL=0")
        except ssl.SSLError:
            pass
        if self.cert_pem is not None:
            with _pem_files(self.cert_pem, self.key_pem or "") as (cert_path, key_path):
                context.load_cert_chain(certfile=cert_path, keyfile=key_path)
        else:
            context.load_cert_chain(certfile=self.certfile, keyfile=self.keyfile)

        raw = socket.create_connection(
            (self.host, info.tls_port), timeout=self.connect_timeout
        )
        try:
            sock = context.wrap_socket(raw, server_hostname=None)
        except Exception:
            raw.close()
            raise
        sock.settimeout(self.request_timeout)
        self._sock = sock
        self.port_info = info
        self._decoder = CoapTcpStreamDecoder()
        # RFC 8323 capabilities message.  The appliance answers with its
        # own CSM; it is not a response to any request, so drain it.
        self._send(build_coap_tcp_csm(receive_max_message_size=4 * 1024 * 1024))
        self._drain_csm()
        return info

    def close(self) -> None:
        with self._lock:
            sock, self._sock = self._sock, None
            if sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass

    def shutdown(self) -> None:
        """Permanently close the client; no reconnect is allowed after this."""
        with self._lock:
            self._shutdown = True
            self.close()

    def __enter__(self) -> Self:
        self.connect()
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    # ------------------------------------------------------------- wire I/O
    def _send(self, data: bytes) -> None:
        if self._sock is None:
            raise OcfError("not connected")
        self._sock.sendall(data)

    def _drain_csm(self) -> None:
        """Read the server's capabilities message, if it sends one promptly."""
        assert self._sock is not None
        old_timeout = self._sock.gettimeout()
        try:
            self._sock.settimeout(0.3)
            while True:
                chunk = self._sock.recv(65535)
                if not chunk:
                    raise OcfError("connection closed during CSM exchange")
                self._decoder.feed(chunk)
        except TimeoutError:
            pass
        finally:
            if self._sock is not None:
                self._sock.settimeout(old_timeout)

    def _exchange(self, request: bytes, token: bytes) -> tuple[int, bytes]:
        if self._shutdown:
            raise OcfError("client is shut down")
        if self._sock is None:
            self.connect()
        assert self._sock is not None
        self._sock.settimeout(self.request_timeout)
        self._send(request)
        deadline = time.monotonic() + self.request_timeout
        while time.monotonic() < deadline:
            self._sock.settimeout(max(0.1, deadline - time.monotonic()))
            try:
                chunk = self._sock.recv(65535)
            except TimeoutError as exc:
                raise OcfTimeout(
                    f"{self.host}: no CoAP response within {self.request_timeout:.1f}s"
                ) from exc
            if not chunk:
                raise OcfError(f"{self.host}: connection closed")
            for message in self._decoder.feed(chunk):
                # CSM / ping / other tokenless messages are not ours.
                if message.token != token:
                    continue
                return message.code, message.payload
        raise OcfTimeout(f"{self.host}: no CoAP response within deadline")

    # ------------------------------------------------------------- resources
    def get(self, path: str) -> tuple[int, Any]:
        """GET one resource and decode its CBOR body."""
        token = os.urandom(4)
        request = build_coap_tcp_get(path, token=token)
        with self._lock:
            try:
                code, payload = self._exchange(request, token)
            except Exception:
                # A half-open TLS session is the common failure mode after a
                # write or after the appliance restarts its OCF stack.
                self.close()
                raise
        decoded = None
        if payload:
            try:
                decoded = cbor2.loads(payload)
            except Exception as exc:
                raise OcfError(f"{path}: invalid CBOR response: {exc}") from exc
        return code, decoded

    def post(self, path: str, body: dict[str, Any]) -> tuple[int, Any]:
        """POST a CBOR partial representation to one resource."""
        token = os.urandom(4)
        request = build_coap_tcp_post(
            path,
            cbor2.dumps(body),
            token=token,
            content_format=60,
        )
        with self._lock:
            try:
                code, payload = self._exchange(request, token)
            except Exception:
                self.close()
                raise
        decoded = None
        if payload:
            try:
                decoded = cbor2.loads(payload)
            except Exception:  # noqa: BLE001 - some boards answer with text
                decoded = payload
        return code, decoded

    def get_required(self, path: str) -> Any:
        """GET a resource, raising if the appliance refuses it."""
        code, body = self.get(path)
        if code not in (COAP_2_05_CONTENT, COAP_2_04_CHANGED):
            raise OcfError(f"{path}: CoAP {code:#04x}")
        return body
