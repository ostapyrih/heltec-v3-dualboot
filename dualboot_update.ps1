# Обгортка для Windows: передає всі аргументи в dualboot_update.py
#   .\dualboot_update.ps1 check
#   .\dualboot_update.ps1 update --flash COM3
#   .\dualboot_update.ps1 flash COM3 rnode
& python (Join-Path $PSScriptRoot "dualboot_update.py") @args
exit $LASTEXITCODE
