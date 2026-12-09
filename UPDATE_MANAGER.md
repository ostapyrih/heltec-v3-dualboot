# Heltec V3 Tripleboot Update Manager

Two scripts to check and update Meshtastic, RNode, MeshCore, and Selector independently.

## Quick Start

```powershell
# Check all for updates
.\dualboot_update.ps1 -Port COM3 -Check

# Update Meshtastic, RNode, and MeshCore only
.\dualboot_update.ps1 -Port COM3 -Update meshtastic,rnode,meshcore

# Update everything (force re-flash)
.\dualboot_update.ps1 -Port COM3 -Update all -Force

# Build all locally (no device needed)
.\dualboot_update.ps1 -Build all
```

## Features

| Feature | Description |
|---------|-------------|
| **Independent checks** | Each component checked separately |
| **Smart updates** | Only flashes components with newer versions |
| **Local builds** | Builds from source if binary missing |
| **GitHub version check** | Fetches latest releases automatically |
| **Partition-aware** | Flashes to correct offsets (0x080000, 0x290000, 0x4A0000, 0x020000) |
| **otadata handling** | Auto-erases otadata after selector update |

## Components

| Component | Partition | Offset | Size | GitHub Repo |
|-----------|-----------|--------|------|-------------|
| **Selector** | `factory` | 0x020000 | 384 KB | official-mesh/dualboot |
| **Meshtastic** | `ota_0` | 0x080000 | 2.0625 MB | meshtastic/firmware |
| **RNode** | `ota_1` | 0x290000 | 2.0625 MB | markqvist/rnode_firmware |
| **MeshCore** | `ota_2` | 0x4A0000 | 2.0625 MB | ripplebiz/MeshCore + `meshcore_dualboot.patch` (local dualboot build) |

## Prerequisites

- Python 3.8+
- PlatformIO (`pip install platformio`)
- esptool.py (`pip install esptool`)
- pyserial (`pip install pyserial`)
- meshtastic-python (`pip install meshtastic`)

## Usage Examples

### Check Only (No Device Required)
```powershell
# Checks local binaries + GitHub releases
.\dualboot_update.ps1 -Check
```

### Check with Device (Reads Current Versions)
```powershell
.\dualboot_update.ps1 -Port COM3 -Check
```

### Update Specific Components
```powershell
# Update only Meshtastic
.\dualboot_update.ps1 -Port COM3 -Update meshtastic

# Update Meshtastic + RNode + MeshCore
.\dualboot_update.ps1 -Port COM3 -Update meshtastic,rnode,meshcore

# Update all four components
.\dualboot_update.ps1 -Port COM3 -Update all
```

### Force Re-flash (Even If Same Version)
```powershell
.\dualboot_update.ps1 -Port COM3 -Update all -Force
```

### Build Locally (No Flashing)
```powershell
# Build all
.\dualboot_update.ps1 -Build all

# Build just RNode
.\dualboot_update.ps1 -Build rnode
```

## How It Works

1. **Version Detection**
   - Meshtastic: Via meshtastic-python serial API
   - RNode: Via KISS `CMD_FW_VERSION` (0x50)
   - Selector: Via serial console output

2. **Latest Version Check**
   - Queries GitHub Releases API for each repo
   - Matches assets for Heltec V3 dualboot

3. **Binary Resolution**
   - Prefers pre-built bins in `bins/`
   - Falls back to PlatformIO build dirs
   - Builds from source if missing

4. **Flashing**
   - Uses esptool.py with correct offsets
   - Verifies binary size fits partition
   - Erases otadata after selector update

## Troubleshooting

### "esptool.py not found"
```powershell
pip install esptool
# Or use PlatformIO's: $env:USERPROFILE\.platformio\packages\tool-esptoolpy\esptool.py
```

### "Port busy" / "Access denied"
- Close other serial monitors (PuTTY, Arduino IDE, meshtastic CLI)
- On Windows: Check Device Manager for COM port conflicts

### "Binary too large"
- Partition sizes are fixed (2.0625 MB for OTA slots)
- Check if you're building wrong variant
- Migrating from dualboot requires one full `erase_flash` + full flash because offsets changed

### Meshtastic version shows "unknown"
- Requires `meshtastic-python` package
- Device must be running Meshtastic (not RNode)

### RNode version shows "unknown"
- Device must be running RNode
- KISS protocol over serial at 115200 8N1

## Manual Flash Commands (If Script Fails)

```bash
# Full flash (all partitions)
esptool.py --chip esp32s3 --port COM3 --baud 921600 \
  --before default_reset --after hard_reset \
  write_flash -z --flash_mode dio --flash_size 8MB \
  0x000000 bins/bootloader.bin \
  0x008000 bins/partitions.bin \
  0x012000 bins/nvs_rnode.bin \
  0x020000 bins/selector.bin \
  0x080000 bins/meshtastic-*.bin \
  0x290000 bins/rnode-*.bin \
  0x4A0000 bins/meshcore-*.bin

# Single slot (Meshtastic only)
esptool.py --chip esp32s3 --port COM3 --baud 921600 \
  write_flash -z --flash_mode dio --flash_size 8MB \
  0x080000 bins/meshtastic-new.bin

# Single slot (RNode only)
esptool.py --chip esp32s3 --port COM3 --baud 921600 \
  write_flash -z --flash_mode dio --flash_size 8MB \
  0x290000 bins/rnode-new.bin

# Single slot (MeshCore only; existing triple-boot partition table required)
esptool.py --chip esp32s3 --port COM3 --baud 921600 \
  write_flash -z --flash_mode dio --flash_size 8MB \
  0x4A0000 bins/meshcore-new.bin
```

## Files

| File | Purpose |
|------|---------|
| `dualboot_update.py` | Main Python script |
| `dualboot_update.ps1` | PowerShell wrapper |
| `bins/` | Pre-built binaries (auto-detected) |