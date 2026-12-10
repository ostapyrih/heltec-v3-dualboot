# Використання: .\flash_heltec_v3.ps1 -Port COM3 [-Band 433]
param(
    [string]$Port = "COM3",
    [int]$Baud = 460800,
    [ValidateSet("868", "915", "433")][string]$Band = "868"
)

$ErrorActionPreference = "Stop"
$esptool = "$env:USERPROFILE\.platformio\packages\tool-esptoolpy\esptool.py"
if (Test-Path $esptool) { $esp = @($esptool) } else { $esp = @("-m", "esptool") }  # інакше: pip install esptool

$bins = Join-Path $PSScriptRoot "bins"
# Шляхи до bin беруться з versions.json (його оновлює multiboot_update.py)
$v = Get-Content (Join-Path $PSScriptRoot "versions.json") -Raw | ConvertFrom-Json
function Bin($name) { Join-Path $PSScriptRoot $v.$name.bin }

# EEPROM RNode: провіжинінг + firmware hash (див. tools/rnode_eeprom.py)
$nvsRnode = Join-Path ([IO.Path]::GetTempPath()) "nvs_rnode.bin"
python (Join-Path $PSScriptRoot "tools\rnode_eeprom.py") --fw (Bin "rnode") --band $Band -o $nvsRnode
if ($LASTEXITCODE -ne 0) { exit 1 }

Write-Host "Erasing flash on $Port..." -ForegroundColor Yellow
python @esp --chip esp32s3 --port $Port --baud $Baud erase_flash

Write-Host "Flashing Heltec V3 Multiboot: meshtastic $($v.meshtastic.version), rnode $($v.rnode.version), meshcore $($v.meshcore.version)..." -ForegroundColor Cyan
python @esp --chip esp32s3 --port $Port --baud $Baud --before default_reset --after hard_reset write_flash -z --flash_mode dio --flash_freq 80m --flash_size 8MB `
  0x000000 (Join-Path $bins "bootloader.bin") `
  0x008000 (Join-Path $bins "partitions.bin") `
  0x012000 $nvsRnode `
  0x020000 (Bin "selector") `
  0x080000 (Bin "meshtastic") `
  0x290000 (Bin "rnode") `
  0x4A0000 (Bin "meshcore")

Write-Host "Done!" -ForegroundColor Green
