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

**Release status:** Version 1.0.0, early access for final acceptance testing.
Relay functionality has been verified in a real Home Assistant installation.
The repository is public; Marketplace catalog inclusion and final live
validation are pending.

See [CHANGELOG.md](CHANGELOG.md) for version history and release notes.

## 1. Requirements

- A working, supported Home Assistant installation (2026.3 or later is
  recommended for the included integration icon).
- A verified Locus-Home account and at least one supported device already
  configured and visible in the Locus-Home app.
- Internet access from Home Assistant to the Locus-Home service.
- For Marketplace installation, administrator access to Home Assistant and a
  connected GitHub account. For manual installation instead, access to the
  Home Assistant configuration directory.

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

### Marketplace / HACS (recommended)

The repository is public but not yet listed in the default Marketplace catalog.
Add it as a custom integration repository using the following link:

[![Open Locus-Home in Home Assistant](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=smoofit&repository=locus-home-ha&category=integration)

1. Open the link in your own Home Assistant instance (Marketplace, or HACS
   on earlier versions). Connect your GitHub account if asked.
2. Add `https://github.com/smoofit/locus-home-ha` as a custom repository of
   category **Integration** if prompted.
3. Open **Locus-Home**, select version 1.0.0 when released, and install it.
4. Restart Home Assistant, then connect your account as described below.

If you previously installed Locus-Home manually, back up your installation.
Keep your existing production account entry and entity identities; use the
Marketplace installation to manage the same `locus_home` integration.

### Manual installation

For installation without Marketplace/HACS:

1. Back up your Home Assistant configuration.
2. Open [Releases](https://github.com/smoofit/locus-home-ha/releases), select
   the desired release and download its source code ZIP. For acceptance testing
   before a release is published, download `main` via **Code → Download ZIP**.
3. Extract the archive and locate `custom_components/locus_home`.
4. Copy the complete `locus_home` folder, including its `brand` subfolder,
   into the `custom_components` directory in Home Assistant's configuration
   directory. Create `custom_components` if it does not exist. The result
   should look like this:

   ```text
   /config/
     custom_components/
       locus_home/
         manifest.json
         __init__.py
         brand/
         ...
   ```

5. In Home Assistant, go to **Settings → System** and restart Home Assistant.
   Do not install Python dependencies manually; Home Assistant manages them.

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
- **Discover newly added devices:** Add them in the Locus-Home app first,
  then reload the integration entry in Home Assistant. Reload after changing its load configuration or name in the app to refresh
  the available entities and device information.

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
A separate account and state check runs approximately every 15 minutes while connected, so missed
updates and changes to account access can be reconciled. This is supplementary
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

| Problem | What to check |
| --- | --- |
| Integration not listed | Confirm the folder path and restart Home Assistant. |
| Sign-in fails | Verify the Locus-Home account email, password and internet access. |
| No devices appear | Check that supported devices exist in the Locus-Home app under the same account; reload the entry. |
| Switch is unavailable | Check that the device and cloud service are online. The integration reconnects and refreshes the devices automatically; resolve any reauthentication prompt. |
| State does not change immediately | Check the actual device and Locus-Home app; do not assume the command succeeded or repeatedly toggle the device. |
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
- [ ] An offline device is unavailable and recovers when its status changes.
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
