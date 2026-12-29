# Locus-Home + Home Assistant – WordPress

Ett fristående WordPress-plugin för locus-home.se. Detta är inte en ändring av
Home Assistant-integrationen och kräver ingen åtkomst till Locus-Home-tjänsten.

## Bygg och installera

Förutsättningar: WordPress 6.0 eller senare, PHP 7.4 eller senare,
behörighet att installera egna tillägg samt fungerande utgående HTTPS och WP-Cron
för automatiska uppdateringar. Rekommenderat: en aktuell, supportad PHP-version.

Bygg från repots rot:

```bash
python website/wordpress/build_plugin.py
```

1. Säkerhetskopiera WordPress eller prova på en staging-sida först.
2. I WordPress: **Tillägg → Lägg till nytt tillägg → Ladda upp tillägg**.
   Välj `dist/locus-home-ha-website.zip`, installera och aktivera.
3. Skapa sidan **Locus-Home för Home Assistant** med permalänk
   `/home-assistant/`. Lägg till ett Shortcode-block med följande innehåll:

   ```text
   [locus_home_ha_info]
   ```

   Förhandsgranska sidan och publicera. Använd WordPress-temats vanliga
   sidmall, titel, navigation och SEO-inställningar.
4. Lägg ett Shortcode-block på startsidan:

   ```text
   [locus_home_ha_badge]
   ```

5. Lägg ett Shortcode-block på MPC-01-produktsidan, i den långa beskrivningen
   eller en annan plats där sidbyggaren stöder shortcodes:

   ```text
   [locus_home_ha_product id="mpc-01"]
   ```

   Förhandsgranska så att texten och länken visas korrekt.
6. Lägg till **Home Assistant** i webbplatsens meny och länka till
   `/home-assistant/`.

Vill du först bara publicera informationssidan kan steg 4–6 vänta. Sökvägen
`/home-assistant/` används av korten och måste överensstämma med sidans adress.
Pluginet skapar inte en sida åt dig och ändrar inte befintliga sidor,
WooCommerce-produkter eller temafiler.

### Uppgradera till WordPress-plugin 1.0.1

Ladda upp den nya ZIP-filen via **Tillägg → Lägg till nytt tillägg → Ladda upp
tillägg** och välj att ersätta det befintliga tillägget. Befintliga shortcodes,
sidor och cachelagrad releaseinformation behålls. Ingen ändring i Divi behövs.

FAQ visas nu från publicerad releaseinformation när den innehåller
`faq_sv`. Äldre releaser visar säkra standardfrågor, inklusive hur man laddar
om integrationen för att upptäcka nya enheter. Informationen om automatisk
upptäckt visas först när v1.0.3 eller en senare release med motsvarande FAQ
har publicerats och hämtats. Pluginversionen är oberoende av HA-versionen.

### SEO

Föreslagen SEO-titel: **Locus-Home för Home Assistant – smart relästyrning och automation**.

Föreslagen metabeskrivning: **Koppla ihop Locus-Home med Home Assistant.
Styr MPC-01 med egna automationer, solcellsöverskott, elpriser och externa
sensorer. Läs hur du installerar integrationen.**

Sätt titel och metabeskrivning i webbplatsens vanliga SEO-tillägg. Se till
att sidan är indexerbar och finns i webbplatsens sitemap. Shortcodes renderar
HTML i WordPress på servern, utan iframe eller JavaScript-krav. SEO-tillägg
kan dock använda olika metoder för innehållsanalys; kontrollera sidans
renderade HTML. Skriv användbara guider med länkar till produkterna.

### Shortcodes

| Shortcode | Innehåll |
| --- | --- |
| `[locus_home_ha_info]` | Komplett informationssida, produktstöd, installation, versionsnyheter och FAQ |
| `[locus_home_ha_badge]` | Kort kompatibilitetsruta med länk till informationssidan |
| `[locus_home_ha_product id="mpc-01"]` | Produktspecifikt kort. Okänt eller ej stött produkt-ID visas inte. |
| `[locus_home_ha_version]` | Versionsnummer för visad releaseinformation och länk till senaste release |
| `[locus_home_ha_changelog]` | Kundnyheter för den visade versionen |
| `[locus_home_ha_install]` | Installationsguide |

## Release och uppdateringar

WordPress kontrollerar GitHubs senaste publicerade stabila release varje timme via
WP-Cron. Inga GitHub-nycklar, Locus-Home-konton eller andra hemligheter används.
Pluginet läser `website/release-info.json` från den taggade releasen (aldrig main
eller en utvecklingsbranch), kontrollerar schema och versionsnummer och
sparar en sammanhängande, senast fungerande version lokalt. Sidrenderingen
gör inga nätverksanrop. Vid nätverksfel, begränsningar eller ogiltig data visas
den senast verifierade informationen och en länk till GitHubs senaste release.
Den första publika releasen v1.0.0 saknar filen, så dess godkända information
finns i pluginpaketets `baseline.json` för omedelbar visning efter installation.

WP-Cron körs normalt i samband med webbplatstrafik. På en lågtrafikerad
webbplats, eller om WP-Cron är avstängt, använd webbhotellets schemaläggning.
Om ett cachetillägg eller CDN cachar färdig HTML bör sidorna ha lämplig
cachetid eller tömmas efter en uppdatering. Versionen och releaseanteckningarna
kan annars visas med fördröjning.

För en manuell kontroll med WP-CLI (om tillgängligt):

```bash
wp cron event run locus_home_ha_refresh_release_v1
```

Cachelagrad data är enbart offentlig produkt- och releaseinformation.
Pluginet hämtar aldrig fjärrkod eller fjärr-HTML. Ingen automatisk installation
av ny WordPress-pluginversion sker. Vid behov av nya sidmallar bygger och
installerar du en ny ZIP; WordPress kan uppdatera en befintlig plugin från ZIP.

### Inför varje ny stabil HA-release

1. Uppdatera `website/release-info.json` med samma version som
   integrationsmanifestet. Skriv korta kundanpassade svenska releasepunkter.
   Lägg bara till produkt-ID, namn, produktens permanenta butikssökväg och
   stödda funktioner som har verifierats. Behåll och uppdatera `faq_sv` vid
   behov: en lista med högst 20 frågor och svar i ren text (`question`, `answer`).
   Förändringar i denna lista kräver inte en ny WordPress-pluginversion.
   Håll `catalog_listed` false tills
   Marketplace-katalogen faktiskt listar Locus-Home.
2. Se över den fristående sidan och kör `python website/sync.py`.
3. Kör testerna, granska PR och publicera den stabila GitHub-releasen från
   rätt commit. Bara den publicerade releasen används av WordPress.
4. Kontrollera efter en WP-Cron-körning och eventuell sidcache att uppgifterna
   på hemsidan matchar releasen.

Schema 1 är avsiktligt litet och innehåller endast publika texter, stabila
produkt-ID:n, lokala sökvägar i formen `/produkt/slug/` och katalogstatus.
Nya produkter och FAQ-texter kan läggas till utan PHP-ändring. Det valfria
`faq_sv`-fältet är bakåtkompatibelt med äldre snapshots och pluginversioner.
Ändra inte fältens betydelse
utan att uppdatera plugin och schema. `baseline.json` är en fast snapshot
av v1.0.0 och ska **inte** synkas mot en utvecklingsversion.

Inga interna protokoll, serveruppgifter, kontouppgifter, devmiljöer eller
råa tekniska loggar ska publiceras i webbplatsinformationen.

## Test

```bash
php -l website/wordpress/locus-home-ha-website/locus-home-ha-website.php
php website/wordpress/tests/test_plugin.php
python -m unittest discover -s tests -p 'test_wordpress.py' -v
```

PHP-testet använder lokala WordPress-stubbar och simulerade GitHub-svar.
Verifiera även visning, WordPress-tema, WooCommerce och cache på staging
eller i förhandsgranskning. Vid avaktivering tas det schemalagda jobbet bort.
Shortcodes slutar visas, medan sidornas övriga innehåll förblir oförändrat.
