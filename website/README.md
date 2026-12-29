# Locus-Home public-facing landing page

`index.html` is a standalone Swedish promotional page intended for
locus-home.se. The page explains Home Assistant compatibility, supported
relay and dimmer functions, solar-surplus and temperature-based automations, and
links to the webshop and official mobile apps. It uses the approved banner
from `assets/locus-home-banner.webp` and contains no internal protocol
information, configuration values or credentials.

## WordPress deployment (recommended for locus-home.se)

Use the [WordPress plugin and installation guide](wordpress/README.md) to
embed the complete Swedish information page and smaller compatibility panels
on the existing website and product pages. WordPress reads only public,
stable GitHub release metadata (`website/release-info.json` at the release
tag). The initial v1.0.0 has a bundled fallback. Update the version, supported
products, Swedish customer-facing highlights and FAQ entries in that JSON
file for every new stable HA release. WordPress plugin 1.0.1 and later render
the FAQ from the published release metadata; older releases use safe default
questions. The standalone page uses the same FAQ source. Publish the release only after those changes are
reviewed. No WordPress credentials or Locus-Home backend access are needed.

## Preview and standalone deployment

Open `website/index.html` in a browser to preview it. To deploy, copy
`index.html` to an appropriate location on locus-home.se, for example
`/home-assistant/index.html`, or adapt its markup and CSS to the site's
content management system. CSS and the banner are embedded; no additional
files, scripts, fonts or external image requests are needed. The page does
not include analytics, account entry or connection to the integration.

The repository does not publish to the website automatically. Review the
copy, release status and links before deploying. The page explains Marketplace installation through Add from link, includes a
direct Marketplace link, and links to the repository's migration instructions.
Catalog listing is pending. Update the status strip and installation
wording when the distribution status changes.

## Keep the page current

After updating the integration version in
`custom_components/locus_home/manifest.json`, the FAQ in
`website/release-info.json` or changing the approved banner,
run from the repository root:

```bash
python website/sync.py
python website/sync.py --check
```

The version, banner and FAQ are synchronized into the standalone HTML file and
checked by the automated test suite. Edit user-facing Swedish explanations
directly in `index.html` when the supported functionality or release status
changes. Include the updated page in the same PR as each relevant release.
