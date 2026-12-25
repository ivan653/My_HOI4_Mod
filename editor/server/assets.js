import fs from 'fs';
import path from 'path';
import crypto from 'crypto';
import zlib from 'zlib';
import os from 'os';
import { execFileSync } from 'child_process';
import { MOD_ROOT } from './modIndex.js';
import { parseClausewitz, serializeClausewitz, getBlock, getProp } from './clausewitz.js';
import { convertImageToPngFile } from './imageCodec.js';

function detectVanillaRoot() {
  if (process.env.HOI4_PATH && fs.existsSync(process.env.HOI4_PATH)) {
    return process.env.HOI4_PATH;
  }
  const candidates = [
    path.join(os.homedir(), '.local', 'share', 'Steam', 'steamapps', 'common', 'Hearts of Iron IV'),
    path.join(os.homedir(), '.steam', 'steam', 'steamapps', 'common', 'Hearts of Iron IV'),
    'C:\\Program Files (x86)\\Steam\\steamapps\\common\\Hearts of Iron IV',
    'C:\\Program Files\\Steam\\steamapps\\common\\Hearts of Iron IV',
    'D:\\SteamLibrary\\steamapps\\common\\Hearts of Iron IV',
    'E:\\SteamLibrary\\steamapps\\common\\Hearts of Iron IV',
    'D:\\Games\\Hearts of Iron IV',
  ];
  for (const c of candidates) {
    if (fs.existsSync(c)) return c;
  }
  return candidates[0];
}

export const VANILLA_ROOT = detectVanillaRoot();
export const CACHE_DIR = path.resolve(process.cwd(), '.cache');
const HELPER_PY = path.resolve(process.cwd(), 'server', 'assetHelper.py');

let _pyBin = null;
function getPythonBin() {
  if (_pyBin) return _pyBin;
  const candidates = process.platform === 'win32' ? ['python', 'py', 'python3'] : ['python3', 'python'];
  for (const bin of candidates) {
    try {
      execFileSync(bin, ['--version'], { stdio: 'ignore' });
      _pyBin = bin;
      return bin;
    } catch {
      // try next
    }
  }
  _pyBin = candidates[0];
  return _pyBin;
}

function ensureDir(d) {
  if (!fs.existsSync(d)) fs.mkdirSync(d, { recursive: true });
}

let spriteCache = null;

function scanGfxDir(dirPath, sourceRoot, map) {
  if (!fs.existsSync(dirPath)) return;
  for (const name of fs.readdirSync(dirPath)) {
    if (!name.endsWith('.gfx')) continue;
    const full = path.join(dirPath, name);
    try {
      const text = fs.readFileSync(full, 'utf8');
      // Brace-aware scanner for spriteType blocks (handles texturefile before name and nested blocks)
      const startRe = /spriteType\s*=\s*\{/gi;
      let m;
      while ((m = startRe.exec(text)) !== null) {
        let depth = 1;
        let idx = m.index + m[0].length;
        while (idx < text.length && depth > 0) {
          const ch = text[idx];
          if (ch === '#') {
            while (idx < text.length && text[idx] !== '\n') idx++;
          } else if (ch === '{') {
            depth++;
          } else if (ch === '}') {
            depth--;
          }
          idx++;
        }
        const body = text.slice(m.index + m[0].length, idx - 1);
        const nameMatch = body.match(/\bname\s*=\s*"([^"]+)"/i);
        const texMatch = body.match(/\btexturefile\s*=\s*"([^"]+)"/i);
        if (nameMatch && texMatch) {
          const spriteName = nameMatch[1];
          const texRel = texMatch[1].replace(/\\/g, '/');
          const fullTex = path.join(sourceRoot, texRel);
          if (fs.existsSync(fullTex)) {
            map.set(spriteName, {
              name: spriteName,
              texturefile: texRel,
              absPath: fullTex,
              source: sourceRoot === MOD_ROOT ? 'mod' : 'vanilla',
            });
          }
        }
        startRe.lastIndex = idx;
      }
    } catch {
      // ignore malformed gfx
    }
  }
}

export function getSpriteMap(forceRefresh = false) {
  if (spriteCache && !forceRefresh) return spriteCache;
  const map = new Map();
  // 1. Vanilla first (so mod overrides vanilla!)
  if (fs.existsSync(VANILLA_ROOT)) {
    scanGfxDir(path.join(VANILLA_ROOT, 'interface'), VANILLA_ROOT, map);
  }
  // 2. Mod overrides
  scanGfxDir(path.join(MOD_ROOT, 'interface'), MOD_ROOT, map);
  spriteCache = map;
  return map;
}

export function listAvailableIcons(prefix = '', limit = 120, search = '') {
  const map = getSpriteMap();
  const q = search.toLowerCase();
  const out = [];
  for (const item of map.values()) {
    if (prefix && !item.name.startsWith(prefix)) continue;
    if (q && !item.name.toLowerCase().includes(q)) continue;
    out.push({ name: item.name, source: item.source });
    if (out.length >= limit) break;
  }
  return out;
}

export function convertToCachedPng(srcAbsPath) {
  ensureDir(CACHE_DIR);
  const stat = fs.statSync(srcAbsPath);
  const hash = crypto
    .createHash('md5')
    .update(`${srcAbsPath}:${stat.mtimeMs}:${stat.size}`)
    .digest('hex');
  const dst = path.join(CACHE_DIR, `${hash}.png`);
  if (!fs.existsSync(dst)) {
    try {
      convertImageToPngFile(srcAbsPath, dst);
    } catch {
      execFileSync(getPythonBin(), [HELPER_PY, 'convert', srcAbsPath, dst]);
    }
  }
  return dst;
}

export function resolveFlagPath(tag) {
  const cleanTag = String(tag || '').replace(/[^A-Za-z0-9_]/g, '');
  if (!cleanTag) return null;
  const candidates = [
    path.join(MOD_ROOT, 'gfx', 'flags', `${cleanTag}.tga`),
    path.join(MOD_ROOT, 'gfx', 'flags', `${cleanTag}_neutrality.tga`),
    path.join(MOD_ROOT, 'gfx', 'flags', `${cleanTag}_democratic.tga`),
    path.join(MOD_ROOT, 'gfx', 'flags', `${cleanTag}_communism.tga`),
    path.join(MOD_ROOT, 'gfx', 'flags', `${cleanTag}_fascism.tga`),
    path.join(VANILLA_ROOT, 'gfx', 'flags', `${cleanTag}.tga`),
  ];
  for (const c of candidates) {
    if (fs.existsSync(c)) return c;
  }
  return null;
}

export function resolveSpritePng(spriteName) {
  const map = getSpriteMap();
  let entry = map.get(spriteName);
  // Also support idea picture short names (e.g. generic_goods_red_bonus -> GFX_idea_generic_goods_red_bonus)
  if (!entry && !spriteName.startsWith('GFX_')) {
    entry = map.get(`GFX_idea_${spriteName}`) || map.get(`GFX_decision_${spriteName}`) || map.get(`GFX_${spriteName}`);
  }
  if (!entry) return null;
  return convertToCachedPng(entry.absPath);
}

/**
 * Pure Node.js PNG -> 32-bit uncompressed TGA converter (no Python needed).
 * Supports standard 8-bit RGBA/RGB PNGs produced by browser <canvas>.toDataURL('image/png').
 */
function decodePng(buf) {
  if (
    buf.length < 33 ||
    buf[0] !== 137 ||
    buf[1] !== 80 ||
    buf[2] !== 78 ||
    buf[3] !== 71
  ) {
    throw new Error('Invalid PNG signature');
  }
  let offset = 8; // skip PNG signature
  let width = 0;
  let height = 0;
  let colorType = 6;
  const idatChunks = [];

  while (offset + 12 <= buf.length) {
    const len = buf.readUInt32BE(offset);
    if (offset + 12 + len > buf.length) break;
    const type = buf.toString('ascii', offset + 4, offset + 8);
    const data = buf.subarray(offset + 8, offset + 8 + len);
    if (type === 'IHDR') {
      width = data.readUInt32BE(0);
      height = data.readUInt32BE(4);
      colorType = data[9];
    } else if (type === 'IDAT') {
      idatChunks.push(data);
    } else if (type === 'IEND') {
      break;
    }
    offset += 12 + len;
  }

  if (!width || !height || (colorType !== 6 && colorType !== 2)) {
    throw new Error(`Unsupported PNG format (colorType=${colorType}, ${width}x${height})`);
  }
  const bpp = colorType === 6 ? 4 : 3;
  const raw = zlib.inflateSync(Buffer.concat(idatChunks));
  const stride = width * bpp;
  const rgba = Buffer.alloc(width * height * 4);

  const prevRow = Buffer.alloc(stride);
  for (let y = 0; y < height; y++) {
    const filter = raw[y * (stride + 1)];
    const row = Buffer.alloc(stride);
    const rowStart = y * (stride + 1) + 1;
    for (let i = 0; i < stride; i++) {
      const x = raw[rowStart + i];
      const a = i >= bpp ? row[i - bpp] : 0;
      const b = prevRow[i];
      const c = i >= bpp ? prevRow[i - bpp] : 0;
      let val = x;
      if (filter === 1) val = (x + a) & 0xff;
      else if (filter === 2) val = (x + b) & 0xff;
      else if (filter === 3) val = (x + ((a + b) >> 1)) & 0xff;
      else if (filter === 4) {
        const p = a + b - c;
        const pa = Math.abs(p - a);
        const pb = Math.abs(p - b);
        const pc = Math.abs(p - c);
        const pr = pa <= pb && pa <= pc ? a : pb <= pc ? b : c;
        val = (x + pr) & 0xff;
      }
      row[i] = val;
    }
    row.copy(prevRow);

    for (let x = 0; x < width; x++) {
      const si = x * bpp;
      const di = (y * width + x) * 4;
      rgba[di] = row[si];
      rgba[di + 1] = row[si + 1];
      rgba[di + 2] = row[si + 2];
      rgba[di + 3] = bpp === 4 ? row[si + 3] : 255;
    }
  }
  return { width, height, rgba };
}

function resizeRgbaNearestOrBilinear(src, sw, sh, dw, dh) {
  if (sw === dw && sh === dh) return src;
  const dst = Buffer.alloc(dw * dh * 4);
  const scaleX = sw / dw;
  const scaleY = sh / dh;

  // Area-averaging box filter for crisp downscaling, bilinear for upscaling
  if (scaleX >= 1 && scaleY >= 1) {
    for (let y = 0; y < dh; y++) {
      const y0 = Math.floor(y * scaleY);
      const y1 = Math.min(sh, Math.max(y0 + 1, Math.ceil((y + 1) * scaleY)));
      for (let x = 0; x < dw; x++) {
        const x0 = Math.floor(x * scaleX);
        const x1 = Math.min(sw, Math.max(x0 + 1, Math.ceil((x + 1) * scaleX)));
        let r = 0, g = 0, b = 0, a = 0, count = 0;
        for (let sy = y0; sy < y1; sy++) {
          for (let sx = x0; sx < x1; sx++) {
            const si = (sy * sw + sx) * 4;
            r += src[si];
            g += src[si + 1];
            b += src[si + 2];
            a += src[si + 3];
            count++;
          }
        }
        const di = (y * dw + x) * 4;
        dst[di] = Math.round(r / count);
        dst[di + 1] = Math.round(g / count);
        dst[di + 2] = Math.round(b / count);
        dst[di + 3] = Math.round(a / count);
      }
    }
    return dst;
  }

  for (let y = 0; y < dh; y++) {
    const gy = (y + 0.5) * scaleY - 0.5;
    const y0 = Math.max(0, Math.min(sh - 1, Math.floor(gy)));
    const y1 = Math.max(0, Math.min(sh - 1, y0 + 1));
    const fy = Math.max(0, Math.min(1, gy - y0));
    for (let x = 0; x < dw; x++) {
      const gx = (x + 0.5) * scaleX - 0.5;
      const x0 = Math.max(0, Math.min(sw - 1, Math.floor(gx)));
      const x1 = Math.max(0, Math.min(sw - 1, x0 + 1));
      const fx = Math.max(0, Math.min(1, gx - x0));
      const i00 = (y0 * sw + x0) * 4;
      const i10 = (y0 * sw + x1) * 4;
      const i01 = (y1 * sw + x0) * 4;
      const i11 = (y1 * sw + x1) * 4;
      const di = (y * dw + x) * 4;
      for (let c = 0; c < 4; c++) {
        const top = src[i00 + c] * (1 - fx) + src[i10 + c] * fx;
        const bot = src[i01 + c] * (1 - fx) + src[i11 + c] * fx;
        dst[di + c] = Math.round(top * (1 - fy) + bot * fy);
      }
    }
  }
  return dst;
}

function writeUncompressedTga(outPath, width, height, rgba) {
  ensureDir(path.dirname(outPath));
  const header = Buffer.alloc(18, 0);
  header[2] = 2; // uncompressed true-color
  header.writeUInt16LE(width, 12);
  header.writeUInt16LE(height, 14);
  header[16] = 32; // 32-bit BGRA
  // HOI4 ignores the top-left origin bit (0x20) and always reads TGA bottom-to-top
  header[17] = 0x08; // bottom-left origin + 8 alpha bits

  const bgra = Buffer.alloc(width * height * 4);
  for (let y = 0; y < height; y++) {
    const srcY = height - 1 - y;
    for (let x = 0; x < width; x++) {
      const si = (srcY * width + x) * 4;
      const di = (y * width + x) * 4;
      bgra[di] = rgba[si + 2]; // B
      bgra[di + 1] = rgba[si + 1]; // G
      bgra[di + 2] = rgba[si]; // R
      bgra[di + 3] = rgba[si + 3]; // A
    }
  }
  fs.writeFileSync(outPath, Buffer.concat([header, bgra]));
}

export function saveUploadedFlag(tag, dataUrl) {
  const cleanTag = String(tag || '').toUpperCase().replace(/[^A-Z0-9_]/g, '');
  if (!cleanTag) throw new Error('Invalid country tag');
  const base64 = dataUrl.includes(',') ? dataUrl.split(',')[1] : dataUrl;
  const pngBuf = Buffer.from(base64, 'base64');
  const { width, height, rgba } = decodePng(pngBuf);

  const targets = [
    [path.join(MOD_ROOT, 'gfx', 'flags', `${cleanTag}.tga`), 82, 52],
    [path.join(MOD_ROOT, 'gfx', 'flags', 'medium', `${cleanTag}.tga`), 41, 26],
    [path.join(MOD_ROOT, 'gfx', 'flags', 'small', `${cleanTag}.tga`), 10, 7],
  ];
  for (const [outPath, tw, th] of targets) {
    const resized = resizeRgbaNearestOrBilinear(rgba, width, height, tw, th);
    writeUncompressedTga(outPath, tw, th, resized);
  }
  return cleanTag;
}

export function deleteFlagFiles(tag) {
  const cleanTag = String(tag || '').toUpperCase().replace(/[^A-Z0-9_]/g, '');
  const targets = [
    path.join(MOD_ROOT, 'gfx', 'flags', `${cleanTag}.tga`),
    path.join(MOD_ROOT, 'gfx', 'flags', 'medium', `${cleanTag}.tga`),
    path.join(MOD_ROOT, 'gfx', 'flags', 'small', `${cleanTag}.tga`),
  ];
  for (const t of targets) {
    if (fs.existsSync(t)) fs.unlinkSync(t);
  }
}

export function listModFlags() {
  const dir = path.join(MOD_ROOT, 'gfx', 'flags');
  if (!fs.existsSync(dir)) return [];
  return fs
    .readdirSync(dir)
    .filter((f) => f.endsWith('.tga'))
    .map((f) => f.replace(/\.tga$/i, ''))
    .sort();
}

export function saveUploadedPortrait({ tag = 'GEN', name, mode = 'large', dataUrl }) {
  const cleanTag = String(tag || 'GEN').toUpperCase().replace(/[^A-Z0-9_]/g, '');
  const cleanName = String(name || 'character').replace(/[^A-Za-z0-9_]/g, '');
  const spriteName = `GFX_portrait_${cleanTag}_${cleanName}${mode === 'small' ? '_small' : ''}`;
  const relTex = `gfx/leaders/${cleanTag}/portrait_${cleanTag}_${cleanName}${mode === 'small' ? '_small' : ''}.tga`;
  const dstAbs = path.join(MOD_ROOT, relTex);

  const base64 = dataUrl.includes(',') ? dataUrl.split(',')[1] : dataUrl;
  const pngBuf = Buffer.from(base64, 'base64');
  const { width, height, rgba } = decodePng(pngBuf);
  const tw = mode === 'small' ? 65 : 156;
  const th = mode === 'small' ? 67 : 210;
  const resized = resizeRgbaNearestOrBilinear(rgba, width, height, tw, th);
  writeUncompressedTga(dstAbs, tw, th, resized);

  // Register in mod/interface/mod_portraits.gfx
  const gfxPath = path.join(MOD_ROOT, 'interface', 'mod_portraits.gfx');
  ensureDir(path.dirname(gfxPath));
  let ast;
  if (fs.existsSync(gfxPath)) {
    ast = parseClausewitz(fs.readFileSync(gfxPath, 'utf8'));
  } else {
    ast = { type: 'root', children: [{ type: 'block', key: 'spriteTypes', op: '=', children: [] }] };
  }
  let spriteTypes = getBlock(ast, 'spriteTypes');
  if (!spriteTypes) {
    spriteTypes = { type: 'block', key: 'spriteTypes', op: '=', children: [] };
    ast.children.push(spriteTypes);
  }
  const existing = spriteTypes.children.find(
    (s) => s.type === 'block' && getProp(s, 'name') === spriteName
  );
  if (existing) {
    const texProp = existing.children.find((c) => c.type === 'prop' && c.key === 'texturefile');
    if (texProp) {
      texProp.value = relTex;
      texProp.quoted = true;
    }
  } else {
    spriteTypes.children.push({
      type: 'block',
      key: 'spriteType',
      op: '=',
      children: [
        { type: 'prop', key: 'name', op: '=', value: spriteName, quoted: true },
        { type: 'prop', key: 'texturefile', op: '=', value: relTex, quoted: true },
      ],
    });
  }
  fs.writeFileSync(gfxPath, serializeClausewitz(ast), 'utf8');
  getSpriteMap(true); // refresh sprite cache

  return { spriteName, texturefile: relTex };
}

export function ensureStateMap(force = false) {
  ensureDir(CACHE_DIR);
  const mapPng = path.join(CACHE_DIR, 'state_map.png');
  const gridPng = path.join(CACHE_DIR, 'state_id_grid.png');
  const centroidsJson = path.join(CACHE_DIR, 'state_centroids.json');

  let stale = force || !fs.existsSync(mapPng) || !fs.existsSync(gridPng) || !fs.existsSync(centroidsJson);
  if (!stale) {
    const cacheMtime = fs.statSync(mapPng).mtimeMs;
    const watchFiles = [
      path.join(MOD_ROOT, 'map', 'provinces.bmp'),
      path.join(MOD_ROOT, 'map', 'definition.csv'),
      path.join(MOD_ROOT, 'common', 'countries', 'colors.txt'),
    ];
    for (const wf of watchFiles) {
      if (fs.existsSync(wf) && fs.statSync(wf).mtimeMs > cacheMtime) {
        stale = true;
        break;
      }
    }
    if (!stale) {
      const statesDir = path.join(MOD_ROOT, 'history', 'states');
      if (fs.existsSync(statesDir)) {
        for (const f of fs.readdirSync(statesDir)) {
          if (f.endsWith('.txt') && fs.statSync(path.join(statesDir, f)).mtimeMs > cacheMtime) {
            stale = true;
            break;
          }
        }
      }
    }
  }

  if (stale) {
    execFileSync(getPythonBin(), [HELPER_PY, 'build-state-map', MOD_ROOT, CACHE_DIR]);
  }
  return { mapPng, gridPng, centroidsJson };
}

let cachedModifiers = null;

function categorizeModifier(key) {
  if (key.includes('sub_unit_') || key.startsWith('army_') || key.includes('breakthrough') || key.includes('dig_in') || key.includes('planning') || key.includes('recon') || key.includes('land_doctrine') || key.includes('special_forces') || key.includes('cavalry') || key.includes('motorized') || key.includes('mechanized')) {
    return 'Армія та підрозділи';
  }
  if (key.startsWith('air_') || key.includes('cas_') || key.includes('air_doctrine')) {
    return 'Авіація';
  }
  if (key.startsWith('naval_') || key.includes('convoy_') || key.includes('navy') || key.includes('dockyard') || key.includes('submarine') || key.includes('carrier')) {
    return 'Флот';
  }
  if (key.startsWith('production_speed_') || key.includes('repair_factor') || key.includes('conversion_cost')) {
    return 'Будівництво';
  }
  if (key.includes('consumer_goods') || key.includes('industrial_capacity') || key.includes('factory') || key.includes('resource') || key.includes('fuel') || key.includes('trade') || key.includes('export') || key.includes('building_slots')) {
    return 'Економіка';
  }
  if (key.includes('conscription') || key.includes('manpower') || key.includes('supply') || key.includes('attrition') || key.includes('mobilization')) {
    return 'Мобілізація та постачання';
  }
  if (key.includes('research') || key.includes('operative') || key.includes('intel') || key.includes('agency') || key.includes('decryption') || key.includes('encryption')) {
    return 'Наука та шпигунство';
  }
  if (key.includes('_drift') || key.includes('_acceptance')) {
    return 'Ідеології';
  }
  if (key.includes('political') || key.includes('stability') || key.includes('war_support') || key.includes('command_power') || key.includes('advisor') || key.includes('surrender')) {
    return 'Політика';
  }
  if (key.includes('resistance') || key.includes('compliance') || key.includes('garrison') || key.includes('wargoal') || key.includes('tension') || key.includes('opinion') || key.includes('autonomy')) {
    return 'Дипломатія та опір';
  }
  return 'Інше';
}

export function getAllVanillaModifiers() {
  if (cachedModifiers) return cachedModifiers;
  const map = new Map();
  const ymlPath = path.join(VANILLA_ROOT, 'localisation', 'english', 'modifiers_l_english.yml');
  if (fs.existsSync(ymlPath)) {
    const raw = fs.readFileSync(ymlPath, 'utf8');
    const lines = raw.split(/\r?\n/);
    for (const line of lines) {
      const m = line.trim().match(/^modifier_([A-Za-z0-9_]+):(?:\d*)\s+"(.*)"$/);
      if (!m) continue;
      const [, key, label] = m;
      if (key.endsWith('_tt') || key.endsWith('_desc') || key.endsWith('_tooltip')) continue;
      if (!map.has(key)) {
        map.set(key, {
          key,
          label: label.replace(/§[A-Za-z!]/g, '').trim(),
          category: categorizeModifier(key),
          defaultValue: key.includes('factor') || key.includes('drift') ? '0.05' : '1',
        });
      }
    }
  }
  cachedModifiers = Array.from(map.values());
  return cachedModifiers;
}

let cachedVanillaLocKeys = null;
export function getVanillaLocalisationKeys() {
  if (cachedVanillaLocKeys) return cachedVanillaLocKeys;
  const keys = new Set();
  const dir = path.join(VANILLA_ROOT, 'localisation', 'english');
  if (fs.existsSync(dir)) {
    const targetFiles = ['ideas_l_english.yml', 'modifiers_l_english.yml', 'decisions_l_english.yml', 'focus_l_english.yml'];
    for (const f of targetFiles) {
      const full = path.join(dir, f);
      if (!fs.existsSync(full)) continue;
      try {
        const raw = fs.readFileSync(full, 'utf8');
        for (const line of raw.split(/\r?\n/)) {
          const m = line.trim().match(/^([A-Za-z0-9_.\-]+):\d*\s+"/);
          if (m) keys.add(m[1]);
        }
      } catch {
        // ignore
      }
    }
  }
  cachedVanillaLocKeys = keys;
  return keys;
}
