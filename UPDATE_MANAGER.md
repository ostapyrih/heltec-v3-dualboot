# Updating firmwares (`multiboot_update.py`)

Upstream projects don't publish builds for this partition layout, so the script
**builds new versions itself** from source with our patches:

1. checks GitHub for a new release;
2. fetches that tag into `.build/<name>` (not committed);
3. applies the patch from `patches/` (return-to-menu hook, partition table, etc.);
4. builds with PlatformIO;
5. puts the image into `bins/` (the old one is removed, it stays in git history) and records the version in `versions.json`;
6. optionally flashes **only the updated slots**. Settings, keys and data are not touched.

## Commands
```sh
python3 multiboot_update.py check                  # what has a new release
python3 multiboot_update.py check --beta           # include Meshtastic beta releases (2.8.x)
python3 multiboot_update.py update                 # build everything that changed
python3 multiboot_update.py update meshtastic rnode
python3 multiboot_update.py update --flash /dev/cu.usbserial-0001   # build and flash right away
python3 multiboot_update.py flash /dev/cu.usbserial-0001 meshcore   # flash a slot from bins/
python3 multiboot_update.py provision-rnode /dev/cu.usbserial-0001 --band 868   # RNode EEPROM
```
On Windows use the wrapper: `.\multiboot_update.ps1 check`, `.\multiboot_update.ps1 update --flash COM3`.

Commit the result so other machines (and the web flasher) get the same images:
```sh
git add -A && git commit -m "Update firmwares" && git push
```
Pushing changes to `bins/` or `versions.json` redeploys the web flasher automatically.

## Version sources
| Component | Upstream | What counts as a new version | Patch | Slot |
|-----------|----------|------------------------------|-------|------|
| Selector | `official-mesh/dualboot` | new commit on branch `rc4` | `patches/selector.patch` | `factory` `0x020000` |
| Meshtastic | `meshtastic/firmware` | stable release `vX.Y.Z.hash` (with `--beta` also betas) | `patches/meshtastic.patch` | `ota_0` `0x080000` |
| RNode | `markqvist/RNode_Firmware` | release `X.YY` | `patches/rnode.patch` | `ota_1` `0x290000` |
| MeshCore | `meshcore-dev/MeshCore` | release `companion-vX.Y.Z` | `patches/meshcore.patch` | `ota_2` `0x4A0000` |

Meshtastic, RNode and MeshCore take the `MeshDualbootHook.h` hook and the partition table from `.build/dualboot`.
The script prepares it automatically from the selector commit recorded in `versions.json`.

RNode firmware-hash validation is disabled in our build, so updating RNode doesn't require re-provisioning.

## Requirements
- Python 3.8+, git
- PlatformIO: `pip install platformio`
- esptool (flashing only): `pip install esptool`

The first build of each firmware downloads toolchains and takes 10+ minutes, later builds are faster.
The script uses the GitHub API without a token (60 requests per hour). If you hit the limit, set `GITHUB_TOKEN`.

## If a patch doesn't apply
Upstream changed exactly the lines we modify. The script stops that component and tells you what to do:
```sh
cd .build/<name>          # new version's source with the patch partly applied
# resolve the conflicts by hand, check: pio run -e <env>
git add -A && git diff --cached HEAD > ../../patches/<name>.patch
python3 multiboot_update.py update <name>
```

## Meshtastic beta
`--beta` picks alpha/beta releases (currently 2.8.x). The settings format may change between major versions.
If something breaks after flashing, take the previous image from git history and flash it with `flash`.
