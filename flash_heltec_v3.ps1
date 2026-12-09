param(
    [string]$Port = "COM3",
    [int]$Baud = 460800
)

$ErrorActionPreference = "Stop"
$esptool = "$env:USERPROFILE\.platformio\packages\tool-esptoolpy\esptool.py"
if (-not (Test-Path $esptool)) {
    Write-Error "esptool.py not found at $esptool"
}

$bins = Join-Path $PSScriptRoot "bins"

Write-Host "Erasing flash on $Port..." -ForegroundColor Yellow
python $esptool --chip esp32s3 --port $Port --baud $Baud erase_flash

Write-Host "Flashing Heltec V3 Tripleboot (Selector + Meshtastic 2.7.26.54e0d8d + RNode 1.86 + MeshCore 1.19.0)..." -ForegroundColor Cyan
python $esptool --chip esp32s3 --port $Port --baud $Baud --before default_reset --after hard_reset write_flash -z --flash_mode dio --flash_freq 80m --flash_size 8MB `
  0x000000 (Join-Path $bins "bootloader.bin") `
  0x008000 (Join-Path $bins "partitions.bin") `
  0x012000 (Join-Path $bins "nvs_rnode.bin") `
  0x020000 (Join-Path $bins "selector.bin") `
  0x080000 (Join-Path $bins "meshtastic-2.7.26.54e0d8d.bin") `
  0x290000 (Join-Path $bins "rnode-1.86.bin") `
  0x4A0000 (Join-Path $bins "meshcore-1.19.0-heltec-v3-dualboot.bin")

Write-Host "Done!" -ForegroundColor Green
