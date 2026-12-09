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
# Шляхи до bin беруться з versions.json (його оновлює dualboot_update.py)
$v = Get-Content (Join-Path $PSScriptRoot "versions.json") -Raw | ConvertFrom-Json
function Bin($name) { Join-Path $PSScriptRoot $v.$name.bin }

Write-Host "Erasing flash on $Port..." -ForegroundColor Yellow
python $esptool --chip esp32s3 --port $Port --baud $Baud erase_flash

Write-Host "Flashing Heltec V3 Tripleboot: meshtastic $($v.meshtastic.version), rnode $($v.rnode.version), meshcore $($v.meshcore.version)..." -ForegroundColor Cyan
python $esptool --chip esp32s3 --port $Port --baud $Baud --before default_reset --after hard_reset write_flash -z --flash_mode dio --flash_freq 80m --flash_size 8MB `
  0x000000 (Join-Path $bins "bootloader.bin") `
  0x008000 (Join-Path $bins "partitions.bin") `
  0x012000 (Join-Path $bins "nvs_rnode.bin") `
  0x020000 (Bin "selector") `
  0x080000 (Bin "meshtastic") `
  0x290000 (Bin "rnode") `
  0x4A0000 (Bin "meshcore")

Write-Host "Done!" -ForegroundColor Green
