<#
.SYNOPSIS
    Heltec V3 Dualboot Update Manager - PowerShell wrapper

.DESCRIPTION
    Checks and updates Meshtastic, RNode, MeshCore, and Selector firmwares independently.

.PARAMETER Port
    Serial port (e.g. COM3)

.PARAMETER Baud
    Baud rate for flashing (default 921600)

.PARAMETER Check
    Only check for updates, don't flash

.PARAMETER Update
    Components to update: meshtastic, rnode, meshcore, selector, or all

.PARAMETER Force
    Force re-flash even if versions match

.PARAMETER Build
    Build components locally instead of flashing

.EXAMPLE
    .\dualboot_update.ps1 -Port COM3 -Check

.EXAMPLE
    .\dualboot_update.ps1 -Port COM3 -Update meshtastic,rnode,meshcore

.EXAMPLE
    .\dualboot_update.ps1 -Port COM3 -Update all -Force

.EXAMPLE
    .\dualboot_update.ps1 -Build all
#>

param(
    [string]$Port = "COM3",
    [int]$Baud = 921600,
    [switch]$Check,
    [string[]]$Update,
    [switch]$Force,
    [string[]]$Build,
    [switch]$NoOtadataErase
)

$scriptPath = Join-Path $PSScriptRoot "dualboot_update.py"
$python = "python"

$args = @()

if ($Port) { $args += "--port", $Port }
if ($Baud) { $args += "--baud", $Baud }
if ($Check) { $args += "--check" }
if ($Update) { $args += "--update", $Update }
if ($Force) { $args += "--force" }
if ($Build) { $args += "--build", $Build }
if ($NoOtadataErase) { $args += "--no-otadata-erase" }

if ($args.Count -eq 0) {
    Write-Host "No action specified. Use -Check, -Update, or -Build" -ForegroundColor Yellow
    exit 1
}

Write-Host "Running: $python $scriptPath $args" -ForegroundColor Cyan
& $python $scriptPath @args
exit $LASTEXITCODE