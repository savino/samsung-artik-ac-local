# Samsung ARTIK AC Local

A native Home Assistant custom integration for **local control of Samsung
ARTIK051 room air conditioners** over the appliance's own OCF
(Open Connectivity Foundation) API — no SmartThings cloud round-trip.

> **Unofficial.** Not affiliated with, endorsed by or supported by Samsung.
> Samsung and SmartThings are trademarks of Samsung Electronics. Use only on
> devices you own. See [SECURITY.md](SECURITY.md) and [PRIVACY.md](PRIVACY.md).

## What it supports

Tested on Samsung `ARTIK051_PRAC_20K` room air conditioners (firmware
`ARTIK051_PRAC_20K_11230313`). Other ARTIK051-era Samsung OCF room ACs may
work; they are not tested.

- **Climate**: power, `heat/cool/dry/fan_only/auto`, target temperature,
  fan speed, swing modes, presets.
- **Presets**: `none`, `sleep`, `speed`, `wind_free`, `wind_free_sleep`;
  `quiet` is exposed as an experimental extra (accepted by this firmware even
  though it is not advertised).
- **Switches**: panel display light, beep, auto-clean.
- **Number**: Good Sleep timer (0–12 h).
- **Select**: dust-filter alarm threshold (180/300/500/700 h).
- **Button**: reset the dust-filter usage counter after cleaning.
- **Sensors**: humidity, power, energy, filter usage/hours/status,
  auto-clean progress.
- **Diagnostics** (disabled by default): outdoor temperature, PM10/PM2.5/PM1,
  odour, clean level, software/firmware versions.

## Installation (HACS custom repository)

This repository is not in the HACS default list. Add it as a custom
integration repository:

1. HACS → three-dot menu → **Custom repositories**
2. URL: `https://github.com/savino/samsung-artik-ac-local`
3. Category: **Integration**
4. Install **Samsung ARTIK AC Local**, restart Home Assistant.
5. **Settings → Devices & services → Add integration → Samsung ARTIK AC**
   and enter the AC's LAN IP address.

Setup:

- reads `/oic/res` over plaintext CoAP to find the advertised OCF TCP-TLS port;
- fetches the public **AC14K_M** CA bundle once (from a public community
  mirror) to read `/oic/sec/doxm` and obtain the appliance owner UUID;
- mints a fresh **ECDSA P-256** client certificate signed by AC14K_M;
- validates the new certificate against `/power/vs/0`;
- stores only that per-install certificate/key in the config entry.

The AC14K_M private key is not included in this repository and is not stored
by the integration. The downloaded bundle is verified against the pinned **AC14K_M certificate
SHA-256 fingerprint**; PEM formatting changes are tolerated, a different CA
is rejected.

> The appliance accepts **one TLS session at a time**. Stop any other local
> probe/bridge (for example a custom bridge using the same AC) before running
> the config flow or when troubleshooting.

To change the IP or name, open the integration entry's **Reconfigure** action
and leave **Re-provision certificate** unticked. To mint a new certificate
after re-pairing the AC, tick that box; the public bundle is fetched only in
that case.

## Entities

The integration creates one device per AC with:

- `climate.<device>` (primary entity, name = device name)
- `sensor.<device>_umidita`, `_potenza`, `_energia`,
  `_filtro_antipolvere`, `_ore_filtro`, `_stato_filtro`,
  `_auto_clean_progresso`
- `binary_sensor.<device>_auto_clean_in_corso`, `_allarme_filtro`
- `switch.<device>_luce_display`, `_beep`, `_auto_clean`
- `number.<device>_good_sleep`
- `select.<device>_soglia_filtro`
- `button.<device>_reset_filtro`
- optional disabled sensors for outdoor temperature, PM, odour, clean level
  and software/firmware versions.

Entity IDs derive from the name you give the device at setup. Rename the
device in Home Assistant to change them.

## Known limitations (firmware, not integration)

- **Fixed vane angles and “home” are not exposed.** This firmware only
  supports `Fix` (freeze where the vanes are), `All`, `Up_And_Low`,
  `Left_And_Right`. `Center/Left/Right` are accepted by the resource but
  ignored; `/wind/oscillation/vs/0` (per-axis angles) is absent. Use the
  physical remote to position the vanes, then select `off`/`Fix` to hold
  that position. For automation of angles, an IR blaster is required.
- **`quiet`** is not in the official preset list but is accepted by this
  firmware (`4.00` reply, state still changes). It is marked experimental.
- **Good Sleep** can be ignored while the unit is off; try it with the AC on.
- **Filter reset** may take up to about a minute to appear in the sensors;
  the cold resources are polled every 60 s.
- The OCF TCP-TLS port is kernel-assigned and changes after a power cycle or
  OCF stack restart; the integration re-discovers it on every reconnect.
- Some ARTIK051 firmware restarts Wi-Fi periodically; the coordinator
  reconnects on the next poll.

## Authentication and security

The appliance authorizes a client certificate by the owner UUID in its
Subject DN; the AC14K_M signing key is public community material. This
integration is an interoperability tool for devices you own, not a remote
exploit. It does **not**:

- contact SmartThings or Samsung cloud services;
- write `/oic/sec/*`, change ownership, transfer the device or reset it;
- scan the Internet or other hosts;
- log or transmit certificates, keys or the owner UUID;
- send telemetry.

Only control resources of the configured appliance are read/written. See
[SECURITY.md](SECURITY.md) for the full scope and reporting process.

## TLS peer authentication

The appliance's OCF TLS certificate is not verified (self-signed, no trust anchor); the client certificate authenticates Home Assistant to the AC, not the reverse. Keep the AC and Home Assistant on a trusted LAN.

## Development tests

```bash
python -m pip install -r requirements_test.txt
python -m pytest -q tests/test_mappings.py

# Full Home Assistant import regression (heavy install):
python -m pip install -r requirements_test_ha.txt
python -m pytest -q tests
```

`test_imports.py` imports every platform module and is skipped when Home
Assistant is not installed; it is the check that catches HA
`EntityDescription` API drift.

## License and attribution

MIT — see [LICENSE](LICENSE).

Protocol work and the CoAP-over-TCP codec come from
[`smartthings-local`](https://github.com/mbillow/smartthings-local) (MIT,
Jack Nagy); the entity/protocol research is inspired by
[`LocalThings`](https://github.com/mbillow/localthings) (MIT, Marc Billow).
The public AC14K_M bundle is fetched from a community mirror and is not
redistributed here. See [NOTICE](NOTICE).
