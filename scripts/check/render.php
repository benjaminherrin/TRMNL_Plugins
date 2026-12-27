<?php
// Run inside the local check container (check_layouts.sh): import each bundled plugin into this throwaway LaraPaper,
// give it fictional data, and render every view on each device model, as HTML and as the device's image.
use App\Models\{User, Device, DeviceModel, Plugin};
use App\Services\{PluginImportService, ImageGenerationService};
use Illuminate\Http\UploadedFile;

$base = '/tmp/lpcheck'; $out = "$base/out"; is_dir($out) || mkdir($out, 0777, true);
$user = User::first() ?? User::create(['name' => 'Check', 'email' => 'check@example.invalid', 'password' => bcrypt(bin2hex(random_bytes(16)))]);
// TRMNL OG, X and Frame for every plugin (on the Frame a half or quadrant shows the plugin's full layout). The X twice: v2 at the regular
// scale, as TRMNL draws it and as the X is set in LaraPaper (the plugins then mark it screen--lg), and v2_default at
// LaraPaper's default for its width (xxlarge, no screen--lg).
$devices = ['og_png', 'og_plus', 'v2', 'v2_default'];
$scales = ['v2' => \App\Enums\ScaleLevel::REGULAR];
$sizes = ['full', 'half_horizontal', 'half_vertical', 'quadrant'];
$index = [];
foreach (glob("$base/bundle/*", GLOB_ONLYDIR) as $dir) {
    $name = basename($dir);
    Plugin::where('user_id', $user->id)->where('trmnlp_id', "check-$name")->delete();
    $zip = new UploadedFile("$dir/plugin.zip", 'plugin.zip', 'application/zip', null, true);
    $plugin = Plugin::find(app(PluginImportService::class)->importFromZip($zip, $user, null, "check-$name")->id);
    $plugin->data_payload = json_decode(file_get_contents("$dir/data.json"), true);
    $plugin->data_payload_updated_at = now();
    $plugin->data_stale_minutes = 100000;
    $plugin->configuration = array_merge($plugin->configuration ?? [], json_decode(file_get_contents("$dir/config.json"), true));
    $plugin->save();
    foreach ([...$devices, 'frame'] as $dm) {
        $model = DeviceModel::where('name', preg_replace('/_default$/', '', $dm))->with('palette')->first();
        $device = new Device; $device->setRelation('deviceModel', $model); $device->setRelation('user', $user); $device->setRelation('palette', $model->palette);
        if (isset($scales[$dm])) $device->scale_level = $scales[$dm];
        foreach ($sizes as $size) {
            $key = "{$name}__{$dm}__{$size}";
            try {
                $html = $plugin->render($size, true, $device);
                file_put_contents("$out/$key.html", $html);
                $uuid = ImageGenerationService::generateImageFromModel(markup: $html, deviceModel: $model, user: $user, palette: $model->palette, plugin: $plugin);
                $ext = $model->mime_type === 'image/bmp' ? 'bmp' : 'png';
                copy(storage_path("app/public/images/generated/$uuid.$ext"), "$out/$key.$ext");
                $index[] = ['key' => $key, 'w' => $model->width, 'h' => $model->height, 'vars' => $model->css_variables, 'ok' => true];
            } catch (Throwable $e) {
                $index[] = ['key' => $key, 'ok' => false, 'error' => substr($e->getMessage(), 0, 300)];
            }
            echo $key, PHP_EOL;
        }
    }
    // Each device turned to portrait, full view only (reported, never a failure). LaraPaper renders a plugin landscape and rotates
    // the image, so the portrait page is made here: the framework's screen--portrait class, and width and height swapped.
    foreach (['og_png', 'v2', 'frame'] as $dm) {
        $model = DeviceModel::where('name', $dm)->with('palette')->first();
        $turned = $model->replicate(); $turned->width = $model->height; $turned->height = $model->width;
        $vars = $model->css_variables ?? [];
        [$vars['--screen-w'], $vars['--screen-h']] = [$vars['--screen-h'] ?? "{$model->height}px", $vars['--screen-w'] ?? "{$model->width}px"];
        $turned->css_variables = $vars;
        $device = new Device; $device->setRelation('deviceModel', $turned); $device->setRelation('user', $user); $device->setRelation('palette', $model->palette);
        if (isset($scales[$dm])) $device->scale_level = $scales[$dm];
        $key = "{$name}__{$dm}_portrait__full_portrait";
        try {
            $html = preg_replace('/class="screen /', 'class="screen screen--portrait ', $plugin->render('full', true, $device), 1);
            file_put_contents("$out/$key.html", $html);
            $uuid = ImageGenerationService::generateImageFromModel(markup: $html, deviceModel: $turned, user: $user, palette: $model->palette, plugin: $plugin);
            $ext = $model->mime_type === 'image/bmp' ? 'bmp' : 'png';
            copy(storage_path("app/public/images/generated/$uuid.$ext"), "$out/$key.$ext");
            $index[] = ['key' => $key, 'w' => $turned->width, 'h' => $turned->height, 'vars' => $vars, 'ok' => true];
        } catch (Throwable $e) {
            $index[] = ['key' => $key, 'ok' => false, 'error' => substr($e->getMessage(), 0, 300)];
        }
        echo $key, PHP_EOL;
    }
}
file_put_contents("$out/index.json", json_encode($index, JSON_PRETTY_PRINT));
