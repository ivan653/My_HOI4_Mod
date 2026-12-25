import React, { useEffect, useState } from 'react';
import {
  Search,
  Save,
  Plus,
  CheckCircle2,
  AlertCircle,
  AlertTriangle,
  RefreshCw,
  Trash2,
  Wand2,
  ArrowUpRight,
} from 'lucide-react';
import { api } from '../api';
import type { ValidationIssue, ValidationResult } from '../types';
import { useStudio } from './StudioContext';

const HOI4_COLOR_MAP: Record<string, string> = {
  G: 'text-emerald-400',
  R: 'text-rose-400',
  Y: 'text-amber-300',
  C: 'text-cyan-300',
  O: 'text-orange-400',
  W: 'text-white',
  H: 'text-amber-200 font-semibold',
  g: 'text-slate-400',
  b: 'text-sky-400',
};

function renderHoi4Preview(text: string): React.ReactNode {
  if (!text.includes('§')) return null;
  const parts: React.ReactNode[] = [];
  let cls = 'text-slate-200';
  let buf = '';
  let keyIdx = 0;

  const flush = () => {
    if (buf) {
      parts.push(
        <span key={keyIdx++} className={cls}>
          {buf}
        </span>
      );
      buf = '';
    }
  };

  for (let i = 0; i < text.length; i++) {
    if (text[i] === '§' && i + 1 < text.length) {
      flush();
      const code = text[i + 1];
      cls = code === '!' ? 'text-slate-200' : HOI4_COLOR_MAP[code] || 'text-slate-200';
      i++;
    } else {
      buf += text[i];
    }
  }
  flush();
  return <div className="mt-1 text-[11px] leading-snug">{parts}</div>;
}

export const LocalisationEditor: React.FC = () => {
  const { notify, promptDialog } = useStudio();
  const [lang, setLang] = useState<'english' | 'ukrainian' | 'russian'>('english');
  const [byFile, setByFile] = useState<
    Record<string, { language: string; entries: Record<string, { value: string; version: string }> }>
  >({});
  const [selectedFile, setSelectedFile] = useState<string>('');
  const [search, setSearch] = useState('');
  const [saving, setSaving] = useState(false);
  const [deletedKeys, setDeletedKeys] = useState<string[]>([]);

  useEffect(() => {
    api
      .getLocalisation(lang)
      .then((res) => {
        setByFile(res.byFile);
        const first = Object.keys(res.byFile)[0] || '';
        setSelectedFile(first);
        setDeletedKeys([]);
      })
      .catch((e) => notify(`Помилка завантаження локалізації: ${String(e)}`, 'error'));
  }, [lang, notify]);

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
    try {
      const payload: Record<string, string | null> = {};
      for (const [k, v] of Object.entries(current.entries)) {
        payload[k] = v.value;
      }
      for (const dk of deletedKeys) {
        if (!(dk in payload)) payload[dk] = null;
      }
      await api.upsertLocalisation(payload, selectedFile, lang);
      setDeletedKeys([]);
      notify('Локалізацію збережено у UTF-8 BOM!', 'success');
    } catch (e) {
      notify(`Помилка збереження: ${String(e)}`, 'error');
    } finally {
      setSaving(false);
    }
  };

  // Ctrl+S shortcut
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
        e.preventDefault();
        handleSave();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  });

  return (
    <div className="flex h-full flex-col overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 bg-slate-900/90 px-4 py-2.5">
        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Мова локалізації"
            value={lang}
            onChange={(e) => setLang(e.target.value as 'english' | 'ukrainian' | 'russian')}
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-amber-300"
          >
            <option value="english">english</option>
            <option value="ukrainian">ukrainian</option>
            <option value="russian">russian</option>
          </select>

          <select
            aria-label="Файл локалізації"
            value={selectedFile}
            onChange={(e) => {
              setSelectedFile(e.target.value);
              setDeletedKeys([]);
            }}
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
            type="button"
            onClick={async () => {
              if (!current) return;
              const k = await promptDialog({
                title: 'Новий ключ локалізації',
                placeholder: 'напр. HLS_new_focus_desc',
                pattern: /^[A-Za-z0-9_.\-]+$/,
                patternError: 'Дозволені лише латиниця, цифри, _, . та -',
              });
              if (!k) return;
              setByFile((prev) => ({
                ...prev,
                [selectedFile]: {
                  ...current,
                  entries: { ...current.entries, [k]: { value: '', version: '0' } },
                },
              }));
            }}
            className="inline-flex items-center gap-1 rounded-lg bg-amber-500/15 px-2.5 py-1.5 text-xs font-medium text-amber-300 hover:bg-amber-500/25"
          >
            <Plus className="h-3.5 w-3.5" /> Додати ключ
          </button>

          <span className="text-[11px] text-slate-500">Ключів: {entries.length}</span>
        </div>

        <button
          type="button"
          onClick={handleSave}
          disabled={saving || !selectedFile}
          className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50"
        >
          <Save className="h-3.5 w-3.5" /> Зберегти (Ctrl+S)
        </button>
      </div>

      <div className="flex-1 overflow-y-auto p-4">
        <div className="mx-auto max-w-5xl space-y-2">
          {entries.map(([key, item]) => (
            <div
              key={key}
              className="grid grid-cols-1 items-start gap-2 rounded-lg border border-slate-800 bg-slate-900/60 p-2.5 sm:grid-cols-12"
            >
              <div className="truncate pt-1.5 font-mono text-xs text-amber-300 sm:col-span-4">
                {key}
              </div>
              <div className="sm:col-span-7">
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
                  className="w-full rounded-md border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
                />
                {renderHoi4Preview(item.value)}
              </div>
              <div className="flex justify-end pt-1 sm:col-span-1">
                <button
                  type="button"
                  aria-label={`Видалити ключ ${key}`}
                  onClick={() => {
                    const nextEntries = { ...current.entries };
                    delete nextEntries[key];
                    setDeletedKeys((prev) => [...prev, key]);
                    setByFile((prev) => ({
                      ...prev,
                      [selectedFile]: { ...current, entries: nextEntries },
                    }));
                  }}
                  className="rounded p-1 text-slate-500 hover:bg-rose-500/20 hover:text-rose-400"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};

export const ValidatorPanel: React.FC<{ onNavigateTab?: (tab: string) => void }> = ({
  onNavigateTab,
}) => {
  const { notify } = useStudio();
  const [result, setResult] = useState<ValidationResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [filter, setFilter] = useState<'all' | 'error' | 'warning'>('all');
  const [fixingKey, setFixingKey] = useState<string | null>(null);

  const runCheck = async () => {
    setLoading(true);
    try {
      setResult(await api.validateMod());
    } catch (e) {
      notify(`Помилка валідації: ${String(e)}`, 'error');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    runCheck();
  }, []);

  const handleQuickFix = async (issue: ValidationIssue) => {
    if (!issue.quickFix || issue.quickFix.type !== 'create_loc') return;
    setFixingKey(issue.quickFix.key);
    try {
      await api.upsertLocalisation({ [issue.quickFix.key]: issue.quickFix.defaultValue });
      notify(`Створено ключ локалізації "${issue.quickFix.key}"`, 'success');
      await runCheck();
    } catch (e) {
      notify(`Помилка Quick Fix: ${String(e)}`, 'error');
    } finally {
      setFixingKey(null);
    }
  };

  const moduleToTab = (mod: string): string | null => {
    if (mod === 'focuses') return 'focuses';
    if (mod === 'events') return 'events';
    if (mod === 'decisions') return 'decisions';
    if (mod === 'ideas') return 'scripts';
    if (mod === 'localisation') return 'localisation';
    if (mod === 'map') return 'map';
    return null;
  };

  const visibleIssues = (result?.issues || []).filter(
    (i) => filter === 'all' || i.severity === filter
  );

  return (
    <div className="h-full overflow-y-auto p-6">
      <div className="mx-auto max-w-4xl space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-bold text-white">Валідатор цілісності моду (HOI4 1.20)</h2>
            <p className="text-xs text-slate-400">
              Перевірка дублікатів ID, битих посилань, default-дерева, UTF-8 BOM, mobilization_laws,
              custom_cost_text_blocked та replace_path
            </p>
          </div>
          <button
            type="button"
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
              <button
                type="button"
                onClick={() => setFilter(filter === 'error' ? 'all' : 'error')}
                className={`rounded-xl border p-3 text-left transition ${
                  filter === 'error'
                    ? 'border-rose-500 bg-rose-500/15'
                    : 'border-slate-800 bg-slate-900/70 hover:border-slate-700'
                }`}
              >
                <div className="text-[11px] text-slate-400">Помилки</div>
                <div className="mt-1 text-2xl font-bold text-rose-400">{result.summary.errors}</div>
              </button>
              <button
                type="button"
                onClick={() => setFilter(filter === 'warning' ? 'all' : 'warning')}
                className={`rounded-xl border p-3 text-left transition ${
                  filter === 'warning'
                    ? 'border-amber-500 bg-amber-500/15'
                    : 'border-slate-800 bg-slate-900/70 hover:border-slate-700'
                }`}
              >
                <div className="text-[11px] text-slate-400">Попередження</div>
                <div className="mt-1 text-2xl font-bold text-amber-400">
                  {result.summary.warnings}
                </div>
              </button>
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
              {visibleIssues.length === 0 ? (
                <div className="flex items-center gap-2 rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-4 text-sm text-emerald-300">
                  <CheckCircle2 className="h-5 w-5" />
                  Чудово! Жодних помилок чи попереджень за цим фільтром не знайдено.
                </div>
              ) : (
                visibleIssues.map((issue, idx) => {
                  const targetTab = moduleToTab(issue.module);
                  return (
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
                      <div className="flex shrink-0 items-center gap-1.5">
                        {issue.quickFix && (
                          <button
                            type="button"
                            disabled={fixingKey === issue.quickFix.key}
                            onClick={() => handleQuickFix(issue)}
                            className="inline-flex items-center gap-1 rounded-lg bg-emerald-600/90 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-emerald-500 disabled:opacity-50"
                          >
                            <Wand2 className="h-3 w-3" /> Quick Fix
                          </button>
                        )}
                        {targetTab && onNavigateTab && (
                          <button
                            type="button"
                            onClick={() => onNavigateTab(targetTab)}
                            className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-900/80 px-2 py-1 text-[11px] text-slate-200 hover:bg-slate-800"
                          >
                            Відкрити <ArrowUpRight className="h-3 w-3" />
                          </button>
                        )}
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </>
        )}
      </div>
    </div>
  );
};
