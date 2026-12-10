# Heltec V3 Multiboot

[🇺🇦 Українською](README.uk.md)

A boot menu for **Heltec WiFi LoRa 32 V3** (ESP32-S3, 8 MB flash) that holds several LoRa mesh firmwares side by side. Currently:

- **[Meshtastic](https://meshtastic.org)** `2.7.26`
- **[RNode](https://github.com/markqvist/RNode_Firmware)** `1.86` for [Reticulum](https://reticulum.network)
- **[MeshCore](https://github.com/meshcore-dev/MeshCore)** `1.19.0` (companion, BLE)

On power-up a small boot menu lets you pick which one runs. Each firmware keeps its own settings, keys and Bluetooth identity, so switching doesn't wipe anything.

## ⚡ Flash from the browser

**👉 [ostapyrih.github.io/heltec-v3-multiboot](https://ostapyrih.github.io/heltec-v3-multiboot/)**

Chrome or Edge on a computer, a USB data cable, one click. The page also provisions RNode for you (see [below](#rnode-provisioning)).

If the board doesn't show up in the port list, install the [CP210x driver](https://www.silabs.com/developers/usb-to-uart-bridge-vcp-drivers). If flashing won't start, hold `PRG`, press `RST`, release `PRG` and try again.

## Using it

| | |
|---|---|
| **Boot menu** | Short press `PRG` moves to the next item, long press starts it. With no input the last firmware starts after 5 s. Items: Meshtastic, RNode, MeshCore, Power Off. |
| **Back to the menu** | Press and release `RST`, then right away hold `PRG` for about a second. |
| **Meshtastic** | Meshtastic app (Android, iOS, [web](https://client.meshtastic.org)) over Bluetooth or USB. |
| **RNode** | Over USB with Reticulum / NomadNet / MeshChat, or over Bluetooth with Sideband. To pair Bluetooth hold `PRG` for 5–10 s; a short press (< 0.7 s) toggles Bluetooth, 0.7–5 s puts it to deep sleep. |
| **MeshCore** | MeshCore app over Bluetooth, the device is named `MC_…`. |

Each firmware has its own Bluetooth MAC address (Meshtastic: factory, RNode: +1, MeshCore: +2), so the phone treats them as three separate devices and keeps the pairing for each.

## RNode provisioning

A stock RNode needs two more steps after flashing: provisioning the EEPROM (`rnodeconf --rom`) and setting the firmware hash (`rnodeconf --firmware-hash`). Without them it reports itself as unprovisioned.

In this build RNode stores its EEPROM as raw bytes in its own `nvs_rnode` partition, so both steps are done **while flashing**: the web flasher and the scripts generate the EEPROM (Heltec LoRa32 v3, your band, random serial, hash of the exact RNode image) and write it to `0x012000`. Nothing extra to run.

- To re-provision an already flashed board: web flasher → “RNode provisioning only”, or `python3 multiboot_update.py provision-rnode <port> --band 868`. This resets RNode settings only.
- To check: pick RNode in the menu and run `rnodeconf <port> -i`.
- The EEPROM isn't signed with a vendor key, so `rnodeconf` reports the device signature as unverified. That's expected for self-built RNodes and doesn't affect operation.

Generator: [`tools/rnode_eeprom.py`](tools/rnode_eeprom.py) (and the same logic in [`site/rnode-eeprom.js`](site/rnode-eeprom.js)).

## Flashing from the command line

```sh
pip install esptool
./flash_heltec_v3.sh                          # finds the port itself
./flash_heltec_v3.sh /dev/cu.usbserial-0001   # or pass it explicitly
RNODE_BAND=433 ./flash_heltec_v3.sh           # 433 MHz board
```
Windows: `.\flash_heltec_v3.ps1 -Port COM3` (add `-Band 433` for a 433 MHz board).

This is a **full install**: it erases the whole flash first. To update firmwares without losing settings use the web flasher's “Update” mode or `multiboot_update.py flash` (see [UPDATE_MANAGER.md](UPDATE_MANAGER.md)).

## Flash layout (8 MB, DIO)

| Address | Partition | Contents |
|---------|-----------|----------|
| `0x000000` | `bootloader` | ESP32-S3 bootloader |
| `0x008000` | `partitions` | Partition table |
| `0x009000` | `nvs` | Meshtastic NVS |
| `0x00D000` | `nvs_sel` | Last menu selection |
| `0x010000` | `otadata` | Active boot slot |
| `0x012000` | `nvs_rnode` | RNode EEPROM / config |
| `0x020000` | `factory` | Boot menu ([official-mesh/dualboot](https://github.com/official-mesh/dualboot)) |
| `0x080000` | `ota_0` (2.06 MiB) | Meshtastic |
| `0x290000` | `ota_1` (2.06 MiB) | RNode |
| `0x4A0000` | `ota_2` (2.06 MiB) | MeshCore |
| `0x6B0000` | `spiffs` (1 MiB) | Meshtastic LittleFS |
| `0x7B0000` | `mc_spiffs` (256 KiB) | MeshCore SPIFFS |
| `0x7F0000` | `coredump` | Crash dumps |

Moving to this layout from any other firmware needs one full install (erase + flash).

## What's changed in each firmware

| Firmware | Changes | Patch |
|----------|---------|-------|
| Boot menu | Heltec V3 support, 3 slots, Power Off item, 8 MB partition table | [`patches/selector.patch`](patches/selector.patch) |
| Meshtastic | Return-to-menu hook, `heltec-v3-dualboot` build env, DIO flash mode (QIO builds can't read their settings back under the DIO bootloader) | [`patches/meshtastic.patch`](patches/meshtastic.patch) |
| RNode | EEPROM in `nvs_rnode`, BLE MAC +1, return-to-menu hook, console mode off (it would format Meshtastic's filesystem) | [`patches/rnode.patch`](patches/rnode.patch) |
| MeshCore | Own `mc_spiffs` partition, keeps shared NVS on format, BLE MAC +2, `MC_` BLE name prefix, return-to-menu hook, DIO flash mode | [`patches/meshcore.patch`](patches/meshcore.patch) |

## Building and updating

Upstream projects don't publish builds for this layout, so [`multiboot_update.py`](multiboot_update.py) checks for new releases, fetches the source, applies the patches, builds with PlatformIO and flashes only the changed slots:

```sh
python3 multiboot_update.py check
python3 multiboot_update.py update --flash /dev/cu.usbserial-0001
```
Details in [UPDATE_MANAGER.md](UPDATE_MANAGER.md).

Upstream sources and the exact commits the patches apply to:

| Build folder | Upstream | Ref |
|--------|----------|-----|
| `.build/dualboot` | [official-mesh/dualboot](https://github.com/official-mesh/dualboot) (`rc4`) | `be701a6b4cc95adcf2afd22ccd541fc3f9fb5784` |
| `.build/meshtastic` | [meshtastic/firmware](https://github.com/meshtastic/firmware) | `v2.7.26.54e0d8d` |
| `.build/rnode` | [markqvist/RNode_Firmware](https://github.com/markqvist/RNode_Firmware) | `1.86` |
| `.build/meshcore` | [meshcore-dev/MeshCore](https://github.com/meshcore-dev/MeshCore) | `companion-v1.19.0` |

## Repository layout

```
bins/                 prebuilt images (paths and versions in versions.json)
patches/              our changes to each upstream project
site/                 web flasher (deployed to GitHub Pages by .github/workflows/pages.yml)
tools/rnode_eeprom.py RNode EEPROM generator
multiboot_update.py    build / update / flash tool
flash_heltec_v3.sh / .ps1   full install from the command line
```

## Licenses

This is an unofficial build. The images in `bins/` are built from:
[Meshtastic](https://github.com/meshtastic/firmware) (GPL-3.0),
[RNode_Firmware](https://github.com/markqvist/RNode_Firmware) (GPL-3.0),
[MeshCore](https://github.com/meshcore-dev/MeshCore) (MIT),
[official-mesh/dualboot](https://github.com/official-mesh/dualboot) (AGPL-3.0).
The corresponding source is the upstream commit listed above plus the patch in this repository.
The web flasher uses [esptool-js](https://github.com/espressif/esptool-js) (Apache-2.0).

The boot menu and slot switching are based on [official-mesh/dualboot](https://github.com/official-mesh/dualboot); that is where names like `MeshDualbootHook.h`, `MDB_DUALBOOT` and the `*_dualboot` build envs come from.
