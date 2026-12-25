import React, { useEffect, useMemo, useState } from 'react';
import {
  Shield,
  Plus,
  Save,
  Trash2,
  CheckCircle2,
  MapPin,
  FilePlus2,
  Copy,
  Swords,
} from 'lucide-react';
import type { AstNode, ModIndex } from '../types';
import { api } from '../api';
import { CountryFlag } from './UiHelpers';
import { StateMapExplorer } from './StateMapExplorer';
import { useCtrlS, useStudio } from './StudioContext';

interface Props {
  modIndex: ModIndex | null;
  onRefreshIndex: () => void;
}

interface GridUnit {
  type: string;
  x: number;
  y: number;
}

interface DivisionTemplate {
  name: string;
  division_names_group: string;
  is_locked: boolean;
  priority: number;
  regiments: GridUnit[];
  support: GridUnit[];
  extraChildren?: AstNode[];
}

interface DivisionInstance {
  name: string;
  location: number;
  division_template: string;
  start_experience_factor: number;
  start_equipment_factor: number;
  start_manpower_factor: number | null;
  extraChildren?: AstNode[];
}

interface OobFile {
  file: string;
  tag: string;
  templates: DivisionTemplate[];
  divisions: DivisionInstance[];
  extraBlocks?: AstNode[];
}

const REGIMENT_TYPES: [string, string][] = [
  ['infantry', 'Піхота (infantry)'],
  ['irregular_infantry', 'Нерегулярна піхота'],
  ['cavalry', 'Кавалерія (cavalry)'],
  ['motorized', 'Моторизована піхота'],
  ['mechanized', 'Механізована піхота'],
  ['mountaineers', 'Гірські стрільці'],
  ['marines', 'Морська піхота'],
  ['paratrooper', 'Десантники'],
  ['artillery_brigade', 'Артилерія (лінійна)'],
  ['anti_air_brigade', 'ППО (лінійна)'],
  ['anti_tank_brigade', 'ПТ-артилерія'],
  ['light_armor', 'Легкі танки'],
  ['medium_armor', 'Середні танки'],
  ['heavy_armor', 'Важкі танки'],
  ['mercenary_infantry', 'Найманці (Roshen)'],
];

const SUPPORT_TYPES: [string, string][] = [
  ['engineer', 'Сапери (engineer)'],
  ['recon', 'Розвідка (recon)'],
  ['artillery', 'Артпідтримка (artillery)'],
  ['anti_air', 'ППО підтримки'],
  ['anti_tank', 'ПТ підтримки'],
  ['military_police', 'Військова поліція'],
  ['logistics_company', 'Логістика'],
  ['field_hospital', 'Польовий госпіталь'],
  ['maintenance_company', 'Ремонтна рота'],
  ['signal_company', 'Зв’язок'],
];

export const OobEditor: React.FC<Props> = ({ modIndex, onRefreshIndex }) => {
  const { notify, promptDialog, setTabDirty } = useStudio();
  const [files, setFiles] = useState<OobFile[]>([]);
  const [fileIdx, setFileIdx] = useState(0);
  const [subTab, setSubTab] = useState<'templates' | 'units'>('templates');
  const [tplIdx, setTplIdx] = useState(0);
  const [saving, setSaving] = useState(false);
  const [status, setStatus] = useState<string | null>(null);
  const [activeBatType, setActiveBatType] = useState('infantry');
  const [activeSupType, setActiveSupType] = useState('engineer');
  const [mapForDivIdx, setMapForDivIdx] = useState<number | null>(null);

  useEffect(() => {
    api.getOobFiles().then(setFiles);
  }, []);

  const curFile = files[fileIdx];
  const curTpl = curFile?.templates[tplIdx] || null;

  // Map province_id -> state info for readable location labels
  const provToState = useMemo(() => {
    const m = new Map<number, { id: number; name: string; owner: string; provinces: number[] }>();
    for (const s of modIndex?.states || []) {
      for (const pid of s.provinces || []) {
        m.set(pid, { id: s.id, name: s.name, owner: s.owner, provinces: s.provinces || [] });
      }
    }
    return m;
  }, [modIndex]);

  const updateCurFile = (updater: (f: OobFile) => OobFile) => {
    setTabDirty('oob', true);
    setFiles((prev) => prev.map((f, i) => (i === fileIdx ? updater(f) : f)));
  };

  const createNewOobFile = async () => {
    const tag = await promptDialog({
      title: 'Новий OOB файл (1936)',
      message: 'Введіть тег країни (напр. OTN):',
      defaultValue: 'OTN',
      pattern: /^[A-Za-z0-9]{2,5}$/,
      patternError: 'Дозволені лише латиниця та цифри',
    });
    if (!tag) return;
    const clean = tag.trim().toUpperCase();
    const newFile: OobFile = {
      file: `history/units/${clean}_1936.txt`,
      tag: clean,
      templates: [
        {
          name: `${clean} Infantry Division`,
          division_names_group: '',
          is_locked: false,
          priority: 1,
          regiments: [
            { type: 'infantry', x: 0, y: 0 },
            { type: 'infantry', x: 0, y: 1 },
            { type: 'infantry', x: 0, y: 2 },
          ],
          support: [],
        },
      ],
      divisions: [],
    };
    setFiles((prev) => [...prev, newFile]);
    setFileIdx(files.length);
    setTplIdx(0);
  };

  const handleSave = async () => {
    if (!curFile) return;
    setSaving(true);
    setStatus(null);
    try {
      await api.saveOobFile(curFile.file, {
        templates: curFile.templates,
        divisions: curFile.divisions,
        extraBlocks: curFile.extraBlocks,
      });
      setStatus(`Збережено у ${curFile.file}!`);
      setTabDirty('oob', false);
      notify(`OOB ${curFile.file} збережено!`, 'success');
      onRefreshIndex();
    } catch (e) {
      setStatus(`Помилка: ${String(e)}`);
      notify(`Помилка: ${String(e)}`, 'error');
    } finally {
      setSaving(false);
    }
  };

  useCtrlS(handleSave, Boolean(curFile));

  const toggleGridCell = (kind: 'regiments' | 'support', x: number, y: number) => {
    if (!curTpl) return;
    const list = curTpl[kind];
    const existing = list.find((u) => u.x === x && u.y === y);
    const chosenType = kind === 'regiments' ? activeBatType : activeSupType;
    let next: GridUnit[];
    if (existing) {
      if (existing.type === chosenType) {
        next = list.filter((u) => !(u.x === x && u.y === y));
      } else {
        next = list.map((u) => (u.x === x && u.y === y ? { ...u, type: chosenType } : u));
      }
    } else {
      next = [...list, { type: chosenType, x, y }];
    }
    updateCurFile((f) => ({
      ...f,
      templates: f.templates.map((t, i) => (i === tplIdx ? { ...t, [kind]: next } : t)),
    }));
  };

  const addDivision = (count = 1) => {
    if (!curFile) return;
    const defaultTpl = curFile.templates[0]?.name || 'Infantry Division';
    const ownState = (modIndex?.states || []).find((s) => s.owner === curFile.tag && (s.provinces?.length || 0) > 0);
    const defaultLoc = curFile.divisions[0]?.location || ownState?.provinces?.[0] || 1;
    const added: DivisionInstance[] = [];
    for (let i = 0; i < count; i++) {
      const n = curFile.divisions.length + i + 1;
      added.push({
        name: `${n}th ${defaultTpl}`,
        location: defaultLoc,
        division_template: defaultTpl,
        start_experience_factor: 0.2,
        start_equipment_factor: 1.0,
        start_manpower_factor: null,
      });
    }
    updateCurFile((f) => ({ ...f, divisions: [...f.divisions, ...added] }));
  };

  return (
    <div className="flex h-full flex-col overflow-hidden">
      {/* Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 bg-slate-900/90 px-4 py-2.5">
        <div className="flex flex-wrap items-center gap-2">
          {curFile && <CountryFlag tag={curFile.tag} size="md" />}
          <select
            value={fileIdx}
            onChange={(e) => {
              setFileIdx(Number(e.target.value));
              setTplIdx(0);
            }}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-slate-100"
          >
            {files.map((f, i) => (
              <option key={f.file} value={i}>
                [{f.tag}] {f.file} ({f.templates.length} шабл. / {f.divisions.length} див.)
              </option>
            ))}
          </select>

          <button
            onClick={createNewOobFile}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs text-slate-200 hover:bg-slate-700"
          >
            <FilePlus2 className="h-3.5 w-3.5" /> Новий OOB
          </button>

          <div className="ml-2 flex rounded-lg border border-slate-700 bg-slate-950 p-0.5">
            <button
              onClick={() => setSubTab('templates')}
              className={`inline-flex items-center gap-1 rounded-md px-3 py-1 text-xs font-medium ${
                subTab === 'templates' ? 'bg-amber-500 text-slate-950' : 'text-slate-300'
              }`}
            >
              <Shield className="h-3.5 w-3.5" /> Шаблони ({curFile?.templates.length || 0})
            </button>
            <button
              onClick={() => setSubTab('units')}
              className={`inline-flex items-center gap-1 rounded-md px-3 py-1 text-xs font-medium ${
                subTab === 'units' ? 'bg-amber-500 text-slate-950' : 'text-slate-300'
              }`}
            >
              <Swords className="h-3.5 w-3.5" /> Дивізії на карті ({curFile?.divisions.length || 0})
            </button>
          </div>
        </div>

        <div className="flex items-center gap-3">
          {status && (
            <span className="inline-flex items-center gap-1 text-xs text-emerald-400">
              <CheckCircle2 className="h-3.5 w-3.5" /> {status}
            </span>
          )}
          <button
            onClick={handleSave}
            disabled={saving || !curFile}
            className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500"
          >
            <Save className="h-3.5 w-3.5" /> Зберегти
          </button>
        </div>
      </div>

      {/* TEMPLATES DESIGNER */}
      {subTab === 'templates' && (
        <div className="flex flex-1 overflow-hidden">
          <div className="w-72 shrink-0 overflow-y-auto border-r border-slate-800 bg-slate-900/50 p-3">
            <button
              onClick={() => {
                if (!curFile) return;
                const nextTpl: DivisionTemplate = {
                  name: `${curFile.tag} New Template ${curFile.templates.length + 1}`,
                  division_names_group: '',
                  is_locked: false,
                  priority: 1,
                  regiments: [{ type: 'infantry', x: 0, y: 0 }],
                  support: [],
                };
                updateCurFile((f) => ({ ...f, templates: [...f.templates, nextTpl] }));
                setTplIdx(curFile.templates.length);
              }}
              className="mb-3 flex w-full items-center justify-center gap-1 rounded-lg bg-amber-500 py-1.5 text-xs font-semibold text-slate-950 hover:bg-amber-400"
            >
              <Plus className="h-3.5 w-3.5" /> Новий шаблон дивізії
            </button>

            <div className="space-y-1.5">
              {curFile?.templates.map((t, idx) => (
                <button
                  key={`${t.name}-${idx}`}
                  onClick={() => setTplIdx(idx)}
                  className={`flex w-full flex-col rounded-lg border px-3 py-2 text-left ${
                    idx === tplIdx
                      ? 'border-amber-500/60 bg-amber-500/10'
                      : 'border-slate-800 bg-slate-950/60 hover:border-slate-700'
                  }`}
                >
                  <span className="truncate text-xs font-semibold text-white">{t.name}</span>
                  <span className="text-[10px] text-slate-400">
                    Батальйонів: {t.regiments.length} · Підтримка: {t.support.length}
                  </span>
                </button>
              ))}
            </div>
          </div>

          <div className="flex-1 overflow-y-auto p-6">
            {curTpl && (
              <div className="mx-auto max-w-4xl space-y-5">
                <div className="flex items-center justify-between">
                  <h2 className="text-base font-bold text-white">{curTpl.name}</h2>
                  <button
                    onClick={() => {
                      updateCurFile((f) => ({
                        ...f,
                        templates: f.templates.filter((_, i) => i !== tplIdx),
                      }));
                      setTplIdx(0);
                    }}
                    className="inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-xs text-rose-400 hover:bg-rose-500/10"
                  >
                    <Trash2 className="h-3.5 w-3.5" /> Видалити шаблон
                  </button>
                </div>

                {/* Template metadata */}
                <div className="grid grid-cols-1 gap-3 rounded-xl border border-slate-800 bg-slate-900/60 p-4 sm:grid-cols-3">
                  <div>
                    <label className="mb-1 block text-[11px] text-slate-400">Назва шаблону</label>
                    <input
                      type="text"
                      value={curTpl.name}
                      onChange={(e) =>
                        updateCurFile((f) => ({
                          ...f,
                          templates: f.templates.map((t, i) =>
                            i === tplIdx ? { ...t, name: e.target.value } : t
                          ),
                        }))
                      }
                      className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-[11px] text-slate-400">Пріоритет спорядження</label>
                    <select
                      value={curTpl.priority}
                      onChange={(e) =>
                        updateCurFile((f) => ({
                          ...f,
                          templates: f.templates.map((t, i) =>
                            i === tplIdx ? { ...t, priority: Number(e.target.value) } : t
                          ),
                        }))
                      }
                      className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
                    >
                      <option value={0}>0 — Низький (Резерв)</option>
                      <option value={1}>1 — Звичайний</option>
                      <option value={2}>2 — Елітний (Високий)</option>
                    </select>
                  </div>
                  <div className="flex items-end pb-1.5">
                    <label className="flex items-center gap-2 text-xs text-slate-200">
                      <input
                        type="checkbox"
                        checked={curTpl.is_locked}
                        onChange={(e) =>
                          updateCurFile((f) => ({
                            ...f,
                            templates: f.templates.map((t, i) =>
                              i === tplIdx ? { ...t, is_locked: e.target.checked } : t
                            ),
                          }))
                        }
                      />
                      Заблокований шаблон (is_locked)
                    </label>
                  </div>
                </div>

                {/* Visual Division Designer Grid */}
                <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
                  {/* Support Column */}
                  <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 lg:col-span-4">
                    <div className="mb-2 text-xs font-bold text-sky-300">Роти підтримки (Support)</div>
                    <select
                      value={activeSupType}
                      onChange={(e) => setActiveSupType(e.target.value)}
                      className="mb-3 w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-amber-200"
                    >
                      {SUPPORT_TYPES.map(([k, lbl]) => (
                        <option key={k} value={k}>
                          {lbl}
                        </option>
                      ))}
                    </select>
                    <div className="space-y-1.5">
                      {[0, 1, 2, 3, 4].map((y) => {
                        const cell = curTpl.support.find((s) => s.x === 0 && s.y === y);
                        return (
                          <button
                            key={y}
                            type="button"
                            onClick={() => toggleGridCell('support', 0, y)}
                            className={`flex h-11 w-full items-center justify-between rounded-lg border px-3 text-xs transition ${
                              cell
                                ? 'border-sky-500/50 bg-sky-500/15 text-sky-200'
                                : 'border-dashed border-slate-700 bg-slate-950/60 text-slate-500 hover:border-slate-500'
                            }`}
                          >
                            <span className="truncate font-medium">
                              {cell
                                ? SUPPORT_TYPES.find((s) => s[0] === cell.type)?.[1] || cell.type
                                : `+ Підтримка #${y + 1}`}
                            </span>
                            {cell && <span className="text-[10px] text-rose-300">×</span>}
                          </button>
                        );
                      })}
                    </div>
                  </div>

                  {/* Regiments 5x5 Grid */}
                  <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 lg:col-span-8">
                    <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                      <span className="text-xs font-bold text-amber-300">
                        Бойові батальйони (5×5 сітка, клік = додати/замінити/прибрати)
                      </span>
                      <select
                        value={activeBatType}
                        onChange={(e) => setActiveBatType(e.target.value)}
                        className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs text-amber-200"
                      >
                        {REGIMENT_TYPES.map(([k, lbl]) => (
                          <option key={k} value={k}>
                            {lbl}
                          </option>
                        ))}
                      </select>
                    </div>

                    <div className="grid grid-cols-5 gap-1.5">
                      {[0, 1, 2, 3, 4].map((y) =>
                        [0, 1, 2, 3, 4].map((x) => {
                          const cell = curTpl.regiments.find((r) => r.x === x && r.y === y);
                          return (
                            <button
                              key={`${x}-${y}`}
                              type="button"
                              onClick={() => toggleGridCell('regiments', x, y)}
                              className={`flex h-12 flex-col items-center justify-center rounded-lg border p-1 text-center transition ${
                                cell
                                  ? 'border-amber-500/60 bg-amber-500/15 text-amber-200'
                                  : 'border-dashed border-slate-800 bg-slate-950/50 text-slate-600 hover:border-slate-600'
                              }`}
                            >
                              <span className="line-clamp-2 text-[10px] font-semibold leading-tight">
                                {cell ? cell.type.replace('_brigade', '') : '+'}
                              </span>
                            </button>
                          );
                        })
                      )}
                    </div>
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* DIVISIONS PLACEMENT TAB */}
      {subTab === 'units' && (
        <div className="flex-1 overflow-y-auto p-5">
          <div className="mx-auto max-w-5xl space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-bold text-white">
                Розміщені дивізії ({curFile?.divisions.length || 0})
              </h3>
              <div className="flex gap-2">
                <button
                  onClick={() => addDivision(1)}
                  className="inline-flex items-center gap-1 rounded-lg bg-amber-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-amber-400"
                >
                  <Plus className="h-3.5 w-3.5" /> Додати дивізію
                </button>
                <button
                  onClick={() => addDivision(5)}
                  className="inline-flex items-center gap-1 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-1.5 text-xs font-medium text-amber-300 hover:bg-amber-500/20"
                >
                  <Copy className="h-3.5 w-3.5" /> +5 дивізій
                </button>
              </div>
            </div>

            <div className="space-y-2">
              {curFile?.divisions.map((div, di) => {
                const stInfo = provToState.get(div.location);
                return (
                  <div
                    key={di}
                    className="grid grid-cols-1 items-center gap-2 rounded-xl border border-slate-800 bg-slate-900/70 p-3 sm:grid-cols-12"
                  >
                    <div className="sm:col-span-3">
                      <label className="mb-0.5 block text-[10px] text-slate-400">Назва</label>
                      <input
                        type="text"
                        value={div.name}
                        onChange={(e) =>
                          updateCurFile((f) => ({
                            ...f,
                            divisions: f.divisions.map((d, i) =>
                              i === di ? { ...d, name: e.target.value } : d
                            ),
                          }))
                        }
                        className="w-full rounded border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs text-white"
                      />
                    </div>

                    <div className="sm:col-span-3">
                      <label className="mb-0.5 block text-[10px] text-slate-400">Шаблон</label>
                      <select
                        value={div.division_template}
                        onChange={(e) =>
                          updateCurFile((f) => ({
                            ...f,
                            divisions: f.divisions.map((d, i) =>
                              i === di ? { ...d, division_template: e.target.value } : d
                            ),
                          }))
                        }
                        className="w-full rounded border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-amber-200"
                      >
                        {curFile.templates.map((t) => (
                          <option key={t.name} value={t.name}>
                            {t.name}
                          </option>
                        ))}
                      </select>
                    </div>

                    <div className="sm:col-span-3">
                      <label className="mb-0.5 block text-[10px] text-slate-400">
                        Провінція {stInfo ? `(${stInfo.name})` : ''}
                      </label>
                      <div className="flex gap-1">
                        {stInfo ? (
                          <select
                            value={div.location}
                            onChange={(e) =>
                              updateCurFile((f) => ({
                                ...f,
                                divisions: f.divisions.map((d, i) =>
                                  i === di ? { ...d, location: Number(e.target.value) } : d
                                ),
                              }))
                            }
                            className="min-w-0 flex-1 rounded border border-slate-700 bg-slate-950 px-2 py-1 font-mono text-xs text-white"
                          >
                            {stInfo.provinces.map((pid) => (
                              <option key={pid} value={pid}>
                                Prov #{pid}
                              </option>
                            ))}
                          </select>
                        ) : (
                          <input
                            type="number"
                            value={div.location}
                            onChange={(e) =>
                              updateCurFile((f) => ({
                                ...f,
                                divisions: f.divisions.map((d, i) =>
                                  i === di ? { ...d, location: Number(e.target.value) || 1 } : d
                                ),
                              }))
                            }
                            className="min-w-0 flex-1 rounded border border-slate-700 bg-slate-950 px-2 py-1 font-mono text-xs text-white"
                          />
                        )}
                        <button
                          type="button"
                          onClick={() => setMapForDivIdx(di)}
                          className="rounded border border-amber-500/40 bg-amber-500/10 px-2 py-1 text-[11px] text-amber-300 hover:bg-amber-500/20"
                          title="Обрати стейт на карті"
                        >
                          <MapPin className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>

                    <div className="sm:col-span-2">
                      <label className="mb-0.5 block text-[10px] text-slate-400">
                        Досвід / Спор.
                      </label>
                      <div className="flex gap-1">
                        <input
                          type="number"
                          step={0.1}
                          min={0}
                          max={1}
                          value={div.start_experience_factor}
                          onChange={(e) =>
                            updateCurFile((f) => ({
                              ...f,
                              divisions: f.divisions.map((d, i) =>
                                i === di ? { ...d, start_experience_factor: Number(e.target.value) } : d
                              ),
                            }))
                          }
                          className="w-1/2 rounded border border-slate-700 bg-slate-950 px-1.5 py-1 text-xs text-white"
                          title="start_experience_factor (0..1)"
                        />
                        <input
                          type="number"
                          step={0.1}
                          min={0}
                          max={1}
                          value={div.start_equipment_factor}
                          onChange={(e) =>
                            updateCurFile((f) => ({
                              ...f,
                              divisions: f.divisions.map((d, i) =>
                                i === di ? { ...d, start_equipment_factor: Number(e.target.value) } : d
                              ),
                            }))
                          }
                          className="w-1/2 rounded border border-slate-700 bg-slate-950 px-1.5 py-1 text-xs text-white"
                          title="start_equipment_factor (0..1)"
                        />
                      </div>
                    </div>

                    <div className="flex justify-end sm:col-span-1">
                      <button
                        onClick={() =>
                          updateCurFile((f) => ({
                            ...f,
                            divisions: f.divisions.filter((_, i) => i !== di),
                          }))
                        }
                        className="rounded p-1.5 text-slate-500 hover:bg-rose-500/10 hover:text-rose-400"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      )}

      {mapForDivIdx !== null && (
        <StateMapExplorer
          modal
          modIndex={modIndex}
          onClose={() => setMapForDivIdx(null)}
          onPickState={(st) => {
            const firstProv = st.provinces?.[0];
            if (firstProv) {
              updateCurFile((f) => ({
                ...f,
                divisions: f.divisions.map((d, i) =>
                  i === mapForDivIdx ? { ...d, location: firstProv } : d
                ),
              }));
            }
            setMapForDivIdx(null);
          }}
        />
      )}
    </div>
  );
};
