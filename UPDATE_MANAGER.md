# Оновлення прошивок (`dualboot_update.py`)

Upstream не публікує dualboot-збірок під нашу розкладку розділів, тому скрипт
**сам збирає** нові версії з вихідного коду з нашими патчами:

1. дивиться на GitHub, чи вийшла нова версія;
2. викачує потрібний тег у `.build/<назва>` (папка не комітиться);
3. накладає патч з `patches/` (повернення в селектор, таблиця розділів тощо);
4. збирає через PlatformIO;
5. кладе bin у `bins/` (стару версію видаляє, вона лишається в історії git) і записує версію в `versions.json`;
6. за бажанням прошиває **лише оновлені слоти**. Налаштування, ключі й дані не зачіпаються.

## Команди
```sh
python3 dualboot_update.py check                  # що оновилось
python3 dualboot_update.py check --beta           # + бета-релізи Meshtastic (2.8.x)
python3 dualboot_update.py update                 # зібрати все, що оновилось
python3 dualboot_update.py update meshtastic rnode
python3 dualboot_update.py update --flash /dev/cu.usbserial-0001   # зібрати й одразу прошити
python3 dualboot_update.py flash /dev/cu.usbserial-0001 meshcore   # прошити слот з bins/
```
На Windows те саме через `.\dualboot_update.ps1 check`, `.\dualboot_update.ps1 update --flash COM3`.

Після оновлення закоміть результат, щоб на іншому комп'ютері були ті самі bin:
```sh
git add -A && git commit -m "Оновлення прошивок" && git push
```

## Джерела версій
| Компонент | Upstream | Що вважається новою версією | Патч | Слот |
|-----------|----------|-----------------------------|------|------|
| Selector | `official-mesh/dualboot` | новий коміт у гілці `rc4` | `patches/dualboot.patch` | `factory` `0x020000` |
| Meshtastic | `meshtastic/firmware` | стабільний реліз `vX.Y.Z.hash` (з `--beta` — також бета) | `patches/meshtastic.patch` | `ota_0` `0x080000` |
| RNode | `markqvist/RNode_Firmware` | реліз `X.YY` | `patches/rnode.patch` | `ota_1` `0x290000` |
| MeshCore | `meshcore-dev/MeshCore` | реліз `companion-vX.Y.Z` | `meshcore_dualboot.patch` | `ota_2` `0x4A0000` |

Meshtastic, RNode і MeshCore беруть хук `MeshDualbootHook.h` і таблицю розділів з `.build/dualboot`.
Скрипт готує його сам, з коміту селектора, записаного у `versions.json`.

## Потрібно
- Python 3.8+, git
- PlatformIO: `pip install platformio`
- esptool (тільки для прошивки): `pip install esptool`

Перша збірка кожної прошивки качає тулчейни і триває 10+ хв, наступні проходять швидше.
Скрипт ходить у GitHub API без токена (60 запитів на годину). Якщо вперся в ліміт, задай `GITHUB_TOKEN`.

## Якщо патч не наклався
Значить, upstream змінив саме ті місця, які ми правимо. Скрипт зупинить цей компонент і скаже, що робити:
```sh
cd .build/<назва>          # тут код нової версії з частково накладеним патчем
# виправ конфлікти вручну, перевір: pio run -e <env>
git add -A && git diff --cached HEAD > ../../patches/<назва>.patch
python3 dualboot_update.py update <назва>
```

## Бета Meshtastic
`--beta` бере alpha/beta-релізи (зараз 2.8.x). Між мажорними версіями формат налаштувань може змінюватися.
Якщо після прошивки щось не так, поверни попередній bin з історії git і проший його через `flash`.
