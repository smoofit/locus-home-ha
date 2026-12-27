# Release notes

## 1.0.1 — Installation guidance and website release information

- Updated recommended installation instructions for Home Assistant Marketplace via Add from link.
- Added migration guidance for existing manual installations, preserving the existing Locus-Home account and entities.
- Added Swedish product and release information for the Locus-Home WordPress website, synchronized with published stable releases.
- No changes to device support, device control, authentication or MQTT communication.

Marketplace default catalog inclusion is still pending.

## 1.0.0 — Initial public release

- Automatic discovery of supported Locus-Home relay and dimmer devices.
- Independent relay and 0–10 V dimmer controls on a combined SmartRelay
  configuration, with reported on/off and brightness updates.
- Account sign-in through the existing Locus-Home service; authenticated,
  encrypted communication and periodic state reconciliation.
- Recovery after connection loss and session renewal; unavailable controls
  when connectivity or the required device state is unknown.
- Standard Home Assistant entities for dashboards, scenes and automations.
- Production account configuration only; existing production entity IDs
  are retained.
- Installation, upgrade, troubleshooting and security guidance.
- MIT license for the integration code.

Initial public version for acceptance testing via a custom Marketplace
repository. Default catalog inclusion and final live validation are pending. No changes to the
existing Locus-Home app, backend or firmware are required.
