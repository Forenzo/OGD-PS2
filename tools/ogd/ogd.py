#!/usr/bin/env python3
# SPDX-License-Identifier: Zlib
"""OGD 0.1 PS2 adapter: package an existing Linux build, inspect, or play."""
import argparse
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import tempfile

DVD_BYTES = 4_700_000_000


def game_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", value):
        raise ValueError("Invalid game ID")
    return value


def inside(root, value):
    if not isinstance(value, str) or Path(value).is_absolute() or ".." in Path(value).parts:
        raise ValueError("Expected a relative path inside the disc")
    path = (root / value).resolve(strict=True)
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError("Path is not a regular file inside the disc")
    return path


def read_manifest(root):
    root = root.resolve(strict=True)
    manifest = json.loads(inside(root, "game.json").read_text(encoding="utf-8"))
    if manifest.get("format") != "OGD" or manifest.get("version") != "0.1":
        raise ValueError("Unsupported OGD format/version")
    game_id(manifest["id"])
    if not isinstance(manifest["title"], str) or not manifest["title"].strip():
        raise ValueError("Invalid title")
    return manifest


def build(args):
    gid = game_id(args.id)
    if not args.title.strip():
        raise ValueError("Title cannot be empty")
    output = args.output.resolve()
    if output.suffix.lower() != ".ogd" or output.exists():
        raise ValueError("Output must be a new .ogd file")
    runner = args.runner.resolve(strict=True)
    disc = args.disc.resolve(strict=True)
    if not runner.is_file() or not disc.is_file():
        raise ValueError("Runner and disc must be files")
    with runner.open("rb") as f:
        hdr = f.read(20)
    if (len(hdr) != 20 or hdr[:6] != b"\x7fELF\x02\x01"
            or int.from_bytes(hdr[18:20], "little") != 62):
        raise ValueError("Runner must be a Linux x86-64 ELF executable")
    if not shutil.which("xorriso"):
        raise ValueError("Install xorriso first")
    with tempfile.TemporaryDirectory(prefix="ogd-") as temp:
        root = Path(temp)
        (root / "bin").mkdir()
        (root / "data").mkdir()
        shutil.copyfile(runner, root / "bin/ps2run")
        (root / "bin/ps2run").chmod(0o755)
        # Keep the original ISO intact; do not extract or alter game sectors.
        shutil.copyfile(disc, root / "data/disc.iso")
        manifest = {"format": "OGD", "version": "0.1", "id": gid,
                    "title": args.title, "adapter": "ps2-native-recomp",
                    "disc": "data/disc.iso",
                    "builds": [{"os": "linux", "architecture": "x86_64",
                                "entrypoint": "bin/ps2run", "args": []}]}
        (root / "game.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        repo = Path(__file__).resolve().parents[2]
        for name in ("LICENSE", "LICENSE-OGD"):
            shutil.copyfile(repo / name, root / name)
        cmd = ["xorriso", "-as", "mkisofs", "-R", "-iso-level", "3",
               "-V", "OGD_" + gid.upper()[:28]]
        sectors = subprocess.check_output(cmd + ["-print-size", str(root)], text=True)
        size = int(sectors.strip().splitlines()[-1]) * 2048
        if size > DVD_BYTES and not args.allow_large:
            raise ValueError("Image exceeds single-layer DVD capacity; use --allow-large for larger media")
        # Never overwrite an existing destination; clean partial outputs on failure.
        output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".ogd-", dir=output.parent) as outdir:
            tmp = Path(outdir) / "image.ogd"
            subprocess.run(cmd + ["-o", str(tmp), str(root)], check=True)
            os.link(tmp, output)
    print(f"Created {output} ({output.stat().st_size:,} bytes)")


def play(args):
    root = args.root.resolve(strict=True)
    manifest = read_manifest(root)
    if platform.system() != "Linux" or platform.machine() != "x86_64":
        raise ValueError("This prototype supports Linux x86-64 only")
    if manifest.get("adapter") != "ps2-native-recomp":
        raise ValueError("Unsupported game adapter")
    candidates = [b for b in manifest["builds"] if b["os"] == "linux"
                  and b["architecture"] == "x86_64"]
    if len(candidates) != 1 or candidates[0].get("args") != []:
        raise ValueError("Expected one PS2 Linux build with no extra arguments")
    runner = inside(root, candidates[0]["entrypoint"])
    disc = inside(root, manifest["disc"])
    if not os.access(runner, os.X_OK):
        raise ValueError("Executable is unavailable or media is mounted noexec; use a trusted executable mount")
    if not args.yes:
        print("Game:", repr(manifest["title"]))
        if input("Run executable from this trusted disc? [y/N] ").strip().lower() != "y":
            return
    state_base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    state = state_base / "ogd" / game_id(manifest["id"])
    state.mkdir(parents=True, exist_ok=True)
    subprocess.run([str(runner), "--disc", str(disc), "--window",
                    "--game-dir", str(state.resolve()), "--memcard",
                    str(state.resolve() / "memory.ps2")], cwd=state, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build")
    b.add_argument("--id", required=True)
    b.add_argument("--title", required=True)
    b.add_argument("--runner", type=Path, required=True)
    b.add_argument("--disc", type=Path, required=True)
    b.add_argument("--output", type=Path, required=True)
    b.add_argument("--allow-large", action="store_true")
    for name in ("inspect", "play"):
        p = sub.add_parser(name)
        p.add_argument("root", type=Path)
        if name == "play":
            p.add_argument("--yes", action="store_true", help="explicitly trust and execute this disc")
    args = parser.parse_args()
    try:
        if args.command == "build":
            build(args)
        elif args.command == "inspect":
            print(json.dumps(read_manifest(args.root), indent=2))
        else:
            play(args)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"OGD: {exc}\n")


if __name__ == "__main__":
    main()
