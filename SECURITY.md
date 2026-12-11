# Security policy

## Scope

Samsung ARTIK AC Local talks to a Samsung ARTIK051 room air conditioner on
the **local LAN** using the appliance's OCF CoAP-over-TLS endpoint. It is
intended only for devices you own and operate yourself.

The firmware authorizes clients by the **owner UUID embedded in the client
certificate Subject DN**; the AC14K_M signing key used to issue the
per-install leaf is public community material, and the owner UUID is readable
from `/oic/sec/doxm` with that certificate. This is a **weak authentication
design** in the appliance, not in this integration. A security reviewer may
classify it as an authentication/authorization bypass. This project is
therefore deliberately scoped as an **interoperability tool for owners**, not
a remote exploit or a generic bypass tool.

## TLS peer authentication

The appliance's OCF TLS certificate is self-signed for a name it does not answer to and is **not verified** by this integration (`CERT_NONE`, no hostname check). The client certificate authenticates Home Assistant to the appliance, not the reverse. A hostile host on the same LAN could impersonate the appliance IP. Keep the AC and Home Assistant on a trusted, isolated LAN; use firewall/segmentation where possible.

## Guardrails

The integration:

- only connects to the host you configure, on your LAN;
- reads `/oic/res`, `/oic/d`, `/oic/p`, `/oic/sec/doxm` and control
  resources;
- does **not** write `/oic/sec/*`, change ACLs, transfer ownership, reset the
  appliance or modify its cloud registration;
- does **not** contact SmartThings or Samsung cloud APIs;
- does **not** scan the network, brute force credentials or enumerate other
  devices;
- stores the per-install client certificate and key only in the Home
  Assistant config entry, and never logs or transmits them;
- sends no telemetry.

Do not bundle the public AC14K_M private key in a repository. Setup fetches
it once from a public community mirror; it is not redistributed by this
project. The bundle is verified against the pinned AC14K_M certificate SHA-256
fingerprint (`AC14K_M_FINGERPRINT`); a different CA is rejected until the new
identity is reviewed.

## Reporting

If you find a vulnerability in this integration, open a private security
advisory on GitHub rather than a public issue. If you believe you have found
a vulnerability in Samsung's appliance or SmartThings platform, report it to
Samsung/SmartThings through their security channels (responsible disclosure).

This project is not affiliated with Samsung. Use at your own risk; the
appliance firmware may change and break local access, and local access may
interact with Samsung's terms of service.
