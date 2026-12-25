import React, { useEffect, useState } from 'react';
import { Plus, Save, Trash2, CheckCircle2, Sparkles, Zap, Code, Image as ImageIcon, SlidersHorizontal } from 'lucide-react';
import type { AstNode, IdeaData, IdeaFile, ModIndex, OnActionFile, ScriptedFile } from '../types';
import { api } from '../api';
import { ON_ACTION_HOOKS } from '../data/hoi4Catalog';
import { ALL_HOI4_MODIFIERS } from '../data/hoi4Modifiers';
import { ScriptBuilder } from './ScriptBuilder';
import { CountryFlag, GfxIcon, IconPickerModal, ModifierPickerModal, guessTagFromString } from './UiHelpers';
import { useCtrlS, useStudio } from './StudioContext';

interface Props {
  modIndex: ModIndex | null;
  onRefreshIndex: () => void;
}

export const IdeasAndScriptsEditor: React.FC<Props> = ({ modIndex, onRefreshIndex }) => {
  const { notify, promptDialog, setTabDirty } = useStudio();
  const [subTab, setSubTab] = useState<
    'ideas' | 'dynamic_modifiers' | 'on_actions' | 'scripted_effects' | 'scripted_triggers'
  >('ideas');
  const [ideaFiles, setIdeaFiles] = useState<IdeaFile[]>([]);
  const [ideaFileIdx, setIdeaFileIdx] = useState(0);
  const [ideaIdx, setIdeaIdx] = useState(0);

  const [dynFiles, setDynFiles] = useState<
    {
      file: string;
      items: {
        id: string;
        icon: string;
        enable: AstNode;
        modifiers: { key: string; value: string }[];
        locName: string;
      }[];
    }[]
  >([]);
  const [dynFileIdx, setDynFileIdx] = useState(0);
  const [dynIdx, setDynIdx] = useState(0);

  const [onActionFiles, setOnActionFiles] = useState<OnActionFile[]>([]);
  const [oaFileIdx, setOaFileIdx] = useState(0);
  const [oaIdx, setOaIdx] = useState(0);

  const [scriptedFiles, setScriptedFiles] = useState<ScriptedFile[]>([]);
  const [scFileIdx, setScFileIdx] = useState(0);
  const [scIdx, setScIdx] = useState(0);

  const [status, setStatus] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [modPickerOpen, setModPickerOpen] = useState(false);
  const [iconPickerOpen, setIconPickerOpen] = useState(false);

  useEffect(() => {
    api.getIdeas().then(setIdeaFiles);
    api.getOnActions().then(setOnActionFiles);
    api.getDynamicModifiers().then(setDynFiles);
  }, []);

  useEffect(() => {
    if (subTab === 'scripted_effects' || subTab === 'scripted_triggers') {
      api.getScripted(subTab).then((res) => {
        setScriptedFiles(res);
        setScFileIdx(0);
        setScIdx(0);
      });
    }
  }, [subTab]);

  // Ideas helpers
  const curIdeaFile = ideaFiles[ideaFileIdx];
  const curIdeaCat = curIdeaFile?.categories[0];
  const curIdea = curIdeaCat?.ideas[ideaIdx] || null;

  const updateCurIdea = (updater: (i: IdeaData) => IdeaData) => {
    setIdeaFiles((prev) =>
      prev.map((f, fi) =>
        fi === ideaFileIdx
          ? {
              ...f,
              categories: f.categories.map((c, ci) =>
                ci === 0 ? { ...c, ideas: c.ideas.map((it, ii) => (ii === ideaIdx ? updater(it) : it)) } : c
              ),
            }
          : f
      )
    );
  };

  // Dynamic modifiers helpers
  const curDynFile = dynFiles[dynFileIdx];
  const curDyn = curDynFile?.items[dynIdx] || null;

  // On-Actions helpers
  const curOaFile = onActionFiles[oaFileIdx];
  const curOa = curOaFile?.actions[oaIdx] || null;

  // Scripted helpers
  const curScFile = scriptedFiles[scFileIdx];
  const curSc = curScFile?.items[scIdx] || null;

  const handleSave = async () => {
    setSaving(true);
    setStatus(null);
    try {
      if (subTab === 'ideas' && curIdeaFile) {
        await api.saveIdeas(curIdeaFile.file, curIdeaFile.categories);
        const locEntries: Record<string, string> = {};
        for (const cat of curIdeaFile.categories) {
          for (const idea of cat.ideas) {
            if (idea.locName) locEntries[idea.id] = idea.locName;
            if (idea.locDesc) locEntries[`${idea.id}_desc`] = idea.locDesc;
          }
        }
        if (Object.keys(locEntries).length) await api.upsertLocalisation(locEntries);
      } else if (subTab === 'dynamic_modifiers' && curDynFile) {
        await api.saveDynamicModifiers(curDynFile.file, curDynFile.items);
        const locEntries: Record<string, string> = {};
        for (const d of curDynFile.items) {
          if (d.locName) locEntries[d.id] = d.locName;
        }
        if (Object.keys(locEntries).length) {
          const base = curDynFile.file.split(/[\\/]/).pop()?.replace(/\.txt$/i, '') || 'dynamic_modifiers';
          await api.upsertLocalisation(locEntries, `localisation/english/${base}_l_english.yml`);
        }
      } else if (subTab === 'on_actions' && curOaFile) {
        await api.saveOnActions(curOaFile.file, curOaFile.actions);
      } else if ((subTab === 'scripted_effects' || subTab === 'scripted_triggers') && curScFile) {
        await api.saveScripted(subTab, curScFile.file, curScFile.items);
      }
      setStatus('Збережено!');
      setTabDirty('scripts', false);
      notify('Духи / Скрипти збережено!', 'success');
      onRefreshIndex();
    } catch (e) {
      setStatus(`Помилка: ${String(e)}`);
      notify(`Помилка: ${String(e)}`, 'error');
    } finally {
      setSaving(false);
    }
  };

  useCtrlS(handleSave);

  return (
    <div className="flex h-full flex-col overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 bg-slate-900/90 px-4 py-2.5">
        <div className="flex flex-wrap items-center gap-1.5">
          {[
            { id: 'ideas', label: 'Національні духи (Ідеї)', icon: Sparkles },
            { id: 'dynamic_modifiers', label: 'Динамічні модифікатори', icon: SlidersHorizontal },
            { id: 'on_actions', label: 'Тригери гри (On Actions)', icon: Zap },
            { id: 'scripted_effects', label: 'Макроси дій (Scripted Effects)', icon: Code },
            { id: 'scripted_triggers', label: 'Макроси умов (Scripted Triggers)', icon: Code },
          ].map((t) => {
            const Icon = t.icon;
            return (
              <button
                key={t.id}
                onClick={() => {
                  setSubTab(t.id as typeof subTab);
                  setStatus(null);
                }}
                className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                  subTab === t.id
                    ? 'bg-amber-500 text-slate-950'
                    : 'bg-slate-800/80 text-slate-300 hover:bg-slate-700'
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                {t.label}
              </button>
            );
          })}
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

      {/* IDEAS VIEW */}
      {subTab === 'ideas' && (
        <div className="flex flex-1 overflow-hidden">
          <div className="w-72 shrink-0 overflow-y-auto border-r border-slate-800 bg-slate-900/50 p-3">
            <div className="mb-2 flex items-center justify-between">
              <select
                value={ideaFileIdx}
                onChange={(e) => {
                  setIdeaFileIdx(Number(e.target.value));
                  setIdeaIdx(0);
                }}
                className="w-full rounded border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-slate-200"
              >
                {ideaFiles.map((f, i) => (
                  <option key={f.file} value={i}>
                    {f.file}
                  </option>
                ))}
              </select>
            </div>
            <button
              onClick={() => {
                if (!curIdeaFile) return;
                const num = (curIdeaCat?.ideas.length || 0) + 1;
                const newIdea: IdeaData = {
                  id: `mod_spirit_${num}`,
                  picture: 'generic_goods_red_bonus',
                  removal_cost: -1,
                  allowed: { type: 'block', key: 'allowed', op: '=', children: [{ type: 'prop', key: 'always', op: '=', value: 'no' }] },
                  allowed_civil_war: { type: 'block', key: 'allowed_civil_war', op: '=', children: [{ type: 'prop', key: 'always', op: '=', value: 'yes' }] },
                  modifiers: [{ key: 'political_power_factor', value: '0.10' }],
                  locName: `Новий дух #${num}`,
                  locDesc: '',
                };
                setIdeaFiles((prev) =>
                  prev.map((f, fi) =>
                    fi === ideaFileIdx
                      ? {
                          ...f,
                          categories: f.categories.map((c, ci) =>
                            ci === 0 ? { ...c, ideas: [...c.ideas, newIdea] } : c
                          ),
                        }
                      : f
                  )
                );
                setIdeaIdx(curIdeaCat?.ideas.length || 0);
              }}
              className="mb-3 flex w-full items-center justify-center gap-1 rounded-lg bg-amber-500/15 py-1.5 text-xs font-medium text-amber-300 hover:bg-amber-500/25"
            >
              <Plus className="h-3.5 w-3.5" /> Додати нац. дух
            </button>

            <div className="space-y-1.5">
              {curIdeaCat?.ideas.map((idea, idx) => {
                const tag = guessTagFromString(idea.id, modIndex?.countries);
                return (
                  <button
                    key={`${idea.id}-${idx}`}
                    onClick={() => setIdeaIdx(idx)}
                    className={`flex w-full items-center gap-2 rounded-lg border px-2.5 py-2 text-left ${
                      idx === ideaIdx
                        ? 'border-amber-500/60 bg-amber-500/10'
                        : 'border-slate-800 bg-slate-950/60 hover:border-slate-700'
                    }`}
                  >
                    <GfxIcon name={idea.picture} className="h-8 w-8" />
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-1.5">
                        {tag && <CountryFlag tag={tag} size="xs" />}
                        <span className="truncate text-xs font-semibold text-white">
                          {idea.locName || idea.id}
                        </span>
                      </div>
                      <span className="block truncate font-mono text-[10px] text-slate-400">
                        {idea.id} · {idea.modifiers.length} модиф.
                      </span>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>

          <div className="flex-1 overflow-y-auto p-6">
            {curIdea && (
              <div className="mx-auto max-w-3xl space-y-5">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-3">
                    <GfxIcon name={curIdea.picture} className="h-12 w-12 rounded-xl border border-slate-700 bg-slate-900 p-1" />
                    <div>
                      <h2 className="text-base font-bold text-white">{curIdea.locName || curIdea.id}</h2>
                      <div className="font-mono text-xs text-slate-400">{curIdea.id}</div>
                    </div>
                  </div>
                  <button
                    onClick={() => {
                      setIdeaFiles((prev) =>
                        prev.map((f, fi) =>
                          fi === ideaFileIdx
                            ? {
                                ...f,
                                categories: f.categories.map((c, ci) =>
                                  ci === 0 ? { ...c, ideas: c.ideas.filter((_, ii) => ii !== ideaIdx) } : c
                                ),
                              }
                            : f
                        )
                      );
                      setIdeaIdx(0);
                    }}
                    className="inline-flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-xs text-rose-400 hover:bg-rose-500/10"
                  >
                    <Trash2 className="h-3.5 w-3.5" /> Видалити дух
                  </button>
                </div>

                <div className="grid grid-cols-1 gap-3 rounded-xl border border-slate-800 bg-slate-900/60 p-4 sm:grid-cols-2">
                  <div>
                    <label className="mb-1 block text-[11px] text-slate-400">Назва у грі</label>
                    <input
                      type="text"
                      value={curIdea.locName}
                      onChange={(e) => updateCurIdea((i) => ({ ...i, locName: e.target.value }))}
                      className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-[11px] text-slate-400">Технічний ID</label>
                    <input
                      type="text"
                      value={curIdea.id}
                      onChange={(e) => updateCurIdea((i) => ({ ...i, id: e.target.value }))}
                      className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 font-mono text-xs text-amber-300"
                    />
                  </div>
                  <div className="sm:col-span-2">
                    <label className="mb-1 block text-[11px] text-slate-400">Іконка (picture)</label>
                    <div className="flex items-center gap-2">
                      <input
                        type="text"
                        value={curIdea.picture}
                        onChange={(e) => updateCurIdea((i) => ({ ...i, picture: e.target.value }))}
                        className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 font-mono text-xs text-slate-200"
                      />
                      <button
                        type="button"
                        onClick={() => setIconPickerOpen(true)}
                        className="inline-flex items-center gap-1 rounded-lg bg-amber-500/15 px-3 py-1.5 text-xs font-medium text-amber-300 hover:bg-amber-500/25"
                      >
                        <ImageIcon className="h-3.5 w-3.5" /> Галерея іконок
                      </button>
                    </div>
                  </div>
                  <div className="sm:col-span-2">
                    <label className="mb-1 block text-[11px] text-slate-400">Опис</label>
                    <textarea
                      rows={2}
                      value={curIdea.locDesc}
                      onChange={(e) => updateCurIdea((i) => ({ ...i, locDesc: e.target.value }))}
                      className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-slate-200"
                    />
                  </div>
                </div>

                {/* Modifiers (All HOI4 Modifiers & Variables with Search/Filter/Sort) */}
                <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
                  <div className="mb-3 flex items-center justify-between">
                    <h3 className="text-sm font-semibold text-white">
                      Модифікатори та змінні ({curIdea.modifiers.length})
                    </h3>
                    <button
                      type="button"
                      onClick={() => setModPickerOpen(true)}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-amber-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-amber-400"
                    >
                      <SlidersHorizontal className="h-3.5 w-3.5" />
                      Додати модифікатор / змінну
                    </button>
                  </div>

                  <div className="space-y-2">
                    {curIdea.modifiers.map((m, mi) => {
                      const meta = ALL_HOI4_MODIFIERS.find((cm) => cm.key === m.key);
                      return (
                        <div
                          key={mi}
                          className="flex items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950/70 px-3 py-2"
                        >
                          <div>
                            <div className="flex items-center gap-2">
                              <span className="text-xs font-medium text-slate-200">
                                {meta ? meta.label : m.key}
                              </span>
                              {meta && (
                                <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-400">
                                  {meta.category}
                                </span>
                              )}
                            </div>
                            <div className="font-mono text-[10px] text-slate-500">{m.key}</div>
                          </div>
                          <div className="flex items-center gap-2">
                            <input
                              type="text"
                              value={m.value}
                              onChange={(e) =>
                                updateCurIdea((i) => ({
                                  ...i,
                                  modifiers: i.modifiers.map((mod, idx) =>
                                    idx === mi ? { ...mod, value: e.target.value } : mod
                                  ),
                                }))
                              }
                              className="w-28 rounded border border-slate-700 bg-slate-900 px-2 py-1 text-right font-mono text-xs text-amber-300"
                            />
                            <button
                              onClick={() =>
                                updateCurIdea((i) => ({
                                  ...i,
                                  modifiers: i.modifiers.filter((_, idx) => idx !== mi),
                                }))
                              }
                              className="rounded p-1 text-slate-500 hover:text-rose-400"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* DYNAMIC MODIFIERS VIEW */}
      {subTab === 'dynamic_modifiers' && (
        <div className="flex flex-1 overflow-hidden">
          <div className="w-72 shrink-0 overflow-y-auto border-r border-slate-800 bg-slate-900/50 p-3">
            {dynFiles.length > 0 && (
              <select
                value={dynFileIdx}
                onChange={(e) => {
                  setDynFileIdx(Number(e.target.value));
                  setDynIdx(0);
                }}
                className="mb-2 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-slate-200"
              >
                {dynFiles.map((f, i) => (
                  <option key={f.file} value={i}>
                    {f.file}
                  </option>
                ))}
              </select>
            )}
            <button
              onClick={async () => {
                const name = await promptDialog({
                  title: 'Новий динамічний модифікатор',
                  message: 'ID (напр. OTN_constitution_mod):',
                  defaultValue: 'my_dynamic_mod',
                  pattern: /^[A-Za-z0-9_]+$/,
                  patternError: 'Дозволені лише латиниця, цифри та _',
                });
                if (!name) return;
                const clean = name.trim().replace(/[^A-Za-z0-9_]/g, '');
                const newItem = {
                  id: clean,
                  icon: 'GFX_idea_generic_pp_unity_bonus',
                  enable: {
                    type: 'block' as const,
                    key: 'enable',
                    op: '=' as const,
                    children: [{ type: 'prop' as const, key: 'always', op: '=' as const, value: 'yes' }],
                  },
                  modifiers: [{ key: 'stability_factor', value: '0.05' }],
                  locName: clean,
                };
                if (curDynFile) {
                  setDynFiles((prev) =>
                    prev.map((f, i) => (i === dynFileIdx ? { ...f, items: [...f.items, newItem] } : f))
                  );
                  setDynIdx(curDynFile.items.length);
                } else {
                  setDynFiles([{ file: 'common/dynamic_modifiers/mod_dynamic_modifiers.txt', items: [newItem] }]);
                  setDynFileIdx(0);
                  setDynIdx(0);
                }
              }}
              className="mb-3 flex w-full items-center justify-center gap-1 rounded-lg bg-amber-500/15 py-1.5 text-xs font-medium text-amber-300"
            >
              <Plus className="h-3.5 w-3.5" /> Додати дин. модифікатор
            </button>

            <div className="space-y-1.5">
              {curDynFile?.items.map((d, idx) => (
                <button
                  key={`${d.id}-${idx}`}
                  onClick={() => setDynIdx(idx)}
                  className={`flex w-full flex-col rounded-lg border px-3 py-2 text-left ${
                    idx === dynIdx
                      ? 'border-amber-500/60 bg-amber-500/10'
                      : 'border-slate-800 bg-slate-950/60'
                  }`}
                >
                  <span className="truncate text-xs font-semibold text-white">{d.locName || d.id}</span>
                  <span className="truncate font-mono text-[10px] text-slate-400">
                    {d.id} · {d.modifiers.length} полів
                  </span>
                </button>
              ))}
            </div>
          </div>

          <div className="flex-1 overflow-y-auto p-6">
            {curDyn && (
              <div className="mx-auto max-w-3xl space-y-5">
                <div className="grid grid-cols-1 gap-3 rounded-xl border border-slate-800 bg-slate-900/60 p-4 sm:grid-cols-2">
                  <div>
                    <label className="mb-1 block text-[11px] text-slate-400">Назва у грі</label>
                    <input
                      type="text"
                      value={curDyn.locName}
                      onChange={(e) =>
                        setDynFiles((prev) =>
                          prev.map((f, fi) =>
                            fi === dynFileIdx
                              ? {
                                  ...f,
                                  items: f.items.map((it, ii) =>
                                    ii === dynIdx ? { ...it, locName: e.target.value } : it
                                  ),
                                }
                              : f
                          )
                        )
                      }
                      className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-[11px] text-slate-400">Технічний ID</label>
                    <input
                      type="text"
                      value={curDyn.id}
                      onChange={(e) =>
                        setDynFiles((prev) =>
                          prev.map((f, fi) =>
                            fi === dynFileIdx
                              ? {
                                  ...f,
                                  items: f.items.map((it, ii) =>
                                    ii === dynIdx ? { ...it, id: e.target.value } : it
                                  ),
                                }
                              : f
                          )
                        )
                      }
                      className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 font-mono text-xs text-amber-300"
                    />
                  </div>
                </div>

                <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
                  <div className="mb-3 flex items-center justify-between">
                    <h3 className="text-sm font-semibold text-white">
                      Модифікатори (значення або назва змінної, напр. roshen_tax_stability_mod)
                    </h3>
                    <button
                      type="button"
                      onClick={() => setModPickerOpen(true)}
                      className="inline-flex items-center gap-1 rounded-lg bg-amber-500 px-3 py-1.5 text-xs font-semibold text-slate-950"
                    >
                      <Plus className="h-3.5 w-3.5" /> Додати поле
                    </button>
                  </div>
                  <div className="space-y-2">
                    {curDyn.modifiers.map((m, mi) => (
                      <div
                        key={mi}
                        className="flex items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950/70 px-3 py-2"
                      >
                        <span className="font-mono text-xs text-slate-200">{m.key}</span>
                        <div className="flex items-center gap-2">
                          <input
                            type="text"
                            value={m.value}
                            onChange={(e) =>
                              setDynFiles((prev) =>
                                prev.map((f, fi) =>
                                  fi === dynFileIdx
                                    ? {
                                        ...f,
                                        items: f.items.map((it, ii) =>
                                          ii === dynIdx
                                            ? {
                                                ...it,
                                                modifiers: it.modifiers.map((mod, idx) =>
                                                  idx === mi ? { ...mod, value: e.target.value } : mod
                                                ),
                                              }
                                            : it
                                        ),
                                      }
                                    : f
                                )
                              )
                            }
                            className="w-48 rounded border border-slate-700 bg-slate-900 px-2 py-1 font-mono text-xs text-amber-300"
                          />
                          <button
                            onClick={() =>
                              setDynFiles((prev) =>
                                prev.map((f, fi) =>
                                  fi === dynFileIdx
                                    ? {
                                        ...f,
                                        items: f.items.map((it, ii) =>
                                          ii === dynIdx
                                            ? {
                                                ...it,
                                                modifiers: it.modifiers.filter((_, idx) => idx !== mi),
                                              }
                                            : it
                                        ),
                                      }
                                    : f
                                )
                              )
                            }
                            className="rounded p-1 text-slate-500 hover:text-rose-400"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>

                <ScriptBuilder
                  title="Умова активації (enable)"
                  mode="trigger"
                  ast={curDyn.enable}
                  onChange={(next) =>
                    setDynFiles((prev) =>
                      prev.map((f, fi) =>
                        fi === dynFileIdx
                          ? {
                              ...f,
                              items: f.items.map((it, ii) =>
                                ii === dynIdx ? { ...it, enable: next } : it
                              ),
                            }
                          : f
                      )
                    )
                  }
                  modIndex={modIndex}
                />
              </div>
            )}
          </div>
        </div>
      )}

      {/* ON ACTIONS VIEW */}
      {subTab === 'on_actions' && (
        <div className="flex flex-1 overflow-hidden">
          <div className="w-72 shrink-0 overflow-y-auto border-r border-slate-800 bg-slate-900/50 p-3">
            <select
              value={oaFileIdx}
              onChange={(e) => {
                setOaFileIdx(Number(e.target.value));
                setOaIdx(0);
              }}
              className="mb-2 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-slate-200"
            >
              {onActionFiles.map((f, i) => (
                <option key={f.file} value={i}>
                  {f.file}
                </option>
              ))}
            </select>

            <button
              onClick={() => {
                if (!curOaFile) return;
                setOnActionFiles((prev) =>
                  prev.map((f, i) =>
                    i === oaFileIdx
                      ? {
                          ...f,
                          actions: [
                            ...f.actions,
                            {
                              hook: 'on_startup',
                              effect: { type: 'block', key: 'effect', op: '=', children: [] },
                              random_events: null,
                            },
                          ],
                        }
                      : f
                  )
                );
                setOaIdx(curOaFile.actions.length);
              }}
              className="mb-3 flex w-full items-center justify-center gap-1 rounded-lg bg-amber-500/15 py-1.5 text-xs font-medium text-amber-300"
            >
              <Plus className="h-3.5 w-3.5" /> Додати On-Action
            </button>

            <div className="space-y-1.5">
              {curOaFile?.actions.map((a, idx) => (
                <button
                  key={`${a.hook}-${idx}`}
                  onClick={() => setOaIdx(idx)}
                  className={`flex w-full flex-col rounded-lg border px-3 py-2 text-left ${
                    idx === oaIdx
                      ? 'border-amber-500/60 bg-amber-500/10'
                      : 'border-slate-800 bg-slate-950/60'
                  }`}
                >
                  <span className="font-mono text-xs font-semibold text-amber-300">{a.hook}</span>
                  <span className="text-[10px] text-slate-400">
                    {ON_ACTION_HOOKS.find((h) => h.value === a.hook)?.label || 'Користувацький хук'}
                  </span>
                </button>
              ))}
            </div>
          </div>

          <div className="flex-1 overflow-y-auto p-6">
            {curOa && (
              <div className="mx-auto max-w-4xl space-y-4">
                <div>
                  <label className="mb-1 block text-xs text-slate-400">Момент спрацювання</label>
                  <select
                    value={curOa.hook}
                    onChange={(e) =>
                      setOnActionFiles((prev) =>
                        prev.map((f, fi) =>
                          fi === oaFileIdx
                            ? {
                                ...f,
                                actions: f.actions.map((a, ai) =>
                                  ai === oaIdx ? { ...a, hook: e.target.value } : a
                                ),
                              }
                            : f
                        )
                      )
                    }
                    className="w-full max-w-md rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                  >
                    {ON_ACTION_HOOKS.map((h) => (
                      <option key={h.value} value={h.value}>
                        {h.label}
                      </option>
                    ))}
                  </select>
                </div>

                <ScriptBuilder
                  title="Ефект (effect)"
                  mode="effect"
                  ast={curOa.effect}
                  onChange={(next) =>
                    setOnActionFiles((prev) =>
                      prev.map((f, fi) =>
                        fi === oaFileIdx
                          ? {
                              ...f,
                              actions: f.actions.map((a, ai) =>
                                ai === oaIdx ? { ...a, effect: next } : a
                              ),
                            }
                          : f
                      )
                    )
                  }
                  modIndex={modIndex}
                />
              </div>
            )}
          </div>
        </div>
      )}

      {/* SCRIPTED TRIGGERS / EFFECTS VIEW */}
      {(subTab === 'scripted_effects' || subTab === 'scripted_triggers') && (
        <div className="flex flex-1 overflow-hidden">
          <div className="w-72 shrink-0 overflow-y-auto border-r border-slate-800 bg-slate-900/50 p-3">
            <button
              onClick={async () => {
                const name = await promptDialog({
                  title: 'Новий макрос (scripted block)',
                  message: 'Назва макросу (ID), напр. HLS_give_reward:',
                  defaultValue: 'my_scripted_block',
                  pattern: /^[A-Za-z0-9_]+$/,
                  patternError: 'Дозволені лише латиниця, цифри та _',
                });
                if (!name) return;
                const targetFile =
                  curScFile?.file || `common/${subTab}/mod_${subTab}.txt`;
                const newItem = {
                  id: name.trim(),
                  body: { type: 'block' as const, key: name.trim(), op: '=' as const, children: [] },
                };
                if (curScFile) {
                  setScriptedFiles((prev) =>
                    prev.map((f, i) =>
                      i === scFileIdx ? { ...f, items: [...f.items, newItem] } : f
                    )
                  );
                  setScIdx(curScFile.items.length);
                } else {
                  setScriptedFiles([{ file: targetFile, items: [newItem] }]);
                  setScFileIdx(0);
                  setScIdx(0);
                }
              }}
              className="mb-3 flex w-full items-center justify-center gap-1 rounded-lg bg-amber-500/15 py-1.5 text-xs font-medium text-amber-300"
            >
              <Plus className="h-3.5 w-3.5" /> Новий макрос
            </button>

            <div className="space-y-1.5">
              {curScFile?.items.map((item, idx) => (
                <button
                  key={`${item.id}-${idx}`}
                  onClick={() => setScIdx(idx)}
                  className={`flex w-full flex-col rounded-lg border px-3 py-2 text-left ${
                    idx === scIdx
                      ? 'border-amber-500/60 bg-amber-500/10'
                      : 'border-slate-800 bg-slate-950/60'
                  }`}
                >
                  <span className="font-mono text-xs font-semibold text-white">{item.id}</span>
                </button>
              ))}
            </div>
          </div>

          <div className="flex-1 overflow-y-auto p-6">
            {curSc ? (
              <div className="mx-auto max-w-4xl space-y-4">
                <ScriptBuilder
                  title={curSc.id}
                  mode={subTab === 'scripted_triggers' ? 'trigger' : 'effect'}
                  ast={curSc.body}
                  onChange={(next) =>
                    setScriptedFiles((prev) =>
                      prev.map((f, fi) =>
                        fi === scFileIdx
                          ? {
                              ...f,
                              items: f.items.map((it, ii) =>
                                ii === scIdx ? { ...it, body: next } : it
                              ),
                            }
                          : f
                      )
                    )
                  }
                  modIndex={modIndex}
                />
              </div>
            ) : (
              <div className="text-sm text-slate-500">
                Створіть новий перевикористовуваний скрипт (макрос).
              </div>
            )}
          </div>
        </div>
      )}
      <ModifierPickerModal
        open={modPickerOpen}
        onClose={() => setModPickerOpen(false)}
        onSelect={(key, defaultVal) => {
          if (subTab === 'dynamic_modifiers') {
            setDynFiles((prev) =>
              prev.map((f, fi) =>
                fi === dynFileIdx
                  ? {
                      ...f,
                      items: f.items.map((it, ii) =>
                        ii === dynIdx
                          ? { ...it, modifiers: [...it.modifiers, { key, value: defaultVal }] }
                          : it
                      ),
                    }
                  : f
              )
            );
          } else {
            updateCurIdea((i) => ({
              ...i,
              modifiers: [...i.modifiers, { key, value: defaultVal }],
            }));
          }
        }}
      />

      <IconPickerModal
        open={iconPickerOpen}
        onClose={() => setIconPickerOpen(false)}
        defaultPrefix="GFX_idea"
        onSelect={(name) =>
          updateCurIdea((i) => ({
            ...i,
            picture: name.replace(/^GFX_idea_/, ''),
          }))
        }
      />
    </div>
  );
};
