# Open Game Disc 0.1 — draft

OGD is a media-independent convention for distributing native games offline.
Version 0.1 targets Linux x86-64 on mounted read-only media. Other platforms
and bootable media are future work.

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
