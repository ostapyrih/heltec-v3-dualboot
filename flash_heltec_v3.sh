#!/usr/bin/env bash
# Повна прошивка Heltec V3 Tripleboot (macOS / Linux).
# Використання: ./flash_heltec_v3.sh [порт] [baud]
# Потрібен esptool: pip install esptool
set -euo pipefail
cd "$(dirname "$0")"

PORT="${1:-}"
BAUD="${2:-460800}"
if [ -z "$PORT" ]; then
  PORT=$(ls /dev/cu.usbserial-* /dev/cu.SLAB_USBtoUART* /dev/ttyUSB* 2>/dev/null | head -1 || true)
fi
if [ -z "$PORT" ]; then
  echo "Порт не знайдено. Підключи плату або передай порт: ./flash_heltec_v3.sh /dev/cu.usbserial-0001" >&2
  exit 1
fi

if command -v esptool.py >/dev/null 2>&1; then ESPTOOL=esptool.py
elif command -v esptool >/dev/null 2>&1; then ESPTOOL=esptool
else ESPTOOL="python3 -m esptool"; fi

echo "Порт: $PORT"
echo "Стираю flash..."
$ESPTOOL --chip esp32s3 --port "$PORT" --baud "$BAUD" erase_flash

echo "Прошиваю Selector + Meshtastic 2.7.26 + RNode 1.86 + MeshCore 1.19.0..."
$ESPTOOL --chip esp32s3 --port "$PORT" --baud "$BAUD" --before default_reset --after hard_reset \
  write_flash -z --flash_mode dio --flash_freq 80m --flash_size 8MB \
  0x000000 bins/bootloader.bin \
  0x008000 bins/partitions.bin \
  0x012000 bins/nvs_rnode.bin \
  0x020000 bins/selector.bin \
  0x080000 bins/meshtastic-2.7.26.54e0d8d.bin \
  0x290000 bins/rnode-1.86.bin \
  0x4A0000 bins/meshcore-1.19.0-heltec-v3-dualboot.bin

echo "Готово!"
