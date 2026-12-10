#!/usr/bin/env python3
"""
Heltec V3 Multiboot: оновлення прошивок.

Upstream не публікує збірок під цю розкладку розділів, тому для кожного оновлення скрипт:
  1. дивиться на GitHub, чи вийшла нова версія;
  2. викачує потрібний тег у .build/<назва>;
  3. накладає наш патч (повернення в селектор, таблиця розділів тощо);
  4. збирає через PlatformIO;
  5. кладе bin у bins/ і записує версію у versions.json;
  6. (за бажанням) прошиває тільки оновлені слоти.

Приклади:
  python3 multiboot_update.py check
  python3 multiboot_update.py check --beta
  python3 multiboot_update.py update
  python3 multiboot_update.py update meshtastic --beta
  python3 multiboot_update.py update --flash /dev/cu.usbserial-0001
  python3 multiboot_update.py flash /dev/cu.usbserial-0001 rnode
  python3 multiboot_update.py provision-rnode /dev/cu.usbserial-0001 --band 868
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BUILD = ROOT / ".build"
BINS = ROOT / "bins"
VERSIONS = ROOT / "versions.json"
DUALBOOT_REPO = "official-mesh/dualboot"
DUALBOOT_BRANCH = "rc4"

# Порядок важливий: selector (база — official-mesh/dualboot) готується першим,
# бо інші прошивки беруть з ../dualboot хук і таблицю розділів (шлях зашитий у їхні platformio.ini).
COMPONENTS = {
    "selector": {
        "title": "Selector (меню)",
        "repo": DUALBOOT_REPO,
        "branch": DUALBOOT_BRANCH,
        "workdir": "dualboot",
        "patch": "patches/selector.patch",
        "exclude": ["selector/lib/ed25519"],
        "subdir": "selector",
        "env": "heltec_v3",
        "offset": 0x020000,
        "size": 0x60000,
        "bin": "selector-{version7}.bin",
    },
    "meshtastic": {
        "title": "Meshtastic",
        "repo": "meshtastic/firmware",
        "tag": r"^v(\d+\.\d+\.\d+\.[0-9a-f]+)$",
        "beta_ok": True,
        "workdir": "meshtastic",
        "submodules": True,
        "patch": "patches/meshtastic.patch",
        "exclude": ["meshtestic"],
        "env": "heltec-v3-dualboot",
        "offset": 0x080000,
        "size": 0x210000,
        "bin": "meshtastic-{version}.bin",
    },
    "rnode": {
        "title": "RNode",
        "repo": "markqvist/RNode_Firmware",
        "tag": r"^(\d+\.\d+)$",
        "workdir": "rnode",
        "patch": "patches/rnode.patch",
        "env": "heltec_v3_dualboot",
        "offset": 0x290000,
        "size": 0x210000,
        "bin": "rnode-{version}.bin",
    },
    "meshcore": {
        "title": "MeshCore (companion BLE)",
        "repo": "meshcore-dev/MeshCore",
        "tag": r"^companion-v(\d+\.\d+\.\d+)$",
        "workdir": "meshcore",
        "patch": "patches/meshcore.patch",
        "copy": {"partitions_app_heltec_v3_8MB.csv": "../dualboot/partitions_app_heltec_v3_8MB.csv"},
        "env": "Heltec_v3_companion_radio_ble_dualboot",
        "offset": 0x4A0000,
        "size": 0x210000,
        "bin": "meshcore-{version}.bin",
    },
}
ORDER = list(COMPONENTS)


class Fail(Exception):
    pass


# ─── Допоміжне ──────────────────────────────────────────────────
def say(msg: str = "") -> None:
    print(msg, flush=True)


def run(cmd: list[str], cwd: Path, quiet: bool = False) -> subprocess.CompletedProcess:
    if not quiet:
        say(f"    $ {' '.join(cmd)}")
    res = subprocess.run(cmd, cwd=cwd, text=True,
                         capture_output=quiet)
    return res


def must(cmd: list[str], cwd: Path, quiet: bool = False) -> subprocess.CompletedProcess:
    res = run(cmd, cwd, quiet)
    if res.returncode != 0:
        detail = (res.stderr or res.stdout or "").strip() if quiet else ""
        raise Fail(f"команда завершилась з помилкою: {' '.join(cmd)}\n{detail}".rstrip())
    return res


def gh_get(path: str):
    req = urllib.request.Request(f"https://api.github.com/{path}",
                                 headers={"Accept": "application/vnd.github+json",
                                          "User-Agent": "heltec-v3-multiboot-updater"})
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 403:
            raise Fail("GitHub API: перевищено ліміт запитів. Задай GITHUB_TOKEN або спробуй пізніше.")
        raise Fail(f"GitHub API {path}: HTTP {e.code}")
    except urllib.error.URLError as e:
        raise Fail(f"немає зв'язку з GitHub: {e.reason}")


def vkey(version: str) -> tuple:
    """'2.7.26.54e0d8d' → (2, 7, 26); '1.86' → (1, 86). Хеш у кінці не враховується."""
    return tuple(int(p) for p in version.split(".")[:3] if p.isdigit())


def load_versions() -> dict:
    return json.loads(VERSIONS.read_text())


def save_versions(data: dict) -> None:
    VERSIONS.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def find_tool(names: list[str], extra: list[Path]) -> str | None:
    for n in names:
        p = shutil.which(n)
        if p:
            return p
    for p in extra:
        if p.exists():
            return str(p)
    return None


def pio_cmd() -> list[str]:
    p = find_tool(["pio", "platformio"],
                  [Path.home() / ".local/bin/pio", Path.home() / ".platformio/penv/bin/pio"])
    if not p:
        raise Fail("PlatformIO не знайдено. Встанови: pip install platformio")
    return [p]


def esptool_cmd() -> list[str]:
    p = find_tool(["esptool", "esptool.py"], [Path.home() / ".platformio/penv/bin/esptool.py"])
    if p:
        return [p]
    pio_esptool = Path.home() / ".platformio/packages/tool-esptoolpy/esptool.py"
    if pio_esptool.exists():
        return [sys.executable, str(pio_esptool)]
    return [sys.executable, "-m", "esptool"]


# ─── Перевірка версій ───────────────────────────────────────────
def latest(name: str, beta: bool) -> tuple[str, str]:
    """Повертає (версія, git-ref) найновішого релізу."""
    c = COMPONENTS[name]
    if "branch" in c:
        sha = gh_get(f"repos/{c['repo']}/commits/{c['branch']}")["sha"]
        return sha, sha
    best = None
    for rel in gh_get(f"repos/{c['repo']}/releases?per_page=60"):
        if rel.get("draft"):
            continue
        if rel.get("prerelease") and not (beta and c.get("beta_ok")):
            continue
        m = re.match(c["tag"], rel["tag_name"])
        if not m:
            continue
        ver = m.group(1)
        if best is None or vkey(ver) > vkey(best[0]):
            best = (ver, rel["tag_name"])
    if not best:
        raise Fail(f"не знайдено релізів у {c['repo']}")
    return best


def is_newer(name: str, new: str, cur: str) -> bool:
    if "branch" in COMPONENTS[name]:
        return new != cur
    return vkey(new) > vkey(cur)


def short(name: str, ver: str) -> str:
    return ver[:7] if "branch" in COMPONENTS[name] else ver


def check(names: list[str], beta: bool) -> dict[str, tuple[str, str]]:
    cur = load_versions()
    found = {}
    say(f"\n{'Компонент':<26}{'Встановлено':<18}{'Найновіша':<18}")
    say("-" * 66)
    for n in names:
        c = COMPONENTS[n]
        have = cur[n]["version"]
        try:
            ver, ref = latest(n, beta)
        except Fail as e:
            say(f"{c['title']:<26}{short(n, have):<18}помилка: {e}")
            continue
        newer = is_newer(n, ver, have)
        mark = "🔔 є оновлення" if newer else "✓"
        say(f"{c['title']:<26}{short(n, have):<18}{short(n, ver):<18}{mark}")
        if newer:
            found[n] = (ver, ref)
    if beta:
        say("\n(--beta: враховуються також бета-релізи Meshtastic)")
    return found


# ─── Збірка ─────────────────────────────────────────────────────
def prepare_source(name: str, ref: str) -> Path:
    """Викачує ref у .build/<workdir> і накладає патч."""
    c = COMPONENTS[name]
    wd = BUILD / c["workdir"]
    url = f"https://github.com/{c['repo']}.git"
    wd.mkdir(parents=True, exist_ok=True)
    if not (wd / ".git").exists():
        must(["git", "init", "-q"], wd)
        must(["git", "remote", "add", "origin", url], wd)
    say(f"  ↓ {c['repo']} @ {short(name, ref)}")
    must(["git", "fetch", "-q", "--depth", "1", "origin", ref], wd)
    must(["git", "reset", "-q", "--hard", "FETCH_HEAD"], wd)
    must(["git", "clean", "-q", "-fd"], wd)  # .pio лишається (він у .gitignore) — повторні збірки швидші
    if c.get("submodules"):
        must(["git", "submodule", "update", "-q", "--init", "--recursive", "--depth", "1"], wd)

    patch = ROOT / c["patch"]
    apply = ["git", "apply", "--whitespace=nowarn"] + [f"--exclude={e}" for e in c.get("exclude", [])]
    if run(apply + ["--check", str(patch)], wd, quiet=True).returncode == 0:
        must(apply + [str(patch)], wd, quiet=True)
    else:
        res = run(apply + ["--3way", str(patch)], wd, quiet=True)
        if res.returncode != 0:
            raise Fail(
                f"патч {c['patch']} не накладається на {c['repo']} {short(name, ref)} — "
                f"upstream змінив ці файли.\n"
                f"Виправ конфлікти вручну в {wd}, потім онови патч:\n"
                f"  cd {wd} && git add -A && git diff --cached HEAD > {patch}\n"
                f"{(res.stderr or '').strip()}")
    say(f"  ✓ патч {c['patch']} накладено")
    for dst, src in c.get("copy", {}).items():
        shutil.copy2((wd / src).resolve(), wd / dst)
    return wd


def ensure_dualboot(versions: dict) -> None:
    """Meshtastic/RNode/MeshCore беруть з ../dualboot хук і таблицю розділів."""
    wd = BUILD / "dualboot"
    want = versions["selector"]["version"]
    head = run(["git", "rev-parse", "HEAD"], wd, quiet=True).stdout.strip() if (wd / ".git").exists() else ""
    if head != want or not (wd / "MeshDualbootHook.h").exists():
        prepare_source("selector", want)


def build(name: str, wd: Path) -> Path:
    c = COMPONENTS[name]
    proj = wd / c.get("subdir", "")
    say(f"  ⚙ збірка {c['env']} (перший раз може тривати 10+ хв)…")
    res = run(pio_cmd() + ["run", "-e", c["env"]], proj)
    if res.returncode != 0:
        raise Fail(f"збірка {c['title']} не вдалася (лог вище)")
    out = proj / ".pio" / "build" / c["env"]
    cands = [out / "firmware.bin"] + sorted(out.glob("firmware-*.bin"))
    cands = [p for p in cands if p.exists() and ".factory." not in p.name]
    if not cands:
        raise Fail(f"не знайдено firmware*.bin у {out}")
    return cands[0]


def install(name: str, built: Path, version: str, versions: dict) -> Path:
    c = COMPONENTS[name]
    size = built.stat().st_size
    if size > c["size"]:
        raise Fail(f"{built.name}: {size:,} байт > розділу {c['size']:,} байт — не влізе в слот")
    dst = BINS / c["bin"].format(version=version, version7=version[:7])
    old = ROOT / versions[name]["bin"]
    shutil.copy2(built, dst)
    if old.exists() and old.resolve() != dst.resolve():
        old.unlink()
    versions[name] = {"version": version, "bin": str(dst.relative_to(ROOT))}
    save_versions(versions)
    say(f"  ✓ {dst.relative_to(ROOT)} ({size:,} байт, {100 * size // c['size']}% слота)")
    return dst


def update(names: list[str], beta: bool, force: bool) -> list[str]:
    todo = check(names, beta)
    if force:
        cur = load_versions()
        for n in names:
            if n not in todo:
                ver, ref = (cur[n]["version"],) * 2 if "branch" in COMPONENTS[n] else latest(n, beta)
                todo[n] = (ver, ref)
    if not todo:
        say("\nУсе актуальне, збирати нічого.")
        return []

    done, failed = [], []
    for n in ORDER:
        if n not in todo:
            continue
        ver, ref = todo[n]
        say(f"\n━━ {COMPONENTS[n]['title']} → {short(n, ver)} ━━")
        try:
            versions = load_versions()
            if n == "selector":
                wd = prepare_source(n, ref)
            else:
                ensure_dualboot(versions)
                wd = prepare_source(n, ref)
            install(n, build(n, wd), ver, versions)
            done.append(n)
        except Fail as e:
            say(f"  ✗ {e}")
            failed.append(n)

    say("\n" + "═" * 50)
    for n in done:
        say(f"  ✓ {COMPONENTS[n]['title']}: оновлено до {short(n, load_versions()[n]['version'])}")
    for n in failed:
        say(f"  ✗ {COMPONENTS[n]['title']}: не вдалося")
    if done:
        say("\nНові bin лежать у bins/, версії — у versions.json. Не забудь закомітити:")
        say("  git add -A && git commit -m 'Оновлення прошивок' && git push")
    if failed:
        raise Fail("частина оновлень не вдалася")
    return done


# ─── Прошивка ───────────────────────────────────────────────────
def flash(port: str, names: list[str], baud: int) -> None:
    versions = load_versions()
    args = []
    for n in ORDER:
        if n in names:
            b = ROOT / versions[n]["bin"]
            if not b.exists():
                raise Fail(f"немає файлу {b}")
            args += [f"0x{COMPONENTS[n]['offset']:06X}", str(b)]
            say(f"  {COMPONENTS[n]['title']:<26} 0x{COMPONENTS[n]['offset']:06X}  {b.name}")
    cmd = esptool_cmd() + ["--chip", "esp32s3", "--port", port, "--baud", str(baud),
                           "--before", "default_reset", "--after", "hard_reset",
                           "write_flash", "-z", "--flash_mode", "dio", "--flash_freq", "80m",
                           "--flash_size", "8MB"] + args
    must(cmd, ROOT)
    say("✓ Прошито. Розділи з даними (налаштування, ключі) не зачеплено.")


def provision_rnode(port: str, band: str, baud: int) -> None:
    """Пише провіжинений EEPROM RNode (провіжинінг + firmware hash) у nvs_rnode."""
    sys.path.insert(0, str(ROOT / "tools"))
    import rnode_eeprom
    fw = ROOT / load_versions()["rnode"]["bin"]
    out = BUILD / "nvs_rnode.bin"
    BUILD.mkdir(exist_ok=True)
    try:
        out.write_bytes(rnode_eeprom.build(fw.read_bytes(), band))
    except ValueError as e:
        raise Fail(f"{fw.name}: {e}")
    say(f"  RNode EEPROM ({band} МГц, hash {fw.name}) → nvs_rnode 0x012000")
    must(esptool_cmd() + ["--chip", "esp32s3", "--port", port, "--baud", str(baud),
                          "--before", "default_reset", "--after", "hard_reset",
                          "write_flash", "0x012000", str(out)], ROOT)
    say("✓ RNode провіжинено. Налаштування RNode скинуто, інші прошивки не зачеплено.")


# ─── CLI ────────────────────────────────────────────────────────
def pick(raw: list[str]) -> list[str]:
    if not raw or "all" in raw:
        return ORDER
    bad = [x for x in raw if x not in COMPONENTS]
    if bad:
        raise Fail(f"невідомі компоненти: {', '.join(bad)}. Доступні: {', '.join(ORDER)}, all")
    return [n for n in ORDER if n in raw]


def main() -> int:
    ap = argparse.ArgumentParser(description="Оновлення прошивок Heltec V3 Multiboot",
                                 formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog=__doc__.split("Приклади:")[1])
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("check", help="показати, для чого вийшли нові версії")
    p.add_argument("components", nargs="*")
    p.add_argument("--beta", action="store_true", help="враховувати бета-релізи Meshtastic")

    p = sub.add_parser("update", help="зібрати нові версії і покласти в bins/")
    p.add_argument("components", nargs="*")
    p.add_argument("--beta", action="store_true", help="брати бета-релізи Meshtastic")
    p.add_argument("--force", action="store_true", help="перезібрати навіть без нової версії")
    p.add_argument("--flash", metavar="PORT", help="одразу прошити оновлені слоти")
    p.add_argument("--baud", type=int, default=460800)

    p = sub.add_parser("flash", help="прошити вибрані слоти з bins/ (без стирання даних)")
    p.add_argument("port")
    p.add_argument("components", nargs="*")
    p.add_argument("--baud", type=int, default=460800)

    p = sub.add_parser("provision-rnode", help="записати провіжинінг і firmware hash RNode (nvs_rnode)")
    p.add_argument("port")
    p.add_argument("--band", default="868", choices=["868", "915", "433"])
    p.add_argument("--baud", type=int, default=460800)

    a = ap.parse_args()
    try:
        if a.cmd == "provision-rnode":
            provision_rnode(a.port, a.band, a.baud)
            return 0
        names = pick(a.components)
        if a.cmd == "check":
            found = check(names, a.beta)
            if found:
                say(f"\nЗібрати: python3 multiboot_update.py update {' '.join(found)}"
                    + (" --beta" if a.beta else ""))
        elif a.cmd == "update":
            done = update(names, a.beta, a.force)
            if done and a.flash:
                say("")
                flash(a.flash, done, a.baud)
        elif a.cmd == "flash":
            flash(a.port, names, a.baud)
    except Fail as e:
        say(f"\n✗ {e}")
        return 1
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
