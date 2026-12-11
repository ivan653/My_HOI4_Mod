import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  MapPin,
  Search,
  ZoomIn,
  ZoomOut,
  Maximize2,
  ArrowUpDown,
  RefreshCw,
  X,
  Check,
  Save,
  CheckCircle2,
  Factory,
  Gem,
} from 'lucide-react';
import type { ModIndex, StateInfo } from '../types';
import { api } from '../api';
import { CountryFlag, CountrySelect } from './UiHelpers';

interface StateMapExplorerProps {
  modIndex: ModIndex | null;
  selectedStateId?: number | null;
  onPickState?: (state: StateInfo) => void;
  onClose?: () => void;
  onRefreshIndex?: () => void;
  modal?: boolean;
}

const STATE_CATEGORIES = [
  'wasteland', 'enclave', 'tiny_island', 'pastoral', 'rural',
  'town', 'large_town', 'city', 'large_city', 'metropolis', 'megalopolis',
];

const RESOURCE_LABELS: [string, string][] = [
  ['steel', 'Сталь (steel)'],
  ['oil', 'Нафта (oil)'],
  ['aluminium', 'Алюміній'],
  ['rubber', 'Гума (rubber)'],
  ['tungsten', 'Вольфрам'],
  ['chromium', 'Хром'],
];

const BUILDING_LABELS: [string, string][] = [
  ['infrastructure', 'Інфраструктура'],
  ['industrial_complex', 'Цивільні фабрики'],
  ['arms_factory', 'Військові заводи'],
  ['dockyard', 'Верфі'],
  ['air_base', 'Авіабаза'],
  ['anti_air_building', 'ППО'],
];

export const StateMapExplorer: React.FC<StateMapExplorerProps> = ({
  modIndex,
  selectedStateId = null,
  onPickState,
  onClose,
  onRefreshIndex,
  modal = false,
}) => {
  const [search, setSearch] = useState('');
  const [countryFilter, setCountryFilter] = useState('');
  const [sortBy, setSortBy] = useState<'id' | 'name' | 'owner' | 'manpower'>('id');
  const [activeId, setActiveId] = useState<number | null>(selectedStateId);
  const [hoverId, setHoverId] = useState<number | null>(null);
  const [centroids, setCentroids] = useState<
    Record<string, { cx: number; cy: number; bbox: [number, number, number, number]; owner: string }>
  >({});
  const [mapDims, setMapDims] = useState({ width: 1024, height: 512 });
  const [cacheBust, setCacheBust] = useState(0);

  // Editable state details (for standalone map editor mode)
  const [editState, setEditState] = useState<{
    id: number;
    file: string;
    locName: string;
    state_category: string;
    manpower: number;
    owner: string;
    cores: string[];
    buildings: Record<string, number>;
    resources: Record<string, number>;
  } | null>(null);
  const [savingState, setSavingState] = useState(false);
  const [saveMsg, setSaveMsg] = useState<string | null>(null);

  useEffect(() => {
    if (modal || !activeId) {
      setEditState(null);
      return;
    }
    setSaveMsg(null);
    api
      .getStateDetails(activeId)
      .then((d) => setEditState(d))
      .catch(() => setEditState(null));
  }, [activeId, modal]);

  // Pan & zoom
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const dragRef = useRef<{ sx: number; sy: number; ox: number; oy: number; moved: boolean } | null>(
    null
  );

  // Offscreen state_id_grid canvas for instant pixel -> state_id lookup
  const gridCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const gridDataRef = useRef<ImageData | null>(null);
  const imgRef = useRef<HTMLImageElement | null>(null);

  const states = modIndex?.states || [];
  const countries = modIndex?.countries || [];
  const stateById = useMemo(() => new Map(states.map((s) => [s.id, s])), [states]);
  const countryByTag = useMemo(() => new Map(countries.map((c) => [c.tag, c])), [countries]);

  useEffect(() => {
    api.getStateCentroids().then((res) => {
      setCentroids(res.states || {});
      setMapDims({ width: res.width || 1024, height: res.height || 512 });
    });
  }, [cacheBust]);

  useEffect(() => {
    const img = new Image();
    img.crossOrigin = 'anonymous';
    img.src = `/api/assets/state-grid.png?v=${cacheBust}`;
    img.onload = () => {
      const c = document.createElement('canvas');
      c.width = img.width;
      c.height = img.height;
      const ctx = c.getContext('2d', { willReadFrequently: true });
      if (ctx) {
        ctx.drawImage(img, 0, 0);
        gridCanvasRef.current = c;
        gridDataRef.current = ctx.getImageData(0, 0, img.width, img.height);
      }
    };
  }, [cacheBust]);

  const filteredStates = useMemo(() => {
    const q = search.toLowerCase().trim();
    const list = states.filter((s) => {
      if (countryFilter && s.owner !== countryFilter) return false;
      if (!q) return true;
      return (
        String(s.id).includes(q) ||
        s.name.toLowerCase().includes(q) ||
        (s.owner || '').toLowerCase().includes(q) ||
        (countryByTag.get(s.owner)?.name || '').toLowerCase().includes(q)
      );
    });
    return [...list].sort((a, b) => {
      if (sortBy === 'id') return a.id - b.id;
      if (sortBy === 'name') return a.name.localeCompare(b.name, 'uk');
      if (sortBy === 'owner') return (a.owner || 'ZZZ').localeCompare(b.owner || 'ZZZ') || a.id - b.id;
      return (b.manpower || 0) - (a.manpower || 0);
    });
  }, [states, search, countryFilter, sortBy, countryByTag]);

  const lookupStateAtMouse = (e: React.MouseEvent<HTMLDivElement>) => {
    const imgEl = imgRef.current;
    const gData = gridDataRef.current;
    if (!imgEl || !gData) return null;
    const rect = imgEl.getBoundingClientRect();
    const rx = (e.clientX - rect.left) / rect.width;
    const ry = (e.clientY - rect.top) / rect.height;
    if (rx < 0 || ry < 0 || rx >= 1 || ry >= 1) return null;
    const px = Math.floor(rx * gData.width);
    const py = Math.floor(ry * gData.height);
    const offset = (py * gData.width + px) * 4;
    const r = gData.data[offset];
    const g = gData.data[offset + 1];
    const sid = (r << 8) | g;
    return sid > 0 ? sid : null;
  };

  const activeState = activeId ? stateById.get(activeId) || null : null;
  const hoverState = hoverId ? stateById.get(hoverId) || null : null;
  const activeCentroid = activeId ? centroids[String(activeId)] : null;
  const hoverCentroid = hoverId ? centroids[String(hoverId)] : null;

  const content = (
    <div className="flex h-full w-full flex-col overflow-hidden bg-slate-950">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 bg-slate-900/95 px-4 py-2.5">
        <div className="flex items-center gap-2">
          <MapPin className="h-4 w-4 text-amber-400" />
          <h3 className="text-sm font-bold text-white">
            Інтерактивна карта стейтів ({filteredStates.length} / {states.length})
          </h3>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => {
              api.getStateCentroids(true).then(() => setCacheBust((v) => v + 1));
            }}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs text-slate-200 hover:bg-slate-700"
            title="Перегенерувати карту стейтів"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Оновити карту
          </button>

          <div className="flex items-center rounded-lg border border-slate-700 bg-slate-950">
            <button
              onClick={() => setZoom((z) => Math.max(0.7, Number((z - 0.2).toFixed(2))))}
              className="p-1.5 text-slate-400 hover:text-white"
            >
              <ZoomOut className="h-3.5 w-3.5" />
            </button>
            <span className="px-2 font-mono text-xs text-slate-300">{Math.round(zoom * 100)}%</span>
            <button
              onClick={() => setZoom((z) => Math.min(8, Number((z + 0.5).toFixed(2))))}
              className="p-1.5 text-slate-400 hover:text-white"
            >
              <ZoomIn className="h-3.5 w-3.5" />
            </button>
            <button
              onClick={() => {
                setZoom(1);
                setPan({ x: 0, y: 0 });
              }}
              className="border-l border-slate-800 p-1.5 text-slate-400 hover:text-white"
            >
              <Maximize2 className="h-3.5 w-3.5" />
            </button>
          </div>

          {onClose && (
            <button
              onClick={onClose}
              className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
            >
              <X className="h-4 w-4" />
            </button>
          )}
        </div>
      </div>

      {/* Split: Left List + Right Map */}
      <div className="flex flex-1 overflow-hidden">
        {/* Left Search / Filter / Sort Panel */}
        <div className="flex w-80 shrink-0 flex-col border-r border-slate-800 bg-slate-900/60">
          <div className="space-y-2 border-b border-slate-800 p-3">
            <div className="relative">
              <Search className="absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-500" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Пошук стейту за назвою або ID..."
                className="w-full rounded-lg border border-slate-700 bg-slate-950 py-1.5 pl-8 pr-3 text-xs text-white focus:border-amber-500 focus:outline-none"
              />
            </div>

            <CountrySelect
              value={countryFilter}
              onChange={setCountryFilter}
              countries={countries}
              allowEmpty
              emptyLabel="Усі країни"
            />

            <div className="flex items-center justify-between gap-1 text-[11px] text-slate-400">
              <span className="flex items-center gap-1">
                <ArrowUpDown className="h-3 w-3" /> Сортування:
              </span>
              <div className="flex gap-1">
                {(
                  [
                    ['id', 'ID'],
                    ['name', 'Назва'],
                    ['owner', 'Країна'],
                    ['manpower', 'Люди'],
                  ] as const
                ).map(([k, lbl]) => (
                  <button
                    key={k}
                    onClick={() => setSortBy(k)}
                    className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${
                      sortBy === k
                        ? 'bg-amber-500 text-slate-950'
                        : 'bg-slate-800 text-slate-300 hover:bg-slate-700'
                    }`}
                  >
                    {lbl}
                  </button>
                ))}
              </div>
            </div>
          </div>

          <div className="flex-1 overflow-y-auto p-2">
            <div className="space-y-1">
              {filteredStates.map((st) => {
                const isActive = st.id === activeId;
                return (
                  <button
                    key={st.id}
                    type="button"
                    onClick={() => setActiveId(st.id)}
                    onDoubleClick={() => onPickState?.(st)}
                    className={`flex w-full items-center justify-between gap-2 rounded-lg border px-2.5 py-2 text-left transition ${
                      isActive
                        ? 'border-amber-500/70 bg-amber-500/15'
                        : 'border-slate-800/80 bg-slate-950/60 hover:border-slate-700'
                    }`}
                  >
                    <div className="flex min-w-0 items-center gap-2">
                      <CountryFlag tag={st.owner} size="sm" />
                      <div className="min-w-0">
                        <div className="truncate text-xs font-semibold text-white">{st.name}</div>
                        <div className="font-mono text-[10px] text-slate-400">
                          #{st.id} · {st.owner || '—'} · {(st.manpower || 0).toLocaleString()} люд.
                        </div>
                      </div>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        {/* Right Interactive Map */}
        <div
          className="relative flex flex-1 items-center justify-center overflow-hidden bg-[#0b1528]"
          onMouseDown={(e) => {
            dragRef.current = {
              sx: e.clientX,
              sy: e.clientY,
              ox: pan.x,
              oy: pan.y,
              moved: false,
            };
          }}
          onMouseMove={(e) => {
            if (dragRef.current) {
              const dx = e.clientX - dragRef.current.sx;
              const dy = e.clientY - dragRef.current.sy;
              if (Math.abs(dx) > 4 || Math.abs(dy) > 4) dragRef.current.moved = true;
              setPan({ x: dragRef.current.ox + dx, y: dragRef.current.oy + dy });
            } else {
              setHoverId(lookupStateAtMouse(e));
            }
          }}
          onMouseUp={(e) => {
            if (dragRef.current && !dragRef.current.moved) {
              const sid = lookupStateAtMouse(e);
              if (sid) setActiveId(sid);
            }
            dragRef.current = null;
          }}
          onMouseLeave={() => {
            dragRef.current = null;
            setHoverId(null);
          }}
          onWheel={(e) => {
            e.preventDefault();
            setZoom((z) => {
              const step = z >= 3 ? 0.5 : 0.25;
              const next = z + (e.deltaY < 0 ? step : -step);
              return Math.min(8, Math.max(0.7, Number(next.toFixed(2))));
            });
          }}
        >
          <div
            style={{
              transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})`,
              transformOrigin: 'center center',
            }}
            className="relative select-none"
          >
            <img
              ref={imgRef}
              src={`/api/assets/state-map.png?v=${cacheBust}`}
              alt="States Map"
              draggable={false}
              className="max-h-[78vh] w-auto rounded-lg border border-slate-700/80 shadow-2xl"
              style={{ imageRendering: 'pixelated' }}
            />

            {/* Hover Pin (1/3 size) */}
            {hoverCentroid && hoverId !== activeId && (
              <div
                style={{
                  left: `${(hoverCentroid.cx / mapDims.width) * 100}%`,
                  top: `${(hoverCentroid.cy / mapDims.height) * 100}%`,
                }}
                className="pointer-events-none absolute -translate-x-1/2 -translate-y-1/2"
              >
                <div className="h-1.5 w-1.5 rounded-full border border-white bg-sky-400/80 shadow" />
              </div>
            )}

            {/* Active Selected Pin (1/3 size) */}
            {activeCentroid && (
              <div
                style={{
                  left: `${(activeCentroid.cx / mapDims.width) * 100}%`,
                  top: `${(activeCentroid.cy / mapDims.height) * 100}%`,
                }}
                className="pointer-events-none absolute -translate-x-1/2 -translate-y-1/2"
              >
                <div className="h-2.5 w-2.5 animate-ping rounded-full bg-amber-400/60" />
                <div className="absolute left-1/2 top-1/2 h-1.5 w-1.5 -translate-x-1/2 -translate-y-1/2 rounded-full border border-white bg-amber-500 shadow" />
              </div>
            )}
          </div>

          {/* Hover Tooltip */}
          {hoverState && (
            <div className="pointer-events-none absolute left-4 top-4 flex items-center gap-2.5 rounded-xl border border-slate-700 bg-slate-900/95 px-3 py-2 shadow-xl backdrop-blur-xs">
              <CountryFlag tag={hoverState.owner} size="md" />
              <div>
                <div className="text-xs font-bold text-white">
                  #{hoverState.id} — {hoverState.name}
                </div>
                <div className="text-[11px] text-slate-400">
                  Власник: {countryByTag.get(hoverState.owner)?.name || hoverState.owner || 'Немає'} ·{' '}
                  {(hoverState.manpower || 0).toLocaleString()} люд.
                </div>
              </div>
            </div>
          )}

          {/* Selected State Bar */}
          {activeState && (
            <div className="absolute bottom-4 left-4 right-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-500/40 bg-slate-900/95 px-4 py-3 shadow-2xl backdrop-blur-xs">
              <div className="flex items-center gap-3">
                <CountryFlag tag={activeState.owner} size="lg" />
                <div>
                  <div className="text-sm font-bold text-white">
                    #{activeState.id} — {activeState.name}
                  </div>
                  <div className="text-xs text-slate-400">
                    Країна: <span className="text-amber-300">{activeState.owner || '—'}</span> (
                    {countryByTag.get(activeState.owner)?.name || '—'}) · Населення:{' '}
                    {(activeState.manpower || 0).toLocaleString()} · Категорія: {activeState.category} ·
                    Провінцій: {activeState.provincesCount}
                  </div>
                </div>
              </div>

              {onPickState && (
                <button
                  type="button"
                  onClick={() => onPickState(activeState)}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-amber-500 px-4 py-2 text-xs font-bold text-slate-950 hover:bg-amber-400"
                >
                  <Check className="h-4 w-4" />
                  Обрати цей стейт (#{activeState.id})
                </button>
              )}
            </div>
          )}
        </div>

        {/* Right State Editor Drawer (standalone mode only) */}
        {!modal && editState && (
          <div className="w-80 shrink-0 overflow-y-auto border-l border-slate-800 bg-slate-900/90 p-4">
            <div className="mb-3 flex items-center justify-between gap-2">
              <div>
                <h4 className="text-sm font-bold text-white">
                  #{editState.id} — {editState.locName}
                </h4>
                <div className="font-mono text-[10px] text-slate-400">{editState.file}</div>
              </div>
              <button
                disabled={savingState}
                onClick={async () => {
                  setSavingState(true);
                  setSaveMsg(null);
                  try {
                    const prevOwner = activeState?.owner;
                    await api.saveStateDetails(editState.id, editState);
                    if (prevOwner !== editState.owner) {
                      await api.getStateCentroids(true);
                      setCacheBust((v) => v + 1);
                    }
                    onRefreshIndex?.();
                    setSaveMsg('Збережено!');
                  } catch (e) {
                    setSaveMsg(`Помилка: ${String(e)}`);
                  } finally {
                    setSavingState(false);
                  }
                }}
                className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500"
              >
                <Save className="h-3.5 w-3.5" /> Зберегти
              </button>
            </div>

            {saveMsg && (
              <div className="mb-3 flex items-center gap-1 rounded-lg bg-emerald-500/15 px-2.5 py-1.5 text-xs text-emerald-300">
                <CheckCircle2 className="h-3.5 w-3.5" /> {saveMsg}
              </div>
            )}

            <div className="space-y-4">
              {/* Owner & Category & Manpower */}
              <div className="space-y-2.5 rounded-xl border border-slate-800 bg-slate-950/60 p-3">
                <div>
                  <label className="mb-1 block text-[11px] text-slate-400">Власник (owner)</label>
                  <CountrySelect
                    value={editState.owner}
                    onChange={(tag) => setEditState({ ...editState, owner: tag })}
                    countries={countries}
                  />
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="mb-1 block text-[11px] text-slate-400">Населення</label>
                    <input
                      type="number"
                      value={editState.manpower}
                      onChange={(e) =>
                        setEditState({ ...editState, manpower: Number(e.target.value) || 0 })
                      }
                      className="w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-[11px] text-slate-400">Категорія</label>
                    <select
                      value={editState.state_category}
                      onChange={(e) =>
                        setEditState({ ...editState, state_category: e.target.value })
                      }
                      className="w-full rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-xs text-white"
                    >
                      {STATE_CATEGORIES.map((c) => (
                        <option key={c} value={c}>
                          {c}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>
                <div>
                  <label className="mb-1 block text-[11px] text-slate-400">
                    Національні права / Cores (через кому)
                  </label>
                  <input
                    type="text"
                    value={editState.cores.join(', ')}
                    onChange={(e) =>
                      setEditState({
                        ...editState,
                        cores: e.target.value
                          .toUpperCase()
                          .split(',')
                          .map((s) => s.trim())
                          .filter(Boolean),
                      })
                    }
                    className="w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 font-mono text-xs text-amber-200"
                  />
                </div>
              </div>

              {/* Buildings */}
              <div className="space-y-2 rounded-xl border border-slate-800 bg-slate-950/60 p-3">
                <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-200">
                  <Factory className="h-3.5 w-3.5 text-amber-400" /> Стартові будівлі
                </div>
                <div className="grid grid-cols-2 gap-2">
                  {BUILDING_LABELS.map(([k, lbl]) => (
                    <div key={k}>
                      <label className="mb-0.5 block text-[10px] text-slate-400">{lbl}</label>
                      <input
                        type="number"
                        min={0}
                        value={editState.buildings[k] ?? 0}
                        onChange={(e) =>
                          setEditState({
                            ...editState,
                            buildings: {
                              ...editState.buildings,
                              [k]: Math.max(0, Number(e.target.value) || 0),
                            },
                          })
                        }
                        className="w-full rounded border border-slate-700 bg-slate-900 px-2 py-1 text-xs text-white"
                      />
                    </div>
                  ))}
                </div>
              </div>

              {/* Resources */}
              <div className="space-y-2 rounded-xl border border-slate-800 bg-slate-950/60 p-3">
                <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-200">
                  <Gem className="h-3.5 w-3.5 text-sky-400" /> Ресурси стейту
                </div>
                <div className="grid grid-cols-2 gap-2">
                  {RESOURCE_LABELS.map(([k, lbl]) => (
                    <div key={k}>
                      <label className="mb-0.5 block text-[10px] text-slate-400">{lbl}</label>
                      <input
                        type="number"
                        min={0}
                        value={editState.resources[k] ?? 0}
                        onChange={(e) =>
                          setEditState({
                            ...editState,
                            resources: {
                              ...editState.resources,
                              [k]: Math.max(0, Number(e.target.value) || 0),
                            },
                          })
                        }
                        className="w-full rounded border border-slate-700 bg-slate-900 px-2 py-1 text-xs text-sky-200"
                      />
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );

  if (modal) {
    return (
      <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4 backdrop-blur-xs">
        <div className="h-[88vh] w-full max-w-6xl overflow-hidden rounded-2xl border border-slate-700 shadow-2xl">
          {content}
        </div>
      </div>
    );
  }

  return content;
};
