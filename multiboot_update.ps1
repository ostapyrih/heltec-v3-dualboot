# Обгортка для Windows: передає всі аргументи в multiboot_update.py
#   .\multiboot_update.ps1 check
#   .\multiboot_update.ps1 update --flash COM3
#   .\multiboot_update.ps1 flash COM3 rnode
& python (Join-Path $PSScriptRoot "multiboot_update.py") @args
exit $LASTEXITCODE
