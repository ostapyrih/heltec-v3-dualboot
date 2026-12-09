// Provisioned RNode EEPROM for the nvs_rnode partition (0x012000).
//
// A stock RNode needs two extra steps after flashing: EEPROM provisioning
// (`rnodeconf --rom`) and setting the firmware hash (`rnodeconf --firmware-hash`).
// Our RNode build keeps its EEPROM as raw bytes in the nvs_rnode partition
// (RNodeNvsEeprom.h), so both are written directly while flashing.
// Same layout as tools/rnode_eeprom.py — keep the two in sync.

export const EEPROM_SIZE = 1024;
const EEPROM_RESERVED = 200;
const EEPROM_OFFSET = EEPROM_SIZE - EEPROM_RESERVED;            // 0x338
const FWHASH_OFFSET = EEPROM_OFFSET - 64 - 32;                  // 0x2D8
const ADDR_CHKSUM = 0x0B;
const ADDR_INFO_LOCK = 0x9B;
const INFO_LOCK_BYTE = 0x73;
const PRODUCT_H32_V3 = 0xC1;
const HW_REV = 0x01;
export const MODELS = { "868": 0xCA, "433": 0xC5 };             // 0xCA covers 850–950 MHz (868 and 915)

// ── MD5 (RNode uses it for the info-block checksum; also used to verify flash writes)
const K = new Uint32Array(64).map((_, i) => Math.floor(Math.abs(Math.sin(i + 1)) * 2 ** 32));
const S = [7, 12, 17, 22, 5, 9, 14, 20, 4, 11, 16, 23, 6, 10, 15, 21];

export function md5(msg) {
  const len = msg.length;
  const blocks = Math.ceil((len + 9) / 64);
  const buf = new Uint8Array(blocks * 64);
  buf.set(msg);
  buf[len] = 0x80;
  const dv = new DataView(buf.buffer);
  dv.setUint32(buf.length - 8, (len * 8) >>> 0, true);
  dv.setUint32(buf.length - 4, Math.floor(len / 0x20000000), true);
  let a0 = 0x67452301, b0 = 0xefcdab89, c0 = 0x98badcfe, d0 = 0x10325476;
  for (let off = 0; off < buf.length; off += 64) {
    let A = a0, B = b0, C = c0, D = d0;
    for (let i = 0; i < 64; i++) {
      let F, g;
      if (i < 16) { F = (B & C) | (~B & D); g = i; }
      else if (i < 32) { F = (D & B) | (~D & C); g = (5 * i + 1) % 16; }
      else if (i < 48) { F = B ^ C ^ D; g = (3 * i + 5) % 16; }
      else { F = C ^ (B | ~D); g = (7 * i) % 16; }
      F = (F + A + K[i] + dv.getUint32(off + g * 4, true)) >>> 0;
      A = D; D = C; C = B;
      const s = S[(i >> 4) * 4 + (i & 3)];
      B = (B + ((F << s) | (F >>> (32 - s)))) >>> 0;
    }
    a0 = (a0 + A) >>> 0; b0 = (b0 + B) >>> 0; c0 = (c0 + C) >>> 0; d0 = (d0 + D) >>> 0;
  }
  const out = new Uint8Array(16);
  const o = new DataView(out.buffer);
  [a0, b0, c0, d0].forEach((v, i) => o.setUint32(i * 4, v, true));
  return out;
}

export const hex = (bytes) => Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");

// What RNode computes via esp_partition_get_sha256(): the SHA-256 appended to the app image.
export async function firmwareHash(fw) {
  if (fw.length < 64 || fw[0] !== 0xe9) throw new Error("not an ESP32 app image");
  if (fw[23] !== 1) throw new Error("image has no appended SHA-256");
  const digest = fw.slice(fw.length - 32);
  const calc = new Uint8Array(await crypto.subtle.digest("SHA-256", fw.slice(0, fw.length - 32)));
  if (hex(calc) !== hex(digest)) throw new Error("RNode image SHA-256 mismatch — file is corrupted");
  return digest;
}

export async function buildRnodeEeprom(fw, { band = "868", serial, made } = {}) {
  if (!(band in MODELS)) throw new Error(`unknown band ${band}`);
  if (serial === undefined) serial = new DataView(crypto.getRandomValues(new Uint8Array(4)).buffer).getUint32(0);
  if (made === undefined) made = Math.floor(Date.now() / 1000);

  const img = new Uint8Array(EEPROM_SIZE).fill(0xff);
  img.set(await firmwareHash(fw), FWHASH_OFFSET);

  const info = new Uint8Array(11);
  const dv = new DataView(info.buffer);
  info[0] = PRODUCT_H32_V3;
  info[1] = MODELS[band];
  info[2] = HW_REV;
  dv.setUint32(3, serial >>> 0, false);
  dv.setUint32(7, made >>> 0, false);
  img.set(info, EEPROM_OFFSET);
  img.set(md5(info), EEPROM_OFFSET + ADDR_CHKSUM);
  img[EEPROM_OFFSET + ADDR_INFO_LOCK] = INFO_LOCK_BYTE;
  return img;
}
