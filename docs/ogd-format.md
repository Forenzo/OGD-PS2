# Open Game Disc 0.1 — draft

OGD is a media-independent convention for distributing native games offline. Its primary intended publishing use is original indie and homebrew games, including freely licensed games and other content the publisher has the right to distribute. Console recompilation is an optional adapter, not a requirement of the format; personal preservation using lawful user-supplied dumps is distinct from public game distribution.
Version 0.1 experimentally targets Linux x86-64 and macOS arm64 on mounted read-only media. Windows and bootable media remain future work.

An .ogd file is an ISO 9660 image with Rock Ridge extensions; burn it as an
image, not as a file on another data disc. A mounted image or directory has
a UTF-8 JSON manifest named game.json at its root.

Required manifest fields: format ("OGD"), version ("0.1"), id (ASCII letters,
digits, hyphens and underscores; stable per game), title, and builds (array).
Each build has os, architecture, entrypoint (relative path), and args
(array of literal strings). For this prototype an optional disc field
identifies the original PS2 image relative to the root. Paths must stay
inside the media root; no traversal or external symlinks. No shell evaluation.

For the PS2 adapter, the player runs the native executable with the original
disc image via --disc, --window and an explicit writable --game-dir and
--memcard. Those runtime options are adapter-specific, not a universal OGD ABI.
Use a writable per-game data directory on the host. Do not write to the disc.
An executable may require compatible host libraries and GPU support.
The initial format does not guarantee portability or eliminate runtime
translation, and runtime cache/toolchain requirements still need validation.

Never auto-execute inserted media: identify the manifest and ask the user
to launch. A manifest is not a security sandbox or a signature.
No elevated privileges should be required for gameplay.

Single-layer DVD capacity is approximately 4.7 billion bytes; large games
plus runtime may require larger media. Game content is supplied by the
user; the project does not distribute commercial game images.

## PC type profiles

Use `python3 tools/ogd/ogd.py pc-types` to list profiles, or append `--choose-pc` to the build command for an interactive menu. `--pc-type default` preserves the upstream build requirements. `--pc-type imac5-1` selects Apple iMac (20-inch, Late 2006), Core 2 Duo, Radeon X1600 and Q4OS. The latter is a reserved target: the exporter refuses to create a falsely labelled legacy image until the CPU build and graphics backend are implemented. The optional manifest field `pc_type` records the selected build profile; absent means default. It is not a compatibility guarantee.

PC profiles select compatibility targets, not graphics quality ceilings. Native resolution and original visual settings are recommended starting points for the iMac, not forced limits. Preserve upstream user controls for resolution, filtering, widescreen, patches and enhancements wherever the selected renderer implements them. Unsupported features must be distinguished from untested or potentially slow features. Benchmark optional enhancements on the actual hardware before imposing any restrictions. These are design requirements; the legacy renderer is not implemented yet.

## Playing directly from the disc

New OGD-PS2 images include a root-level executable `Play` launcher, the bundled Python player, and OGD artwork. No separate OGD Player installation is required. The prototype needs Python 3.9+ and the upstream runtime dependencies on a compatible Linux host. Open the mounted disc and explicitly run `Play` only if you trust its contents. From a terminal in the mounted directory, use `./Play`.

If the disc does not mount, mount it using the desktop file manager or the distribution's normal removable-media tools. If execution fails, check the mount options (for example, `findmnt -T /path/to/disc`). Optical media are read-only: executable permissions are set by the creator, not by chmod after burning. If mounted noexec, use an administrator-approved executable mount for that trusted disc, or copy its contents to a local directory where execution is permitted and enable the launcher and runner with `chmod +x Play bin/*/ps2run`. Do not change global removable-media security policy. Do not run games as root.

The optional manifest field `launcher` identifies the bundled entry point. A graphical launcher and automatic disc detection are future features. Bundled launcher playback has not yet been tested on physical media.

## Personal use and game ownership

OGD-PS2 is intended for personal use with your own lawfully obtained PS2 discs and personally made dumps, where permitted by applicable law. No copyrighted third-party game media is included: the project supplies tools, not game ISOs, ROMs, proprietary BIOS images, game assets or precompiled commercial games. Do not upload or redistribute generated game discs containing copyrighted material without the necessary rights. The software licences do not grant rights to third-party game content.

## Portable playback

OGD aims to support installation-free, offline playback from physical media on compatible Windows and Linux PCs, with bundled launchers and shared game data. Play should run directly from the disc; local installation and optional asset caching must be separate, explicit choices. Saves, settings and necessary runtime data may be written to user-accessible storage.

Normal playback should not require administrator privileges or system-wide installation, provided the host already permits execution and meets the runtime requirements. OGD is not intended to bypass application allowlists, removable-media restrictions, workplace policies or other security controls. Use only on computers where you have permission to run the software. Windows OGD packaging and AutoPlay remain planned; the experimental branch supports Linux x86-64 and macOS arm64 runners.


## ZSO compression (experimental)

The `feature/ogd-zso` branch adds optional ZSO (ZISO v1, 2048-byte sectors, LZ4 blocks) inside ordinary ISO 9660 OGD media. Build the runner from this branch first; on the creator host install maxcso, then append `--compression zso --zso-runner` to the OGD build command. `--compression none` remains the default. The `compression` manifest field records the selected codec; absent means uncompressed. The native disc reader detects ZISO by its magic and reads individual sectors on demand without extracting the original ISO. Only the creation host needs maxcso. The reader is currently a bounded original LZ4 block decoder, not a bundled external library. A standalone synthetic test is in `tests/ogd_zso.cpp`. Full runtime builds, interoperability with maxcso output, physical DVD performance and iMac playback remain unverified. The iMac target is still blocked until its renderer is implemented.

## Multiplatform images (experimental)

Repeat `--runner` for each separately compiled native executable of the same game and disc revision. The creator detects Linux x86-64 ELF and macOS arm64 Mach-O headers, rejects duplicate platform targets, and stores each runner under `bin/<os>-<architecture>/ps2run`. One shared ISO or ZSO is stored in `data/`. The bundled player selects the matching manifest build at launch. For example:

```bash
python3 tools/ogd/ogd.py build --id mygame --title "My Game" \\
  --runner /path/to/linux/ps2run --runner /path/to/macos/ps2run \\
  --disc /path/to/game.iso --compression zso --zso-runner \\
  --output mygame.ogd
```

Both runners must be built with ZSO support when compression is selected. Header detection does not prove runtime compatibility or that both runners were built for the same game; the creator must supply matching builds. Python 3.9+ and compatible runtime libraries are still required on the playback host. Portable dependency bundling, macOS signing and Finder integration, and actual multiplatform playback remain untested or unimplemented. The legacy iMac profile remains reserved pending its renderer.
