import fs from 'fs';
import path from 'path';
import { execFile } from 'child_process';
import { promisify } from 'util';
import { MOD_ROOT, resolveModPath } from './modIndex.js';
import { detectParadoxUserDir } from './hoi4Sync.js';

const execFileAsync = promisify(execFile);
const REPO_ROOT = path.resolve(MOD_ROOT, '..');
const TOOLS_DIR = path.join(REPO_ROOT, 'tools');

/**
 * Read & categorize HOI4 runtime logs from Paradox User Data/logs/
 */
export function readHoi4Logs(fileName = 'error.log', maxLines = 400) {
  const allowed = new Set(['error.log', 'game.log', 'exceptions.log', 'setup.log']);
  const safeName = allowed.has(fileName) ? fileName : 'error.log';
  const logsDir = path.join(detectParadoxUserDir(), 'logs');
  const fullPath = path.join(logsDir, safeName);

  if (!fs.existsSync(fullPath)) {
    return {
      found: false,
      path: fullPath,
      fileName: safeName,
      updatedAt: null,
      totalLines: 0,
      entries: [],
      counts: { error: 0, warning: 0, map: 0, script: 0, loc: 0, gfx: 0 },
    };
  }

  const stat = fs.statSync(fullPath);
  const raw = fs.readFileSync(fullPath, 'utf8');
  const allLines = raw.split(/\r?\n/).filter((l) => l.trim().length > 0);
  const sliced = allLines.slice(-maxLines);

  const counts = { error: 0, warning: 0, map: 0, script: 0, loc: 0, gfx: 0 };
  const entries = sliced.map((line, idx) => {
    const lower = line.toLowerCase();
    let category = 'other';
    if (lower.includes('map') || lower.includes('province') || lower.includes('river') || lower.includes('building') || lower.includes('state')) {
      category = 'map';
      counts.map++;
    } else if (lower.includes('localisation') || lower.includes('loc') || lower.includes('.yml')) {
      category = 'loc';
      counts.loc++;
    } else if (lower.includes('gfx') || lower.includes('sprite') || lower.includes('texture') || lower.includes('.dds') || lower.includes('.tga')) {
      category = 'gfx';
      counts.gfx++;
    } else if (lower.includes('focus') || lower.includes('event') || lower.includes('decision') || lower.includes('idea') || lower.includes('effect') || lower.includes('trigger')) {
      category = 'script';
      counts.script++;
    }

    const severity =
      lower.includes('error') || lower.includes('invalid') || lower.includes('failed') || lower.includes('crash') || lower.includes('sigsegv')
        ? 'error'
        : 'warning';
    counts[severity]++;

    // Try to extract referenced mod file path (e.g. common/national_focus/HLS_focus.txt:123)
    const fileMatch = line.match(/\b((?:common|events|history|interface|localisation|map)\/[A-Za-z0-9_.\-/]+\.(?:txt|yml|gfx|gui|csv|lua))(?::(\d+))?/i);

    return {
      lineNumber: allLines.length - sliced.length + idx + 1,
      severity,
      category,
      text: line,
      file: fileMatch ? fileMatch[1] : null,
      fileLine: fileMatch && fileMatch[2] ? Number(fileMatch[2]) : null,
    };
  });

  return {
    found: true,
    path: fullPath,
    fileName: safeName,
    updatedAt: stat.mtime.toISOString(),
    totalLines: allLines.length,
    entries: entries.reverse(),
    counts,
  };
}

/**
 * Cross-reference search across all mod text/yml/gfx/gui files
 */
export function findUsages(query, maxMatches = 200) {
  const q = String(query || '').trim();
  if (!q || q.length < 2) return { query: q, matches: [], total: 0 };

  const matches = [];
  const exts = new Set(['.txt', '.yml', '.gfx', '.gui', '.lua', '.mod']);
  const dirsToScan = ['common', 'events', 'history', 'interface', 'localisation', 'map'];

  function walk(dir) {
    if (!fs.existsSync(dir) || matches.length >= maxMatches) return;
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      if (matches.length >= maxMatches) return;
      const full = path.join(dir, entry.name);
      if (entry.isDirectory()) {
        walk(full);
      } else if (entry.isFile() && exts.has(path.extname(entry.name).toLowerCase())) {
        try {
          const text = fs.readFileSync(full, 'utf8');
          if (!text.includes(q)) continue;
          const rel = path.relative(MOD_ROOT, full).replace(/\\/g, '/');
          const lines = text.split(/\r?\n/);
          for (let i = 0; i < lines.length; i++) {
            if (lines[i].includes(q)) {
              matches.push({
                file: rel,
                line: i + 1,
                preview: lines[i].trim().slice(0, 180),
              });
              if (matches.length >= maxMatches) break;
            }
          }
        } catch {
          // ignore
        }
      }
    }
  }

  for (const d of dirsToScan) {
    walk(path.join(MOD_ROOT, d));
  }

  return { query: q, matches, total: matches.length };
}

/**
 * Safe Rename ID across mod files (word-boundary replacement)
 */
export function safeRenameId(oldId, newId, dryRun = true) {
  const from = String(oldId || '').trim();
  const to = String(newId || '').trim();
  if (!/^[A-Za-z0-9_.\-]{3,}$/.test(from) || !/^[A-Za-z0-9_.\-]{3,}$/.test(to)) {
    throw new Error('ID повинен містити щонайменше 3 символи (латиниця, цифри, _, ., -)');
  }
  if (from === to) {
    throw new Error('Новий ID співпадає зі старим');
  }

  const escaped = from.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const re = new RegExp(`(?<![A-Za-z0-9_])${escaped}(?![A-Za-z0-9_])`, 'g');
  const exts = new Set(['.txt', '.yml']);
  const dirsToScan = ['common', 'events', 'history', 'localisation'];

  const affectedFiles = [];
  let totalReplacements = 0;

  function walk(dir) {
    if (!fs.existsSync(dir)) return;
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      const full = path.join(dir, entry.name);
      if (entry.isDirectory()) {
        walk(full);
      } else if (entry.isFile() && exts.has(path.extname(entry.name).toLowerCase())) {
        const raw = fs.readFileSync(full, 'utf8');
        const hits = raw.match(re);
        if (hits && hits.length > 0) {
          const rel = path.relative(MOD_ROOT, full).replace(/\\/g, '/');
          affectedFiles.push({ file: rel, count: hits.length });
          totalReplacements += hits.length;
          if (!dryRun) {
            const updated = raw.replace(re, to);
            fs.writeFileSync(resolveModPath(rel), updated, 'utf8');
          }
        }
      }
    }
  }

  for (const d of dirsToScan) {
    walk(path.join(MOD_ROOT, d));
  }

  return { oldId: from, newId: to, dryRun, totalReplacements, affectedFiles };
}

/**
 * Whitelisted Python scripts from tools/ that can be run safely from the Dev Tools Hub
 */
const ALLOWED_TOOL_SCRIPTS = [
  {
    id: 'simulate_hls_crisis',
    name: 'Симулятор кризи Голоскова (HLS)',
    description: 'Запуск Monte Carlo / детермінованої симуляції балансу PP, CP та довіри сіл у кризі HLS',
    script: 'simulate_hls_crisis.py',
    category: 'balance',
  },
  {
    id: 'apply_real_population',
    name: 'Перевірка/оновлення населення стейтів',
    description: 'Скрипт синхронізації реального населення Прикарпаття по стейтах',
    script: 'apply_real_population.py',
    category: 'map',
  },
];

export function listDevTools() {
  return ALLOWED_TOOL_SCRIPTS.map((t) => ({
    ...t,
    available: fs.existsSync(path.join(TOOLS_DIR, t.script)),
  }));
}

export async function runDevTool(toolId) {
  const def = ALLOWED_TOOL_SCRIPTS.find((t) => t.id === toolId);
  if (!def) throw new Error(`Невідомий інструмент: ${toolId}`);
  const scriptPath = path.join(TOOLS_DIR, def.script);
  if (!fs.existsSync(scriptPath)) {
    throw new Error(`Скрипт не знайдено: tools/${def.script}`);
  }

  const pyBin = process.platform === 'win32' ? 'python' : 'python3';
  const started = Date.now();
  try {
    const { stdout, stderr } = await execFileAsync(pyBin, [scriptPath], {
      cwd: REPO_ROOT,
      encoding: 'utf8',
      timeout: 60000,
      maxBuffer: 4 * 1024 * 1024,
    });
    return {
      ok: true,
      toolId,
      durationMs: Date.now() - started,
      stdout,
      stderr,
    };
  } catch (err) {
    return {
      ok: false,
      toolId,
      durationMs: Date.now() - started,
      stdout: err.stdout || '',
      stderr: err.stderr || err.message || String(err),
    };
  }
}
