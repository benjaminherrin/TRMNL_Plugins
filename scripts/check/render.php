<?php
// Run inside the check container. With PART=0: imports each bundled plugin into this throwaway LaraPaper and gives it its made-up
// settings and data. With PART=1 and up, several at the same time: renders every view on each screen, as HTML and as the image the
// device would get, each run taking the next view that no other has taken.
use App\Enums\ScaleLevel;
use App\Models\{User, Device, DeviceModel, DevicePalette, Plugin};
use App\Services\{PluginImportService, ImageGenerationService};
use Illuminate\Http\UploadedFile;

$base = '/tmp/lpcheck'; $out = "$base/out"; $taken = "$base/taken"; $part = (int) getenv('PART');
foreach ([$out, $taken] as $folder) is_dir($folder) || @mkdir($folder, 0777, true);
$user = User::first() ?? User::create(['name' => 'Check', 'email' => 'check@example.invalid', 'password' => bcrypt(bin2hex(random_bytes(16)))]);
// The OG (og_plus is its 2-bit version), the X and the Frame. The X twice: v2 at the regular scale, which these plugins are
// drawn for (they then mark it screen--lg), and v2_default at LaraPaper's default for its width (xxlarge, no screen--lg).
$screens = ['og_png', 'og_plus', 'v2', 'v2_default', 'frame'];
$sizes = ['full', 'half_horizontal', 'half_vertical', 'quadrant'];
// A phone as a screen, which Weather has a design of its own for: the full view alone. LaraPaper has no model for it; its name may have capitals.
$phone = new DeviceModel(['name' => 'Pixel_6a', 'label' => 'Pixel 6a', 'width' => 2400, 'height' => 1080, 'colors' => 16777216, 'bit_depth' => 24,
    'scale_factor' => 1, 'rotation' => 0, 'mime_type' => 'image/png', 'offset_x' => 0, 'offset_y' => 0, 'css_name' => null,
    'css_variables' => ['--screen-w' => '1067px', '--screen-h' => '480px', '--pixel-ratio' => '2.25', '--dither-pixel-ratio' => '2', '--device-ui-scale' => '1.0', '--gap-scale' => '1.0']]);
$phone->setRelation('palette', DevicePalette::where('name', 'color-24bit')->firstOrFail());
$index = [];

// Renders one view. $turned: as a portrait screen would show it. LaraPaper renders a plugin in landscape and turns the image, so
// the portrait page is made here: the framework's screen--portrait class, and width and height swapped.
$render = function (Plugin $plugin, string $screen, string $size, string $key, bool $turned = false) use ($user, $out, $taken, $phone, &$index) {
    if (!@fopen("$taken/$key", 'x')) return;
    try {
        $model = $screen === 'pixel_6a' ? $phone : DeviceModel::where('name', str_replace('_default', '', $screen))->with('palette')->first();
        $palette = $model->palette;
        if ($turned) {
            $wide = $model; $vars = $wide->css_variables ?? [];
            $model = $wide->replicate(); $model->width = $wide->height; $model->height = $wide->width;
            $model->css_variables = ['--screen-w' => $vars['--screen-h'] ?? "{$wide->height}px", '--screen-h' => $vars['--screen-w'] ?? "{$wide->width}px"] + $vars;
        }
        $device = new Device; $device->setRelation('deviceModel', $model); $device->setRelation('user', $user); $device->setRelation('palette', $palette);
        if (in_array($screen, ['v2', 'pixel_6a'])) $device->scale_level = ScaleLevel::REGULAR;
        $html = $plugin->render($size, true, $device);
        if ($turned) $html = preg_replace('/class="screen /', 'class="screen screen--portrait ', $html, 1);
        file_put_contents("$out/$key.html", $html);
        $uuid = ImageGenerationService::generateImageFromModel(markup: $html, deviceModel: $model, user: $user, palette: $palette, plugin: $plugin);
        $ext = $model->mime_type === 'image/bmp' ? 'bmp' : 'png';
        copy(storage_path("app/public/images/generated/$uuid.$ext"), "$out/$key.$ext");
        $index[] = ['key' => $key, 'vars' => $model->css_variables, 'ok' => true];
    } catch (Throwable $e) {
        $index[] = ['key' => $key, 'ok' => false, 'error' => substr($e->getMessage(), 0, 300)];
    }
    echo $key, PHP_EOL;
};

foreach (glob("$base/bundle/*", GLOB_ONLYDIR) as $dir) {
    $name = basename($dir);
    if (!$part) {
        Plugin::where('user_id', $user->id)->where('trmnlp_id', "check-$name")->delete();
        $zip = new UploadedFile("$dir/plugin.zip", 'plugin.zip', 'application/zip', null, true);
        $plugin = Plugin::find(app(PluginImportService::class)->importFromZip($zip, $user, null, "check-$name")->id);
        $plugin->data_payload = json_decode(file_get_contents("$dir/data.json"), true);
        $plugin->data_payload_updated_at = now();
        $plugin->data_stale_minutes = 100000;
        $plugin->configuration = array_merge($plugin->configuration ?? [], json_decode(file_get_contents("$dir/config.json"), true));
        $plugin->save();
        continue;
    }
    $plugin = Plugin::where('user_id', $user->id)->where('trmnlp_id', "check-$name")->firstOrFail();
    foreach ($screens as $screen) {
        foreach ($sizes as $size) $render($plugin, $screen, $size, "{$name}__{$screen}__{$size}");
    }
    if (str_starts_with($name, 'weather')) $render($plugin, 'pixel_6a', 'full', "{$name}__pixel_6a__full");
    // The full view turned to portrait is only reported, never a failure (measure.mjs).
    foreach (['og_png', 'v2', 'frame'] as $screen) $render($plugin, $screen, 'full', "{$name}__{$screen}_portrait__full_portrait", true);
}
if ($part) file_put_contents("$out/index$part.json", json_encode($index, JSON_PRETTY_PRINT));
