#!/usr/bin/env python3
"""
Генерує провіжинений EEPROM RNode для розділу nvs_rnode (0x012000).

Звичайний RNode після прошивки треба ще «провіжинити» (rnodeconf --rom) і
записати firmware hash (rnodeconf --firmware-hash). У нашій збірці RNode
тримає EEPROM просто в розділі nvs_rnode (RNodeNvsEeprom.h), тож ті самі
байти можна записати одразу під час прошивки, і окремі кроки не потрібні.

Розкладка (RNode_Firmware, ESP32: EEPROM_SIZE=1024, EEPROM_RESERVED=200):
  0x2D8  firmware hash (32 байти)        DEV_FWHASH_OFFSET
  0x338  інфо-блок пристрою              EEPROM_OFFSET
    +0x00 product, +0x01 model, +0x02 hw_rev,
    +0x03 serial (4, BE), +0x07 made (4, BE, unix time),
    +0x0B md5(перші 11 байт), +0x9B info lock (0x73)

Приклади:
  python3 tools/rnode_eeprom.py --fw bins/rnode-1.86.bin -o nvs_rnode.bin
  python3 tools/rnode_eeprom.py --fw bins/rnode-1.86.bin --band 433 -o nvs_rnode.bin
"""

from __future__ import annotations

import argparse
import hashlib
import os
import struct
import sys
import time

EEPROM_SIZE = 1024
EEPROM_RESERVED = 200
EEPROM_OFFSET = EEPROM_SIZE - EEPROM_RESERVED          # 0x338
DEV_SIG_LEN = 64
DEV_HASH_LEN = 32
FWHASH_OFFSET = EEPROM_OFFSET - DEV_SIG_LEN - DEV_HASH_LEN  # 0x2D8

ADDR_PRODUCT, ADDR_MODEL, ADDR_HW_REV = 0x00, 0x01, 0x02
ADDR_SERIAL, ADDR_MADE, ADDR_CHKSUM = 0x03, 0x07, 0x0B
ADDR_INFO_LOCK, INFO_LOCK_BYTE = 0x9B, 0x73

PRODUCT_H32_V3 = 0xC1
MODELS = {"433": 0xC5, "868": 0xCA, "915": 0xCA}  # 868 і 915 — та сама модель (850–950 МГц)
HW_REV = 0x01


def firmware_hash(fw: bytes) -> bytes:
    """Те, що RNode рахує через esp_partition_get_sha256: SHA-256 у кінці образу."""
    if len(fw) < 64 or fw[0] != 0xE9:
        raise ValueError("це не образ ESP32-застосунку")
    if fw[23] != 1:
        raise ValueError("в образі немає дописаного SHA-256 (hash_appended=0)")
    digest = fw[-32:]
    if hashlib.sha256(fw[:-32]).digest() != digest:
        raise ValueError("SHA-256 в кінці образу не збігається — файл пошкоджений")
    return digest


def build(fw: bytes, band: str = "868", serial: int | None = None, made: int | None = None) -> bytes:
    if band not in MODELS:
        raise ValueError(f"band має бути одним з {', '.join(MODELS)}")
    if serial is None:
        serial = int.from_bytes(os.urandom(4), "big")
    if made is None:
        made = int(time.time())

    img = bytearray(b"\xff" * EEPROM_SIZE)
    img[FWHASH_OFFSET:FWHASH_OFFSET + DEV_HASH_LEN] = firmware_hash(fw)

    info = struct.pack(">BBBII", PRODUCT_H32_V3, MODELS[band], HW_REV, serial & 0xFFFFFFFF, made & 0xFFFFFFFF)
    base = EEPROM_OFFSET
    img[base + ADDR_PRODUCT:base + ADDR_CHKSUM] = info
    img[base + ADDR_CHKSUM:base + ADDR_CHKSUM + 16] = hashlib.md5(info).digest()
    img[base + ADDR_INFO_LOCK] = INFO_LOCK_BYTE
    return bytes(img)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fw", required=True, help="bin RNode, який прошивається в ota_1")
    ap.add_argument("--band", default="868", choices=sorted(MODELS), help="діапазон плати (за замовчуванням 868)")
    ap.add_argument("--serial", type=lambda s: int(s, 0), help="серійний номер (за замовчуванням випадковий)")
    ap.add_argument("-o", "--out", required=True)
    a = ap.parse_args()
    try:
        data = build(open(a.fw, "rb").read(), a.band, a.serial)
    except (OSError, ValueError) as e:
        print(f"✗ {e}", file=sys.stderr)
        return 1
    with open(a.out, "wb") as f:
        f.write(data)
    print(f"✓ {a.out}: RNode Heltec V3, {a.band} МГц, firmware hash {data[FWHASH_OFFSET:FWHASH_OFFSET + 8].hex()}…")
    return 0


if __name__ == "__main__":
    sys.exit(main())
