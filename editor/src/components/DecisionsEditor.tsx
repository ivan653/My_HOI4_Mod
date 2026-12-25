import React, { useEffect, useState } from 'react';
import { Plus, Save, Trash2, CheckCircle2, FilePlus2, Timer } from 'lucide-react';
import type { DecisionCategoryData, DecisionData, DecisionsPayload, ModIndex } from '../types';
import { api } from '../api';
import { ScriptBuilder } from './ScriptBuilder';
import { useCtrlS, useStudio } from './StudioContext';

interface DecisionsEditorProps {
  modIndex: ModIndex | null;
  onRefreshIndex: () => void;
}

export const DecisionsEditor: React.FC<DecisionsEditorProps> = ({ modIndex, onRefreshIndex }) => {
  const { notify, promptDialog, setTabDirty } = useStudio();
  const [data, setData] = useState<DecisionsPayload>({ categories: [], decisionFiles: [] });
  const [fileIdx, setFileIdx] = useState(0);
  const [groupIdx, setGroupIdx] = useState(0);
  const [decIdx, setDecIdx] = useState(0);
  const [saving, setSaving] = useState(false);
  const [status, setStatus] = useState<string | null>(null);

  useEffect(() => {
    api.getDecisions().then(setData);
  }, []);

  const currentFile = data.decisionFiles[fileIdx];
  const currentGroup = currentFile?.groups[groupIdx];
  const currentDecision = currentGroup?.decisions[decIdx] || null;

  const updateDecision = (updater: (d: DecisionData) => DecisionData) => {
    setTabDirty('decisions', true);
    setData((prev) => ({
      ...prev,
      decisionFiles: prev.decisionFiles.map((f, fi) =>
        fi === fileIdx
          ? {
              ...f,
              groups: f.groups.map((g, gi) =>
                gi === groupIdx
                  ? { ...g, decisions: g.decisions.map((d, di) => (di === decIdx ? updater(d) : d)) }
                  : g
              ),
            }
          : f
      ),
    }));
  };

  const addCategoryAndFile = async () => {
    const raw = await promptDialog({
      title: 'Нова категорія рішень',
      message: 'Введіть ID категорії (напр. HLS_economy_decisions):',
      defaultValue: 'HLS_decisions',
      pattern: /^[a-zA-Z0-9_]+$/,
      patternError: 'Дозволені лише латиниця, цифри та _',
    });
    if (!raw) return;
    const id = raw.trim().replace(/[^a-zA-Z0-9_]/g, '');
    const catFile = `common/decisions/categories/${id}_categories.txt`;
    const decFile = `common/decisions/${id}.txt`;
    const newCat: DecisionCategoryData = {
      id,
      icon: 'generic_political_actions',
      priority: 10,
      allowed: { type: 'block', key: 'allowed', op: '=', children: [] },
      visible: { type: 'block', key: 'visible', op: '=', children: [] },
      locName: id,
      locDesc: '',
    };
    setData((prev) => ({
      categories: [...prev.categories, { file: catFile, categories: [newCat] }],
      decisionFiles: [...prev.decisionFiles, { file: decFile, groups: [{ category: id, decisions: [] }] }],
    }));
    setFileIdx(data.decisionFiles.length);
    setGroupIdx(0);
    setDecIdx(0);
  };

  const addDecision = () => {
    if (!currentGroup) return;
    const num = currentGroup.decisions.length + 1;
    const id = `${currentGroup.category}_action_${num}`;
    const newDec: DecisionData = {
      id,
      icon: 'generic_operation',
      cost: 25,
      days_remove: 30,
      days_re_enable: 0,
      fire_only_once: false,
      is_good: true,
      days_mission_timeout: null,
      allowed: { type: 'block', key: 'allowed', op: '=', children: [] },
      available: { type: 'block', key: 'available', op: '=', children: [] },
      visible: { type: 'block', key: 'visible', op: '=', children: [] },
      complete_effect: { type: 'block', key: 'complete_effect', op: '=', children: [] },
      remove_effect: { type: 'block', key: 'remove_effect', op: '=', children: [] },
      timeout_effect: { type: 'block', key: 'timeout_effect', op: '=', children: [] },
      ai_will_do: {
        type: 'block',
        key: 'ai_will_do',
        op: '=',
        children: [{ type: 'prop', key: 'factor', op: '=', value: '1' }],
      },
      locName: `Нове рішення #${num}`,
      locDesc: '',
    };
    setData((prev) => ({
      ...prev,
      decisionFiles: prev.decisionFiles.map((f, fi) =>
        fi === fileIdx
          ? {
              ...f,
              groups: f.groups.map((g, gi) =>
                gi === groupIdx ? { ...g, decisions: [...g.decisions, newDec] } : g
              ),
            }
          : f
      ),
    }));
    setDecIdx(currentGroup.decisions.length);
  };

  const handleSave = async () => {
    setSaving(true);
    setStatus(null);
    try {
      for (const cf of data.categories) {
        await api.saveDecisionCategories(cf.file, cf.categories);
      }
      if (currentFile) {
        await api.saveDecisions(currentFile.file, currentFile.groups);
      }
      const locEntries: Record<string, string> = {};
      for (const cf of data.categories) {
        for (const c of cf.categories) {
          if (c.locName) locEntries[c.id] = c.locName;
          if (c.locDesc) locEntries[`${c.id}_desc`] = c.locDesc;
        }
      }
      if (currentFile) {
        for (const g of currentFile.groups) {
          for (const d of g.decisions) {
            if (d.locName) locEntries[d.id] = d.locName;
            if (d.locDesc) locEntries[`${d.id}_desc`] = d.locDesc;
          }
        }
      }
      if (Object.keys(locEntries).length > 0) {
        const base = currentFile?.file.split(/[\\/]/).pop()?.replace(/\.txt$/i, '') || 'decisions';
        await api.upsertLocalisation(locEntries, `localisation/english/${base}_l_english.yml`);
      }
      setTabDirty('decisions', false);
      notify('Рішення та локалізацію збережено!', 'success');
      setStatus('Рішення та категорії збережено!');
      onRefreshIndex();
    } catch (e) {
      setStatus(`Помилка: ${String(e)}`);
    } finally {
      setSaving(false);
    }
  };

  useCtrlS(handleSave);

  return (
    <div className="flex h-full flex-col overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 bg-slate-900/90 px-4 py-2.5">
        <div className="flex flex-wrap items-center gap-2">
          {data.decisionFiles.length > 0 && (
            <select
              value={fileIdx}
              onChange={(e) => {
                setFileIdx(Number(e.target.value));
                setGroupIdx(0);
                setDecIdx(0);
              }}
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-slate-100"
            >
              {data.decisionFiles.map((f, i) => (
                <option key={f.file} value={i}>
                  {f.file}
                </option>
              ))}
            </select>
          )}

          <button
            onClick={addCategoryAndFile}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs text-slate-200 hover:bg-slate-700"
          >
            <FilePlus2 className="h-3.5 w-3.5" />
            Нова категорія
          </button>

          <button
            onClick={addDecision}
            disabled={!currentGroup}
            className="inline-flex items-center gap-1.5 rounded-lg bg-amber-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-amber-400 disabled:opacity-40"
          >
            <Plus className="h-3.5 w-3.5" />
            Додати рішення
          </button>
        </div>

        <div className="flex items-center gap-3">
          {status && (
            <span className="inline-flex items-center gap-1 text-xs text-emerald-400">
              <CheckCircle2 className="h-3.5 w-3.5" />
              {status}
            </span>
          )}
          <button
            onClick={handleSave}
            disabled={saving}
            className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500"
          >
            <Save className="h-3.5 w-3.5" />
            {saving ? 'Збереження...' : 'Зберегти'}
          </button>
        </div>
      </div>

      <div className="flex flex-1 overflow-hidden">
        <div className="w-72 shrink-0 overflow-y-auto border-r border-slate-800 bg-slate-900/50 p-3">
          <div className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            Категорія: {currentGroup?.category || 'немає'}
          </div>
          <div className="space-y-1.5">
            {currentGroup?.decisions.map((d, idx) => (
              <button
                key={`${d.id}-${idx}`}
                onClick={() => setDecIdx(idx)}
                className={`flex w-full flex-col rounded-lg border px-3 py-2 text-left transition ${
                  idx === decIdx
                    ? 'border-amber-500/60 bg-amber-500/10'
                    : 'border-slate-800 bg-slate-950/60 hover:border-slate-700'
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="truncate text-xs font-semibold text-white">
                    {d.locName || d.id}
                  </span>
                  {d.days_mission_timeout !== null && (
                    <Timer className="h-3.5 w-3.5 text-rose-400" />
                  )}
                </div>
                <span className="mt-0.5 truncate font-mono text-[10px] text-slate-400">
                  {d.id} · {d.cost} PP
                </span>
              </button>
            ))}
          </div>
        </div>

        <div className="flex-1 overflow-y-auto p-6">
          {!currentDecision ? (
            <div className="text-sm text-slate-500">
              Створіть категорію та додайте перше рішення або місію.
            </div>
          ) : (
            <div className="mx-auto max-w-4xl space-y-5">
              <div className="flex items-center justify-between">
                <h2 className="text-base font-bold text-white">{currentDecision.id}</h2>
                <button
                  onClick={() => {
                    setData((prev) => ({
                      ...prev,
                      decisionFiles: prev.decisionFiles.map((f, fi) =>
                        fi === fileIdx
                          ? {
                              ...f,
                              groups: f.groups.map((g, gi) =>
                                gi === groupIdx
                                  ? { ...g, decisions: g.decisions.filter((_, i) => i !== decIdx) }
                                  : g
                              ),
                            }
                          : f
                      ),
                    }));
                    setDecIdx(0);
                  }}
                  className="inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-xs text-rose-400 hover:bg-rose-500/10"
                >
                  <Trash2 className="h-3.5 w-3.5" /> Видалити
                </button>
              </div>

              <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/60 p-4">
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div>
                    <label className="mb-1 block text-[11px] text-slate-400">Назва у грі</label>
                    <input
                      type="text"
                      value={currentDecision.locName}
                      onChange={(e) =>
                        updateDecision((d) => ({ ...d, locName: e.target.value }))
                      }
                      className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-[11px] text-slate-400">Технічний ID</label>
                    <input
                      type="text"
                      value={currentDecision.id}
                      onChange={(e) => updateDecision((d) => ({ ...d, id: e.target.value }))}
                      className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 font-mono text-xs text-amber-300"
                    />
                  </div>
                </div>
                <div>
                  <label className="mb-1 block text-[11px] text-slate-400">Опис</label>
                  <textarea
                    rows={2}
                    value={currentDecision.locDesc}
                    onChange={(e) => updateDecision((d) => ({ ...d, locDesc: e.target.value }))}
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-slate-200"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3 rounded-xl border border-slate-800 bg-slate-900/60 p-4 sm:grid-cols-4">
                <div>
                  <label className="mb-1 block text-[11px] text-slate-400">Вартість (PP)</label>
                  <input
                    type="number"
                    value={currentDecision.cost}
                    onChange={(e) =>
                      updateDecision((d) => ({ ...d, cost: Number(e.target.value) || 0 }))
                    }
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-[11px] text-slate-400">Тривалість (днів)</label>
                  <input
                    type="number"
                    value={currentDecision.days_remove}
                    onChange={(e) =>
                      updateDecision((d) => ({ ...d, days_remove: Number(e.target.value) || 0 }))
                    }
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-[11px] text-slate-400">Перезарядка (днів)</label>
                  <input
                    type="number"
                    value={currentDecision.days_re_enable}
                    onChange={(e) =>
                      updateDecision((d) => ({
                        ...d,
                        days_re_enable: Number(e.target.value) || 0,
                      }))
                    }
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-[11px] text-slate-400">
                    Таймер місії (пусто = звичайне рішення)
                  </label>
                  <input
                    type="number"
                    value={currentDecision.days_mission_timeout ?? ''}
                    placeholder="Напр. 60"
                    onChange={(e) =>
                      updateDecision((d) => ({
                        ...d,
                        days_mission_timeout: e.target.value ? Number(e.target.value) : null,
                      }))
                    }
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
                  />
                </div>
              </div>

              <ScriptBuilder
                title="Цільова країна — таргетоване рішення (target_trigger)"
                mode="trigger"
                ast={
                  currentDecision.target_trigger || {
                    type: 'block',
                    key: 'target_trigger',
                    op: '=',
                    children: [],
                  }
                }
                onChange={(next) => updateDecision((d) => ({ ...d, target_trigger: next }))}
                modIndex={modIndex}
              />

              <ScriptBuilder
                title="Доступно (available)"
                mode="trigger"
                ast={currentDecision.available}
                onChange={(next) => updateDecision((d) => ({ ...d, available: next }))}
                modIndex={modIndex}
              />

              <ScriptBuilder
                title="Видимо (visible)"
                mode="trigger"
                ast={currentDecision.visible}
                onChange={(next) => updateDecision((d) => ({ ...d, visible: next }))}
                modIndex={modIndex}
              />

              <ScriptBuilder
                title="Тимчасові модифікатори поки рішення активне (modifier)"
                mode="any"
                ast={
                  currentDecision.modifier || {
                    type: 'block',
                    key: 'modifier',
                    op: '=',
                    children: [],
                  }
                }
                onChange={(next) => updateDecision((d) => ({ ...d, modifier: next }))}
                modIndex={modIndex}
              />

              <ScriptBuilder
                title="Ефект при натисканні (complete_effect)"
                mode="effect"
                ast={currentDecision.complete_effect}
                onChange={(next) => updateDecision((d) => ({ ...d, complete_effect: next }))}
                modIndex={modIndex}
              />

              <ScriptBuilder
                title="Ефект після завершення (remove_effect)"
                mode="effect"
                ast={currentDecision.remove_effect}
                onChange={(next) => updateDecision((d) => ({ ...d, remove_effect: next }))}
                modIndex={modIndex}
              />
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
