# Manual installation (advanced)

Installing through [Home Assistant Marketplace](../README.md#2-install-the-integration)
is recommended. The manual method is for advanced users, troubleshooting,
and installations without Marketplace or HACS.

1. Back up your Home Assistant configuration.
2. Open [Releases](https://github.com/smoofit/locus-home-ha/releases), select
   the desired release and download its source code ZIP.
3. Extract the archive and locate `custom_components/locus_home`.
4. Copy the complete `locus_home` folder, including its `brand` subfolder,
   into the `custom_components` directory in Home Assistant's configuration
   directory. Create `custom_components` if it does not exist.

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
   Home Assistant manages Python dependencies; do not install them manually.
6. If the account is not already configured, follow the
   [account setup instructions](../README.md#3-connect-your-locus-home-account).

To update a manual installation, back up your configuration and replace only
the entire `custom_components/locus_home` folder with the new release, then
restart Home Assistant. Do not remove the integration entry or surrounding
configuration directory.

To switch to Marketplace management, follow
[Already installed manually?](../README.md#already-installed-manually).
