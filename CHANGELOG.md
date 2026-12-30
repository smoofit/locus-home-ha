# Release notes

## Unreleased

- Display the existing translated wrong-account message when reauthentication
  uses a different account; the original account remains unchanged.

## 1.0.4 — Hardware validation and release documentation

- Documented real-hardware verification of relay and dimmer control on MPC-01,
  including bidirectional state feedback and independent controls.
- Recorded live testing and account-scoped access confirmation by the service operator.
- Updated user-facing documentation and moved the recurring live regression
  test procedure to maintainer documentation.
- Synchronized website release metadata. Marketplace catalog inclusion is pending.

No changes to integration functionality, device support, authentication, MQTT,
entity IDs, configuration, firmware or backend.

## 1.0.3 — Dynamic device discovery

- Includes the connectivity and command feedback improvements from 1.0.2.
- Automatically add supported devices and newly enabled relay/dimmer entities
  when the existing account refresh or a known device configuration update
  is received. No additional polling or integration reload is required.
- Preserve existing entity IDs and automations; unavailable or removed
  controls are not automatically deleted from the entity registry.
- Added discovery, lifecycle, authorization and periodic refresh tests.

No changes to authentication, device protocols, firmware or backend.
The 1.0.2 changes were accepted in long-term testing but not released separately.

## 1.0.2 — MQTT connectivity and command feedback

- Faster detection of silent connection loss using a shorter MQTT keepalive.
- Broker acknowledgment failures invalidate the session and initiate reconnect;
  controls resume only after subscription and device/account state refresh.
- Changed commands wait briefly for matching service-reported state. Missing
  reports raise an uncertainty error and request a rate-limited state refresh.
- Independent controls remain independent; newer explicit commands supersede
  older observations of the same control. No automatic replay across sessions,
  no optimistic state and no claim of physical device acknowledgment.
- Added offline/loopback tests for missing acknowledgments, silent brokers,
  missing state reports, recovery, rate limiting, and overlapping commands.

No changes to product support, authentication, entity IDs or backend.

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
