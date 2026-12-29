<?php
// Offline functional tests: narrow WordPress stubs, no real network or accounts.
define('ABSPATH', __DIR__);
$options = array();
$shortcodes = array();
$http = array();
$requests = array();
$scheduled = false;
function add_action($name, $callback) {}
function add_shortcode($name, $callback) { $GLOBALS['shortcodes'][$name] = $callback; }
function register_activation_hook($file, $callback) {}
function register_deactivation_hook($file, $callback) {}
function get_option($name, $default = false) { return $GLOBALS['options'][$name] ?? $default; }
function update_option($name, $value, $autoload = null) { $GLOBALS['options'][$name] = $value; return true; }
function wp_safe_remote_get($url, $args) {
    $GLOBALS['requests'][] = $url;
    check(isset($args['limit_response_size']) && $args['redirection'] === 0, 'HTTP limits');
    return $GLOBALS['http'][$url] ?? array('code' => 404, 'body' => '');
}
function is_wp_error($r) { return $r === false; }
function wp_remote_retrieve_response_code($r) { return $r['code']; }
function wp_remote_retrieve_body($r) { return $r['body']; }
function esc_html($s) { return htmlspecialchars($s, ENT_QUOTES, 'UTF-8'); }
function esc_attr($s) { return esc_html($s); }
function esc_url($s) { return esc_html($s); }
function home_url($path) { return 'https://www.locus-home.se' . $path; }
function plugins_url($path, $file) { return 'https://www.locus-home.se/wp-content/plugins/locus-home-ha-website/' . $path; }
function shortcode_atts($defaults, $args, $name) { return array_merge($defaults, $args); }
function wp_next_scheduled($name) { return $GLOBALS['scheduled']; }
function wp_schedule_event($time, $interval, $name) { $GLOBALS['scheduled'] = $time; }
function wp_clear_scheduled_hook($name) { $GLOBALS['scheduled'] = false; }
function check($condition, $message) {
    if (!$condition) {
        fwrite(STDERR, "FAILED: " . $message . PHP_EOL);
        exit(1);
    }
}
function response($data, $code = 200) { return array('code' => $code, 'body' => json_encode($data)); }
function release($tag, $pre = false, $draft = false) {
    return response(array('tag_name' => $tag, 'draft' => $draft, 'prerelease' => $pre));
}
require __DIR__ . '/../locus-home-ha-website/locus-home-ha-website.php';
$class = 'Locus_Home_HA_Website';
$api = $class::RELEASE_API;
$raw = $class::RAW;
$file = '/website/release-info.json';

check(count($shortcodes) === 6, 'all shortcodes registered');
$class::activate();
$first_schedule = $scheduled;
$class::activate();
check($first_schedule !== false && $scheduled === $first_schedule, 'single scheduled event');
$class::deactivate();
check($scheduled === false, 'scheduled event cleared');

$baseline = $class::snapshot();
check($baseline['version'] === '1.0.0', 'baseline available immediately');
check(strpos($class::info(), 'Add from link') !== false, 'custom repository installation path');
check(strpos($class::info(), 'https://www.locus-home.se/produkt/mpc-01/') !== false, 'product link');
check(strpos($class::badge(), '/home-assistant/') !== false, 'home page link');
check(strpos($class::product(array('id' => 'mpc-01')), 'Dimmerstyrning') !== false, 'product supported');
check($class::product(array('id' => 'unknown')) === '', 'unknown product not advertised');
check(count($requests) === 0, 'page rendering does not call GitHub');

$http[$api] = release('v1.0.0');
check($class::refresh(), 'v1.0.0 missing release-info falls back to baseline');
check($class::snapshot()['version'] === '1.0.0', 'baseline cached');
$current = json_decode(file_get_contents(__DIR__ . '/../../release-info.json'), true);
check($class::validate($current, $current['version']) !== null, 'current public metadata valid');

// FAQs are optional and follow stable release metadata, not the plugin's version.
check(strpos($class::info(), 'Hur lägger jag till en ny Locus-Home-enhet') !== false,
    'fallback FAQ includes manual reload guidance');
check(strpos($class::info(), 'Ladda om (Reload)') !== false, 'fallback reload action');
check(strpos($class::info(), 'normalt inom 15 minuter') === false,
    'older stable metadata does not advertise automatic discovery');
$tag = 'v' . $current['version'];
$http[$raw . $tag . $file] = response($current);
$http[$api] = release($tag, true);
check(!$class::refresh(), 'candidate FAQ not published');
check(strpos($class::info(), 'normalt inom 15 minuter') === false,
    'candidate FAQ is not visible');
$http[$api] = release($tag);
check($class::refresh(), 'stable FAQ metadata applied');
check($class::snapshot()['faq_sv'] === $current['faq_sv'], 'FAQ kept across cache validation');
check(strpos($class::info(), 'normalt inom 15 minuter') !== false,
    'automatic discovery FAQ rendered after stable release');
check(strpos($class::info(), 'Ladda om (Reload)') !== false, 'manual fallback remains visible');

$faq = $current;
$faq['faq_sv'][] = array('question' => 'Fråga & svar', 'answer' => 'Text med &-tecken');
$http[$raw . $tag . $file] = response($faq);
check($class::refresh(), 'valid new FAQ entry accepted');
check(strpos($class::info(), 'Fråga &amp; svar') !== false, 'FAQ text escaped');
foreach (array(null, array(), array('bad'), array(array('question' => 'Fråga', 'answer' => '<script>bad</script>')),
    array(array('question' => '<b>Fråga</b>', 'answer' => 'Svar')),
    array(array('question' => 'Fråga', 'answer' => str_repeat('a', 1501))),
    array(array('question' => 'Fråga', 'answer' => 'Svar'), array('question' => 'Fråga', 'answer' => 'Dubblett'))) as $bad_faq) {
    $invalid_faq = $current;
    $invalid_faq['faq_sv'] = $bad_faq;
    $http[$raw . $tag . $file] = response($invalid_faq);
    check(!$class::refresh(), 'invalid FAQ rejected');
    check($class::snapshot()['faq_sv'] === $faq['faq_sv'], 'last good FAQ retained');
}


$next = $baseline;
$next['version'] = '1.1.0';
$next['highlights_sv'] = array('Ny funktion & förbättring');
$next['products'][] = array('id' => 'example', 'name' => 'Example', 'path' => '/produkt/example/',
    'description_sv' => 'Ny produkt', 'features_sv' => array('Sensorvärde'));
$http[$api] = release('v1.1.0');
$http[$raw . 'v1.1.0' . $file] = response($next);
check($class::refresh(), 'new release applied');
check($class::snapshot()['version'] === '1.1.0', 'latest snapshot');
check(strpos($class::changelog(), '&amp;') !== false, 'escaped dynamic text');
check(strpos($class::product(array('id' => 'example')), 'Sensorvärde') !== false, 'new products without PHP changes');
$next['catalog_listed'] = true;
$http[$raw . 'v1.1.0' . $file] = response($next);
check($class::refresh(), 'catalog listing metadata');
check(strpos($class::install(), 'Add from link') === false, 'catalog installation wording');

foreach (array(release('v1.2.0', true), release('v1.2.0', false, true), release('../../main'),
    release('v1.2.0-beta'), response(array(), 403), false) as $invalid_release) {
    $http[$api] = $invalid_release;
    check(!$class::refresh(), 'unpublished/invalid/rate-limited release rejected');
    check($class::snapshot()['version'] === '1.1.0', 'last known good retained');
}
$http[$api] = release('v1.2.0');
check(!$class::refresh(), 'missing metadata rejected');
check($class::snapshot()['version'] === '1.1.0', 'retain coherent version for missing metadata');

$invalid = $next;
$http[$raw . 'v1.2.0' . $file] = response($invalid);
check(!$class::refresh(), 'version mismatch rejected');
$invalid['version'] = '1.2.0';
$invalid['products'][0]['path'] = '//example.invalid/produkt/test/';
$http[$raw . 'v1.2.0' . $file] = response($invalid);
check(!$class::refresh(), 'external product URL rejected');
$invalid = $next;
$invalid['version'] = '1.2.0';
$invalid['highlights_sv'] = array('<script>bad</script>');
$http[$raw . 'v1.2.0' . $file] = response($invalid);
check(!$class::refresh(), 'remote markup rejected');
check($class::snapshot()['version'] === '1.1.0', 'no invalid snapshot saved');
$http[$raw . 'v1.2.0' . $file] = array('code' => 200, 'body' => '{broken');
check(!$class::refresh(), 'invalid JSON rejected');
check($class::snapshot()['version'] === '1.1.0', 'last known good survives bad JSON');
echo "WordPress plugin functional checks passed.\n";
