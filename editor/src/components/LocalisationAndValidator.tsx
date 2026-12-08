import React, { useEffect, useState } from 'react';
import {
  Search,
  Save,
  Plus,
  CheckCircle2,
  AlertCircle,
  AlertTriangle,
  RefreshCw,
} from 'lucide-react';
import { api } from '../api';
import type { ValidationResult } from '../types';

export const LocalisationEditor: React.FC = () => {
  const [byFile, setByFile] = useState<
    Record<string, { language: string; entries: Record<string, { value: string; version: string }> }>
  >({});
  const [selectedFile, setSelectedFile] = useState<string>('');
  const [search, setSearch] = useState('');
  const [saving, setSaving] = useState(false);
  const [status, setStatus] = useState<string | null>(null);

  useEffect(() => {
    api.getLocalisation('english').then((res) => {
      setByFile(res.byFile);
      const first = Object.keys(res.byFile)[0] || '';
      setSelectedFile(first);
    });
  }, []);

  const current = byFile[selectedFile];
  const entries = current
    ? Object.entries(current.entries).filter(
        ([k, v]) =>
          !search ||
          k.toLowerCase().includes(search.toLowerCase()) ||
          v.value.toLowerCase().includes(search.toLowerCase())
      )
    : [];

  const handleSave = async () => {
    if (!selectedFile || !current) return;
    setSaving(true);
    setStatus(null);
    try {
      const flat: Record<string, string> = {};
      for (const [k, v] of Object.entries(current.entries)) {
        flat[k] = v.value;
      }
      await api.upsertLocalisation(flat, selectedFile, 'english');
      setStatus('Збережено у UTF-8 BOM!');
    } catch (e) {
      setStatus(`Помилка: ${String(e)}`);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="flex h-full flex-col overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 bg-slate-900/90 px-4 py-2.5">
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={selectedFile}
            onChange={(e) => setSelectedFile(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-slate-100"
          >
            {Object.keys(byFile).map((f) => (
              <option key={f} value={f}>
                {f}
              </option>
            ))}
          </select>

          <div className="relative">
            <Search className="absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-500" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Пошук ключа або тексту..."
              className="rounded-lg border border-slate-700 bg-slate-950 py-1.5 pl-8 pr-3 text-xs text-white"
            />
          </div>

          <button
            onClick={() => {
              const k = prompt('Введіть новий ключ локалізації:');
              if (!k || !current) return;
              setByFile((prev) => ({
                ...prev,
                [selectedFile]: {
                  ...current,
                  entries: { ...current.entries, [k.trim()]: { value: '', version: '0' } },
                },
              }));
            }}
            className="inline-flex items-center gap-1 rounded-lg bg-amber-500/15 px-2.5 py-1.5 text-xs font-medium text-amber-300"
          >
            <Plus className="h-3.5 w-3.5" /> Додати ключ
          </button>
        </div>

        <div className="flex items-center gap-3">
          {status && (
            <span className="inline-flex items-center gap-1 text-xs text-emerald-400">
              <CheckCircle2 className="h-3.5 w-3.5" /> {status}
            </span>
          )}
          <button
            onClick={handleSave}
            disabled={saving || !selectedFile}
            className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500"
          >
            <Save className="h-3.5 w-3.5" /> Зберегти
          </button>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-4">
        <div className="mx-auto max-w-5xl space-y-2">
          {entries.map(([key, item]) => (
            <div
              key={key}
              className="grid grid-cols-1 items-center gap-2 rounded-lg border border-slate-800 bg-slate-900/60 p-2.5 sm:grid-cols-12"
            >
              <div className="truncate font-mono text-xs text-amber-300 sm:col-span-4">{key}</div>
              <input
                type="text"
                value={item.value}
                onChange={(e) =>
                  setByFile((prev) => ({
                    ...prev,
                    [selectedFile]: {
                      ...current,
                      entries: {
                        ...current.entries,
                        [key]: { ...item, value: e.target.value },
                      },
                    },
                  }))
                }
                className="rounded-md border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white sm:col-span-8"
              />
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};

export const ValidatorPanel: React.FC = () => {
  const [result, setResult] = useState<ValidationResult | null>(null);
  const [loading, setLoading] = useState(false);

  const runCheck = async () => {
    setLoading(true);
    try {
      setResult(await api.validateMod());
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    runCheck();
  }, []);

  return (
    <div className="h-full overflow-y-auto p-6">
      <div className="mx-auto max-w-4xl space-y-6">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-lg font-bold text-white">Валідатор цілісності моду (HOI4 1.20)</h2>
            <p className="text-xs text-slate-400">
              Перевірка дублікатів ID, битих посилань, обов’язкового default-дерева та локалізації
            </p>
          </div>
          <button
            onClick={runCheck}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-lg bg-amber-500 px-3.5 py-2 text-xs font-semibold text-slate-950 hover:bg-amber-400"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            Перевірити зараз
          </button>
        </div>

        {result && (
          <>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-3">
                <div className="text-[11px] text-slate-400">Помилки</div>
                <div className="mt-1 text-2xl font-bold text-rose-400">{result.summary.errors}</div>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-3">
                <div className="text-[11px] text-slate-400">Попередження</div>
                <div className="mt-1 text-2xl font-bold text-amber-400">
                  {result.summary.warnings}
                </div>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-3">
                <div className="text-[11px] text-slate-400">Країн / Стейтів</div>
                <div className="mt-1 text-xl font-bold text-white">
                  {result.summary.countries} / {result.summary.states}
                </div>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-3">
                <div className="text-[11px] text-slate-400">Фокусів</div>
                <div className="mt-1 text-xl font-bold text-white">{result.summary.focuses}</div>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-3">
                <div className="text-[11px] text-slate-400">Подій / Ідей</div>
                <div className="mt-1 text-xl font-bold text-white">
                  {result.summary.events} / {result.summary.ideas}
                </div>
              </div>
            </div>

            <div className="space-y-2">
              {result.issues.length === 0 ? (
                <div className="flex items-center gap-2 rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-4 text-sm text-emerald-300">
                  <CheckCircle2 className="h-5 w-5" />
                  Чудово! Жодних помилок чи попереджень не знайдено.
                </div>
              ) : (
                result.issues.map((issue, idx) => (
                  <div
                    key={idx}
                    className={`flex items-start gap-3 rounded-xl border p-3.5 ${
                      issue.severity === 'error'
                        ? 'border-rose-500/30 bg-rose-500/10'
                        : 'border-amber-500/30 bg-amber-500/10'
                    }`}
                  >
                    {issue.severity === 'error' ? (
                      <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
                    ) : (
                      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
                    )}
                    <div className="min-w-0 flex-1">
                      <div className="text-xs font-medium text-white">{issue.message}</div>
                      <div className="mt-0.5 font-mono text-[11px] text-slate-400">
                        {issue.file} {issue.itemId ? `· ${issue.itemId}` : ''}
                      </div>
                    </div>
                  </div>
                ))
              )}
            </div>
          </>
        )}
      </div>
    </div>
  );
};
