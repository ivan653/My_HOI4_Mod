import express from 'express';
import cors from 'cors';
import path from 'path';
import fs from 'fs';
import {
  MOD_ROOT,
  resolveModPath,
  getModIndex,
  loadFocusTrees,
  saveFocusTreeFile,
  loadEventFiles,
  saveEventFile,
  loadDecisionFiles,
  saveDecisionCategoryFile,
  saveDecisionFile,
  loadIdeaFiles,
  saveIdeaFile,
  loadOnActions,
  saveOnActionsFile,
  loadScriptedFiles,
  saveScriptedFile,
  loadAllLocalisation,
  writeLocalisationFile,
  loadCharacterFiles,
  saveCharacterFile,
  deleteModFile,
  getCountryHistoryMeta,
  syncCountryHistory,
  loadStateDetails,
  saveStateDetails,
  loadCountryHistoryFull,
  saveCountryHistoryFull,
  loadDynamicModifiers,
  saveDynamicModifiersFile,
  loadOobFiles,
  saveOobFile,
} from './modIndex.js';
import {
  resolveFlagPath,
  resolveSpritePng,
  convertToCachedPng,
  listAvailableIcons,
  listModFlags,
  saveUploadedFlag,
  deleteFlagFiles,
  saveUploadedPortrait,
  ensureStateMap,
  getAllVanillaModifiers,
} from './assets.js';
import {
  getGitStatus,
  setupGit,
  pullFromRemote,
  syncToRemote,
  setAutoSync,
  scheduleAutoSync,
  loginGitInteractive,
  resolveGitConflict,
} from './gitSync.js';
import {
  getHoi4SyncStatus,
  updateHoi4SyncConfig,
  syncToHoi4Folder,
} from './hoi4Sync.js';
import { parseClausewitz, serializeClausewitz } from './clausewitz.js';
import { validateMod } from './validator.js';
import {
  readHoi4Logs,
  findUsages,
  safeRenameId,
  listDevTools,
  runDevTool,
} from './devTools.js';

const app = express();
const PORT = process.env.PORT || 3001;
const HOST = process.env.HOST || '127.0.0.1';

app.use(
  cors({
    origin(origin, cb) {
      if (!origin || /^https?:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/i.test(origin)) {
        return cb(null, true);
      }
      return cb(new Error('CORS origin not allowed'));
    },
  })
);
app.use(express.json({ limit: '10mb' }));

// Health & Mod Index
app.get('/api/index', (_req, res) => {
  try {
    res.json(getModIndex());
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

// AST <-> Raw Clausewitz conversion (for Code <-> Visual toggle)
app.post('/api/clausewitz/parse', (req, res) => {
  try {
    const ast = parseClausewitz(req.body.code || '');
    res.json({ ast });
  } catch (err) {
    res.status(400).json({ error: String(err) });
  }
});

app.post('/api/clausewitz/serialize', (req, res) => {
  try {
    const code = serializeClausewitz(req.body.ast);
    res.json({ code });
  } catch (err) {
    res.status(400).json({ error: String(err) });
  }
});

// Focus Trees
app.get('/api/focuses', (_req, res) => {
  try {
    res.json(loadFocusTrees());
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

app.post('/api/focuses/save', (req, res) => {
  try {
    const { file, trees } = req.body;
    saveFocusTreeFile(file, trees);
    scheduleAutoSync(`Фокуси: оновлено ${file}`);
    res.json({ ok: true });
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

// Events
app.get('/api/events', (_req, res) => {
  try {
    res.json(loadEventFiles());
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

app.post('/api/events/save', (req, res) => {
  try {
    const { file, namespaces, events } = req.body;
    saveEventFile(file, namespaces, events);
    scheduleAutoSync(`Події: оновлено ${file}`);
    res.json({ ok: true });
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

// Decisions
app.get('/api/decisions', (_req, res) => {
  try {
    res.json(loadDecisionFiles());
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

app.post('/api/decisions/categories/save', (req, res) => {
  try {
    const { file, categories } = req.body;
    saveDecisionCategoryFile(file, categories);
    scheduleAutoSync(`Категорії рішень: оновлено ${file}`);
    res.json({ ok: true });
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

app.post('/api/decisions/save', (req, res) => {
  try {
    const { file, groups } = req.body;
    saveDecisionFile(file, groups);
    scheduleAutoSync(`Рішення: оновлено ${file}`);
    res.json({ ok: true });
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

// Ideas
app.get('/api/ideas', (_req, res) => {
  try {
    res.json(loadIdeaFiles());
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

app.post('/api/ideas/save', (req, res) => {
  try {
    const { file, categories } = req.body;
    saveIdeaFile(file, categories);
    scheduleAutoSync(`Нац. духи: оновлено ${file}`);
    res.json({ ok: true });
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

// On Actions
app.get('/api/on_actions', (_req, res) => {
  try {
    res.json(loadOnActions());
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

app.post('/api/on_actions/save', (req, res) => {
  try {
    const { file, actions } = req.body;
    saveOnActionsFile(file, actions);
    scheduleAutoSync(`On Actions: оновлено ${file}`);
    res.json({ ok: true });
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

// Scripted Triggers & Effects
app.get('/api/scripted/:kind', (req, res) => {
  try {
    const { kind } = req.params;
    if (kind !== 'scripted_triggers' && kind !== 'scripted_effects') {
      return res.status(400).json({ error: 'Invalid kind' });
    }
    res.json(loadScriptedFiles(kind));
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

app.post('/api/scripted/:kind/save', (req, res) => {
  try {
    const { kind } = req.params;
    if (kind !== 'scripted_triggers' && kind !== 'scripted_effects') {
      return res.status(400).json({ error: 'Invalid kind' });
    }
    const { file, items } = req.body;
    saveScriptedFile(file, items);
    scheduleAutoSync(`${kind}: оновлено ${file}`);
    res.json({ ok: true });
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

// Localisation
app.get('/api/localisation', (req, res) => {
  try {
    const lang = req.query.lang || 'english';
    res.json(loadAllLocalisation(String(lang)));
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

app.post('/api/localisation/upsert', (req, res) => {
  try {
    const { lang = 'english', file = `localisation/${lang}/editor_generated_l_${lang}.yml`, entries } = req.body;
    const normalizedFile = String(file).replace(/\\/g, '/');
    const fullPath = resolveModPath(normalizedFile);
    const existing = loadAllLocalisation(lang).byFile[normalizedFile]?.entries || {};
    const merged = { ...existing };
    for (const [k, v] of Object.entries(entries || {})) {
      if (v === null) {
        delete merged[k];
      } else {
        merged[k] = typeof v === 'string' ? { value: v, version: '0' } : v;
      }
    }
    writeLocalisationFile(fullPath, `l_${lang}`, merged);
    scheduleAutoSync(`Локалізація: оновлено ${normalizedFile}`);
    res.json({ ok: true, file: normalizedFile });
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

// Validator
app.get('/api/validate', (_req, res) => {
  try {
    res.json(validateMod());
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

// All Vanilla Modifiers
app.get('/api/modifiers', (_req, res) => {
  try {
    res.json({ modifiers: getAllVanillaModifiers() });
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

// Characters / Advisors / Leaders
app.get('/api/characters', (_req, res) => {
  try {
    res.json(loadCharacterFiles());
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

app.get('/api/characters/country-meta/:tag', (req, res) => {
  try {
    res.json(getCountryHistoryMeta(req.params.tag));
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

app.post('/api/characters/save', (req, res) => {
  try {
    const { file, characters, tag, recruitedIds, removeIds, rulingParty } = req.body;
    saveCharacterFile(file, characters);
    if (tag && (recruitedIds?.length || removeIds?.length || rulingParty)) {
      syncCountryHistory(tag, { recruitedIds, removeIds, rulingParty });
    }
    scheduleAutoSync(`Персонажі: оновлено ${file}`);
    res.json({ ok: true });
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

// Flags CRUD
app.get('/api/flags', (_req, res) => {
  try {
    res.json({ flags: listModFlags() });
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

app.post('/api/flags/upload', (req, res) => {
  try {
    const { tag, dataUrl } = req.body;
    const savedTag = saveUploadedFlag(tag, dataUrl);
    scheduleAutoSync(`Прапор: оновлено ${savedTag}`);
    res.json({ ok: true, tag: savedTag });
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

app.delete('/api/flags/:tag', (req, res) => {
  try {
    deleteFlagFiles(req.params.tag);
    scheduleAutoSync(`Прапор: видалено ${req.params.tag}`);
    res.json({ ok: true });
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

// Portraits Upload
app.post('/api/portraits/upload', (req, res) => {
  try {
    const result = saveUploadedPortrait(req.body);
    scheduleAutoSync(`Портрет: оновлено ${result.spriteName}`);
    res.json({ ok: true, ...result });
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

// Delete mod file (focuses, events, decisions, ideas, characters, scripts)
app.delete('/api/files', (req, res) => {
  try {
    deleteModFile(req.body?.file);
    scheduleAutoSync(`Видалено файл ${req.body?.file}`);
    res.json({ ok: true });
  } catch (err) {
    res.status(400).json({ error: String(err) });
  }
});

// Assets: Flags, GFX Icons, State Map
app.get('/api/assets/flag/:tag', (req, res) => {
  try {
    const flagPath = resolveFlagPath(req.params.tag);
    if (flagPath) {
      const png = convertToCachedPng(flagPath);
      res.setHeader('Cache-Control', 'public, max-age=300');
      return res.sendFile(png);
    }
    const tag = String(req.params.tag || '???').slice(0, 3).toUpperCase();
    res.setHeader('Content-Type', 'image/svg+xml');
    res.send(
      `<svg xmlns="http://www.w3.org/2000/svg" width="82" height="52" viewBox="0 0 82 52"><rect width="82" height="52" rx="4" fill="#1e293b" stroke="#475569" stroke-width="2"/><text x="41" y="31" text-anchor="middle" fill="#cbd5e1" font-family="monospace" font-size="16" font-weight="bold">${tag}</text></svg>`
    );
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

app.get('/api/assets/gfx/:name', (req, res) => {
  try {
    const png = resolveSpritePng(req.params.name);
    if (png) {
      res.setHeader('Cache-Control', 'public, max-age=3600');
      return res.sendFile(png);
    }
    res.status(404).end();
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

app.get('/api/assets/icons', (req, res) => {
  try {
    const prefix = String(req.query.prefix || '');
    const search = String(req.query.search || '');
    const limit = Math.min(300, Number(req.query.limit || 120));
    res.json({ icons: listAvailableIcons(prefix, limit, search) });
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

app.get('/api/assets/state-map.png', (req, res) => {
  try {
    const { mapPng } = ensureStateMap(req.query.rebuild === '1');
    res.setHeader('Cache-Control', 'no-cache');
    res.sendFile(mapPng);
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

app.get('/api/assets/state-grid.png', (req, res) => {
  try {
    const { gridPng } = ensureStateMap(req.query.rebuild === '1');
    res.setHeader('Cache-Control', 'no-cache');
    res.sendFile(gridPng);
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

app.get('/api/assets/state-centroids', (req, res) => {
  try {
    const { centroidsJson } = ensureStateMap(req.query.rebuild === '1');
    res.setHeader('Content-Type', 'application/json');
    res.sendFile(centroidsJson);
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

// Git Version Control & Auto-Sync
app.get('/api/git/status', (_req, res) => {
  try {
    res.json(getGitStatus());
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

app.post('/api/git/setup', async (req, res) => {
  try {
    res.json(await setupGit(req.body || {}));
  } catch (err) {
    res.status(400).json({ error: String(err) });
  }
});

app.post('/api/git/pull', async (_req, res) => {
  try {
    const st = await pullFromRemote();
    syncToHoi4Folder(false);
    res.json(st);
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

app.post('/api/git/sync', async (req, res) => {
  try {
    res.json(await syncToRemote(req.body?.message));
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

app.post('/api/git/login', async (_req, res) => {
  try {
    res.json(await loginGitInteractive());
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

app.post('/api/git/resolve', async (req, res) => {
  try {
    const st = await resolveGitConflict(req.body?.mode || 'reset_to_remote');
    syncToHoi4Folder(false);
    res.json(st);
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

// HOI4 Paradox Mod Folder Auto-Sync
app.get('/api/hoi4-sync/status', (_req, res) => {
  try {
    res.json(getHoi4SyncStatus());
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

app.post('/api/hoi4-sync/config', (req, res) => {
  try {
    const st = updateHoi4SyncConfig(req.body || {});
    if (st.enabled) syncToHoi4Folder(true);
    res.json(getHoi4SyncStatus());
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

app.post('/api/hoi4-sync/run', (_req, res) => {
  try {
    res.json(syncToHoi4Folder(true));
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

// State Details & Editing
app.get('/api/states/:id', (req, res) => {
  try {
    const details = loadStateDetails(Number(req.params.id));
    if (!details) return res.status(404).json({ error: 'State not found' });
    res.json(details);
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

app.post('/api/states/:id', (req, res) => {
  try {
    const rel = saveStateDetails(Number(req.params.id), req.body || {});
    scheduleAutoSync(`Стейт #${req.params.id}: оновлено ${rel}`);
    res.json({ ok: true, file: rel });
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

// Country Starting History (1936)
app.get('/api/country-history/:tag', (req, res) => {
  try {
    const data = loadCountryHistoryFull(req.params.tag);
    if (!data) return res.status(404).json({ error: 'Country history not found' });
    res.json(data);
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

app.post('/api/country-history/:tag', (req, res) => {
  try {
    const rel = saveCountryHistoryFull(req.params.tag, req.body || {});
    scheduleAutoSync(`Країна ${req.params.tag}: оновлено ${rel}`);
    res.json({ ok: true, file: rel });
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

// Dynamic Modifiers
app.get('/api/dynamic_modifiers', (_req, res) => {
  try {
    res.json(loadDynamicModifiers());
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

app.post('/api/dynamic_modifiers/save', (req, res) => {
  try {
    const { file, items } = req.body;
    saveDynamicModifiersFile(file, items);
    scheduleAutoSync(`Динамічні модифікатори: оновлено ${file}`);
    res.json({ ok: true });
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

// OOB & Division Templates
app.get('/api/oob', (_req, res) => {
  try {
    res.json(loadOobFiles());
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

app.post('/api/oob/save', (req, res) => {
  try {
    const { file, templates, divisions, extraBlocks } = req.body;
    saveOobFile(file, { templates, divisions, extraBlocks });
    scheduleAutoSync(`Армія (OOB): оновлено ${file}`);
    res.json({ ok: true });
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

app.post('/api/git/auto-sync', (req, res) => {
  try {
    const enabled = setAutoSync(req.body?.enabled);
    res.json({ autoSyncEnabled: enabled });
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

// Dev Tools: HOI4 Live Logs, Cross-Reference Usages, Safe Rename ID, Python Tool Runner
app.get('/api/devtools/logs', (req, res) => {
  try {
    const file = String(req.query.file || 'error.log');
    const maxLines = Math.min(2000, Math.max(50, Number(req.query.maxLines || 400)));
    res.json(readHoi4Logs(file, maxLines));
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

app.get('/api/devtools/usages', (req, res) => {
  try {
    const q = String(req.query.q || '');
    res.json(findUsages(q));
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

app.post('/api/devtools/rename', (req, res) => {
  try {
    const { oldId, newId, dryRun = true } = req.body || {};
    const result = safeRenameId(oldId, newId, Boolean(dryRun));
    if (!dryRun && result.totalReplacements > 0) {
      scheduleAutoSync(`Перейменування ID: ${oldId} -> ${newId}`);
    }
    res.json(result);
  } catch (err) {
    res.status(400).json({ error: String(err) });
  }
});

app.get('/api/devtools/scripts', (_req, res) => {
  try {
    res.json({ tools: listDevTools() });
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

app.post('/api/devtools/scripts/:id/run', async (req, res) => {
  try {
    const result = await runDevTool(req.params.id);
    res.json(result);
  } catch (err) {
    res.status(400).json({ error: String(err) });
  }
});

// Serve built frontend if present
const distDir = path.resolve(process.cwd(), 'dist');
if (fs.existsSync(distDir)) {
  app.use(express.static(distDir));
  app.get('*', (_req, res) => {
    res.sendFile(path.join(distDir, 'index.html'));
  });
}

app.listen(PORT, HOST, () => {
  console.log(`[HOI4 Mod Studio API] Listening on http://${HOST}:${PORT}`);
  console.log(`[HOI4 Mod Studio API] Mod root: ${MOD_ROOT}`);
  syncToHoi4Folder(false);
});
