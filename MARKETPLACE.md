# Marketplace distribution

This repository is maintained by Smoofit AB. It contains the production
Locus-Home Home Assistant integration only.

## Release checklist

- [ ] Verify device discovery, relay/dimmer control and feedback, account
  reauthentication, reconnect, offline behavior and upgrade in Home Assistant.
- [ ] Review the exact release tree for secrets, internal interfaces and
  customer information; confirm server-side authorization independently.
- [ ] Ensure the repository description, topics and Issues are configured.
- [ ] Ensure the manifest version, changelog, website version and release tag
  agree. The integration domain must remain `locus_home`.
- [ ] Run the offline suite and Hassfest against the release commit.
- [ ] Run HACS validation without ignores against the public repository.
- [ ] After successful automated validation, create a full GitHub Release (not
  just a tag), then test installation as a custom integration in Marketplace.
- [ ] Complete live acceptance testing before catalog submission.
- [ ] Submit a pull request to [hacs/default](https://github.com/hacs/default)
  adding `smoofit/locus-home-ha` to the `integration` list in alphabetical
  order. Complete the submission checklist and provide the passing validation
  links and the release link.
- [ ] Once the catalog inclusion is approved, verify discovery and update the
  distribution status if necessary.

See the [Marketplace contributor guide](https://contributors.home-assistant.io/marketplace/guides/catalog/)
for the current submission requirements. These workflows do not publish a
release or submit a catalog pull request automatically.
