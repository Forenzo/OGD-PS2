#!/usr/bin/env python3
# SPDX-License-Identifier: Zlib
"""OGD 0.1 PS2 adapter: package existing native builds, inspect, or play."""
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
PC_TYPES = {
    "default": {"label": "Default", "architecture": "x86_64",
                "status": "upstream", "graphics": "Vulkan"},
    "imac5-1": {"label": "Apple iMac (20-inch, Late 2006) — iMac5,1",
                "architecture": "x86_64", "cpu": "Core 2 Duo",
                "compiler_target": "core2", "gpu": "ATI Radeon X1600",
                "graphics": "OpenGL 2.1 (planned)", "os": "Q4OS Linux",
                "status": "planned",
                "recommended_video_defaults": {"resolution_scale": 1,
                    "enhancements": "original"},
                "video_settings_policy": "user-configurable; renderer capabilities only"},
}


def select_pc():
    print("PC type:")
    for n, profile in enumerate(PC_TYPES.values(), 1):
        print(f"  {n}. {profile['label']}")
    choice = input("Select PC type [1]: ").strip() or "1"
    if choice not in ("1", "2"):
        raise ValueError("Select 1 or 2")
    return tuple(PC_TYPES)[int(choice) - 1]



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


def runner_target(runner):
    with runner.open("rb") as f:
        hdr = f.read(20)
    if len(hdr) == 20 and hdr[:6] == b"\x7fELF\x02\x01" and int.from_bytes(hdr[18:20], "little") == 62:
        return "linux", "x86_64"
    elif len(hdr) == 20 and hdr[:4] == b"\xcf\xfa\xed\xfe" and int.from_bytes(hdr[4:8], "little") == 0x0100000c and int.from_bytes(hdr[12:16], "little") == 2:
        return "macos", "arm64"
    else:
        raise ValueError("Expected Linux x86-64 ELF or Apple Silicon Mach-O executable")


def build(args):
    target = args.pc_type or (select_pc() if args.choose_pc else 'default')
    if PC_TYPES[target]['status'] != 'upstream':
        raise ValueError('iMac5,1 target selected: legacy renderer and CPU build are not implemented yet; no image created')
    gid = game_id(args.id)
    if not args.title.strip():
        raise ValueError("Title cannot be empty")
    output = args.output.resolve()
    if output.suffix.lower() != ".ogd" or output.exists():
        raise ValueError("Output must be a new .ogd file")
    disc = args.disc.resolve(strict=True)
    if not disc.is_file():
        raise ValueError("Disc must be a file")
    runners = {}
    for path in args.runner:
        runner = path.resolve(strict=True)
        if not runner.is_file():
            raise ValueError("Runner must be a file")
        key = runner_target(runner)
        if key in runners:
            raise ValueError(f"Duplicate runner target: {key}")
        runners[key] = runner
    if not shutil.which("xorriso"):
        raise ValueError("Install xorriso first")
    with tempfile.TemporaryDirectory(prefix="ogd-") as temp:
        root = Path(temp)
        (root / "bin").mkdir()
        (root / "data").mkdir()
        builds = []
        for (target_os, arch), runner in sorted(runners.items()):
            entry = Path("bin") / f"{target_os}-{arch}" / "ps2run"
            dest = root / entry
            dest.parent.mkdir()
            shutil.copyfile(runner, dest)
            dest.chmod(0o755)
            builds.append({"os": target_os, "architecture": arch,
                           "entrypoint": entry.as_posix(), "args": []})
        # Keep the original ISO intact; do not extract or alter game sectors.
        disc_name = "disc.iso"
        if args.compression == "zso":
            if not args.zso_runner:
                raise ValueError("Confirm all runners were built with ZSO support using --zso-runner")
            if not shutil.which("maxcso"):
                raise ValueError("Install maxcso to create ZSO images")
            if not disc.stat().st_size or disc.stat().st_size % 2048:
                raise ValueError("ZSO requires a nonempty 2048-byte-sector ISO")
            disc_name = "disc.zso"
            subprocess.run(["maxcso", "--format=zso", "--block=2048",
                            "-o", str(root / "data" / disc_name), str(disc)], check=True)
            with (root / "data" / disc_name).open("rb") as f:
                import struct
                magic, header, size, block, version, align = struct.unpack("<4sIQIBB2x", f.read(24))
            if (magic, header, size, block, version) != (b"ZISO", 24, disc.stat().st_size, 2048, 1) or align > 8:
                raise ValueError("Compressor returned an unsupported ZSO header")
        else:
            shutil.copyfile(disc, root / "data" / disc_name)
        manifest = {"format": "OGD", "version": "0.1", "id": gid,
                    "title": args.title, "adapter": "ps2-native-recomp",
                    "disc": "data/" + disc_name, "compression": args.compression, "pc_type": target, "launcher": "Play",
                    "builds": builds}
        (root / "game.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        repo = Path(__file__).resolve().parents[2]
        # Bundle the same player implementation so no OGD installation is needed.
        shutil.copyfile(Path(__file__).resolve(), root / "ogd.py")
        launcher = root / "Play"
        launcher.write_text('#!/bin/sh\nset -eu\nROOT=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)\nexec python3 "$ROOT/ogd.py" play "$ROOT" --yes\n', encoding="utf-8")
        launcher.chmod(0o755)
        shutil.copyfile(repo / "branding/ogd-animated.svg", root / "ogd.svg")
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
    host_os = {"Linux": "linux", "Darwin": "macos"}.get(platform.system())
    host_arch = platform.machine()
    if (host_os, host_arch) not in (("linux", "x86_64"), ("macos", "arm64")):
        raise ValueError("This prototype supports Linux x86-64 and macOS arm64")
    if manifest.get("adapter") != "ps2-native-recomp":
        raise ValueError("Unsupported game adapter")
    candidates = [b for b in manifest["builds"] if b["os"] == host_os
                  and b["architecture"] == host_arch]
    if len(candidates) != 1 or candidates[0].get("args") != []:
        raise ValueError("Expected one compatible PS2 build with no extra arguments")
    runner = inside(root, candidates[0]["entrypoint"])
    disc = inside(root, manifest["disc"])
    if not os.access(runner, os.X_OK):
        raise ValueError("Executable is unavailable or media is mounted noexec; use a trusted executable mount")
    if not args.yes:
        print("Game:", repr(manifest["title"]))
        if input("Run executable from this trusted disc? [y/N] ").strip().lower() != "y":
            return
    state_base = (Path.home() / "Library/Application Support" if host_os == "macos"
                  else Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share"))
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
    b.add_argument("--runner", type=Path, required=True, action="append",
                   help="native game runner; repeat for each OS/architecture")
    b.add_argument("--disc", type=Path, required=True)
    b.add_argument("--output", type=Path, required=True)
    b.add_argument("--allow-large", action="store_true")
    b.add_argument("--compression", choices=("none", "zso"), default="none")
    b.add_argument("--zso-runner", action="store_true", help="confirm all runners were built from the ZSO-enabled source")
    target = b.add_mutually_exclusive_group()
    target.add_argument("--pc-type", choices=tuple(PC_TYPES))
    target.add_argument("--choose-pc", action="store_true", help="show interactive PC type menu")
    sub.add_parser("pc-types", help="list target PC profiles")
    for name in ("inspect", "play"):
        p = sub.add_parser(name)
        p.add_argument("root", type=Path)
        if name == "play":
            p.add_argument("--yes", action="store_true", help="explicitly trust and execute this disc")
    args = parser.parse_args()
    try:
        if args.command == "pc-types":
            print(json.dumps(PC_TYPES, indent=2))
        elif args.command == "build":
            build(args)
        elif args.command == "inspect":
            print(json.dumps(read_manifest(args.root), indent=2))
        else:
            play(args)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"OGD: {exc}\n")


if __name__ == "__main__":
    main()
