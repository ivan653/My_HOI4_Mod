import fs from 'fs';
import path from 'path';
import { execFileSync, execFile } from 'child_process';
import { promisify } from 'util';

const execFileAsync = promisify(execFile);
export const REPO_ROOT = path.resolve(process.cwd(), '..');
const CONFIG_PATH = path.resolve(process.cwd(), '.git_sync_config.json');

let state = {
  autoSyncEnabled: true,
  syncing: false,
  lastSyncAt: null,
  lastMessage: null,
  lastError: null,
};

function sanitizeRemoteUrl(url) {
  if (!url) return '';
  // Never leak embedded PAT / credentials to frontend API
  return String(url).replace(/(https?:\/\/[^:@/\s]+:)[^@/\s]+(@)/i, '$1***$2');
}

function loadConfig() {
  try {
    if (fs.existsSync(CONFIG_PATH)) {
      const data = JSON.parse(fs.readFileSync(CONFIG_PATH, 'utf8'));
      if (typeof data.autoSyncEnabled === 'boolean') {
        state.autoSyncEnabled = data.autoSyncEnabled;
      }
    }
  } catch {
    // ignore
  }
}
loadConfig();

export function setAutoSync(enabled) {
  state.autoSyncEnabled = Boolean(enabled);
  try {
    fs.writeFileSync(CONFIG_PATH, JSON.stringify({ autoSyncEnabled: state.autoSyncEnabled }), 'utf8');
  } catch {
    // ignore
  }
  return state.autoSyncEnabled;
}

function runGitSync(args) {
  return execFileSync('git', args, { cwd: REPO_ROOT, encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] }).trim();
}

async function runGitAsync(args) {
  const { stdout } = await execFileAsync('git', args, {
    cwd: REPO_ROOT,
    encoding: 'utf8',
    timeout: 25000,
    env: { ...process.env, GIT_TERMINAL_PROMPT: '0', GCM_INTERACTIVE: 'never' },
  });
  return stdout.trim();
}

export function getGitStatus() {
  let gitInstalled = true;
  try {
    execFileSync('git', ['--version'], { stdio: 'ignore' });
  } catch {
    gitInstalled = false;
  }

  if (!gitInstalled) {
    return { gitInstalled: false, isRepo: false, ...state, changedFiles: [] };
  }

  let isRepo = false;
  try {
    isRepo = runGitSync(['rev-parse', '--is-inside-work-tree']) === 'true';
  } catch {
    isRepo = false;
  }

  if (!isRepo) {
    return { gitInstalled: true, isRepo: false, ...state, changedFiles: [] };
  }

  let branch = 'main';
  try {
    branch = runGitSync(['rev-parse', '--abbrev-ref', 'HEAD']) || 'main';
  } catch {
    // empty repo without commits
  }

  let remoteUrl = '';
  try {
    remoteUrl = sanitizeRemoteUrl(runGitSync(['remote', 'get-url', 'origin']));
  } catch {
    remoteUrl = '';
  }

  let userName = '';
  let userEmail = '';
  try {
    userName = runGitSync(['config', 'user.name']);
  } catch {
    // ignore
  }
  try {
    userEmail = runGitSync(['config', 'user.email']);
  } catch {
    // ignore
  }

  let changedFiles = [];
  try {
    const porcelain = runGitSync(['status', '--porcelain']);
    if (porcelain) {
      changedFiles = porcelain
        .split(/\r?\n/)
        .filter(Boolean)
        .map((line) => ({ status: line.slice(0, 2).trim(), file: line.slice(3).trim() }));
    }
  } catch {
    // ignore
  }

  let ahead = 0;
  let behind = 0;
  try {
    const counts = runGitSync(['rev-list', '--left-right', '--count', 'HEAD...@{u}']);
    const parts = counts.split(/\s+/).map(Number);
    if (parts.length === 2) {
      ahead = parts[0] || 0;
      behind = parts[1] || 0;
    }
  } catch {
    // no upstream tracking yet
  }

  return {
    gitInstalled,
    isRepo,
    branch,
    remoteUrl,
    userName,
    userEmail,
    changedFiles,
    ahead,
    behind,
    ...state,
  };
}

export async function setupGit({ remoteUrl, userName, userEmail, token }) {
  const status = getGitStatus();
  if (!status.gitInstalled) throw new Error('Git не встановлено на цьому ПК');

  if (!status.isRepo) {
    try {
      await runGitAsync(['init', '-b', 'main']);
    } catch {
      await runGitAsync(['init']);
    }
  }

  if (userName?.trim()) {
    await runGitAsync(['config', 'user.name', userName.trim()]);
  }
  if (userEmail?.trim()) {
    await runGitAsync(['config', 'user.email', userEmail.trim()]);
  }

  if (remoteUrl !== undefined || token?.trim()) {
    let rawExisting = '';
    try {
      rawExisting = runGitSync(['remote', 'get-url', 'origin']);
    } catch {
      rawExisting = '';
    }
    let url = (remoteUrl !== undefined ? remoteUrl : rawExisting || '').trim();
    // Do not overwrite real remote with masked placeholder
    if (url.includes(':***@') && rawExisting) {
      url = rawExisting;
    }
    if (token?.trim() && url.startsWith('https://')) {
      const cleanUrl = url.replace(/^https:\/\/[^@]+@/, 'https://');
      url = cleanUrl.replace('https://', `https://x-access-token:${token.trim()}@`);
    }
    if (url) {
      try {
        await runGitAsync(['remote', 'get-url', 'origin']);
        await runGitAsync(['remote', 'set-url', 'origin', url]);
      } catch {
        await runGitAsync(['remote', 'add', 'origin', url]);
      }
      try {
        await runGitAsync(['fetch', 'origin']);
      } catch {
        // ignore if empty remote or offline
      }
    }
  }

  state.lastError = null;
  return getGitStatus();
}

export async function loginGitInteractive() {
  if (state.syncing) return getGitStatus();
  const st = getGitStatus();
  if (!st.isRepo || !st.remoteUrl) {
    throw new Error('Спочатку підключіть репозиторій');
  }
  state.syncing = true;
  state.lastError = null;
  try {
    await execFileAsync('git', ['push', '-u', 'origin', st.branch], {
      cwd: REPO_ROOT,
      encoding: 'utf8',
      timeout: 120000,
    });
    state.lastSyncAt = new Date().toISOString();
    state.lastMessage = 'Успішний вхід у GitHub!';
  } catch (err) {
    state.lastError = sanitizeRemoteUrl(err.stderr || err.message || String(err));
  } finally {
    state.syncing = false;
  }
  return getGitStatus();
}

export async function resolveGitConflict(mode = 'reset_to_remote') {
  if (state.syncing) return getGitStatus();
  state.syncing = true;
  state.lastError = null;
  try {
    try {
      await runGitAsync(['rebase', '--abort']);
    } catch {
      // not in rebase
    }
    try {
      await runGitAsync(['merge', '--abort']);
    } catch {
      // not in merge
    }

    let branch = 'main';
    try {
      const cur = await runGitAsync(['rev-parse', '--abbrev-ref', 'HEAD']);
      if (cur && cur !== 'HEAD') {
        branch = cur;
      } else {
        await runGitAsync(['checkout', 'main']);
      }
    } catch {
      // keep default main
    }

    if (mode === 'keep_mine') {
      await runGitAsync(['add', 'mod/', '.gitignore']);
      const porcelain = await runGitAsync(['status', '--porcelain', 'mod/', '.gitignore']);
      if (porcelain) {
        await runGitAsync(['commit', '-m', 'Mod Studio: збереження локальних змін']);
      }
      await runGitAsync(['fetch', 'origin']);
      try {
        await runGitAsync(['merge', '-X', 'ours', '--no-edit', `origin/${branch}`]);
      } catch {
        // ignore if already up to date
      }
      await runGitAsync(['push', '-u', 'origin', branch]);
      state.lastMessage = 'Конфлікт вирішено (залишено ваші зміни)!';
    } else {
      await runGitAsync(['fetch', 'origin']);
      await runGitAsync(['reset', '--hard', `origin/${branch}`]);
      await runGitAsync(['clean', '-fd', 'mod/']);
      state.lastMessage = 'Оновлено до останньої версії з GitHub!';
    }
    state.lastSyncAt = new Date().toISOString();
  } catch (err) {
    state.lastError = sanitizeRemoteUrl(err.stderr || err.message || String(err));
  } finally {
    state.syncing = false;
  }
  return getGitStatus();
}

export async function pullFromRemote() {
  if (state.syncing) return getGitStatus();
  const st = getGitStatus();
  if (!st.isRepo || !st.remoteUrl) return st;
  state.syncing = true;
  state.lastError = null;
  try {
    await runGitAsync(['pull', '--rebase', '--autostash', 'origin', st.branch]);
    state.lastSyncAt = new Date().toISOString();
    state.lastMessage = 'Оновлено з Git (pull)';
  } catch (err) {
    state.lastError = sanitizeRemoteUrl(err.stderr || err.message || String(err));
  } finally {
    state.syncing = false;
  }
  return getGitStatus();
}

export async function syncToRemote(message = 'Mod Studio: автоматичне збереження змін') {
  if (state.syncing) return getGitStatus();
  const st = getGitStatus();
  if (!st.isRepo) return st;

  state.syncing = true;
  state.lastError = null;
  try {
    await runGitAsync(['add', 'mod/', '.gitignore']);
    const porcelain = await runGitAsync(['status', '--porcelain', 'mod/', '.gitignore']);
    if (porcelain) {
      await runGitAsync(['commit', '-m', message]);
    }
    if (st.remoteUrl) {
      try {
        await runGitAsync(['pull', '--rebase', '--autostash', 'origin', st.branch]);
      } catch (pullErr) {
        const msg = String(pullErr?.stderr || pullErr?.message || pullErr);
        // Only ignore if remote branch does not exist yet (first push)
        if (!/couldn't find remote ref|does not appear to be a git repository/i.test(msg)) {
          throw pullErr;
        }
      }
      await runGitAsync(['push', '-u', 'origin', st.branch]);
    }
    state.lastSyncAt = new Date().toISOString();
    state.lastMessage = st.remoteUrl ? 'Синхронізовано з Git' : 'Збережено локальний коміт';
    try {
      const { syncToHoi4Folder } = await import('./hoi4Sync.js');
      syncToHoi4Folder(false);
    } catch {
      // ignore
    }
  } catch (err) {
    state.lastError = sanitizeRemoteUrl(err.stderr || err.message || String(err));
  } finally {
    state.syncing = false;
  }
  return getGitStatus();
}

let autoSyncTimer = null;
export function scheduleAutoSync(reason = 'Mod Studio: оновлення моду') {
  if (!state.autoSyncEnabled) return;
  const st = getGitStatus();
  if (!st.isRepo) return;

  if (autoSyncTimer) clearTimeout(autoSyncTimer);
  autoSyncTimer = setTimeout(() => {
    syncToRemote(reason).catch(() => {});
  }, 1800);
}
