# Heltec V3 Multiboot

[🇬🇧 English](README.md)

Меню вибору прошивки для **Heltec WiFi LoRa 32 V3** (ESP32-S3, 8 MB flash), в якому поруч живуть кілька LoRa-mesh прошивок. Зараз це:

- **[Meshtastic](https://meshtastic.org)** `2.7.26`
- **[RNode](https://github.com/markqvist/RNode_Firmware)** `1.86` для [Reticulum](https://reticulum.network)
- **[MeshCore](https://github.com/meshcore-dev/MeshCore)** `1.19.0` (companion, BLE)

При старті з'являється меню, в якому вибираєш, що запустити. Кожна прошивка зберігає свої налаштування, ключі й Bluetooth-ідентичність окремо, тож перемикання нічого не стирає.

## ⚡ Прошити з браузера

**👉 [ostapyrih.github.io/heltec-v3-multiboot](https://ostapyrih.github.io/heltec-v3-multiboot/)**

Потрібні Chrome або Edge на комп'ютері і USB-кабель з передачею даних, далі одна кнопка. Сторінка заодно провіжинить RNode ([деталі нижче](#провіжинінг-rnode)).

Якщо плати немає у списку портів, встанови [драйвер CP210x](https://www.silabs.com/developers/usb-to-uart-bridge-vcp-drivers). Якщо прошивка не стартує, затисни `PRG`, натисни `RST`, відпусти `PRG` і спробуй ще раз.

## Керування

| | |
|---|---|
| **Меню при старті** | Короткий клік `PRG` перемикає пункт, довгий запускає вибране. Без натискань через 5 с запускається остання прошивка. Пункти: Meshtastic, RNode, MeshCore, Power Off. |
| **Повернутись у меню** | Натисни й відпусти `RST`, одразу затисни `PRG` приблизно на секунду. |
| **Meshtastic** | Застосунок Meshtastic (Android, iOS, [web](https://client.meshtastic.org)) через Bluetooth або USB. |
| **RNode** | Через USB з Reticulum / NomadNet / MeshChat або по Bluetooth із Sideband. Спарити Bluetooth: тримай `PRG` 5–10 с. Короткий клік (< 0.7 с) вмикає або вимикає Bluetooth, 0.7–5 с переводить у глибокий сон. |
| **MeshCore** | Застосунок MeshCore через Bluetooth, пристрій називається `MC_…`. |

У кожної прошивки своя Bluetooth MAC-адреса (Meshtastic заводська, RNode +1, MeshCore +2). Телефон бачить три окремі пристрої і тримає сполучення з кожним.

## Провіжинінг RNode

Звичайний RNode після прошивки треба ще провіжинити (`rnodeconf --rom`) і записати firmware hash (`rnodeconf --firmware-hash`). Без цього він вважає себе непровіжиненим.

У цій збірці RNode тримає EEPROM просто байтами у своєму розділі `nvs_rnode`, тож обидва кроки виконуються **під час прошивки**. Веб-прошивальник і скрипти генерують EEPROM (Heltec LoRa32 v3, твій діапазон, випадковий серійник, хеш саме цього образу RNode) і пишуть його в `0x012000`. Окремо нічого запускати не треба.

- Перепровіжинити вже прошиту плату: веб-прошивальник → «Лише провіжинінг RNode», або `python3 multiboot_update.py provision-rnode <порт> --band 868`. Скидаються тільки налаштування RNode.
- Перевірити: вибери RNode у меню і виконай `rnodeconf <порт> -i`.
- EEPROM не підписаний ключем виробника, тому `rnodeconf` покаже підпис пристрою як неперевірений. Для самозібраних RNode це нормально і на роботу не впливає.

Генератор: [`tools/rnode_eeprom.py`](tools/rnode_eeprom.py) (та сама логіка в [`site/rnode-eeprom.js`](site/rnode-eeprom.js)).

## Прошивка з командного рядка

```sh
pip install esptool
./flash_heltec_v3.sh                          # порт знайде сам
./flash_heltec_v3.sh /dev/cu.usbserial-0001   # або вкажи явно
RNODE_BAND=433 ./flash_heltec_v3.sh           # плата на 433 МГц
```
Windows: `.\flash_heltec_v3.ps1 -Port COM3` (для 433 МГц додай `-Band 433`).

Це **повне встановлення**: спершу стирається вся flash. Щоб оновити прошивки без втрати налаштувань, вибери режим «Оновлення» у веб-прошивальнику або `multiboot_update.py flash` (див. [UPDATE_MANAGER.md](UPDATE_MANAGER.md)).

## Карта розділів (8 MB, DIO)

| Адреса | Розділ | Вміст |
|--------|--------|-------|
| `0x000000` | `bootloader` | Завантажувач ESP32-S3 |
| `0x008000` | `partitions` | Таблиця розділів |
| `0x009000` | `nvs` | Meshtastic NVS |
| `0x00D000` | `nvs_sel` | Останній вибір у меню |
| `0x010000` | `otadata` | Активний слот |
| `0x012000` | `nvs_rnode` | EEPROM / конфіг RNode |
| `0x020000` | `factory` | Меню ([official-mesh/dualboot](https://github.com/official-mesh/dualboot)) |
| `0x080000` | `ota_0` (2.06 MiB) | Meshtastic |
| `0x290000` | `ota_1` (2.06 MiB) | RNode |
| `0x4A0000` | `ota_2` (2.06 MiB) | MeshCore |
| `0x6B0000` | `spiffs` (1 MiB) | Meshtastic LittleFS |
| `0x7B0000` | `mc_spiffs` (256 KiB) | MeshCore SPIFFS |
| `0x7F0000` | `coredump` | Crash dumps |

Перехід на цю розкладку з будь-якої іншої прошивки потребує одного повного встановлення (стирання + прошивка).

## Що змінено в кожній прошивці

| Прошивка | Зміни | Патч |
|----------|-------|------|
| Меню | Підтримка Heltec V3, 3 слоти, пункт Power Off, таблиця розділів на 8 MB | [`patches/selector.patch`](patches/selector.patch) |
| Meshtastic | Хук повернення в меню, env `heltec-v3-dualboot`, режим флешу DIO (QIO-збірка під DIO-завантажувачем не може прочитати свої налаштування) | [`patches/meshtastic.patch`](patches/meshtastic.patch) |
| RNode | EEPROM у `nvs_rnode`, BLE MAC +1, хук повернення в меню, вимкнений console mode (він форматував би файлову систему Meshtastic) | [`patches/rnode.patch`](patches/rnode.patch) |
| MeshCore | Власний розділ `mc_spiffs`, не стирає спільний NVS при форматуванні, BLE MAC +2, префікс імені `MC_`, хук повернення в меню, режим флешу DIO | [`patches/meshcore.patch`](patches/meshcore.patch) |

## Збірка й оновлення

Upstream-проєкти не публікують збірок під цю розкладку, тому [`multiboot_update.py`](multiboot_update.py) перевіряє нові релізи, качає код, накладає патчі, збирає через PlatformIO і прошиває тільки змінені слоти:

```sh
python3 multiboot_update.py check
python3 multiboot_update.py update --flash /dev/cu.usbserial-0001
```
Деталі в [UPDATE_MANAGER.md](UPDATE_MANAGER.md) (англійською).

## Ліцензії

Це неофіційна збірка. Образи в `bins/` зібрані з:
[Meshtastic](https://github.com/meshtastic/firmware) (GPL-3.0),
[RNode_Firmware](https://github.com/markqvist/RNode_Firmware) (GPL-3.0),
[MeshCore](https://github.com/meshcore-dev/MeshCore) (MIT),
[official-mesh/dualboot](https://github.com/official-mesh/dualboot) (AGPL-3.0).
Відповідний вихідний код — це upstream-коміт з таблиці в [README.md](README.md#building-and-updating) плюс патч із цього репозиторію.
Веб-прошивальник використовує [esptool-js](https://github.com/espressif/esptool-js) (Apache-2.0).

Меню і перемикання слотів зроблені на основі [official-mesh/dualboot](https://github.com/official-mesh/dualboot). Звідти ж і назви `MeshDualbootHook.h`, `MDB_DUALBOOT` та env `*_dualboot`.
