import { ESPLoader, Transport } from "./vendor/esptool-js-0.7.1.js";
import { buildRnodeEeprom, md5, hex } from "./rnode-eeprom.js";

const $ = (id) => document.getElementById(id);

// ── i18n: Ukrainian lives in the HTML, English here ────────────────────
const EN = {
  title: "Three firmwares on one Heltec V3",
  lead: "Meshtastic, RNode (Reticulum) and MeshCore on a single Heltec WiFi LoRa 32 V3. Pick the firmware from a boot menu; each keeps its own settings.",
  flashTitle: "Flash from the browser",
  unsupported: "Your browser can't talk to USB serial ports. Open this page in Chrome or Edge on a computer.",
  modeLegend: "What to do",
  modeFull: "Full install",
  modeFullHint: "Erases the whole flash. For a new board or when coming from another firmware.",
  modeUpdate: "Update",
  modeUpdateHint: "Rewrites only the menu and the three firmwares. Settings, keys and contacts stay.",
  modeRnode: "RNode provisioning only",
  modeRnodeHint: "Writes the RNode EEPROM (provisioning + firmware hash). RNode settings are reset.",
  band: "LoRa band of your board",
  band868: "863–928 MHz (868 / 915)",
  band433: "433 MHz",
  go: "Connect and flash",
  log: "Log",
  portHint: 'Board not in the list? Use a data USB cable and install the <a href="https://www.silabs.com/developers/usb-to-uart-bridge-vcp-drivers">CP210x</a> driver. If flashing won\'t start, hold <kbd>PRG</kbd>, press <kbd>RST</kbd>, release <kbd>PRG</kbd> and try again.',
  rnodeTitle: "RNode: provisioning and firmware hash",
  rnodeText: "A stock RNode needs two more steps after flashing: provisioning (<code>rnodeconf --rom</code>) and setting the firmware hash (<code>rnodeconf --firmware-hash</code>). Here both happen while flashing: the page generates the RNode EEPROM with a random serial and the hash of this exact image and writes it to the <code>nvs_rnode</code> partition. Nothing else to run.",
  rnodeCheck: "To check: pick RNode in the menu and run <code>rnodeconf /dev/ttyUSB0 -i</code>. You should see “Device info” with Heltec LoRa32 v3.",
  useTitle: "How to use",
  useMenuT: "Boot menu",
  useMenu: "Short press <kbd>PRG</kbd> moves to the next item, long press starts it. With no input the last firmware starts after 5 s. Items: Meshtastic, RNode, MeshCore, Power Off.",
  useBackT: "Back to the menu",
  useBack: "Press and release <kbd>RST</kbd>, then right away hold <kbd>PRG</kbd> for about a second.",
  useMt: 'Meshtastic app (Android, iOS, <a href="https://client.meshtastic.org">web</a>) over Bluetooth or USB.',
  useRn: "Over USB with Reticulum / NomadNet / MeshChat, or over Bluetooth with Sideband. To pair Bluetooth, hold <kbd>PRG</kbd> for 5–10 s. A short press turns Bluetooth on or off.",
  useMc: "MeshCore app over Bluetooth, the device is named <code>MC_…</code>.",
  foot: 'Unofficial build. Firmwares: <a href="https://github.com/meshtastic/firmware">Meshtastic</a> (GPL-3.0), <a href="https://github.com/markqvist/RNode_Firmware">RNode</a> (GPL-3.0), <a href="https://github.com/meshcore-dev/MeshCore">MeshCore</a> (MIT), menu <a href="https://github.com/official-mesh/dualboot">official-mesh/dualboot</a> (AGPL-3.0). Our changes are in <a href="https://github.com/ostapyrih/heltec-v3-dualboot/tree/main/patches">patches/</a>.',
  // runtime messages
  s_load: "Downloading firmware…",
  s_connect: "Connecting to the board…",
  s_chip: (c) => `Connected: ${c}`,
  s_erase: "Erasing flash (about 30 s)…",
  s_write: (p) => `Writing ${p}…`,
  s_reset: "Restarting the board…",
  s_done: "Done! The board is restarting into the menu.",
  s_doneRnode: "Done! RNode is provisioned. Pick RNode in the menu.",
  s_cancel: "No port selected.",
  s_err: (m) => `Error: ${m}`,
  s_notEsp32s3: (c) => `This is ${c}, not ESP32-S3. Heltec V3 is ESP32-S3.`,
};
const UK = {
  s_load: "Завантажую прошивки…",
  s_connect: "Підключаюсь до плати…",
  s_chip: (c) => `Підключено: ${c}`,
  s_erase: "Стираю пам'ять (близько 30 с)…",
  s_write: (p) => `Записую ${p}…`,
  s_reset: "Перезапускаю плату…",
  s_done: "Готово! Плата перезапускається в меню.",
  s_doneRnode: "Готово! RNode провіжинено. Вибери RNode у меню.",
  s_cancel: "Порт не вибрано.",
  s_err: (m) => `Помилка: ${m}`,
  s_notEsp32s3: (c) => `Це ${c}, а не ESP32-S3. Heltec V3 має ESP32-S3.`,
};
document.querySelectorAll("[data-i18n]").forEach((el) => (UK[el.dataset.i18n] = el.textContent));
document.querySelectorAll("[data-i18n-html]").forEach((el) => (UK[el.dataset.i18nHtml] = el.innerHTML));

let lang = localStorage.getItem("lang") || ((navigator.language || "").toLowerCase().startsWith("uk") ? "uk" : "en");
const t = (k, ...a) => {
  const v = (lang === "en" ? EN : UK)[k];
  return typeof v === "function" ? v(...a) : v;
};
function applyLang() {
  document.documentElement.lang = lang;
  document.querySelectorAll("[data-i18n]").forEach((el) => (el.textContent = t(el.dataset.i18n)));
  document.querySelectorAll("[data-i18n-html]").forEach((el) => (el.innerHTML = t(el.dataset.i18nHtml)));
  $("lang").textContent = lang === "en" ? "UA" : "EN";
}
$("lang").addEventListener("click", () => {
  lang = lang === "en" ? "uk" : "en";
  localStorage.setItem("lang", lang);
  applyLang();
});
applyLang();

// ── Firmware layout (same as flash_heltec_v3.sh) ───────────────────────
const PARTS = [
  { name: "bootloader", addr: 0x000000, file: "bins/bootloader.bin", modes: ["full"] },
  { name: "partitions", addr: 0x008000, file: "bins/partitions.bin", modes: ["full"] },
  { name: "nvs_rnode (RNode EEPROM)", addr: 0x012000, eeprom: true, modes: ["full", "rnode"] },
  { name: "selector", addr: 0x020000, key: "selector", modes: ["full", "update"] },
  { name: "Meshtastic", addr: 0x080000, key: "meshtastic", modes: ["full", "update"] },
  { name: "RNode", addr: 0x290000, key: "rnode", modes: ["full", "update"] },
  { name: "MeshCore", addr: 0x4a0000, key: "meshcore", modes: ["full", "update"] },
];

let versions = null;
async function loadVersions() {
  const r = await fetch("versions.json", { cache: "no-cache" });
  if (!r.ok) throw new Error(`versions.json: HTTP ${r.status}`);
  versions = await r.json();
  const v = (k) => (k === "selector" ? versions[k].version.slice(0, 7) : versions[k].version);
  $("versions").innerHTML = ["meshtastic", "rnode", "meshcore"]
    .map((k) => `<li>${{ meshtastic: "Meshtastic", rnode: "RNode", meshcore: "MeshCore" }[k]} <b>${v(k)}</b></li>`)
    .join("");
}
loadVersions().catch((e) => log(String(e)));

async function fetchBin(path) {
  const r = await fetch(path);
  if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`);
  return new Uint8Array(await r.arrayBuffer());
}

// ── UI helpers ──────────────────────────────────────────────────────────
const logEl = $("log");
function log(s) {
  logEl.textContent += s.endsWith("\n") ? s : s + "\n";
  logEl.scrollTop = logEl.scrollHeight;
}
const terminal = {
  clean: () => {},
  writeLine: (d) => log(d),
  write: (d) => { logEl.textContent += d; logEl.scrollTop = logEl.scrollHeight; },
};
function status(text, cls = "") {
  $("progress").hidden = false;
  $("status").textContent = text;
  $("status").className = "status " + cls;
}
const setBar = (f) => ($("bar-fill").style.width = `${Math.round(f * 100)}%`);
const mode = () => document.querySelector('input[name="mode"]:checked').value;

function syncMode() {
  $("band-field").hidden = mode() === "update";
}
document.querySelectorAll('input[name="mode"]').forEach((r) => r.addEventListener("change", syncMode));
syncMode();

if (!("serial" in navigator)) {
  $("unsupported").hidden = false;
  $("go").disabled = true;
}

// ── Flashing ────────────────────────────────────────────────────────────
$("go").addEventListener("click", async () => {
  const m = mode();
  let port;
  try {
    port = await navigator.serial.requestPort();
  } catch {
    status(t("s_cancel"));
    return;
  }

  $("go").disabled = true;
  setBar(0);
  let transport;
  try {
    status(t("s_load"));
    if (!versions) await loadVersions();
    const parts = PARTS.filter((p) => p.modes.includes(m));
    const rnodeFw = await fetchBin(versions.rnode.bin);
    const files = [];
    for (const p of parts) {
      let data;
      if (p.eeprom) {
        data = await buildRnodeEeprom(rnodeFw, { band: $("band").value });
        log(`RNode EEPROM: band ${$("band").value}, firmware hash ${hex(data.slice(0x2d8, 0x2e0))}…`);
      } else if (p.key === "rnode") {
        data = rnodeFw;
      } else {
        data = await fetchBin(p.file || versions[p.key].bin);
      }
      files.push({ ...p, data });
    }
    const total = files.reduce((s, f) => s + f.data.length, 0);

    status(t("s_connect"));
    transport = new Transport(port, false);
    const loader = new ESPLoader({ transport, baudrate: 460800, terminal, debugLogging: false });
    const chip = await loader.main();
    status(t("s_chip", chip));
    if (!/ESP32-S3/i.test(chip)) throw new Error(t("s_notEsp32s3", chip));

    if (m === "full") {
      status(t("s_erase"));
      await loader.eraseFlash();
    }

    let done = 0;
    for (const f of files) {
      status(t("s_write", f.name));
      await loader.writeFlash({
        fileArray: [{ data: f.data, address: f.addr }],
        flashSize: "8MB",
        flashMode: "dio",
        flashFreq: "80m",
        eraseAll: false,
        compress: true,
        reportProgress: (_i, written, size) => setBar((done + (written / size) * f.data.length) / total),
        calculateMD5Hash: (img) => hex(md5(img)),
      });
      done += f.data.length;
      setBar(done / total);
    }

    status(t("s_reset"));
    await loader.after("hard_reset");
    status(m === "rnode" ? t("s_doneRnode") : t("s_done"), "ok");
  } catch (e) {
    console.error(e);
    log(String(e && e.stack ? e.stack : e));
    status(t("s_err", e && e.message ? e.message : String(e)), "err");
  } finally {
    try { if (transport) await transport.disconnect(); } catch {}
    $("go").disabled = false;
  }
});
