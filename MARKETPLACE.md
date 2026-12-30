# Marketplace distribution

This repository is maintained by Smoofit AB. It contains the production
Locus-Home Home Assistant integration only.

## Maintainer release procedure

- Verify device discovery, relay/dimmer control and feedback, account
  reauthentication, reconnect, offline behavior and upgrade in Home Assistant.
- Review the exact release tree for secrets, internal interfaces and
  customer information; confirm server-side authorization independently.
- Ensure the repository description, topics and Issues are configured.
- Ensure the manifest version, changelog, website version and release tag
  agree. The integration domain must remain `locus_home`.
- Run the offline suite and Hassfest against the release commit.
- Run HACS validation without ignores against the public repository.
- After successful automated validation, create a full GitHub Release (not
  just a tag), then test installation as a custom integration in Marketplace.
- Complete live acceptance testing before catalog submission.
- For initial inclusion, submit a pull request to [hacs/default](https://github.com/hacs/default)
  adding `smoofit/locus-home-ha` to the `integration` list in alphabetical
  order. Complete the submission template with validation and release links.
  For feedback on the existing submission, publish a corrected release and
  request review on the existing pull request rather than creating a duplicate.
- Once the catalog inclusion is approved, verify discovery and update the
  distribution status if necessary.

## Live regression test procedure

Use non-critical test devices throughout. Apply these checks to future release candidates as appropriate to the changes.

- Fresh installation and account sign-in work.
- Initial states match the Locus-Home app; switching and state feedback
  work in both directions.
- Dimmer-only and combined configurations expose the correct entities;
  brightness and on/off feedback work in both directions without changing
  the relay. Verify 0%, 1%, 50% and 100% on a non-critical load.
- A Home Assistant automation controls a supported device correctly.
- Restart/reload preserves entity identities, connects again and does not
  require the password under normal conditions.
- Leave the integration running for at least 24–72 hours. Confirm it still
  receives updates and controls devices after several token renewal intervals.
- A temporary connection loss renders switches unavailable; once restored,
  ability to control only resumes after a refreshed account/device list.
- Add a newly configured supported device in Locus-Home while Home Assistant
  is running. Within the next successful account refresh, verify that it appears
  without reloading and can be controlled.
- Change a non-critical MPC load configuration in Locus-Home. Verify that
  newly enabled controls appear, disabled controls become unavailable, and
  restoring the original configuration reuses existing entity IDs.
- An offline device is unavailable and recovers when its status changes.
- With a non-critical test load, briefly interrupt the HA network connection
  and verify that an attempted action reports uncertainty or unavailability,
  that the integration recovers automatically, and that no old command is
  replayed. Check actual device and app state before a new action.
- Verify ordinary relay and dimmer commands and rapid changes on a
  non-critical load; ensure the final reported state matches the app.
- Review logs for repeated errors or unexpected resource growth. Confirm
  refreshed state matches the app after the connection is restored.

See the [Marketplace contributor guide](https://contributors.home-assistant.io/marketplace/guides/catalog/)
for the current submission requirements. These workflows do not publish a
release or submit a catalog pull request automatically.
