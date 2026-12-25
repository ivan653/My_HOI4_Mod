import fs from 'fs';
import path from 'path';
import os from 'os';
import { MOD_ROOT } from './modIndex.js';

const CONFIG_PATH = path.resolve(process.cwd(), '.hoi4_sync_config.json');

function isValidPathForPlatform(dirPath) {
  if (!dirPath || typeof dirPath !== 'string') return false;
  const trimmed = dirPath.trim();
  if (!trimmed) return false;
  const looksLikeWindows = /^[A-Za-z]:[\\/]/.test(trimmed) || trimmed.startsWith('\\\\');
  if (process.platform === 'win32') {
    return looksLikeWindows;
  }
  // On Linux/macOS reject Windows drive-letter paths (prevents creating literal "C:\..." folders)
  return !looksLikeWindows && path.isAbsolute(trimmed);
}

export function detectParadoxUserDir() {
  const candidates = [];
  if (process.platform === 'win32') {
    const home = os.homedir();
    candidates.push(
      path.join(home, 'Documents', 'Paradox Interactive', 'Hearts of Iron IV'),
      path.join(home, 'OneDrive', 'Documents', 'Paradox Interactive', 'Hearts of Iron IV'),
      path.join(home, 'OneDrive', 'Документи', 'Paradox Interactive', 'Hearts of Iron IV')
    );
  } else {
    candidates.push(
      path.join(os.homedir(), '.local', 'share', 'Paradox Interactive', 'Hearts of Iron IV')
    );
  }
  for (const c of candidates) {
    if (fs.existsSync(c)) return c;
  }
  return candidates[0];
}

function detectParadoxModDir() {
  return path.join(detectParadoxUserDir(), 'mod');
}

let config = {
  enabled: false,
  mode: 'link', // 'link' (path=".../mod") | 'copy' (copies mod/ into Paradox/mod/my_hoi4_mod)
  targetModDir: detectParadoxModDir(),
  descriptorName: 'my_hoi4_mod.mod',
  lastSyncAt: null,
  lastError: null,
};

function loadConfig() {
  try {
    if (fs.existsSync(CONFIG_PATH)) {
      const saved = JSON.parse(fs.readFileSync(CONFIG_PATH, 'utf8'));
      if (saved.targetModDir && !isValidPathForPlatform(saved.targetModDir)) {
        // Foreign OS path saved in config — reset to current OS default
        saved.targetModDir = detectParadoxModDir();
        saved.lastError = null;
      }
      config = { ...config, ...saved };
    }
  } catch {
    // ignore
  }
}
loadConfig();

function saveConfig() {
  try {
    fs.writeFileSync(CONFIG_PATH, JSON.stringify(config, null, 2), 'utf8');
  } catch {
    // ignore
  }
}

export function getHoi4SyncStatus() {
  const descriptorPath = path.join(config.targetModDir, config.descriptorName);
  return {
    ...config,
    descriptorExists: fs.existsSync(descriptorPath),
    targetDirExists: fs.existsSync(path.dirname(config.targetModDir)),
  };
}

export function updateHoi4SyncConfig(patch) {
  if (typeof patch.enabled === 'boolean') config.enabled = patch.enabled;
  if (patch.mode === 'link' || patch.mode === 'copy') config.mode = patch.mode;
  if (typeof patch.targetModDir === 'string' && patch.targetModDir.trim()) {
    const candidate = patch.targetModDir.trim();
    if (!isValidPathForPlatform(candidate)) {
      throw new Error(`Некоректний шлях для поточної ОС (${process.platform}): ${candidate}`);
    }
    config.targetModDir = candidate;
  }
  saveConfig();
  return getHoi4SyncStatus();
}

function mirrorDirRecursive(src, dst) {
  if (!fs.existsSync(dst)) fs.mkdirSync(dst, { recursive: true });
  const srcEntries = fs.readdirSync(src, { withFileTypes: true });
  const srcNames = new Set(srcEntries.map((e) => e.name));

  // Remove stale entries in dst that no longer exist in src
  for (const dstEntry of fs.readdirSync(dst, { withFileTypes: true })) {
    if (!srcNames.has(dstEntry.name)) {
      fs.rmSync(path.join(dst, dstEntry.name), { recursive: true, force: true });
    }
  }

  for (const entry of srcEntries) {
    const s = path.join(src, entry.name);
    const d = path.join(dst, entry.name);
    if (entry.isDirectory()) {
      mirrorDirRecursive(s, d);
    } else if (entry.isFile()) {
      const sStat = fs.statSync(s);
      let needCopy = true;
      if (fs.existsSync(d)) {
        const dStat = fs.statSync(d);
        if (dStat.size === sStat.size && Math.abs(dStat.mtimeMs - sStat.mtimeMs) < 1000) {
          needCopy = false;
        }
      }
      if (needCopy) {
        fs.copyFileSync(s, d);
      }
    }
  }
}

export function syncToHoi4Folder(force = false) {
  if (!force && !config.enabled) return getHoi4SyncStatus();
  config.lastError = null;

  try {
    if (!isValidPathForPlatform(config.targetModDir)) {
      config.targetModDir = detectParadoxModDir();
    }
    if (!fs.existsSync(config.targetModDir)) {
      fs.mkdirSync(config.targetModDir, { recursive: true });
    }

    const descSrc = path.join(MOD_ROOT, 'descriptor.mod');
    let descText = fs.existsSync(descSrc)
      ? fs.readFileSync(descSrc, 'utf8')
      : 'version="0.1.0"\nname="My HOI4 Mod"\nsupported_version="1.20.*"\n';

    // Remove any existing path= line
    descText = descText.replace(/^\s*path\s*=.*\r?\n?/gm, '').trimEnd();

    let modPathValue;
    if (config.mode === 'copy') {
      const folderName = config.descriptorName.replace(/\.mod$/i, '');
      const copyTarget = path.join(config.targetModDir, folderName);
      mirrorDirRecursive(MOD_ROOT, copyTarget);
      modPathValue = `mod/${folderName}`;
    } else {
      // HOI4 requires forward slashes even on Windows
      modPathValue = MOD_ROOT.replace(/\\/g, '/');
    }

    const finalDescriptor = `${descText}\npath="${modPathValue}"\n`;
    const descriptorOut = path.join(config.targetModDir, config.descriptorName);
    fs.writeFileSync(descriptorOut, finalDescriptor, 'utf8');

    config.lastSyncAt = new Date().toISOString();
    saveConfig();
  } catch (err) {
    config.lastError = String(err);
    saveConfig();
  }

  return getHoi4SyncStatus();
}
