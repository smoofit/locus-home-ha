<?php
/**
 * Plugin Name: Locus-Home – Home Assistant
 * Description: Visar svensk produkt-, installations- och releaseinformation för Locus-Home i WordPress.
 * Version: 1.0.1
 * Requires at least: 6.0
 * Requires PHP: 7.4
 * Author: Smoofit AB
 * License: MIT
 */

if (!defined('ABSPATH')) {
    exit;
}

final class Locus_Home_HA_Website {
    const REPO = 'https://github.com/smoofit/locus-home-ha';
    const RELEASE_API = 'https://api.github.com/repos/smoofit/locus-home-ha/releases/latest';
    const RAW = 'https://raw.githubusercontent.com/smoofit/locus-home-ha/';
    const INSTALL = 'https://my.home-assistant.io/redirect/marketplace_repository/?owner=smoofit&repository=locus-home-ha&category=integration';
    const OPTION = 'locus_home_ha_release_snapshot_v1';
    const CRON = 'locus_home_ha_refresh_release_v1';
    const VERSION = '1.0.1';

    public static function boot() {
        add_action(self::CRON, array(__CLASS__, 'refresh'));
        add_action('wp_enqueue_scripts', array(__CLASS__, 'styles'));
        foreach (array('badge', 'info', 'product', 'version', 'changelog', 'install') as $name) {
            add_shortcode('locus_home_ha_' . $name, array(__CLASS__, $name));
        }
    }

    public static function activate() {
        if (!wp_next_scheduled(self::CRON)) {
            wp_schedule_event(time() + 60, 'hourly', self::CRON);
        }
    }

    public static function deactivate() {
        wp_clear_scheduled_hook(self::CRON);
        // Keep the last known release information across plugin upgrades.
    }

    public static function styles() {
        wp_enqueue_style(
            'locus-home-ha-website',
            plugins_url('style.css', __FILE__),
            array(),
            self::VERSION
        );
    }

    private static function version_valid($v) {
        return is_string($v) && preg_match('/\A[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}\z/', $v) === 1;
    }

    private static function plain_text($value, $max) {
        return is_string($value) && strlen($value) <= $max && trim($value) !== ''
            && preg_match('/[<>\x00-\x1f\x7f]/', $value) === 0;
    }

    private static function text_list($list) {
        if (!is_array($list) || count($list) < 1 || count($list) > 20 || array_values($list) !== $list) {
            return false;
        }
        foreach ($list as $item) {
            if (!self::plain_text($item, 500)) {
                return false;
            }
        }
        return true;
    }

    // Only display reviewed, structured public data. Never load remote HTML or PHP.
    public static function validate($data, $expected_version = null) {
        if (!is_array($data)
            || ($data['schema_version'] ?? null) !== 1
            || !self::version_valid($data['version'] ?? null)
            || ($expected_version !== null && $data['version'] !== $expected_version)
            || !is_bool($data['catalog_listed'] ?? null)
            || !is_array($data['products'] ?? null)
            || count($data['products']) > 50
            || array_values($data['products']) !== $data['products']
            || !self::text_list($data['highlights_sv'] ?? null)) {
            return null;
        }
        $products = array();
        $seen = array();
        foreach ($data['products'] as $product) {
            if (!is_array($product)
                || !is_string($product['id'] ?? null)
                || !preg_match('/\A[a-z0-9][a-z0-9-]{0,63}\z/', $product['id'])
                || isset($seen[$product['id']])
                || !self::plain_text($product['name'] ?? null, 150)
                || !self::plain_text($product['description_sv'] ?? null, 1000)
                || !self::text_list($product['features_sv'] ?? null)
                || !is_string($product['path'] ?? null)
                || !preg_match('~\A/produkt/[a-z0-9][a-z0-9-]{0,127}/\z~', $product['path'])) {
                return null;
            }
            $seen[$product['id']] = true;
            $products[] = array_intersect_key($product, array_flip(array(
                'id', 'name', 'path', 'description_sv', 'features_sv'
            )));
        }
        $snapshot = array(
            'schema_version' => 1,
            'version' => $data['version'],
            'catalog_listed' => $data['catalog_listed'],
            'products' => $products,
            'highlights_sv' => $data['highlights_sv'],
        );
        // Optional additive field: older releases and cached snapshots remain valid.
        if (array_key_exists('faq_sv', $data)) {
            $faq = $data['faq_sv'];
            if (!is_array($faq) || count($faq) < 1 || count($faq) > 20
                || array_values($faq) !== $faq) {
                return null;
            }
            $snapshot['faq_sv'] = array();
            $questions = array();
            foreach ($faq as $item) {
                if (!is_array($item)
                    || !self::plain_text($item['question'] ?? null, 250)
                    || !self::plain_text($item['answer'] ?? null, 1500)
                    || isset($questions[$item['question']])) {
                    return null;
                }
                $questions[$item['question']] = true;
                $snapshot['faq_sv'][] = array('question' => $item['question'], 'answer' => $item['answer']);
            }
        }
        return $snapshot;
    }

    private static function baseline() {
        $path = __DIR__ . '/baseline.json';
        if (!is_readable($path)) {
            return null;
        }
        return self::validate(json_decode(file_get_contents($path), true));
    }

    public static function snapshot() {
        return self::validate(get_option(self::OPTION, null)) ?? self::baseline();
    }

    // The shortcode render path never makes network requests. WP-Cron updates
    // the whole snapshot atomically after validation; failures retain the last good data.
    private static function get_json($url) {
        $response = wp_safe_remote_get($url, array(
            'timeout' => 8,
            'redirection' => 0,
            'limit_response_size' => 131072,
            'headers' => array('Accept' => 'application/json'),
        ));
        if (is_wp_error($response) || wp_remote_retrieve_response_code($response) !== 200) {
            return null;
        }
        $data = json_decode(wp_remote_retrieve_body($response), true, 32);
        return is_array($data) ? $data : null;
    }

    public static function refresh() {
        $release = self::get_json(self::RELEASE_API);
        $tag = $release['tag_name'] ?? null;
        if (!is_array($release) || ($release['draft'] ?? null) !== false
            || ($release['prerelease'] ?? null) !== false
            || !is_string($tag) || substr($tag, 0, 1) !== 'v'
            || !self::version_valid(substr($tag, 1))) {
            return false;
        }
        $version = substr($tag, 1);
        $data = self::validate(
            self::get_json(self::RAW . rawurlencode($tag) . '/website/release-info.json'),
            $version
        );
        // v1.0.0 predates the website manifest. Use its bundled approved copy.
        if ($data === null && $version === '1.0.0') {
            $data = self::validate(self::baseline(), $version);
        }
        if ($data === null) {
            return false;
        }
        update_option(self::OPTION, $data, false);
        return true;
    }

    private static function info_url() {
        return home_url('/home-assistant/');
    }

    private static function link($url, $label, $class = '') {
        return '<a' . ($class === '' ? '' : ' class="' . esc_attr($class) . '"')
            . ' href="' . esc_url($url) . '">' . esc_html($label) . '</a>';
    }

    private static function list_html($items) {
        $html = '<ul>';
        foreach ($items as $item) {
            $html .= '<li>' . esc_html($item) . '</li>';
        }
        return $html . '</ul>';
    }

    public static function badge() {
        $data = self::snapshot();
        if (!$data || !$data['products']) {
            return '';
        }
        return '<div class="lhha lhha-badge"><strong>Kompatibel med Home Assistant</strong>'
            . '<p>Skapa egna automationer med Locus-Home och andra smarta produkter.</p>'
            . self::link(self::info_url(), 'Läs om Locus-Home för Home Assistant') . '</div>';
    }

    private static function product_html($product, $show_name = true, $product_link = true) {
        return '<div class="lhha-product">'
            . ($show_name ? '<h3>' . esc_html($product['name']) . '</h3>' : '<strong>Kompatibel med Home Assistant</strong>')
            . '<p>' . esc_html($product['description_sv']) . '</p>'
            . self::list_html($product['features_sv'])
            . ($product_link
                ? self::link(home_url($product['path']), 'Läs mer om ' . $product['name'])
                : self::link(self::info_url(), 'Läs om Home Assistant-integrationen'))
            . '</div>';
    }

    public static function product($atts = array()) {
        $atts = shortcode_atts(array('id' => ''), (array) $atts, 'locus_home_ha_product');
        $data = self::snapshot();
        foreach ($data['products'] ?? array() as $product) {
            if ($product['id'] === $atts['id']) {
                return '<div class="lhha lhha-compact">' . self::product_html($product, false, false) . '</div>';
            }
        }
        return '';
    }

    public static function version() {
        $data = self::snapshot();
        if (!$data) {
            return '<p class="lhha">' . self::link(self::REPO . '/releases/latest', 'Se senaste release på GitHub') . '</p>';
        }
        return '<p class="lhha lhha-version">Releaseinformation: <strong>v'
            . esc_html($data['version']) . '</strong> · '
            . self::link(self::REPO . '/releases/latest', 'Se senaste publicerade version') . '</p>';
    }

    public static function changelog() {
        $data = self::snapshot();
        if (!$data) {
            return self::version();
        }
        return '<div class="lhha lhha-changelog"><h2>Nyheter i v'
            . esc_html($data['version']) . '</h2>'
            . self::list_html($data['highlights_sv'])
            . '<p>' . self::link(self::REPO . '/releases/tag/v' . $data['version'], 'Fullständiga release notes på GitHub')
            . '</p></div>';
    }

    public static function install() {
        $data = self::snapshot();
        $available = $data && $data['catalog_listed'];
        $html = '<section class="lhha lhha-install"><h2>Installera Locus-Home i Home Assistant</h2>'
            . '<p>Du behöver ett befintligt Locus-Home-konto, en produkt som stöds och är installerad i appen samt en internetansluten Home Assistant-installation.</p>';
        if ($available) {
            $html .= '<p>Sök efter Locus-Home i Home Assistant Marketplace och installera den senaste publicerade versionen.</p>';
        } else {
            $html .= '<p>Marketplace finns i Home Assistant 2026.11 och senare. Locus-Home kan redan installeras via en egen repository-länk; integrationen är ännu inte listad i standardkatalogen.</p>'
                . '<ol><li>Öppna Inställningar → Marketplace → Add from link.</li>'
                . '<li>Lägg till <code>' . esc_html(self::REPO) . '</code> och anslut ditt GitHub-konto om det efterfrågas.</li>'
                . '<li>Välj Locus-Home och installera den senaste publicerade releasen.</li></ol>'
                . '<p>' . self::link(self::INSTALL, 'Lägg till i Home Assistant', 'lhha-button') . '</p>';
        }
        return $html
            . '<p>Starta om Home Assistant om det efterfrågas. Gå sedan till Inställningar → Enheter och tjänster → Lägg till integration, välj Locus-Home och logga in med ditt befintliga konto. Dina enheter som stöds visas automatiskt.</p>'
            . '<p>Använder du en äldre Home Assistant-version med HACS, eller har du redan installerat integrationen manuellt? '
            . self::link(self::REPO . '#2-install-the-integration', 'Se installations- och uppgraderingsguiden') . '.</p>'
            . '</section>';
    }

    private static function faq($data) {
        // Safe, version-neutral fallback for releases without FAQ metadata.
        $items = $data['faq_sv'] ?? array(
            array('question' => 'Kan jag fortsätta använda Locus-Home-appen?',
                'answer' => 'Ja. Du använder samma konto och befintligt konfigurerade produkter. Home Assistant kompletterar appen.'),
            array('question' => 'Hur lägger jag till en ny Locus-Home-enhet i Home Assistant?',
                'answer' => 'Konfigurera enheten i Locus-Home-appen med samma konto som i Home Assistant. Om enheten inte visas, välj Inställningar → Enheter och tjänster → Locus-Home → trepunktsmenyn → Ladda om (Reload). Du behöver inte installera om integrationen eller lägga till kontot igen.'),
            array('question' => 'Behöver jag välja relä- eller dimmertyp på nytt?',
                'answer' => 'Nej. Home Assistant visar de funktioner som stöds utifrån din MPC-01:s befintliga konfiguration. Produktkonfigurationen görs i Locus-Home.'),
            array('question' => 'Behöver jag en molnanslutning?',
                'answer' => 'Ja, både ett Locus-Home-konto och internetanslutning krävs.'),
        );
        $html = '<section><h2>Vanliga frågor</h2>';
        foreach ($items as $item) {
            $html .= '<h3>' . esc_html($item['question']) . '</h3><p>'
                . esc_html($item['answer']) . '</p>';
        }
        return $html . '</section>';
    }

    public static function info() {
        $data = self::snapshot();
        $image = plugins_url('banner.webp', __FILE__);
        $out = '<div class="lhha lhha-info"><div class="lhha-hero">'
            . '<div><p class="lhha-intro">Koppla ihop Locus-Home med Home Assistant</p>'
            . '<p>Styr ditt hem med egna automationer. Kombinera Locus-Home med andra smarta produkter, energimätare och sensorer – oavsett varumärke.</p>'
            . '<p>' . self::link('#lhha-get-started', 'Kom igång', 'lhha-button') . ' '
            . self::link(self::REPO, 'Integration på GitHub') . '</p></div>'
            . '<img src="' . esc_url($image) . '" alt="Locus-Home-appen" width="1024" height="500" loading="eager"></div>'
            . self::version()
            . '<section><h2>Så fungerar integrationen</h2>'
            . '<p>Home Assistant ansluts till ditt befintliga Locus-Home-konto. Produkter som stöds kan användas direkt i Home Assistants dashboard, scener och automationer. Du behåller Locus-Home-appen och dess produktkonfiguration som vanligt. Ingen omkonfigurering av enheterna behövs.</p>'
            . '<p>Integrationen använder Locus-Homes molntjänst och kräver en fungerande internetanslutning. Den är inte avsedd för lokal offline-styrning.</p></section>';
        if ($data && $data['products']) {
            $out .= '<section><h2>Produkter med stöd för Home Assistant</h2><div class="lhha-grid">';
            foreach ($data['products'] as $product) {
                $out .= self::product_html($product);
            }
            $out .= '</div></section>';
        }
        $out .= '<section><h2>Exempel på smarta automationer</h2><div class="lhha-grid">'
            . '<article><h3>Värm varmvatten med egen solel</h3>'
            . '<p>Använd en elmätare eller växelriktare i Home Assistant för att upptäcka tillräckligt överskott från solceller. Låt en automation begära att ett lämpligt anslutet relä slår på varmvattenberedaren när villkoren är uppfyllda och slå av när de inte längre är det.</p></article>'
            . '<article><h3>Komplettera temperaturstyrningen</h3>'
            . '<p>Använd en extern temperatursensor i Home Assistant för att begära extra uppvärmning när temperaturen sjunker under ett valt värde.</p></article>'
            . '<article><h3>Anpassa efter elpris och tid</h3><p>Kombinera elprisdata, tid och andra villkor i Home Assistant för att styra dina enheter när det passar hushållet.</p></article>'
            . '</div><p><small>Exemplen är kompletterande automationer. Behåll oberoende termostat och säkerhetsskydd. Använd endast utrustning och laster som är lämpliga för fjärrstyrning.</small></p></section>'
            . '<div id="lhha-get-started">' . self::install() . '</div>'
            . self::changelog()
            . self::faq($data)
            . '<section><h2>Upptäck Locus-Home</h2><p>'
            . self::link(home_url('/produkt/mpc-01/'), 'Handla MPC-01', 'lhha-button')
            . ' ' . self::link('https://play.google.com/store/apps/details?id=com.smoofit.io.locushome', 'Android-appen')
            . ' · ' . self::link('https://apps.apple.com/se/app/locus-home/id6450832586', 'iPhone-appen')
            . '</p></section></div>';
        return $out;
    }
}

Locus_Home_HA_Website::boot();
register_activation_hook(__FILE__, array('Locus_Home_HA_Website', 'activate'));
register_deactivation_hook(__FILE__, array('Locus_Home_HA_Website', 'deactivate'));
