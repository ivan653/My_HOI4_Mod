import React, { useEffect, useState } from 'react';
import {
  GitBranch,
  CloudUpload,
  CloudDownload,
  Settings2,
  CheckCircle2,
  AlertCircle,
  RefreshCw,
  X,
  FolderSync,
} from 'lucide-react';
import { api } from '../api';
import type { GitStatus } from '../types';
import { useStudio } from './StudioContext';

export const GitWidget: React.FC<{ onPulled?: () => void }> = ({ onPulled }) => {
  const { notify, confirmDialog } = useStudio();
  const [status, setStatus] = useState<GitStatus | null>(null);
  const [setupOpen, setSetupOpen] = useState(false);
  const [remoteUrl, setRemoteUrl] = useState('');
  const [userName, setUserName] = useState('');
  const [userEmail, setUserEmail] = useState('');
  const [token, setToken] = useState('');
  const [busy, setBusy] = useState(false);

  const [hoi4Sync, setHoi4Sync] = useState<{
    enabled: boolean;
    mode: 'link' | 'copy';
    targetModDir: string;
    descriptorExists: boolean;
    lastError: string | null;
  } | null>(null);
  const [hoi4SettingsOpen, setHoi4SettingsOpen] = useState(false);
  const [hoi4DirInput, setHoi4DirInput] = useState('');
  const [showChanges, setShowChanges] = useState(false);

  const refresh = () => {
    api
      .getGitStatus()
      .then((st) => {
        setStatus(st);
        setRemoteUrl((prev) => prev || st.remoteUrl || '');
        setUserName((prev) => prev || st.userName || '');
        setUserEmail((prev) => prev || st.userEmail || '');
      })
      .catch(() => {});
    api
      .getHoi4SyncStatus()
      .then((hs) => {
        setHoi4Sync(hs);
        setHoi4DirInput((prev) => prev || hs.targetModDir || '');
      })
      .catch(() => {});
  };

  useEffect(() => {
    refresh();
    const timer = setInterval(() => {
      if (!document.hidden) refresh();
    }, 10000);
    return () => clearInterval(timer);
  }, []);

  if (!status) return null;

  return (
    <>
      <div className="hidden rounded-xl border border-slate-800 bg-slate-950/80 p-3 text-[11px] text-slate-300 md:block">
        <div className="mb-1.5 flex items-center justify-between">
          <span className="flex items-center gap-1.5 font-semibold text-slate-200">
            <GitBranch className="h-3.5 w-3.5 text-amber-400" />
            Git Контроль версій
          </span>
          <button
            onClick={() => setSetupOpen(true)}
            className="rounded p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
            title="Налаштувати Git репозиторій"
          >
            <Settings2 className="h-3.5 w-3.5" />
          </button>
        </div>

        {!status.gitInstalled ? (
          <div className="text-rose-400">Git не знайдено на ПК</div>
        ) : !status.isRepo ? (
          <button
            onClick={() => setSetupOpen(true)}
            className="mt-1 w-full rounded-lg bg-amber-500/15 py-1.5 text-center font-medium text-amber-300 hover:bg-amber-500/25"
          >
            Підключити репозиторій
          </button>
        ) : (
          <div className="space-y-2">
            <div className="flex items-center justify-between text-[10px]">
              <span className="font-mono text-amber-300">{status.branch}</span>
              {status.changedFiles.length > 0 ? (
                <button
                  type="button"
                  onClick={() => setShowChanges((v) => !v)}
                  className="rounded bg-amber-500/15 px-1.5 py-0.5 text-amber-300 hover:bg-amber-500/25"
                  title="Показати список змінених файлів"
                >
                  {status.changedFiles.length} змін(и) {showChanges ? '▲' : '▼'}
                </button>
              ) : (
                <span className="flex items-center gap-1 text-emerald-400">
                  <CheckCircle2 className="h-3 w-3" /> Чисто
                </span>
              )}
            </div>

            {showChanges && status.changedFiles.length > 0 && (
              <div className="max-h-28 space-y-0.5 overflow-y-auto rounded-lg border border-slate-800 bg-slate-900/90 p-1.5 font-mono text-[9px]">
                {status.changedFiles.map((cf, i) => (
                  <div key={i} className="flex items-center gap-1.5 truncate text-slate-300">
                    <span
                      className={`w-4 shrink-0 text-center font-bold ${
                        cf.status.includes('D')
                          ? 'text-rose-400'
                          : cf.status.includes('?') || cf.status.includes('A')
                          ? 'text-emerald-400'
                          : 'text-amber-300'
                      }`}
                    >
                      {cf.status || 'M'}
                    </span>
                    <span className="truncate" title={cf.file}>
                      {cf.file}
                    </span>
                  </div>
                ))}
              </div>
            )}

            {status.lastError && (
              <div className="space-y-1.5 rounded bg-rose-500/10 p-1.5 text-[10px] text-rose-300">
                <div className="flex items-start gap-1">
                  <AlertCircle className="mt-0.5 h-3 w-3 shrink-0" />
                  <span className="line-clamp-2">{status.lastError}</span>
                </div>
                {(status.lastError.includes('prompt') ||
                  status.lastError.includes('interactivity') ||
                  status.lastError.includes('Authentication') ||
                  status.lastError.includes('403')) && (
                  <button
                    disabled={busy}
                    onClick={async () => {
                      setBusy(true);
                      try {
                        setStatus(await api.loginGit());
                      } finally {
                        setBusy(false);
                      }
                    }}
                    className="w-full rounded bg-amber-500 py-1 text-[10px] font-bold text-slate-950 hover:bg-amber-400"
                  >
                    Увійти в GitHub (через браузер)
                  </button>
                )}
                {(status.lastError.includes('unmerged') ||
                  status.lastError.includes('conflict') ||
                  status.lastError.includes('CONFLICT') ||
                  status.branch === 'HEAD') && (
                  <div className="flex gap-1 pt-1">
                    <button
                      disabled={busy}
                      onClick={async () => {
                        const ok = await confirmDialog({
                          title: 'Скинути локальні конфліктні зміни?',
                          message: 'Локальні зміни буде перезаписано версією з GitHub.',
                          confirmLabel: 'Взяти з GitHub',
                          danger: true,
                        });
                        if (!ok) return;
                        setBusy(true);
                        try {
                          setStatus(await api.resolveGit('reset_to_remote'));
                          onPulled?.();
                          notify('Оновлено до версії з GitHub', 'success');
                        } finally {
                          setBusy(false);
                        }
                      }}
                      className="flex-1 rounded bg-sky-500/20 py-1 text-[10px] font-semibold text-sky-200 hover:bg-sky-500/30"
                    >
                      Взяти з GitHub
                    </button>
                    <button
                      disabled={busy}
                      onClick={async () => {
                        setBusy(true);
                        try {
                          setStatus(await api.resolveGit('keep_mine'));
                          onPulled?.();
                        } finally {
                          setBusy(false);
                        }
                      }}
                      className="flex-1 rounded bg-amber-500/20 py-1 text-[10px] font-semibold text-amber-200 hover:bg-amber-500/30"
                    >
                      Залишити мої
                    </button>
                  </div>
                )}
              </div>
            )}

            <label className="flex cursor-pointer items-center gap-1.5 text-[10px] text-slate-300">
              <input
                type="checkbox"
                checked={status.autoSyncEnabled}
                onChange={async (e) => {
                  const res = await api.setGitAutoSync(e.target.checked);
                  setStatus((prev) => (prev ? { ...prev, autoSyncEnabled: res.autoSyncEnabled } : prev));
                }}
                className="rounded border-slate-700 bg-slate-900"
              />
              Авто-коміт і Push при збереженні
            </label>

            <div className="flex gap-1.5">
              <button
                disabled={busy || status.syncing}
                onClick={async () => {
                  setBusy(true);
                  try {
                    const st = await api.pullGit();
                    setStatus(st);
                    onPulled?.();
                  } finally {
                    setBusy(false);
                  }
                }}
                className="flex flex-1 items-center justify-center gap-1 rounded-lg border border-slate-700 bg-slate-900 py-1 text-[10px] text-slate-200 hover:bg-slate-800 disabled:opacity-50"
                title="Отримати зміни з Git"
              >
                <CloudDownload className="h-3 w-3" /> Pull
              </button>
              <button
                disabled={busy || status.syncing}
                onClick={async () => {
                  setBusy(true);
                  try {
                    const st = await api.syncGit();
                    setStatus(st);
                  } finally {
                    setBusy(false);
                  }
                }}
                className="flex flex-1 items-center justify-center gap-1 rounded-lg bg-amber-500/20 py-1 text-[10px] font-medium text-amber-200 hover:bg-amber-500/30 disabled:opacity-50"
                title="Зберегти і відправити зміни в Git"
              >
                {busy || status.syncing ? (
                  <RefreshCw className="h-3 w-3 animate-spin" />
                ) : (
                  <CloudUpload className="h-3 w-3" />
                )}
                Sync
              </button>
            </div>
          </div>
        )}
      </div>

      {/* HOI4 Mod Folder Auto-Sync Card */}
      {hoi4Sync && (
        <div className="hidden rounded-xl border border-slate-800 bg-slate-950/80 p-3 text-[11px] text-slate-300 md:block">
          <div className="mb-1.5 flex items-center justify-between">
            <span className="flex items-center gap-1.5 font-semibold text-slate-200">
              <FolderSync className="h-3.5 w-3.5 text-emerald-400" />
              Папка модів HOI4
            </span>
            <button
              onClick={() => setHoi4SettingsOpen(true)}
              className="rounded p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
              title="Налаштувати папку модів HOI4"
            >
              <Settings2 className="h-3.5 w-3.5" />
            </button>
          </div>

          <label className="mb-2 flex cursor-pointer items-center gap-1.5 text-[10px] text-slate-300">
            <input
              type="checkbox"
              checked={hoi4Sync.enabled}
              onChange={async (e) => {
                setHoi4Sync(await api.updateHoi4SyncConfig({ enabled: e.target.checked }));
              }}
              className="rounded border-slate-700 bg-slate-900"
            />
            Авто-підтягувати у HOI4
          </label>

          {hoi4Sync.lastError && (
            <div className="mb-1.5 rounded bg-rose-500/10 p-1 text-[10px] text-rose-300">
              {hoi4Sync.lastError}
            </div>
          )}

          <div className="flex items-center justify-between gap-1.5">
            <span className="text-[10px] text-slate-400">
              {hoi4Sync.descriptorExists ? 'Підключено ✓' : 'Не підключено'}
            </span>
            <button
              disabled={busy}
              onClick={async () => {
                setBusy(true);
                try {
                  setHoi4Sync(await api.runHoi4Sync());
                } finally {
                  setBusy(false);
                }
              }}
              className="rounded-lg bg-emerald-600/25 px-2.5 py-1 text-[10px] font-medium text-emerald-300 hover:bg-emerald-600/35"
            >
              Оновити в HOI4
            </button>
          </div>
        </div>
      )}

      {/* HOI4 Mod Folder Settings Modal */}
      {hoi4SettingsOpen && hoi4Sync && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-xs">
          <div className="w-full max-w-md rounded-2xl border border-slate-700 bg-slate-900 p-5 shadow-2xl">
            <div className="mb-4 flex items-center justify-between">
              <h3 className="text-sm font-bold text-white">Папка модів HOI4 (Launcher)</h3>
              <button
                onClick={() => setHoi4SettingsOpen(false)}
                className="rounded p-1 text-slate-400 hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="space-y-3">
              <div>
                <label className="mb-1 block text-xs text-slate-400">
                  Шлях до папки `Hearts of Iron IV/mod`
                </label>
                <input
                  type="text"
                  value={hoi4DirInput}
                  onChange={(e) => setHoi4DirInput(e.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-amber-200"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-400">Спосіб синхронізації</label>
                <select
                  value={hoi4Sync.mode}
                  onChange={async (e) => {
                    setHoi4Sync(
                      await api.updateHoi4SyncConfig({ mode: e.target.value as 'link' | 'copy' })
                    );
                  }}
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                >
                  <option value="link">Пряме посилання (.mod → папка репозиторію, миттєво)</option>
                  <option value="copy">Повне копіювання файлів у папку модів HOI4</option>
                </select>
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  onClick={() => setHoi4SettingsOpen(false)}
                  className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300"
                >
                  Закрити
                </button>
                <button
                  onClick={async () => {
                    setHoi4Sync(
                      await api.updateHoi4SyncConfig({ targetModDir: hoi4DirInput, enabled: true })
                    );
                    setHoi4SettingsOpen(false);
                  }}
                  className="rounded-lg bg-emerald-600 px-4 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500"
                >
                  Зберегти й оновити
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Git Setup Modal */}
      {setupOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-xs">
          <div className="w-full max-w-md rounded-2xl border border-slate-700 bg-slate-900 p-5 shadow-2xl">
            <div className="mb-4 flex items-center justify-between">
              <h3 className="text-sm font-bold text-white">Налаштування Git-репозиторію</h3>
              <button
                onClick={() => setSetupOpen(false)}
                className="rounded p-1 text-slate-400 hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="space-y-3">
              <div>
                <label className="mb-1 block text-xs text-slate-400">
                  Посилання на репозиторій (GitHub / GitLab URL)
                </label>
                <input
                  type="text"
                  value={remoteUrl}
                  onChange={(e) => setRemoteUrl(e.target.value)}
                  placeholder="https://github.com/username/my-hoi4-mod.git"
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-amber-200 focus:border-amber-500 focus:outline-none"
                />
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="mb-1 block text-xs text-slate-400">Ваше ім’я (Author)</label>
                  <input
                    type="text"
                    value={userName}
                    onChange={(e) => setUserName(e.target.value)}
                    placeholder="Ivan"
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs text-slate-400">Email</label>
                  <input
                    type="email"
                    value={userEmail}
                    onChange={(e) => setUserEmail(e.target.value)}
                    placeholder="friend@example.com"
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
                  />
                </div>
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-400">
                  GitHub Token (якщо браузерний вхід не працює)
                </label>
                <input
                  type="password"
                  value={token}
                  onChange={(e) => setToken(e.target.value)}
                  placeholder="ghp_... або github_pat_..."
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 font-mono text-xs text-amber-200 focus:border-amber-500 focus:outline-none"
                />
              </div>

              <div className="flex justify-end gap-2 pt-2">
                <button
                  onClick={() => setSetupOpen(false)}
                  className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300"
                >
                  Скасувати
                </button>
                <button
                  disabled={busy}
                  onClick={async () => {
                    setBusy(true);
                    try {
                      const st = await api.setupGit({ remoteUrl, userName, userEmail, token });
                      setStatus(st);
                      setToken('');
                      setSetupOpen(false);
                      notify('Git репозиторій підключено!', 'success');
                    } catch (e) {
                      notify(String(e), 'error');
                    } finally {
                      setBusy(false);
                    }
                  }}
                  className="rounded-lg bg-amber-500 px-4 py-1.5 text-xs font-semibold text-slate-950 hover:bg-amber-400"
                >
                  Підключити Git
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </>
  );
};
