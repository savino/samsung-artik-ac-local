"""Per-install certificate provisioning for Samsung ARTIK051 ACs.

The appliance's OCF access-control list grants read/write to the SmartThings
owner UUID installed when the AC was paired.  That UUID is readable from
``/oic/sec/doxm`` over the appliance's OCF TCP-TLS port with Samsung's public
AC14K_M certificate.  This module:

1. splits the public AC14K_M bundle;
2. reads the owner UUID and device identity;
3. mints a fresh ECDSA P-256 leaf whose Subject CN is ``urn:uuid:<owner>``;
4. validates the new credential by reading /power/vs/0.

The AC14K_M private key is public community material and is only used to sign
the per-install leaf; it is not stored by the integration.  The generated
ECDSA key and certificate are stored in the Home Assistant config entry.
"""

from __future__ import annotations

import datetime as dt
import re
import time
from dataclasses import dataclass

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID, ObjectIdentifier

try:
    from .ocf import (
        COAP_2_04_CHANGED,
        COAP_2_05_CONTENT,
        OcfError,
        OcfTcpClient,
        discover,
    )
except ImportError:  # standalone tests/scripts from the component directory
    from ocf import (  # type: ignore[no-redef]
        COAP_2_04_CHANGED,
        COAP_2_05_CONTENT,
        OcfError,
        OcfTcpClient,
        discover,
    )

SAMSUNG_IOT_IDENTITY_OID = ObjectIdentifier("1.3.6.1.4.1.51414.0.1.2")
SAMSUNG_ROLE_OID = ObjectIdentifier("1.3.6.1.4.1.51414.1.3")
SAMSUNG_HUB_ROLE = b"\x0c\x10samsung.role.hub"  # DER UTF8String


class ProvisionError(RuntimeError):
    """The appliance could not be provisioned."""


class InvalidBundle(ProvisionError):
    """The AC14K_M bundle is missing, malformed or inconsistent."""


@dataclass(frozen=True)
class Bundle:
    key: rsa.RSAPrivateKey
    key_pem: str
    certs: list[str]  # leaf (AC14K_M) first, then upstream CAs


@dataclass(frozen=True)
class ProvisionResult:
    host: str
    di: str
    name: str | None
    model: str | None
    serial: str | None
    sw_version: str | None
    firmware_version: str | None
    cert_pem: str
    key_pem: str
    tls_port: int


def _pem_cert(cert: x509.Certificate) -> str:
    return cert.public_bytes(serialization.Encoding.PEM).decode("ascii")


def split_bundle(bundle_pem: str) -> Bundle:
    """Split the public bundle into its RSA key and certificate chain.

    The bundle is expected to carry exactly one private key and four
    certificates (AC14K_M + RemoteAccessCA + upstream CAs).  The key is
    checked against the first certificate before anything is signed.
    """
    try:
        raw = bundle_pem.encode("utf-8")
        certs = x509.load_pem_x509_certificates(raw)
        key = serialization.load_pem_private_key(raw, password=None)
    except Exception as exc:
        raise InvalidBundle("AC14K_M bundle is not valid PEM") from exc
    if len(certs) != 4:
        raise InvalidBundle(f"expected 4 certificates, found {len(certs)}")
    if not isinstance(key, rsa.RSAPrivateKey):
        raise InvalidBundle("AC14K_M private key is not RSA")
    if not isinstance(certs[0].public_key(), rsa.RSAPublicKey):
        raise InvalidBundle("first bundle certificate is not RSA")
    if key.public_key().public_numbers() != certs[0].public_key().public_numbers():
        raise InvalidBundle("AC14K_M key does not match the first certificate")
    key_pem = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.TraditionalOpenSSL,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("ascii")
    return Bundle(key=key, key_pem=key_pem, certs=[_pem_cert(cert) for cert in certs])


def mint_leaf(
    owner_uuid: str,
    ca_cert: x509.Certificate,
    ca_key: rsa.RSAPrivateKey,
) -> tuple[str, str]:
    """Mint an ECDSA P-256 client leaf keyed to the owner UUID."""
    leaf_key = ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name(
        [
            x509.NameAttribute(NameOID.COMMON_NAME, f"urn:uuid:{owner_uuid}"),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Samsung Electronics"),
            x509.NameAttribute(NameOID.COUNTRY_NAME, "KR"),
        ]
    )
    now = dt.datetime.now(dt.UTC)
    builder = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(ca_cert.subject)
        .public_key(leaf_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - dt.timedelta(days=1))
        .not_valid_after(now + dt.timedelta(days=3650))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=False,
                crl_sign=False,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(
            x509.ExtendedKeyUsage(
                [
                    ExtendedKeyUsageOID.CLIENT_AUTH,
                    ExtendedKeyUsageOID.SERVER_AUTH,
                    SAMSUNG_IOT_IDENTITY_OID,
                ]
            ),
            critical=False,
        )
        .add_extension(
            x509.UnrecognizedExtension(SAMSUNG_ROLE_OID, SAMSUNG_HUB_ROLE),
            critical=False,
        )
        .add_extension(
            x509.SubjectAlternativeName(
                [
                    x509.UniformResourceIdentifier(f"urn:uuid:{owner_uuid}"),
                    x509.DNSName(owner_uuid),
                ]
            ),
            critical=False,
        )
    )
    leaf = builder.sign(private_key=ca_key, algorithm=hashes.SHA256())
    key_pem = leaf_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("ascii")
    return _pem_cert(leaf), key_pem


def _get_json(client: OcfTcpClient, path: str) -> dict:
    code, body = client.get(path)
    if code not in (COAP_2_04_CHANGED, COAP_2_05_CONTENT):
        return {}
    return body if isinstance(body, dict) else {}


def _version_item(info: dict, kind: str) -> str | None:
    items = info.get("x.com.samsung.da.items")
    if not isinstance(items, list):
        return None
    for item in items:
        if not isinstance(item, dict):
            continue
        if item.get("x.com.samsung.da.type") == kind:
            value = item.get("x.com.samsung.da.number")
            return str(value) if value is not None else None
    return None


def _uuid(value: object) -> str | None:
    text = str(value or "").strip()
    return (
        text
        if re.fullmatch(
            r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
            r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12}",
            text,
        )
        else None
    )


def provision_device(host: str, bundle_pem: str) -> ProvisionResult:
    """Discover, bootstrap and validate a per-install certificate."""
    bundle = split_bundle(bundle_pem)
    ca_cert = x509.load_pem_x509_certificate(bundle.certs[0].encode("ascii"))

    try:
        info = discover(host)
        with OcfTcpClient(
            host,
            cert_pem=bundle.certs[0],
            key_pem=bundle.key_pem,
        ) as client:
            doxm = _get_json(client, "/oic/sec/doxm")
            owner = _uuid(doxm.get("devowneruuid") or doxm.get("rowneruuid"))
            if owner is None:
                raise ProvisionError(
                    "the appliance did not return a devowneruuid from /oic/sec/doxm"
                )
            oicd = _get_json(client, "/oic/d")
            oicp = _get_json(client, "/oic/p")
            detail = _get_json(client, "/information/vs/0")
    except (OcfError, OSError) as exc:
        raise ProvisionError(str(exc)) from exc

    di = str(oicd.get("di") or "").strip()
    if not di:
        raise ProvisionError("the appliance did not return a device id from /oic/d")
    model_raw = str(oicp.get("mnmo") or "").strip()
    model = model_raw.split("|", 1)[0] or None
    firmware = str(oicp.get("mnfv") or "").strip() or None
    serial = detail.get("x.com.samsung.da.serialNum")
    software = _version_item(detail, "Software")
    firmware_version = _version_item(detail, "Firmware")

    leaf_pem, key_pem = mint_leaf(owner, ca_cert, bundle.key)
    fullchain = leaf_pem + "".join(bundle.certs)

    last_error: Exception | None = None
    last_code: int | None = None
    for attempt in range(1, 4):
        try:
            with OcfTcpClient(host, cert_pem=fullchain, key_pem=key_pem) as client:
                code, _ = client.get("/power/vs/0")
        except (OcfError, OSError) as exc:
            last_error = exc
        else:
            if code in (COAP_2_04_CHANGED, COAP_2_05_CONTENT):
                break
            last_code = code
        if attempt < 3:
            time.sleep(2)
    else:
        if last_error is not None:
            raise ProvisionError(
                f"new certificate validation failed: {last_error}"
            ) from last_error
        raise ProvisionError(
            f"new certificate validation failed: /power/vs/0 CoAP {last_code:#04x}"
        )

    return ProvisionResult(
        host=host,
        di=di,
        name=str(oicd.get("n") or "").strip() or None,
        model=model,
        serial=str(serial) if serial is not None else None,
        sw_version=software or firmware_version or firmware,
        firmware_version=firmware_version or firmware,
        cert_pem=fullchain,
        key_pem=key_pem,
        tls_port=info.tls_port,
    )
