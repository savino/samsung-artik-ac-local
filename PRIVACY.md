# Privacy

Samsung ARTIK AC Local is a local-only Home Assistant integration.

- It does **not** send telemetry, analytics or crash reports.
- It does **not** contact SmartThings or Samsung cloud services.
- It communicates only with the appliance IP configured in the config entry.
- It fetches the public AC14K_M bundle **once at setup** from a public
  community GitHub mirror. That request contains no account data, device
  identifier or certificate; it is a plain HTTPS GET for a public file.
- The config entry stores, locally in Home Assistant:
  - the appliance host/IP;
  - the appliance device id, model, serial number and software version;
  - the per-install client certificate and private key.

The certificate/key are credentials for your appliance. They are stored in
Home Assistant's local config entry storage and are never logged, included in
diagnostics, or transmitted. Diagnostics redact the certificate, key and
serial number.

Removing the integration entry removes its stored data. You can also inspect
and delete the config entry from Home Assistant's storage if needed.

No data is shared with the author of this integration.
