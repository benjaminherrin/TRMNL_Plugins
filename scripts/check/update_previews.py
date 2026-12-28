#!/usr/bin/env python3
"""Copy newly drawn previews over the ones in a git folder, but only those that changed, so that commits don't fill up with
pictures. A preview is replaced when its plugin (src, tests) or the drawing (previews.mjs) changed after the picture's last commit,
and the new file differs. Tessie's random car, Weather's live radar and CrowdStrike's clock differ on every run, so a different file alone says nothing.
    python3 scripts/check/update_previews.py [--all] <drawn previews> <folder> [name ...]
Updates the pictures the folder has, and adds the named ones. --all replaces every one that differs, for a new LaraPaper version.
build_previews.sh runs it for previews/ and the wiki."""

import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]


def git(folder, *arguments):
    """Git's answer, empty outside a repository (a downloaded copy: every preview that differs is then replaced)."""
    return subprocess.run(["git", "-C", str(folder), *arguments], capture_output=True, text=True).stdout.strip()


def sources(name, root):
    """What a preview is drawn from: its plugin's folders, those its links lead to, and the drawing itself."""
    plugins = {path.parent.name for path in root.glob("*/src")}
    plugin = max((p for p in plugins if name == p or name.startswith(p + "-")), key=len)
    linked = {file.resolve().parent for file in (root / plugin / "src").iterdir()}
    return [str(path) for path in sorted(linked | {root / plugin / "src", root / plugin / "tests"})] + ["scripts/check/previews.mjs"]


def changed(name, picture, root):
    """Whether the preview's sources changed after the picture's last commit, or are not committed yet."""
    drawn = git(picture.parent, "log", "-1", "--format=%ct", "--", picture.name)
    paths = sources(name, root)
    return not drawn or bool(git(root, "status", "--porcelain", "--", *paths)) or int(git(root, "log", "-1", "--format=%ct", "--", *paths)) > int(drawn)


def update(new, folder, names=(), everything=False, root=ROOT):
    """{name: what was done} for each preview the folder has or is to have."""
    done = {}
    for name in sorted({path.stem for path in folder.glob("*.webp")} | set(names)):
        source, picture = new / f"{name}.webp", folder / f"{name}.webp"
        if not source.is_file():
            done[name] = "not drawn"
        elif picture.is_file() and picture.read_bytes() == source.read_bytes():
            done[name] = "same"
        elif picture.is_file() and not everything and not changed(name, picture, root):
            done[name] = "kept, the plugin has not changed"
        else:
            picture.write_bytes(source.read_bytes())
            done[name] = "updated"
    return done


if __name__ == "__main__":
    arguments = [a for a in sys.argv[1:] if a != "--all"]
    if len(arguments) < 2:
        raise SystemExit(__doc__)
    target = pathlib.Path(arguments[1]).resolve()
    for preview, result in update(pathlib.Path(arguments[0]), target, arguments[2:], "--all" in sys.argv).items():
        print(f"{target.name}/{preview}.webp: {result}")
