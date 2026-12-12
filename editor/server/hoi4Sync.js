import fs from 'fs';
import path from 'path';
import os from 'os';
import { MOD_ROOT } from './modIndex.js';

const CONFIG_PATH = path.resolve(process.cwd(), '.hoi4_sync_config.json');

function detectParadoxModDir() {
  const candidates = [];
  if (process.platform === 'win32') {
    const home = os.homedir();
    candidates.push(
      path.join(home, 'Documents', 'Paradox Interactive', 'Hearts of Iron IV', 'mod'),
      path.join(home, 'OneDrive', 'Documents', 'Paradox Interactive', 'Hearts of Iron IV', 'mod'),
      path.join(home, 'OneDrive', 'Документи', 'Paradox Interactive', 'Hearts of Iron IV', 'mod')
    );
  } else {
    candidates.push(
      path.join(os.homedir(), '.local', 'share', 'Paradox Interactive', 'Hearts of Iron IV', 'mod')
    );
  }
  for (const c of candidates) {
    if (fs.existsSync(c) || fs.existsSync(path.dirname(c))) return c;
  }
  return candidates[0];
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
    config.targetModDir = patch.targetModDir.trim();
  }
  saveConfig();
  return getHoi4SyncStatus();
}

function copyDirRecursive(src, dst) {
  if (!fs.existsSync(dst)) fs.mkdirSync(dst, { recursive: true });
  for (const entry of fs.readdirSync(src, { withFileTypes: true })) {
    const s = path.join(src, entry.name);
    const d = path.join(dst, entry.name);
    if (entry.isDirectory()) {
      copyDirRecursive(s, d);
    } else if (entry.isFile()) {
      fs.copyFileSync(s, d);
    }
  }
}

export function syncToHoi4Folder(force = false) {
  if (!force && !config.enabled) return getHoi4SyncStatus();
  config.lastError = null;

  try {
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
      copyDirRecursive(MOD_ROOT, copyTarget);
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
