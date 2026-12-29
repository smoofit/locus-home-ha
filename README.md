# Locus-Home for Home Assistant

## Intended use

Connect your existing **Locus-Home account** to Home Assistant and use your
supported Locus-Home switches and MPC (SmartRelay) devices in dashboards,
scenes and automations alongside other Home Assistant devices. Turn a device
on or off, adjust a supported dimmer and see its reported state update in both Home Assistant and the
Locus-Home app.

**Build your own smart home automations.** Use sensor data and other entities
from any compatible Home Assistant integration to switch supported Locus-Home
devices on or off. Combine Locus-Home devices with energy meters, solar
inverters, temperature sensors and other smart home equipment, regardless of
brand. For example, use surplus solar electricity to heat water, or use an
external temperature sensor to request additional heating when needed.

![Locus-Home app](assets/locus-home-banner.webp)

**Get Locus-Home**

- [Locus-Home webshop](https://www.locus-home.se/)
- [Android app — Google Play](https://play.google.com/store/apps/details?id=com.smoofit.io.locushome)
- [iPhone and iPad app — App Store](https://apps.apple.com/se/app/locus-home/id6450832586)

This custom integration uses the existing Locus-Home cloud service. There is
no device reconfiguration, separate MQTT setup, or change to the Locus-Home
app, backend or firmware required. It does not offer a local/offline control
mode. A working internet connection and Locus-Home account are required.

**Release status:** Version 1.0.3 in the source tree. See [GitHub Releases](https://github.com/smoofit/locus-home-ha/releases) for published versions.
Relay functionality has been verified in a real Home Assistant installation.
Marketplace catalog inclusion is pending. Unreleased changes require live
acceptance testing before publication.

See [CHANGELOG.md](CHANGELOG.md) for version history and release notes.

## 1. Requirements

- A working, supported Home Assistant installation (2026.3 or later is
  recommended for the included integration icon).
- A verified Locus-Home account and at least one supported device already
  configured and visible in the Locus-Home app.
- Internet access from Home Assistant to the Locus-Home service.
- For Marketplace installation, Home Assistant 2026.11 or later,
  administrator access and a connected GitHub account for custom repositories.
  Older installations can use HACS or the manual installation guide.

Supported functionality: on/off relay control and independent dimmer control
for MPC/SmartRelay. The device's existing Locus-Home configuration selects
the entities:

| MPC configuration | Home Assistant entities |
| --- | --- |
| Relay | Switch |
| Dimmer | Light (brightness) |
| Dimmer with relay | Light and switch on the same device |
| No load or unknown configuration | No controllable entities |

Home Assistant does not configure the product. Schedules and other device
settings are not exposed. Use only devices and loads suitable for remote
control; retain independent safety and temperature protection.

## 2. Install the integration

### Home Assistant Marketplace (recommended)

Marketplace is built into Home Assistant 2026.11 and later. Locus-Home can
already be installed as a custom repository, even though it is not yet listed
in the default catalog.

1. In Home Assistant, go to **Settings → Marketplace** and choose
   **Add from link**.
2. Enter this repository URL:

   ```text
   https://github.com/smoofit/locus-home-ha
   ```

3. Connect your GitHub account if asked, select **Integration** if prompted,
   and add the repository.
4. Open **Locus-Home**, select the latest published release, and choose
   **Install**.
5. Restart Home Assistant if requested (always restart when replacing an
   already loaded integration), then connect your Locus-Home account as
   described below if it is not already configured.

Alternatively, open the repository directly in your own Home Assistant:

[![Open Locus-Home in Home Assistant](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=smoofit&repository=locus-home-ha&category=integration)

Keep your GitHub connection active to receive updates for this custom
repository. Once Locus-Home is included in the catalog, installations added
this way can continue to receive updates without reinstalling.

### Already installed manually?

You should not have to uninstall or set up your Locus-Home account again.
Marketplace installs the same integration domain (`locus_home`) into the same
`custom_components/locus_home` directory.

1. Back up your Home Assistant configuration, including the existing
   integration files and configuration entries.
2. Follow the Marketplace installation steps above and install the
   current published release.
3. Restart Home Assistant and verify that the existing production account,
   entities, dashboards and automations still work.
4. Verify that Locus-Home is shown as installed in Marketplace.

**Do not delete the existing Locus-Home entry under Devices & services.**
A compatible existing production account and its entity identities should
be retained. If installation reports a conflict (for example another
repository already manages the same domain), stop and contact support rather
than deleting the integration or its configuration.

### Older Home Assistant versions (HACS)

If you use HACS instead of Marketplace, add the same GitHub URL as a custom
repository of type **Integration**, install Locus-Home and restart Home Assistant.

### Advanced: manual installation

For installations without Marketplace/HACS, see the
[manual installation guide](docs/manual-installation.md).

## 3. Connect your Locus-Home account

1. Go to **Settings → Devices & services → Add integration**.
2. Search for **Locus-Home** and select it.
3. Enter your Locus-Home account email and password in the Home Assistant
   configuration dialog, then submit. Do not enter credentials in YAML or
   modify the integration files.
4. Open **Settings → Devices & services → Locus-Home**. Your supported devices
   and their supported entities should appear automatically.
5. If desired, open a device to rename its Home Assistant entity or assign it
   to an area. To connect another Locus-Home account, use **Add hub**.

## 4. Use the integration

- **Control a device:** Open its Home Assistant device page and use the
  switch or light control. You can also add the entity to a dashboard.
  Relay and dimmer actions are independent. Standard light actions support
  on/off and brightness; a turn-on without brightness restores the last
  reported nonzero level during the current session (100% if none has been
  received).
- **Check live state:** Change the device in the Locus-Home app, then verify
  that the Home Assistant entity updates. Change it in Home Assistant and
  check that the physical device and app reflect the new state.
- **Create automations:** In **Settings → Automations & scenes**, create an
  automation with your preferred trigger (for example a temperature crossing
  a threshold), then choose the Locus-Home switch as the action target and
  select **Turn on** or **Turn off**. Standard `switch.turn_on` and
  `switch.turn_off` actions are supported.
- **Discover newly added devices:** From version 1.0.3, supported devices
  and newly enabled relay/dimmer entities appear automatically. See
  [how to add a new device](#how-do-i-add-a-new-locus-home-device-after-setup).

### Automation examples

Home Assistant handles the automation logic. Any compatible sensor reading,
device state or other Home Assistant trigger can be combined with conditions
and standard on/off actions for your Locus-Home devices.

- **Use surplus solar energy for hot water:** Use a solar inverter or grid
  power meter integrated with Home Assistant to detect surplus electricity
  exported to the grid. Turn on a Locus-Home-controlled water heater (VVB)
  when sufficient surplus is available, and turn it off when the configured
  conditions are no longer met. Consider the heater's power consumption and
  use suitable thresholds and delays to avoid repeated switching.
- **Additional low-temperature safeguard:** Use a separate temperature sensor
  available in Home Assistant to request heating when the temperature drops
  below a chosen threshold. For example, turn on a Locus-Home-controlled water
  heater when an external water temperature sensor reports that additional
  heating is needed. This is supplementary automation, not a replacement for
  the heater's independent thermostat or safety protections.

Both examples use normal Home Assistant automations and require no additional
Locus-Home integration features.

The integration reports service-confirmed state, not an assumed result of a
command. Acceptance by the cloud service is not proof of physical actuation.
An observed offline device or disconnected integration is unavailable. If a
reported control state is unknown, control is refused until a valid state is
received. A failed command is not automatically repeated by the integration.

If the broker does not acknowledge a command, the integration makes the
connection unavailable and starts recovery with refreshed account/device
information. If a changed state is not reported within eight seconds after
broker acknowledgment, the action reports an uncertain outcome and requests
a rate-limited state refresh without automatically resending the command or
reconnecting solely because one device did not report. An already matching
reported value, or a later explicit command to the same control, does not
require waiting for another matching report. Reported state is not a
command-specific or physical acknowledgment.

A separate account and state check runs approximately every 15 minutes while connected, so missed
updates, new devices, and changes to account access can be reconciled. This is supplementary
to live updates; it is not a real-time safety mechanism.

**Do not use the cloud integration as the sole protection for heating,
industrial equipment, emergency actions or any safety-critical function.**
Existing app schedules or other automations can also change the device state.
Home Assistant does not override them or provide exclusive control.

## 5. Update or uninstall

**Update:** Back up Home Assistant. If installed through Marketplace/HACS,
use its update function. For manual installations, download the approved new version, replace
the entire `custom_components/locus_home` folder (not the surrounding configuration
directory), and restart Home Assistant. Existing compatible production account
entries and entity identities are retained. Non-production entries are not
supported; remove them rather than reusing their credentials. Avoid downgrading
an entry across incompatible versions.

**Uninstall:** Remove each Locus-Home integration entry via **Settings →
Devices & services → Locus-Home → three-dot menu → Delete**. Remove the
`custom_components/locus_home` folder, then restart Home Assistant. Review
remaining automations and dashboards that referenced the removed entities.
Uninstalling does not delete your Locus-Home account or physical devices.

## 6. Troubleshooting

### Frequently asked questions

#### How do I add a new Locus-Home device after setup?

1. Add and configure the device in the Locus-Home app, using the same account
   as your Home Assistant integration.
2. **From version 1.0.3**, supported devices appear automatically after the
   next successful account refresh, normally within 15 minutes while connected.
3. To discover the device immediately, or when using a version before 1.0.3,
   open **Settings → Devices & services → Locus-Home → three-dot menu → Reload**
   for your integration entry. There is no need to uninstall the integration,
   restart Home Assistant or add the account again.

If the device still does not appear, check that its product and configuration
are supported, that it is visible under the same Locus-Home account, and that
the integration can connect to the cloud service.

When an MPC is reconfigured in the Locus-Home app, newly enabled relay or
dimmer entities are added automatically in 1.0.3 and later. Unsupported or
removed controls become unavailable rather than being automatically deleted.
Existing entity IDs are retained. Reload the integration to refresh device
names or if a device changes product type.

### Common problems

| Problem | What to check |
| --- | --- |
| Integration not listed | Confirm the folder path and restart Home Assistant. |
| Sign-in fails | Verify the Locus-Home account email, password and internet access. |
| Newly added devices do not appear | Check that supported devices are configured in the app under the same account. From 1.0.3, wait for the next successful refresh (normally within 15 minutes), or reload the integration entry. Earlier versions require a reload. |
| Switch is unavailable | Check that the device and cloud service are online. The integration reconnects and refreshes the devices automatically; resolve any reauthentication prompt. |
| State does not change immediately | Check the actual device and Locus-Home app; do not assume the command succeeded or repeatedly toggle the device. |
| Device command could not be confirmed by broker | The integration invalidates the connection and reconnects. Wait for availability and check the actual state before deciding whether to send another command. |
| Requested device state was not reported | The broker accepted the command, but the expected state was not observed within the report window. A state refresh is requested. Check the actual device and app; the command may still have taken effect. |
| Icon is absent | Use Home Assistant 2026.3 or later, ensure the `brand` folder was copied, and refresh the browser. |

For long-term testing, check **Settings → System → Logs**. Enable debug
logging for the integration temporarily if needed. Connection, reauthentication
and account/state reconciliation messages are intentionally generic. Report the
integration/HA versions and error category, not raw payloads or credentials.

## 7. Privacy and security

Home Assistant stores the account refresh token and identifying information in
its local configuration. The integration does not persist the account password
or MQTT credentials. Protect access to the Home Assistant configuration, logs
and backups. Do not share full configuration files or raw diagnostic dumps.
See [SECURITY.md](SECURITY.md) for private vulnerability reporting and
responsible handling of credentials.

## Long-term validation checklist

Use non-critical test devices throughout. Complete the following acceptance checks
for this release before general availability.

- [ ] Fresh installation and account sign-in work.
- [ ] Initial states match the Locus-Home app; switching and state feedback
  work in both directions.
- [ ] Dimmer-only and combined configurations expose the correct entities;
  brightness and on/off feedback work in both directions without changing
  the relay. Verify 0%, 1%, 50% and 100% on a non-critical load.
- [ ] A Home Assistant automation controls a supported device correctly.
- [ ] Restart/reload preserves entity identities, connects again and does not
  require the password under normal conditions.
- [ ] Leave the integration running for at least 24–72 hours. Confirm it still
  receives updates and controls devices after several token renewal intervals.
- [ ] A temporary connection loss renders switches unavailable; once restored,
  ability to control only resumes after a refreshed account/device list.
- [ ] Add a newly configured supported device in Locus-Home while Home Assistant
  is running. Within the next successful account refresh, verify that it appears
  without reloading and can be controlled.
- [ ] Change a non-critical MPC load configuration in Locus-Home. Verify that
  newly enabled controls appear, disabled controls become unavailable, and
  restoring the original configuration reuses existing entity IDs.
- [ ] An offline device is unavailable and recovers when its status changes.
- [ ] With a non-critical test load, briefly interrupt the HA network connection
  and verify that an attempted action reports uncertainty or unavailability,
  that the integration recovers automatically, and that no old command is
  replayed. Check actual device and app state before a new action.
- [ ] Verify ordinary relay and dimmer commands and rapid changes on a
  non-critical load; ensure the final reported state matches the app.
- [ ] Review logs for repeated errors or unexpected resource growth. Confirm
  refreshed state matches the app after the connection is restored.

## Contributing and release

The repository includes a standalone Swedish promotional landing page for
locus-home.se at [website/index.html](website/index.html). See
[website/README.md](website/README.md) for deployment and version
synchronization. Update the page when the integration's capabilities or
release status change.

Product support is defined in `device_mapping.py`: a node type and, where
needed, its existing load configuration select a profile listing Home Assistant
platforms, validated reported attributes and writable commands. REST and MQTT share that contract and `device_store.py`
retains only mapped, confirmed values. Add a profile and the required entity
platform/class for a new product; do not extend the transport with device-specific
logic. Existing switch entity IDs and command formats are retained for products
with a configured relay. Switching is no longer exposed for dimmer-only products.
Additional Modbus profiles are not implemented until their client contracts
are verified.

See [MARKETPLACE.md](MARKETPLACE.md) for Marketplace distribution
preparation, candidate packaging and the approval checklist. These tools
do not publish the integration automatically.

Run offline tests with Python 3.12+ and OpenSSL CLI available:

```bash
python -m pip install 'aiohttp>=3.9,<4' 'aiomqtt==2.5.1' 'paho-mqtt==2.1.0'
python -m unittest discover -s tests -v
```

Tests use synthetic data and a loopback-only broker; they never contact live
services. The repository must contain only the minimum external client
contract and approved brand assets. Never commit account credentials,
internal service documentation, private keys or real customer payloads.
Catalog submission requires approval after the remaining live validation,
server-side authorization review and distribution/security review. Passing client tests alone does not certify the cloud service or
physical equipment.

## License

The Home Assistant integration is licensed under the [MIT License](LICENSE),
copyright Smoofit AB. The Locus-Home cloud service, firmware and app are not
distributed in this repository.
