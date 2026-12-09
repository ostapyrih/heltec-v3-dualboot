#!/usr/bin/env bash
# Повна прошивка Heltec V3 Tripleboot (macOS / Linux).
# Використання: ./flash_heltec_v3.sh [порт] [baud]
#   RNODE_BAND=433 ./flash_heltec_v3.sh   — для 433 МГц плати (за замовчуванням 868/915)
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

# Шляхи до bin беруться з versions.json (його оновлює dualboot_update.py)
bin() { python3 -c "import json,sys; print(json.load(open('versions.json'))[sys.argv[1]]['bin'])" "$1"; }
SELECTOR=$(bin selector); MESHTASTIC=$(bin meshtastic); RNODE=$(bin rnode); MESHCORE=$(bin meshcore)

# EEPROM RNode: провіжинінг + firmware hash (див. tools/rnode_eeprom.py)
NVS_RNODE=$(mktemp -t nvs_rnode.XXXXXX)
trap 'rm -f "$NVS_RNODE"' EXIT
python3 tools/rnode_eeprom.py --fw "$RNODE" --band "${RNODE_BAND:-868}" -o "$NVS_RNODE"

echo "Порт: $PORT"
echo "Стираю flash..."
$ESPTOOL --chip esp32s3 --port "$PORT" --baud "$BAUD" erase_flash

echo "Прошиваю $SELECTOR, $MESHTASTIC, $RNODE, $MESHCORE..."
$ESPTOOL --chip esp32s3 --port "$PORT" --baud "$BAUD" --before default_reset --after hard_reset \
  write_flash -z --flash_mode dio --flash_freq 80m --flash_size 8MB \
  0x000000 bins/bootloader.bin \
  0x008000 bins/partitions.bin \
  0x012000 "$NVS_RNODE" \
  0x020000 "$SELECTOR" \
  0x080000 "$MESHTASTIC" \
  0x290000 "$RNODE" \
  0x4A0000 "$MESHCORE"

echo "Готово!"
