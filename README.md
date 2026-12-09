# Heltec WiFi LoRa 32 V3 — Tripleboot (Meshtastic + RNode + MeshCore)

## Склад проекту
- `dualboot/` — адаптований `official-mesh/dualboot` під **Heltec V3 (8 MB)** з **3 прошивками + `Power Off`** у меню.
- `meshtastic_official/` — офіційний **Meshtastic `v2.7.26.54e0d8d`** з підключеним `MeshDualbootHook.h`.
- `RNode_Firmware/` — **RNode `1.86`** (Heltec V3 850–950 MHz, SX1262) з:
  - ізольованим EEPROM у розділі `nvs_rnode` (`0x012000`) через `RNodeNvsEeprom.h`;
  - зсувом BLE MAC на `+1` байт (`RNODE_BLE_MAC_OFFSET=1`);
  - хуком повернення в селектор `MeshDualbootHook.h`.
- **MeshCore `1.19.0`** — `bins/meshcore-1.19.0-heltec-v3-dualboot.bin`; патч для вихідного репозиторію MeshCore: `meshcore_dualboot.patch`.
  - повернення в селектор `MeshDualbootHook.h`;
  - окремий розділ `mc_spiffs`, щоб не зачепити дані Meshtastic;
  - завантаження зі слота `ota_2` і відповідна таблиця `dualboot/partitions_app_heltec_v3_8MB.csv`.
- `bins/` — готові зібрані бінарники (`bootloader.bin`, `partitions.bin`, `nvs_rnode.bin`, `selector.bin`, `meshtastic-2.7.26.54e0d8d.bin`, `rnode-1.86.bin`, `meshcore-1.19.0-heltec-v3-dualboot.bin`).
- `flash_heltec_v3.ps1` — швидка повна прошивка всіх розділів на нову плату (`.\flash_heltec_v3.ps1 -Port COM3`).

## Карта розділів (8 MB, `DIO`)
| Адреса | Розділ | Призначення |
|--------|--------|-------------|
| `0x000000` | `bootloader` | 8 MB DIO bootloader |
| `0x008000` | `partitions` | Таблиця розділів |
| `0x009000` | `nvs` | Meshtastic NVS |
| `0x00d000` | `nvs_sel` | Вибір слота селектора |
| `0x010000` | `otadata` | Активний слот завантаження |
| `0x012000` | `nvs_rnode` | Ізольований EEPROM/конфіг RNode |
| `0x020000` | `factory` | Меню `mesh-dualboot` (`Meshtastic` / `RNode` / `MeshCore` / `Power Off`) |
| `0x080000` | `ota_0`, `0x210000` | Meshtastic `2.7.26.54e0d8d` |
| `0x290000` | `ota_1`, `0x210000` | RNode `1.86` |
| `0x4A0000` | `ota_2`, `0x210000` | MeshCore `1.19.0` |
| `0x6B0000` | `spiffs`, `0x100000` | Meshtastic LittleFS (1 MB) |
| `0x7B0000` | `mc_spiffs`, `0x40000` | Окремий SPIFFS MeshCore (256 KB) |
| `0x7F0000` | `coredump`, `0x10000` | Crash dumps |

Кожен OTA-слот — **2.0625 MiB**. Три прошивки на 8 MB поміщаються за рахунок зменшення старих слотів по 3.1875 MiB. Розкладка змінилася: **потрібна одноразова повна прошивка з `erase_flash`**, звичайне `--only` оновлення зі старою таблицею розділів недостатньо. Повний скрипт `flash_heltec_v3.ps1` спочатку стирає всю flash.

## Керування
- **У меню селектора:** короткий клік `PRG` — перемикання пункту, довгий клік (або 5 с очікування) — запуск / `Power Off`.
- **Повернення в меню селектора (з Meshtastic, RNode або MeshCore):** коротко натисни `RST`, відпусти й одразу затисни `PRG` на ~1 с.
- **BLE Pairing у RNode:** утримуй `PRG` 5–10 с (короткий клік `< 0.7 с` — вкл/викл Bluetooth, `0.7–5 с` — Deep Sleep).
- **BLE MeshCore:** збірка використовує окремий BLE-префікс `MC_`; повернення в меню — затисни `PRG` після reset протягом ~1.5 с і тримай ~0.9 с.

## Перезбірка MeshCore
```sh
git clone https://github.com/ripplebiz/MeshCore.git ~/src/MeshCore
cd ~/src/MeshCore
git checkout companion-v1.19.0
git apply /path/to/heltec-v3-dualboot/meshcore_dualboot.patch
cp /path/to/heltec-v3-dualboot/dualboot/partitions_app_heltec_v3_8MB.csv .
pio run -e Heltec_v3_companion_radio_ble_dualboot
```

Для `flash_all.py` поклади `firmware.bin` із `.pio/build/Heltec_v3_companion_radio_ble_dualboot/` у `bins/meshcore-1.19.0-heltec-v3-dualboot.bin`, або передай `--slot2 <path>`. Готова зібрана `bins/meshcore-1.19.0-heltec-v3-dualboot.bin` уже включена.

## Швидка прошивка з Mac / Linux
```sh
pip install esptool
./flash_heltec_v3.sh                         # порт знайде сам
./flash_heltec_v3.sh /dev/cu.usbserial-0001  # або вкажи явно
```
На Windows: `.\flash_heltec_v3.ps1 -Port COM3`.

## Оновлення прошивок
```sh
python3 dualboot_update.py check                                  # чи вийшли нові версії
python3 dualboot_update.py update --flash /dev/cu.usbserial-0001  # зібрати й прошити оновлене
```
Деталі в [UPDATE_MANAGER.md](UPDATE_MANAGER.md).

## Вихідні коди підпроєктів (`patches/`)
Папки `dualboot/`, `meshtastic_official/`, `RNode_Firmware/` у репозиторій не входять. Усі зміни в них лежать у `patches/`, і їх можна відновити так:

| Папка | Upstream | Коміт | Патч |
|-------|----------|-------|------|
| `dualboot/` | https://github.com/official-mesh/dualboot (гілка `rc4`) | `be701a6b4cc95adcf2afd22ccd541fc3f9fb5784` | `patches/dualboot.patch` |
| `meshtastic_official/` | https://github.com/meshtastic/firmware (тег `v2.7.26.54e0d8d`) | `54e0d8d0ab2ff56b3a9ce967e53f79e49af560fb` | `patches/meshtastic.patch` |
| `RNode_Firmware/` | https://github.com/markqvist/RNode_Firmware | `56775c51b60a6190242e324c210997dcc7637e53` | `patches/rnode.patch` |

```sh
git clone https://github.com/official-mesh/dualboot.git && cd dualboot && git checkout be701a6b4cc95adcf2afd22ccd541fc3f9fb5784 && git apply ../patches/dualboot.patch
```
