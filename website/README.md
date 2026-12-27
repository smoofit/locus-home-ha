# Locus-Home public-facing landing page

`index.html` is a standalone Swedish promotional page intended for
locus-home.se. The page explains Home Assistant compatibility, supported
relay and dimmer functions, solar-surplus and temperature-based automations, and
links to the webshop and official mobile apps. It uses the approved banner
from `assets/locus-home-banner.webp` and contains no internal protocol
information, configuration values or credentials.

## Preview and deployment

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
`custom_components/locus_home/manifest.json` or changing the approved banner,
run from the repository root:

```bash
python website/sync.py
python website/sync.py --check
```

The version and banner are synchronized into the standalone HTML file and
checked by the automated test suite. Edit user-facing Swedish explanations
directly in `index.html` when the supported functionality or release status
changes. Include the updated page in the same PR as each relevant release.
