import React, { useEffect, useState } from 'react';
import {
  Terminal,
  Search,
  Replace,
  Play,
  RefreshCw,
  AlertCircle,
  AlertTriangle,
  FileCode2,
  CheckCircle2,
  Clock,
} from 'lucide-react';
import { api } from '../api';
import { useStudio } from './StudioContext';

type SubTab = 'logs' | 'xref' | 'scripts';

export const DevToolsHub: React.FC<{ onRefreshIndex?: () => void }> = ({ onRefreshIndex }) => {
  const { notify, confirmDialog } = useStudio();
  const [subTab, setSubTab] = useState<SubTab>('logs');

  // --- Live Logs state ---
  const [logFile, setLogFile] = useState('error.log');
  const [logCategory, setLogCategory] = useState<string>('all');
  const [logSearch, setLogSearch] = useState('');
  const [autoRefresh, setAutoRefresh] = useState(false);
  const [logLoading, setLogLoading] = useState(false);
  const [logData, setLogData] = useState<Awaited<ReturnType<typeof api.getHoi4Logs>> | null>(null);

  const fetchLogs = async () => {
    setLogLoading(true);
    try {
      setLogData(await api.getHoi4Logs(logFile, 500));
    } catch (e) {
      notify(`Не вдалося прочитати лог: ${String(e)}`, 'error');
    } finally {
      setLogLoading(false);
    }
  };

  useEffect(() => {
    if (subTab === 'logs') fetchLogs();
  }, [subTab, logFile]);

  useEffect(() => {
    if (!autoRefresh || subTab !== 'logs') return;
    const t = setInterval(() => {
      if (!document.hidden) fetchLogs();
    }, 4000);
    return () => clearInterval(t);
  }, [autoRefresh, subTab, logFile]);

  // --- Cross-Reference & Safe Rename state ---
  const [xrefQuery, setXrefQuery] = useState('');
  const [xrefResult, setXrefResult] = useState<Awaited<ReturnType<typeof api.findUsages>> | null>(null);
  const [xrefLoading, setXrefLoading] = useState(false);

  const [renameFrom, setRenameFrom] = useState('');
  const [renameTo, setRenameTo] = useState('');
  const [renamePreview, setRenamePreview] = useState<Awaited<ReturnType<typeof api.safeRenameId>> | null>(null);
  const [renameBusy, setRenameBusy] = useState(false);

  // --- Python Tools Runner state ---
  const [scripts, setScripts] = useState<Awaited<ReturnType<typeof api.listDevScripts>>['tools']>([]);
  const [runningId, setRunningId] = useState<string | null>(null);
  const [scriptOutput, setScriptOutput] = useState<Awaited<ReturnType<typeof api.runDevScript>> | null>(null);

  useEffect(() => {
    if (subTab === 'scripts') {
      api.listDevScripts().then((r) => setScripts(r.tools)).catch(() => {});
    }
  }, [subTab]);

  const filteredLogEntries = (logData?.entries || []).filter((e) => {
    if (logCategory !== 'all' && e.category !== logCategory) return false;
    if (logSearch && !e.text.toLowerCase().includes(logSearch.toLowerCase())) return false;
    return true;
  });

  const handleFindUsages = async () => {
    if (xrefQuery.trim().length < 2) return;
    setXrefLoading(true);
    try {
      setXrefResult(await api.findUsages(xrefQuery.trim()));
    } catch (e) {
      notify(`Помилка пошуку: ${String(e)}`, 'error');
    } finally {
      setXrefLoading(false);
    }
  };

  const handlePreviewRename = async () => {
    setRenameBusy(true);
    try {
      setRenamePreview(await api.safeRenameId(renameFrom, renameTo, true));
    } catch (e) {
      notify(String(e), 'error');
    } finally {
      setRenameBusy(false);
    }
  };

  const handleExecuteRename = async () => {
    if (!renamePreview || renamePreview.totalReplacements === 0) return;
    const ok = await confirmDialog({
      title: 'Підтвердити Safe Rename ID',
      message: `Замінити "${renamePreview.oldId}" → "${renamePreview.newId}" (${renamePreview.totalReplacements} входжень у ${renamePreview.affectedFiles.length} файлах)?`,
      confirmLabel: 'Перейменувати',
      danger: true,
    });
    if (!ok) return;
    setRenameBusy(true);
    try {
      const res = await api.safeRenameId(renamePreview.oldId, renamePreview.newId, false);
      notify(`Успішно замінено ${res.totalReplacements} входжень у ${res.affectedFiles.length} файлах`, 'success');
      setRenamePreview(null);
      onRefreshIndex?.();
    } catch (e) {
      notify(String(e), 'error');
    } finally {
      setRenameBusy(false);
    }
  };

  const handleRunScript = async (id: string) => {
    setRunningId(id);
    setScriptOutput(null);
    try {
      const res = await api.runDevScript(id);
      setScriptOutput(res);
      notify(res.ok ? `Скрипт виконано за ${(res.durationMs / 1000).toFixed(2)}с` : 'Скрипт завершився з помилкою', res.ok ? 'success' : 'error');
    } catch (e) {
      notify(String(e), 'error');
    } finally {
      setRunningId(null);
    }
  };

  return (
    <div className="flex h-full flex-col overflow-hidden">
      {/* Sub-navigation */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 bg-slate-900/90 px-4 py-2.5">
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => setSubTab('logs')}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
              subTab === 'logs'
                ? 'bg-amber-500/20 text-amber-300 ring-1 ring-amber-500/30'
                : 'text-slate-400 hover:bg-slate-800 hover:text-white'
            }`}
          >
            <Terminal className="h-3.5 w-3.5" /> HOI4 Live Logs
          </button>
          <button
            type="button"
            onClick={() => setSubTab('xref')}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
              subTab === 'xref'
                ? 'bg-amber-500/20 text-amber-300 ring-1 ring-amber-500/30'
                : 'text-slate-400 hover:bg-slate-800 hover:text-white'
            }`}
          >
            <Replace className="h-3.5 w-3.5" /> Find Usages &amp; Safe Rename
          </button>
          <button
            type="button"
            onClick={() => setSubTab('scripts')}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
              subTab === 'scripts'
                ? 'bg-amber-500/20 text-amber-300 ring-1 ring-amber-500/30'
                : 'text-slate-400 hover:bg-slate-800 hover:text-white'
            }`}
          >
            <Play className="h-3.5 w-3.5" /> Симуляції та Python Tools
          </button>
        </div>
      </div>

      {/* Tab 1: HOI4 Live Logs */}
      {subTab === 'logs' && (
        <div className="flex flex-1 flex-col overflow-hidden p-4">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <select
                aria-label="Файл логів HOI4"
                value={logFile}
                onChange={(e) => setLogFile(e.target.value)}
                className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
              >
                <option value="error.log">error.log</option>
                <option value="game.log">game.log</option>
                <option value="exceptions.log">exceptions.log</option>
                <option value="setup.log">setup.log</option>
              </select>

              <select
                aria-label="Категорія логів"
                value={logCategory}
                onChange={(e) => setLogCategory(e.target.value)}
                className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
              >
                <option value="all">Усі категорії</option>
                <option value="script">Скрипти ({logData?.counts.script ?? 0})</option>
                <option value="map">Карта ({logData?.counts.map ?? 0})</option>
                <option value="loc">Локалізація ({logData?.counts.loc ?? 0})</option>
                <option value="gfx">GFX / Текстури ({logData?.counts.gfx ?? 0})</option>
              </select>

              <div className="relative">
                <Search className="absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-500" />
                <input
                  type="text"
                  value={logSearch}
                  onChange={(e) => setLogSearch(e.target.value)}
                  placeholder="Фільтр тексту..."
                  className="rounded-lg border border-slate-700 bg-slate-950 py-1.5 pl-8 pr-3 text-xs text-white"
                />
              </div>
            </div>

            <div className="flex items-center gap-2">
              <label className="flex cursor-pointer items-center gap-1.5 text-xs text-slate-300">
                <input
                  type="checkbox"
                  checked={autoRefresh}
                  onChange={(e) => setAutoRefresh(e.target.checked)}
                  className="rounded border-slate-600 bg-slate-900 accent-amber-500"
                />
                Автооновлення (4с)
              </label>
              <button
                type="button"
                onClick={fetchLogs}
                disabled={logLoading}
                className="inline-flex items-center gap-1.5 rounded-lg bg-amber-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-amber-400"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${logLoading ? 'animate-spin' : ''}`} />
                Оновити
              </button>
            </div>
          </div>

          {logData && !logData.found ? (
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-6 text-center text-xs text-slate-400">
              Файл логів не знайдено за шляхом: <span className="font-mono text-slate-200">{logData.path}</span>
              <br />
              Запустіть HOI4 із прапорцями <code className="text-amber-300">-debug -crash_data_log</code>, щоб згенерувати логи.
            </div>
          ) : (
            <div className="flex-1 overflow-y-auto rounded-xl border border-slate-800 bg-slate-950 p-2 font-mono text-[11px]">
              {filteredLogEntries.length === 0 ? (
                <div className="flex items-center justify-center gap-2 p-8 text-emerald-400">
                  <CheckCircle2 className="h-4 w-4" /> Записів за цим фільтром немає.
                </div>
              ) : (
                filteredLogEntries.map((entry) => (
                  <div
                    key={entry.lineNumber}
                    className={`mb-1 flex items-start gap-2 rounded-md px-2 py-1 ${
                      entry.severity === 'error'
                        ? 'bg-rose-500/10 text-rose-200'
                        : 'bg-slate-900/70 text-slate-300'
                    }`}
                  >
                    {entry.severity === 'error' ? (
                      <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-rose-400" />
                    ) : (
                      <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-400" />
                    )}
                    <span className="w-10 shrink-0 text-right text-slate-500">{entry.lineNumber}</span>
                    <span className="flex-1 break-all">{entry.text}</span>
                    {entry.file && (
                      <span className="shrink-0 rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-amber-300">
                        {entry.file}{entry.fileLine ? `:${entry.fileLine}` : ''}
                      </span>
                    )}
                  </div>
                ))
              )}
            </div>
          )}
        </div>
      )}

      {/* Tab 2: Cross-Reference & Safe Rename */}
      {subTab === 'xref' && (
        <div className="grid flex-1 grid-cols-1 gap-4 overflow-y-auto p-4 lg:grid-cols-2">
          {/* Find Usages */}
          <div className="flex flex-col rounded-xl border border-slate-800 bg-slate-900/60 p-4">
            <h3 className="flex items-center gap-2 text-sm font-bold text-white">
              <Search className="h-4 w-4 text-amber-400" />
              Пошук усіх використань (Find Usages)
            </h3>
            <p className="mt-1 text-xs text-slate-400">
              Шукає ID фокусу, події, ідеї, змінної або прапорця по всіх файлах у <code>mod/</code>.
            </p>
            <div className="mt-3 flex gap-2">
              <input
                type="text"
                value={xrefQuery}
                onChange={(e) => setXrefQuery(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && handleFindUsages()}
                placeholder="Напр. HLS_defend_holoskiv або roshen_chocolates"
                className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 font-mono text-xs text-white"
              />
              <button
                type="button"
                onClick={handleFindUsages}
                disabled={xrefLoading}
                className="rounded-lg bg-amber-500 px-3.5 py-1.5 text-xs font-semibold text-slate-950 hover:bg-amber-400"
              >
                Знайти
              </button>
            </div>
            {xrefResult && (
              <div className="mt-3 flex-1 space-y-1.5 overflow-y-auto">
                <div className="text-[11px] text-slate-400">
                  Знайдено: <span className="font-bold text-amber-300">{xrefResult.total}</span>
                </div>
                {xrefResult.matches.map((m, i) => (
                  <div key={i} className="rounded-lg border border-slate-800 bg-slate-950/80 p-2 font-mono text-[11px]">
                    <div className="flex items-center gap-1.5 text-amber-300">
                      <FileCode2 className="h-3 w-3" />
                      <span>{m.file}:{m.line}</span>
                    </div>
                    <div className="mt-1 truncate text-slate-300">{m.preview}</div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Safe Rename */}
          <div className="flex flex-col rounded-xl border border-slate-800 bg-slate-900/60 p-4">
            <h3 className="flex items-center gap-2 text-sm font-bold text-white">
              <Replace className="h-4 w-4 text-emerald-400" />
              Безпечне перейменування ID (Safe Rename)
            </h3>
            <p className="mt-1 text-xs text-slate-400">
              Перейменовує ID по всьому моду (фокуси, prerequisite, події, рішення, локалізація) з попереднім Dry-Run.
            </p>
            <div className="mt-3 space-y-2">
              <input
                type="text"
                value={renameFrom}
                onChange={(e) => setRenameFrom(e.target.value)}
                placeholder="Старий ID (напр. str_focus_tree_focus_20)"
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 font-mono text-xs text-white"
              />
              <input
                type="text"
                value={renameTo}
                onChange={(e) => setRenameTo(e.target.value)}
                placeholder="Новий ID (напр. STR_industrial_expansion)"
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 font-mono text-xs text-white"
              />
              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={renameBusy}
                  onClick={handlePreviewRename}
                  className="rounded-lg border border-amber-500/40 bg-amber-500/15 px-3 py-1.5 text-xs font-semibold text-amber-300 hover:bg-amber-500/25"
                >
                  Попередній перегляд (Dry-Run)
                </button>
                {renamePreview && renamePreview.totalReplacements > 0 && (
                  <button
                    type="button"
                    disabled={renameBusy}
                    onClick={handleExecuteRename}
                    className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500"
                  >
                    Застосувати ({renamePreview.totalReplacements})
                  </button>
                )}
              </div>
            </div>

            {renamePreview && (
              <div className="mt-3 space-y-1.5 rounded-lg border border-slate-800 bg-slate-950 p-3 text-xs">
                <div className="font-semibold text-slate-200">
                  Входжень: <span className="text-amber-300">{renamePreview.totalReplacements}</span> у{' '}
                  {renamePreview.affectedFiles.length} файлах
                </div>
                {renamePreview.affectedFiles.map((f) => (
                  <div key={f.file} className="flex justify-between font-mono text-[11px] text-slate-400">
                    <span>{f.file}</span>
                    <span className="text-emerald-400">×{f.count}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Tab 3: Python Tools & Balance Simulations */}
      {subTab === 'scripts' && (
        <div className="flex flex-1 flex-col gap-4 overflow-y-auto p-4">
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {scripts.map((s) => (
              <div
                key={s.id}
                className="flex flex-col justify-between rounded-xl border border-slate-800 bg-slate-900/70 p-4"
              >
                <div>
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="text-sm font-bold text-white">{s.name}</h3>
                    <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[10px] text-amber-300">
                      tools/{s.script}
                    </span>
                  </div>
                  <p className="mt-1.5 text-xs text-slate-400">{s.description}</p>
                </div>
                <div className="mt-4 flex justify-end">
                  <button
                    type="button"
                    disabled={!s.available || runningId !== null}
                    onClick={() => handleRunScript(s.id)}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50"
                  >
                    <Play className="h-3.5 w-3.5" />
                    {runningId === s.id ? 'Виконується...' : 'Запустити'}
                  </button>
                </div>
              </div>
            ))}
          </div>

          {scriptOutput && (
            <div className="flex flex-1 flex-col overflow-hidden rounded-xl border border-slate-800 bg-slate-950">
              <div className="flex items-center justify-between border-b border-slate-800 px-3 py-2 text-xs">
                <span className={scriptOutput.ok ? 'font-semibold text-emerald-400' : 'font-semibold text-rose-400'}>
                  {scriptOutput.ok ? 'Успішно виконано' : 'Помилка виконання'}
                </span>
                <span className="flex items-center gap-1 text-slate-400">
                  <Clock className="h-3.5 w-3.5" /> {(scriptOutput.durationMs / 1000).toFixed(2)}s
                </span>
              </div>
              <pre className="flex-1 overflow-auto p-3 font-mono text-[11px] leading-relaxed text-slate-200">
                {scriptOutput.stdout}
                {scriptOutput.stderr ? `\n--- STDERR ---\n${scriptOutput.stderr}` : ''}
              </pre>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
