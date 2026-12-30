# Security and privacy

This custom integration is intended for authenticated, authorized
use of supported Locus-Home relays and dimmers. It does not provide safety-critical local
control or replace independent physical safety protections.

## Reporting a concern

Report suspected vulnerabilities privately to the Locus-Home maintainers via
an established private support channel. Do not post credentials, tokens,
customer information, raw service responses or exploit details in public issues.
Include the integration and Home Assistant versions, a concise description, and
sanitized reproduction information. Never test another user's account or
physical devices without authorization.

## Protecting your installation

- Keep Home Assistant and its dependencies updated and restrict administrative
  access, configuration directory access and access to backups.
- Use your own verified account. The integration stores a refresh token in
  Home Assistant's local configuration; it does not store your password or
  broker credentials on disk.
- Delete an unused integration entry. If you suspect credentials have been
  exposed, contact the service operator and use the available account/session
  revocation procedures. Removing an integration alone is not credential
  revocation and does not remove existing backup copies.
- Only share sanitized logs. Do not paste raw account or device responses.

## Maintainers

Only the required client-facing interface belongs in this repository. Do not
include internal service or device implementation details, signing keys,
service-account keys, privileged credentials, or customer data. Only production client settings are included. Review the release tree
for each public release.

Standard client-side validation is defense in depth, not the authorization
boundary. The service operator has confirmed account-scoped device access through
the authenticated REST API and MQTT credentials. Server-side account/device
authorization and session/credential revocation remain essential independent
controls and are reviewed as relevant to future changes. Do not rely on
obscurity of client-side configuration.
