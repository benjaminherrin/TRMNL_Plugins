#!/usr/bin/env python3
"""Gather each plugin for check_layouts.sh: its src as a zip, and made-up settings and data.
Usage: bundle.py <output folder> [plugin ...] (default: every plugin). Standard library only.

A plugin's samples are in <plugin>/tests/samples/<name>/ (settings.json and data.json: what LaraPaper polled, before the
plugin's transform.js, which prepare.mjs runs). "default" is the plugin itself; another sample is a second copy of it, named
<plugin>-<name>, with the default sample's data unless it has its own. Tessie's samples all show one car, a random one each time
(../random_tesla.py)."""

import json
import pathlib
import shutil
import sys
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import random_tesla  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[2]


def main() -> None:
    out, chosen = pathlib.Path(sys.argv[1]), set(sys.argv[2:])
    shutil.rmtree(out, ignore_errors=True)
    for plugin in sorted(p.parent for p in ROOT.glob("*/tests") if (p.parent / "src" / "settings.yml").is_file()):
        if chosen and plugin.name not in chosen:
            continue
        if plugin.name == "tessie":
            tesla, car = random_tesla.answers(plugin / "tests" / "fixtures")
            print(f'This run\'s car: {car} (again: TESSIE_CAR="{car}")')
        for sample in sorted((plugin / "tests" / "samples").glob("*/")):
            folder = out / (plugin.name if sample.name == "default" else f"{plugin.name}-{sample.name}")
            folder.mkdir(parents=True)
            with zipfile.ZipFile(folder / "plugin.zip", "w", zipfile.ZIP_DEFLATED) as archive:
                for file in sorted(f for f in (plugin / "src").rglob("*") if f.is_file() and not f.name.startswith(".")):
                    archive.write(file, file.relative_to(plugin / "src"))
            own = sample / "data.json"
            if plugin.name == "tessie":
                data = random_tesla.polled(tesla, json.loads((sample / "settings.json").read_text()))
            else:
                data = json.loads((own if own.is_file() else plugin / "tests/samples/default/data.json").read_text())
            (folder / "data.json").write_text(json.dumps(data))
            shutil.copy(sample / "settings.json", folder / "config.json")
            for extra in (plugin / "src" / "transform.js", plugin / "tests" / "fake_fetch.mjs"):
                if extra.is_file():
                    shutil.copy(extra, folder / extra.name)


if __name__ == "__main__":
    main()
