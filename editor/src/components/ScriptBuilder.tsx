import React, { useMemo, useState } from 'react';
import {
  Code2,
  Eye,
  Plus,
  Trash2,
  ChevronDown,
  ChevronRight,
  Search,
  Layers,
  GitBranch,
  ArrowUp,
  ArrowDown,
  MapPin,
} from 'lucide-react';
import type { AstNode, ClausewitzOp, ModIndex } from '../types';
import {
  BUILDINGS,
  EFFECT_TEMPLATES,
  IDEOLOGIES,
  LOGIC_BLOCKS,
  SCOPE_BLOCKS,
  TRIGGER_TEMPLATES,
  type ParamKind,
  type ScriptTemplate,
} from '../data/hoi4Catalog';
import { api } from '../api';
import { CountryFlag, CountrySelect, GfxIcon } from './UiHelpers';
import { StateMapExplorer } from './StateMapExplorer';

interface ScriptBuilderProps {
  title: string;
  mode: 'trigger' | 'effect' | 'any';
  ast: AstNode;
  onChange: (next: AstNode) => void;
  modIndex: ModIndex | null;
  compact?: boolean;
}

function SmartValueInput({
  value,
  kind,
  onChange,
  modIndex,
}: {
  value: string;
  kind?: ParamKind;
  onChange: (val: string) => void;
  modIndex: ModIndex | null;
}) {
  const [mapOpen, setMapOpen] = useState(false);

  if (kind === 'boolean') {
    return (
      <select
        value={value === 'no' ? 'no' : 'yes'}
        onChange={(e) => onChange(e.target.value)}
        className="rounded-md border border-slate-700 bg-slate-900 px-2.5 py-1 text-xs text-slate-100 focus:border-amber-500 focus:outline-none"
      >
        <option value="yes">Так (yes)</option>
        <option value="no">Ні (no)</option>
      </select>
    );
  }

  if (kind === 'ideology') {
    return (
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="rounded-md border border-slate-700 bg-slate-900 px-2.5 py-1 text-xs text-slate-100 focus:border-amber-500 focus:outline-none"
      >
        {IDEOLOGIES.map((i) => (
          <option key={i.value} value={i.value}>
            {i.label}
          </option>
        ))}
      </select>
    );
  }

  if (kind === 'building') {
    return (
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="rounded-md border border-slate-700 bg-slate-900 px-2.5 py-1 text-xs text-slate-100 focus:border-amber-500 focus:outline-none"
      >
        {BUILDINGS.map((b) => (
          <option key={b.value} value={b.value}>
            {b.label}
          </option>
        ))}
      </select>
    );
  }

  if (kind === 'country' && modIndex?.countries.length) {
    return (
      <div className="flex items-center gap-1.5">
        <CountrySelect
          value={value}
          onChange={onChange}
          countries={modIndex.countries}
          className="w-52"
        />
        <input
          type="text"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          className="w-16 rounded-md border border-slate-700 bg-slate-900 px-2 py-1 text-xs font-mono text-amber-300 focus:border-amber-500 focus:outline-none"
          placeholder="TAG"
        />
      </div>
    );
  }

  if (kind === 'state' && modIndex?.states.length) {
    const matchedState = modIndex.states.find((s) => String(s.id) === String(value));
    return (
      <div className="flex flex-wrap items-center gap-1.5">
        {matchedState?.owner && <CountryFlag tag={matchedState.owner} size="xs" />}
        <select
          value={matchedState ? String(matchedState.id) : '__custom__'}
          onChange={(e) => {
            if (e.target.value !== '__custom__') onChange(e.target.value);
          }}
          className="max-w-[190px] rounded-md border border-slate-700 bg-slate-900 px-2 py-1 text-xs text-slate-100 focus:border-amber-500 focus:outline-none"
        >
          {modIndex.states.map((s) => (
            <option key={s.id} value={String(s.id)}>
              #{s.id} — {s.name} ({s.owner || '—'})
            </option>
          ))}
          <option value="__custom__">Інший ID...</option>
        </select>
        <button
          type="button"
          onClick={() => setMapOpen(true)}
          className="inline-flex items-center gap-1 rounded-md border border-amber-500/40 bg-amber-500/10 px-2 py-1 text-[11px] font-medium text-amber-300 hover:bg-amber-500/20"
          title="Обрати стейт на карті"
        >
          <MapPin className="h-3 w-3" /> Карта
        </button>
        {mapOpen && (
          <StateMapExplorer
            modal
            modIndex={modIndex}
            selectedStateId={matchedState ? matchedState.id : null}
            onClose={() => setMapOpen(false)}
            onPickState={(st) => {
              onChange(String(st.id));
              setMapOpen(false);
            }}
          />
        )}
      </div>
    );
  }

  if (kind === 'idea' && modIndex?.ideas.length) {
    const matchedIdea = modIndex.ideas.find((i) => i.id === value);
    const iconName = matchedIdea?.picture || value;
    return (
      <div className="flex items-center gap-1.5">
        {iconName && <GfxIcon name={iconName} className="h-6 w-6" />}
        <select
          value={value}
          onChange={(e) => onChange(e.target.value)}
          className="max-w-[230px] rounded-md border border-slate-700 bg-slate-900 px-2 py-1 text-xs text-slate-100 focus:border-amber-500 focus:outline-none"
        >
          <option value="">-- Оберіть нац. дух --</option>
          {modIndex.ideas.map((i) => (
            <option key={i.id} value={i.id}>
              {i.name} ({i.id})
            </option>
          ))}
          {value && !modIndex.ideas.some((i) => i.id === value) && (
            <option value={value}>{value}</option>
          )}
        </select>
      </div>
    );
  }

  if (kind === 'event' && modIndex?.events.length) {
    return (
      <div className="flex items-center gap-1">
        <select
          value={modIndex.events.some((ev) => ev.id === value) ? value : '__custom__'}
          onChange={(e) => {
            if (e.target.value !== '__custom__') onChange(e.target.value);
          }}
          className="max-w-[220px] rounded-md border border-slate-700 bg-slate-900 px-2 py-1 text-xs text-slate-100 focus:border-amber-500 focus:outline-none"
        >
          <option value="__custom__">-- Оберіть або введіть ID --</option>
          {modIndex.events.map((ev) => (
            <option key={ev.id} value={ev.id}>
              {ev.id} ({ev.name})
            </option>
          ))}
        </select>
        <input
          type="text"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          className="w-36 rounded-md border border-slate-700 bg-slate-900 px-2 py-1 text-xs font-mono text-amber-300 focus:border-amber-500 focus:outline-none"
          placeholder="event.id"
        />
      </div>
    );
  }

  if (kind === 'focus' && modIndex?.focuses.length) {
    return (
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="max-w-[240px] rounded-md border border-slate-700 bg-slate-900 px-2 py-1 text-xs text-slate-100 focus:border-amber-500 focus:outline-none"
      >
        <option value="">-- Оберіть фокус --</option>
        {modIndex.focuses.map((f) => (
          <option key={f.id} value={f.id}>
            {f.name} ({f.id})
          </option>
        ))}
        {value && !modIndex.focuses.some((f) => f.id === value) && (
          <option value={value}>{value}</option>
        )}
      </select>
    );
  }

  return (
    <input
      type={kind === 'number' || kind === 'percent' ? 'number' : 'text'}
      step={kind === 'percent' ? '0.01' : '1'}
      value={value}
      onChange={(e) => onChange(e.target.value)}
      className="w-40 rounded-md border border-slate-700 bg-slate-900 px-2.5 py-1 text-xs text-slate-100 focus:border-amber-500 focus:outline-none"
    />
  );
}

export const ScriptBuilder: React.FC<ScriptBuilderProps> = ({
  title,
  mode,
  ast,
  onChange,
  modIndex,
  compact = false,
}) => {
  const [codeMode, setCodeMode] = useState(false);
  const [rawCode, setRawCode] = useState('');
  const [codeError, setCodeError] = useState<string | null>(null);
  const [pickerPath, setPickerPath] = useState<number[] | null>(null);
  const [search, setSearch] = useState('');

  const templates = useMemo(() => {
    if (mode === 'trigger') return TRIGGER_TEMPLATES;
    if (mode === 'effect') return EFFECT_TEMPLATES;
    return [...TRIGGER_TEMPLATES, ...EFFECT_TEMPLATES];
  }, [mode]);

  const templateMap = useMemo(() => {
    const map = new Map<string, ScriptTemplate>();
    for (const t of [...TRIGGER_TEMPLATES, ...EFFECT_TEMPLATES]) {
      map.set(t.key, t);
    }
    return map;
  }, []);

  const toggleCodeMode = async () => {
    if (!codeMode) {
      try {
        const res = await api.serializeClausewitz({
          type: 'root',
          children: ast.children || [],
        });
        setRawCode(res.code.trim());
        setCodeError(null);
        setCodeMode(true);
      } catch (e) {
        setCodeError(String(e));
      }
    } else {
      try {
        const res = await api.parseClausewitz(rawCode);
        if (res.ast.diagnostics && res.ast.diagnostics.length > 0) {
          const d = res.ast.diagnostics[0];
          setCodeError(`Рядок ${d.line}, поз. ${d.col}: ${d.message}`);
          return;
        }
        onChange({ ...ast, children: res.ast.children || [] });
        setCodeError(null);
        setCodeMode(false);
      } catch (e) {
        setCodeError(String(e));
      }
    }
  };

  const updateAtPath = (path: number[], updater: (children: AstNode[]) => AstNode[]) => {
    const clone: AstNode = structuredClone(ast);
    let curr: AstNode = clone;
    for (const idx of path) {
      if (!curr.children) curr.children = [];
      curr = curr.children[idx];
    }
    curr.children = updater(curr.children || []);
    onChange(clone);
  };

  const addNodeAtPath = (path: number[], node: AstNode) => {
    updateAtPath(path, (children) => [...children, node]);
    setPickerPath(null);
    setSearch('');
  };

  const addTemplate = (tpl: ScriptTemplate) => {
    if (pickerPath === null) return;
    if (tpl.kind === 'prop') {
      addNodeAtPath(pickerPath, {
        type: 'prop',
        key: tpl.key,
        op: '=',
        value: tpl.defaultValue ?? '',
      });
    } else {
      addNodeAtPath(pickerPath, {
        type: 'block',
        key: tpl.key,
        op: '=',
        children: (tpl.fields || []).map((f) => ({
          type: 'prop',
          key: f.key,
          op: '=',
          value: f.defaultValue ?? '',
        })),
      });
    }
  };

  const renderNodeList = (children: AstNode[], path: number[]) => {
    if (children.length === 0) {
      return (
        <div className="rounded-lg border border-dashed border-slate-800 px-3 py-2 text-xs text-slate-500">
          Порожньо. Натисніть «+ Додати», щоб додати умову, дію або блок.
        </div>
      );
    }

    return (
      <div className="space-y-2">
        {children.map((node, idx) => {
          const nodePath = [...path, idx];
          const move = (dir: -1 | 1) => {
            updateAtPath(path, (list) => {
              const next = [...list];
              const target = idx + dir;
              if (target < 0 || target >= next.length) return list;
              [next[idx], next[target]] = [next[target], next[idx]];
              return next;
            });
          };
          const remove = () => {
            updateAtPath(path, (list) => list.filter((_, i) => i !== idx));
          };

          if (node.type === 'comment') {
            return (
              <div
                key={idx}
                className="flex items-center justify-between rounded-md bg-slate-900/60 px-3 py-1.5 text-xs italic text-slate-400"
              >
                <span># {String(node.value)}</span>
                <button onClick={remove} className="text-slate-500 hover:text-rose-400">
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            );
          }

          if (node.type === 'prop') {
            const tpl = node.key ? templateMap.get(node.key) : undefined;
            return (
              <div
                key={idx}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-900/90 px-3 py-2"
              >
                <div className="flex flex-wrap items-center gap-2">
                  <div className="flex flex-col">
                    <span className="text-xs font-medium text-slate-200">
                      {tpl ? tpl.label : node.key}
                    </span>
                    {tpl && (
                      <span className="text-[10px] font-mono text-slate-500">{node.key}</span>
                    )}
                  </div>

                  {tpl?.supportsComparison ? (
                    <select
                      value={node.op || '='}
                      onChange={(e) => {
                        const op = e.target.value as ClausewitzOp;
                        updateAtPath(path, (list) =>
                          list.map((it, i) => (i === idx ? { ...it, op } : it))
                        );
                      }}
                      className="rounded border border-slate-700 bg-slate-950 px-1.5 py-1 text-xs font-mono text-amber-300"
                    >
                      <option value="=">=</option>
                      <option value=">">&gt;</option>
                      <option value="<">&lt;</option>
                      <option value=">=">&gt;=</option>
                      <option value="<=">&lt;=</option>
                    </select>
                  ) : (
                    <span className="text-xs font-mono text-slate-500">{node.op || '='}</span>
                  )}

                  <SmartValueInput
                    value={String(node.value ?? '')}
                    kind={tpl?.valueKind}
                    modIndex={modIndex}
                    onChange={(val) =>
                      updateAtPath(path, (list) =>
                        list.map((it, i) => (i === idx ? { ...it, value: val } : it))
                      )
                    }
                  />
                </div>

                <div className="flex items-center gap-1">
                  <button
                    onClick={() => move(-1)}
                    className="rounded p-1 text-slate-500 hover:bg-slate-800 hover:text-slate-200"
                    title="Вгору"
                  >
                    <ArrowUp className="h-3.5 w-3.5" />
                  </button>
                  <button
                    onClick={() => move(1)}
                    className="rounded p-1 text-slate-500 hover:bg-slate-800 hover:text-slate-200"
                    title="Вниз"
                  >
                    <ArrowDown className="h-3.5 w-3.5" />
                  </button>
                  <button
                    onClick={remove}
                    className="rounded p-1 text-slate-500 hover:bg-rose-500/10 hover:text-rose-400"
                    title="Видалити"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            );
          }

          if (node.type === 'block') {
            const logicMeta = LOGIC_BLOCKS.find((l) => l.key === node.key);
            const scopeMeta = SCOPE_BLOCKS.find((s) => s.key === node.key);
            const tpl = node.key ? templateMap.get(node.key) : undefined;
            const borderClass =
              logicMeta?.color ||
              (scopeMeta ? 'border-emerald-500/40 bg-emerald-500/5' : 'border-slate-700 bg-slate-900/50');

            // Structured block template (e.g. country_event, add_building_construction)
            if (tpl && tpl.fields) {
              return (
                <div key={idx} className="rounded-lg border border-indigo-500/30 bg-indigo-500/5 p-3">
                  <div className="mb-2 flex items-center justify-between">
                    <div>
                      <span className="text-xs font-semibold text-indigo-200">{tpl.label}</span>
                      <span className="ml-2 text-[10px] font-mono text-indigo-400/70">{node.key}</span>
                    </div>
                    <button
                      onClick={remove}
                      className="rounded p-1 text-slate-500 hover:bg-rose-500/10 hover:text-rose-400"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                    {tpl.fields.map((field) => {
                      const existing = (node.children || []).find(
                        (c) => c.type === 'prop' && c.key === field.key
                      );
                      const curVal = existing ? String(existing.value ?? '') : field.defaultValue ?? '';
                      return (
                        <div key={field.key} className="flex flex-col gap-1">
                          <label className="text-[11px] text-slate-400">{field.label}</label>
                          <SmartValueInput
                            value={curVal}
                            kind={field.valueKind}
                            modIndex={modIndex}
                            onChange={(val) => {
                              updateAtPath(nodePath, (inner) => {
                                const found = inner.some((c) => c.type === 'prop' && c.key === field.key);
                                if (found) {
                                  return inner.map((c) =>
                                    c.type === 'prop' && c.key === field.key ? { ...c, value: val } : c
                                  );
                                }
                                return [...inner, { type: 'prop', key: field.key, op: '=', value: val }];
                              });
                            }}
                          />
                        </div>
                      );
                    })}
                  </div>
                </div>
              );
            }

            return (
              <BlockContainer
                key={idx}
                label={logicMeta?.label || scopeMeta?.label || String(node.key || 'Блок')}
                sublabel={node.key || ''}
                borderClass={borderClass}
                onRemove={remove}
                onAddChild={() => setPickerPath(nodePath)}
              >
                {renderNodeList(node.children || [], nodePath)}
              </BlockContainer>
            );
          }

          return (
            <div
              key={idx}
              className="flex items-center justify-between rounded border border-slate-800 bg-slate-900 px-3 py-1.5 text-xs font-mono text-slate-300"
            >
              <span>{String(node.value)}</span>
              <button onClick={remove} className="text-slate-500 hover:text-rose-400">
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          );
        })}
      </div>
    );
  };

  const filteredTemplates = templates.filter(
    (t) =>
      t.label.toLowerCase().includes(search.toLowerCase()) ||
      t.key.toLowerCase().includes(search.toLowerCase()) ||
      t.category.toLowerCase().includes(search.toLowerCase())
  );

  return (
    <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Layers className="h-4 w-4 text-amber-400" />
          <h4 className={`font-semibold text-slate-100 ${compact ? 'text-xs' : 'text-sm'}`}>
            {title}
          </h4>
          <span className="rounded-full bg-slate-800 px-2 py-0.5 text-[10px] text-slate-400">
            {(ast.children || []).length}
          </span>
        </div>

        <div className="flex items-center gap-2">
          {!codeMode && mode !== 'trigger' && (
            <select
              aria-label="Швидкі сніпети моду"
              value=""
              onChange={(e) => {
                const v = e.target.value;
                if (!v) return;
                const presets: Record<string, AstNode[]> = {
                  roshen_plus_50: [
                    {
                      type: 'block',
                      key: 'add_to_variable',
                      op: '=',
                      children: [
                        { type: 'prop', key: 'var', op: '=', value: 'roshen_chocolates' },
                        { type: 'prop', key: 'value', op: '=', value: '50' },
                      ],
                    },
                  ],
                  roshen_init: [
                    { type: 'prop', key: 'roshen_init_economy', op: '=', value: 'yes' },
                  ],
                  mig_prestige_5: [
                    {
                      type: 'block',
                      key: 'add_to_variable',
                      op: '=',
                      children: [
                        { type: 'prop', key: 'var', op: '=', value: 'mig_prestige_perm_bonus' },
                        { type: 'prop', key: 'value', op: '=', value: '5' },
                      ],
                    },
                  ],
                  mig_crime_minus_5: [
                    {
                      type: 'block',
                      key: 'add_to_variable',
                      op: '=',
                      children: [
                        { type: 'prop', key: 'var', op: '=', value: 'mig_crime_perm_reduction' },
                        { type: 'prop', key: 'value', op: '=', value: '5' },
                      ],
                    },
                  ],
                  pp_and_stab: [
                    { type: 'prop', key: 'add_political_power', op: '=', value: '50' },
                    { type: 'prop', key: 'add_stability', op: '=', value: '0.05' },
                  ],
                };
                const nodes = presets[v];
                if (nodes) {
                  updateAtPath([], (children) => [...children, ...nodes]);
                }
              }}
              className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-[11px] text-amber-200 focus:outline-none"
            >
              <option value="">⚡ Сніпети моду...</option>
              <option value="roshen_plus_50">Roshen: +50 шоколадок</option>
              <option value="roshen_init">Roshen: ініціалізувати економіку</option>
              <option value="mig_prestige_5">Міграція: +5 Престижу (постійно)</option>
              <option value="mig_crime_minus_5">Міграція: -5 Злочинності (постійно)</option>
              <option value="pp_and_stab">Політика: +50 PP і +5% Стабільності</option>
            </select>
          )}
          {!codeMode && (
            <button
              type="button"
              onClick={() => setPickerPath([])}
              className="inline-flex items-center gap-1 rounded-lg bg-amber-500/15 px-2.5 py-1 text-xs font-medium text-amber-300 transition hover:bg-amber-500/25"
            >
              <Plus className="h-3.5 w-3.5" />
              Додати
            </button>
          )}
          <button
            type="button"
            onClick={toggleCodeMode}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1 text-xs text-slate-300 transition hover:border-slate-600 hover:text-white"
          >
            {codeMode ? <Eye className="h-3.5 w-3.5" /> : <Code2 className="h-3.5 w-3.5" />}
            {codeMode ? 'Візуально' : 'Код'}
          </button>
        </div>
      </div>

      {codeError && (
        <div className="mb-2 rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
          {codeError}
        </div>
      )}

      {codeMode ? (
        <textarea
          value={rawCode}
          onChange={(e) => setRawCode(e.target.value)}
          rows={8}
          spellCheck={false}
          className="w-full rounded-lg border border-slate-800 bg-slate-900 p-3 font-mono text-xs text-amber-200 focus:border-amber-500 focus:outline-none"
          placeholder="add_political_power = 50"
        />
      ) : (
        renderNodeList(ast.children || [], [])
      )}

      {/* Visual Block / Action Picker Modal */}
      {pickerPath !== null && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-xs">
          <div className="flex max-h-[85vh] w-full max-w-2xl flex-col overflow-hidden rounded-2xl border border-slate-700 bg-slate-900 shadow-2xl">
            <div className="flex items-center justify-between border-b border-slate-800 px-4 py-3">
              <h3 className="text-sm font-semibold text-white">
                Додати {mode === 'trigger' ? 'умову' : mode === 'effect' ? 'дію' : 'елемент'}
              </h3>
              <button
                onClick={() => setPickerPath(null)}
                className="rounded-lg px-2 py-1 text-xs text-slate-400 hover:bg-slate-800 hover:text-white"
              >
                Закрити
              </button>
            </div>

            <div className="border-b border-slate-800 p-3">
              <div className="relative">
                <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
                <input
                  type="text"
                  autoFocus
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Пошук дії або умови (напр. фабрика, війна, подія, стабільність)..."
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 py-2 pl-9 pr-3 text-sm text-white placeholder-slate-500 focus:border-amber-500 focus:outline-none"
                />
              </div>
            </div>

            <div className="flex-1 space-y-4 overflow-y-auto p-4">
              {/* Logic & Scopes */}
              <div>
                <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-400">
                  <GitBranch className="h-3.5 w-3.5" /> Логіка та контекст (Scopes)
                </div>
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  {[...LOGIC_BLOCKS, ...SCOPE_BLOCKS]
                    .filter(
                      (b) =>
                        !search ||
                        b.label.toLowerCase().includes(search.toLowerCase()) ||
                        b.key.toLowerCase().includes(search.toLowerCase())
                    )
                    .map((b) => (
                      <button
                        key={b.key}
                        onClick={() =>
                          addNodeAtPath(pickerPath, {
                            type: 'block',
                            key: b.key,
                            op: '=',
                            children: [],
                          })
                        }
                        className="flex flex-col items-start rounded-lg border border-slate-800 bg-slate-950/60 p-2.5 text-left transition hover:border-amber-500/50 hover:bg-slate-800/70"
                      >
                        <span className="text-xs font-semibold text-slate-100">{b.label}</span>
                        <span className="text-[11px] text-slate-400">{b.description}</span>
                      </button>
                    ))}
                </div>
              </div>

              {/* Templates */}
              <div>
                <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Готові дії та умови
                </div>
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  {filteredTemplates.map((tpl) => (
                    <button
                      key={tpl.key}
                      onClick={() => addTemplate(tpl)}
                      className="flex flex-col items-start rounded-lg border border-slate-800 bg-slate-950/60 p-2.5 text-left transition hover:border-amber-500/50 hover:bg-slate-800/70"
                    >
                      <div className="flex w-full items-center justify-between">
                        <span className="text-xs font-semibold text-amber-200">{tpl.label}</span>
                        <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-400">
                          {tpl.category}
                        </span>
                      </div>
                      <span className="mt-0.5 text-[11px] text-slate-400">{tpl.description}</span>
                    </button>
                  ))}
                </div>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

const BlockContainer: React.FC<{
  label: string;
  sublabel: string;
  borderClass: string;
  onRemove: () => void;
  onAddChild: () => void;
  children: React.ReactNode;
}> = ({ label, sublabel, borderClass, onRemove, onAddChild, children }) => {
  const [open, setOpen] = useState(true);
  return (
    <div className={`rounded-lg border p-2.5 ${borderClass}`}>
      <div className="flex items-center justify-between gap-2">
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          className="flex items-center gap-1.5 text-left"
        >
          {open ? (
            <ChevronDown className="h-3.5 w-3.5 text-slate-400" />
          ) : (
            <ChevronRight className="h-3.5 w-3.5 text-slate-400" />
          )}
          <span className="text-xs font-semibold text-slate-100">{label}</span>
          {sublabel && sublabel !== label && (
            <span className="text-[10px] font-mono text-slate-400">{sublabel}</span>
          )}
        </button>

        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={onAddChild}
            className="inline-flex items-center gap-1 rounded bg-slate-800/80 px-2 py-0.5 text-[11px] text-slate-200 hover:bg-slate-700"
          >
            <Plus className="h-3 w-3" /> Всередину
          </button>
          <button
            type="button"
            onClick={onRemove}
            className="rounded p-1 text-slate-500 hover:bg-rose-500/10 hover:text-rose-400"
          >
            <Trash2 className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>
      {open && <div className="mt-2 pl-3">{children}</div>}
    </div>
  );
};
