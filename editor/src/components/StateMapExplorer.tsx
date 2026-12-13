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
  Shield,
  Trophy,
  Plus,
  Trash2,
  Layers,
  Map as MapIcon,
} from 'lucide-react';
import type { ModIndex, StateDetails, StateInfo } from '../types';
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

type MapMode =
  | 'political'
  | 'population'
  | 'resources'
  | 'infrastructure'
  | 'vp'
  | 'diplomacy'
  | 'category';

const MAP_MODES: { id: MapMode; label: string }[] = [
  { id: 'political', label: 'Політична' },
  { id: 'population', label: 'Населення' },
  { id: 'resources', label: 'Ресурси' },
  { id: 'infrastructure', label: 'Інфра / Заводи' },
  { id: 'vp', label: 'Переможні очки' },
  { id: 'diplomacy', label: 'Cores / Claims' },
  { id: 'category', label: 'Категорії' },
];

const STATE_CATEGORIES = [
  'wasteland',
  'enclave',
  'tiny_island',
  'pastoral',
  'rural',
  'town',
  'large_town',
  'city',
  'large_city',
  'metropolis',
  'megalopolis',
];

const CATEGORY_COLORS: Record<string, [number, number, number]> = {
  wasteland: [71, 85, 105],
  enclave: [100, 116, 139],
  tiny_island: [56, 189, 248],
  pastoral: [132, 204, 22],
  rural: [34, 197, 94],
  town: [234, 179, 8],
  large_town: [245, 158, 11],
  city: [249, 115, 22],
  large_city: [239, 68, 68],
  metropolis: [217, 70, 239],
  megalopolis: [168, 85, 247],
};

const RESOURCE_LABELS: [string, string][] = [
  ['steel', 'Сталь (steel)'],
  ['oil', 'Нафта (oil)'],
  ['aluminium', 'Алюміній'],
  ['rubber', 'Гума (rubber)'],
  ['tungsten', 'Вольфрам'],
  ['chromium', 'Хром'],
  ['coal', 'Вугілля (coal)'],
];

const BUILDING_LABELS: [string, string][] = [
  ['infrastructure', 'Інфраструктура'],
  ['industrial_complex', 'Цивільні фабрики'],
  ['arms_factory', 'Військові заводи'],
  ['dockyard', 'Верфі'],
  ['air_base', 'Авіабаза'],
  ['anti_air_building', 'ППО'],
  ['radar_station', 'Радар'],
  ['synthetic_refinery', 'Синтетичний завод'],
  ['fuel_silo', 'Паливне сховище'],
  ['rocket_site', 'Ракетний полігон'],
  ['nuclear_reactor', 'Ядерний реактор'],
];

const PROVINCE_BUILDING_LABELS: [string, string][] = [
  ['naval_base', 'Морська база'],
  ['bunker', 'Укріплення (ДОТ)'],
  ['coastal_bunker', 'Берегове укріпл.'],
  ['supply_node', 'Вузол постачання'],
];

function lerpColor(
  c1: [number, number, number],
  c2: [number, number, number],
  t: number
): [number, number, number] {
  const k = Math.max(0, Math.min(1, t));
  return [
    Math.round(c1[0] + (c2[0] - c1[0]) * k),
    Math.round(c1[1] + (c2[1] - c1[1]) * k),
    Math.round(c1[2] + (c2[2] - c1[2]) * k),
  ];
}

function heatColor(t: number): [number, number, number] {
  const k = Math.max(0, Math.min(1, t));
  if (k < 0.33) return lerpColor([30, 58, 138], [16, 185, 129], k / 0.33);
  if (k < 0.66) return lerpColor([16, 185, 129], [245, 158, 11], (k - 0.33) / 0.33);
  return lerpColor([245, 158, 11], [239, 68, 68], (k - 0.66) / 0.34);
}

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
  const [mapDims, setMapDims] = useState({ width: 1024, height: 512 });
  const [cacheBust, setCacheBust] = useState(0);
  const [gridVersion, setGridVersion] = useState(0);

  // View modes
  const [mapMode, setMapMode] = useState<MapMode>('political');
  const [resourceFilter, setResourceFilter] = useState<string>('all');

  // Editable state details (for standalone map editor mode)
  const [editState, setEditState] = useState<StateDetails | null>(null);
  const [provincesText, setProvincesText] = useState('');
  const [newCoreTag, setNewCoreTag] = useState('');
  const [newClaimTag, setNewClaimTag] = useState('');
  const [newVpProv, setNewVpProv] = useState<number>(0);
  const [newVpVal, setNewVpVal] = useState<number>(1);
  const [selectedProvForBld, setSelectedProvForBld] = useState<string>('');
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
      .then((d) => {
        setEditState(d);
        setProvincesText((d.provinces || []).join(' '));
        setNewVpProv(d.provinces?.[0] || 0);
        setSelectedProvForBld(d.provinces?.[0] ? String(d.provinces[0]) : '');
      })
      .catch(() => setEditState(null));
  }, [activeId, modal]);

  // Pan & zoom (up to 1500% = 15x)
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const dragRef = useRef<{ sx: number; sy: number; ox: number; oy: number; moved: boolean } | null>(
    null
  );

  // Offscreen state_id_grid canvas + overlay canvases
  const gridDataRef = useRef<ImageData | null>(null);
  const imgRef = useRef<HTMLImageElement | null>(null);
  const modeCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const highlightCanvasRef = useRef<HTMLCanvasElement | null>(null);

  const states = modIndex?.states || [];
  const countries = modIndex?.countries || [];
  const stateById = useMemo(() => new Map(states.map((s) => [s.id, s])), [states]);
  const countryByTag = useMemo(() => new Map(countries.map((c) => [c.tag, c])), [countries]);

  useEffect(() => {
    api.getStateCentroids().then((res) => {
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
        gridDataRef.current = ctx.getImageData(0, 0, img.width, img.height);
        setMapDims({ width: img.width, height: img.height });
        setGridVersion((v) => v + 1);
      }
    };
  }, [cacheBust]);

  const maxManpower = useMemo(
    () => Math.max(1, ...states.map((s) => s.manpower || 0)),
    [states]
  );

  const maxVp = useMemo(
    () => Math.max(1, ...states.map((s) => s.victoryPointsTotal || 0)),
    [states]
  );

  const diplomacyTag = useMemo(() => {
    if (countryFilter) return countryFilter;
    if (activeId) return stateById.get(activeId)?.owner || '';
    return countries[0]?.tag || '';
  }, [countryFilter, activeId, stateById, countries]);

  // Render map mode overlay canvas
  useEffect(() => {
    const canvas = modeCanvasRef.current;
    const gData = gridDataRef.current;
    if (!canvas || !gData) return;

    const w = gData.width;
    const h = gData.height;
    if (canvas.width !== w) canvas.width = w;
    if (canvas.height !== h) canvas.height = h;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    if (mapMode === 'political') {
      ctx.clearRect(0, 0, w, h);
      return;
    }

    // Precompute per-state RGBA color for fast pixel loop
    const stateColorMap = new Map<number, [number, number, number, number]>();
    for (const st of states) {
      let rgba: [number, number, number, number] = [30, 41, 59, 210];
      if (mapMode === 'population') {
        const ratio = Math.log10(1 + (st.manpower || 0)) / Math.log10(1 + maxManpower);
        const [r, g, b] = heatColor(ratio);
        rgba = [r, g, b, 215];
      } else if (mapMode === 'resources') {
        const resObj = st.resources || {};
        const amount =
          resourceFilter === 'all'
            ? Object.values(resObj).reduce((acc, v) => acc + (v || 0), 0)
            : resObj[resourceFilter] || 0;
        if (amount > 0) {
          const ratio = Math.min(1, Math.sqrt(amount / 60));
          const [r, g, b] = lerpColor([14, 165, 233], [16, 185, 129], ratio);
          rgba = [r, g, b, 225];
        } else {
          rgba = [22, 30, 46, 200];
        }
      } else if (mapMode === 'infrastructure') {
        const bld = st.buildings || {};
        const score =
          (bld.infrastructure || 0) * 1.2 +
          (bld.industrial_complex || 0) * 3 +
          (bld.arms_factory || 0) * 3 +
          (bld.dockyard || 0) * 3;
        if (score > 0) {
          const [r, g, b] = heatColor(Math.min(1, score / 20));
          rgba = [r, g, b, 215];
        } else {
          rgba = [22, 30, 46, 200];
        }
      } else if (mapMode === 'vp') {
        const vp = st.victoryPointsTotal || 0;
        if (vp > 0) {
          const [r, g, b] = lerpColor([168, 85, 247], [250, 204, 21], Math.min(1, vp / maxVp));
          rgba = [r, g, b, 230];
        } else {
          rgba = [22, 30, 46, 205];
        }
      } else if (mapMode === 'diplomacy') {
        const isCore = diplomacyTag && st.cores.includes(diplomacyTag);
        const isClaim = diplomacyTag && (st.claims || []).includes(diplomacyTag);
        const isOwner = diplomacyTag && st.owner === diplomacyTag;
        if (isCore && isOwner) rgba = [16, 185, 129, 220];
        else if (isCore) rgba = [52, 211, 153, 215];
        else if (isClaim) rgba = [245, 158, 11, 220];
        else if (isOwner) rgba = [56, 189, 248, 210];
        else rgba = [30, 41, 59, 205];
      } else if (mapMode === 'category') {
        const [r, g, b] = CATEGORY_COLORS[st.category] || [100, 116, 139];
        rgba = [r, g, b, 215];
      }
      stateColorMap.set(st.id, rgba);
    }

    const out = ctx.createImageData(w, h);
    const src = gData.data;
    const dst = out.data;

    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        const idx = (y * w + x) * 4;
        const sid = (src[idx] << 8) | src[idx + 1];
        if (sid === 0) continue;

        const c = stateColorMap.get(sid);
        if (!c) continue;

        // Subtle state border darkening
        let isBorder = false;
        if (x > 0) {
          const leftSid = (src[idx - 4] << 8) | src[idx - 3];
          if (leftSid !== sid && leftSid !== 0) isBorder = true;
        }
        if (!isBorder && y > 0) {
          const upIdx = ((y - 1) * w + x) * 4;
          const upSid = (src[upIdx] << 8) | src[upIdx + 1];
          if (upSid !== sid && upSid !== 0) isBorder = true;
        }

        dst[idx] = isBorder ? Math.max(0, c[0] - 55) : c[0];
        dst[idx + 1] = isBorder ? Math.max(0, c[1] - 55) : c[1];
        dst[idx + 2] = isBorder ? Math.max(0, c[2] - 55) : c[2];
        dst[idx + 3] = c[3];
      }
    }

    ctx.putImageData(out, 0, 0);
  }, [mapMode, resourceFilter, states, maxManpower, maxVp, diplomacyTag, gridVersion]);

  // Render crisp state highlight (replaces circle pins)
  useEffect(() => {
    const canvas = highlightCanvasRef.current;
    const gData = gridDataRef.current;
    if (!canvas || !gData) return;

    const w = gData.width;
    const h = gData.height;
    if (canvas.width !== w) canvas.width = w;
    if (canvas.height !== h) canvas.height = h;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    if (!activeId && !hoverId) {
      ctx.clearRect(0, 0, w, h);
      return;
    }

    const out = ctx.createImageData(w, h);
    const src = gData.data;
    const dst = out.data;

    const sidAt = (px: number, py: number) => {
      if (px < 0 || py < 0 || px >= w || py >= h) return 0;
      const o = (py * w + px) * 4;
      return (src[o] << 8) | src[o + 1];
    };

    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        const idx = (y * w + x) * 4;
        const sid = (src[idx] << 8) | src[idx + 1];
        if (sid === 0) continue;

        if (activeId && sid === activeId) {
          const isEdge =
            sidAt(x - 1, y) !== activeId ||
            sidAt(x + 1, y) !== activeId ||
            sidAt(x, y - 1) !== activeId ||
            sidAt(x, y + 1) !== activeId;
          if (isEdge) {
            dst[idx] = 255;
            dst[idx + 1] = 255;
            dst[idx + 2] = 255;
            dst[idx + 3] = 245;
          } else {
            dst[idx] = 251;
            dst[idx + 1] = 191;
            dst[idx + 2] = 36;
            dst[idx + 3] = 105;
          }
        } else if (hoverId && sid === hoverId) {
          const isEdge =
            sidAt(x - 1, y) !== hoverId ||
            sidAt(x + 1, y) !== hoverId ||
            sidAt(x, y - 1) !== hoverId ||
            sidAt(x, y + 1) !== hoverId;
          if (isEdge) {
            dst[idx] = 125;
            dst[idx + 1] = 211;
            dst[idx + 2] = 252;
            dst[idx + 3] = 225;
          } else {
            dst[idx] = 56;
            dst[idx + 1] = 189;
            dst[idx + 2] = 248;
            dst[idx + 3] = 75;
          }
        }
      }
    }

    ctx.putImageData(out, 0, 0);
  }, [activeId, hoverId, gridVersion]);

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

  const handleSave = async () => {
    if (!editState) return;
    setSavingState(true);
    setSaveMsg(null);
    try {
      const parsedProvs = provincesText
        .split(/[\s,;]+/)
        .map((s) => Number(s.trim()))
        .filter((n) => Number.isFinite(n) && n > 0);
      const payload: StateDetails = {
        ...editState,
        provinces: parsedProvs.length > 0 ? parsedProvs : editState.provinces,
      };
      const prevOwner = activeState?.owner;
      await api.saveStateDetails(editState.id, payload as unknown as Record<string, unknown>);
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
  };

  const content = (
    <div className="flex h-full w-full flex-col overflow-hidden bg-slate-950">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 bg-slate-900/95 px-4 py-2">
        <div className="flex items-center gap-2">
          <MapPin className="h-4 w-4 text-amber-400" />
          <h3 className="text-sm font-bold text-white">
            Інтерактивна карта стейтів ({filteredStates.length} / {states.length})
          </h3>
        </div>

        {/* View Modes */}
        <div className="flex flex-wrap items-center gap-1 rounded-lg border border-slate-800 bg-slate-950 p-1">
          <Layers className="ml-1 mr-0.5 h-3.5 w-3.5 text-slate-400" />
          {MAP_MODES.map((m) => (
            <button
              key={m.id}
              type="button"
              onClick={() => setMapMode(m.id)}
              className={`rounded px-2 py-1 text-[11px] font-medium transition ${
                mapMode === m.id
                  ? 'bg-amber-500 text-slate-950'
                  : 'text-slate-300 hover:bg-slate-800'
              }`}
            >
              {m.label}
            </button>
          ))}
          {mapMode === 'resources' && (
            <select
              value={resourceFilter}
              onChange={(e) => setResourceFilter(e.target.value)}
              className="ml-1 rounded border border-slate-700 bg-slate-900 px-1.5 py-0.5 text-[11px] text-sky-300"
            >
              <option value="all">Усі ресурси</option>
              {RESOURCE_LABELS.map(([k, lbl]) => (
                <option key={k} value={k}>
                  {lbl}
                </option>
              ))}
            </select>
          )}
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
              onClick={() =>
                setZoom((z) => Math.max(0.7, Number((z - (z > 8 ? 1 : 0.25)).toFixed(2))))
              }
              className="p-1.5 text-slate-400 hover:text-white"
            >
              <ZoomOut className="h-3.5 w-3.5" />
            </button>
            <span className="min-w-[48px] px-1.5 text-center font-mono text-xs text-slate-300">
              {Math.round(zoom * 100)}%
            </span>
            <button
              onClick={() =>
                setZoom((z) => Math.min(15, Number((z + (z >= 8 ? 1 : 0.5)).toFixed(2))))
              }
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
              title="Скинути масштаб (100%)"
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

      {/* Split: Left List + Center Map + Right Editor */}
      <div className="flex flex-1 overflow-hidden">
        {/* Left Search / Filter / Sort Panel */}
        <div className="flex w-72 shrink-0 flex-col border-r border-slate-800 bg-slate-900/60">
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

        {/* Center Interactive Map */}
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
              const step = z >= 8 ? 1 : z >= 3 ? 0.5 : 0.25;
              const next = z + (e.deltaY < 0 ? step : -step);
              return Math.min(15, Math.max(0.7, Number(next.toFixed(2))));
            });
          }}
        >
          <div
            style={{
              transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})`,
              transformOrigin: 'center center',
            }}
            className="relative inline-block select-none"
          >
            <img
              ref={imgRef}
              src={`/api/assets/state-map.png?v=${cacheBust}`}
              alt="States Map"
              draggable={false}
              className="block max-h-[78vh] w-auto rounded-lg border border-slate-700/80 shadow-2xl"
              style={{ imageRendering: 'pixelated' }}
            />

            {/* View mode overlay canvas */}
            <canvas
              ref={modeCanvasRef}
              width={mapDims.width}
              height={mapDims.height}
              className="pointer-events-none absolute inset-0 h-full w-full rounded-lg"
              style={{ imageRendering: 'pixelated' }}
            />

            {/* Selected & Hovered state highlight canvas */}
            <canvas
              ref={highlightCanvasRef}
              width={mapDims.width}
              height={mapDims.height}
              className="pointer-events-none absolute inset-0 h-full w-full rounded-lg"
              style={{ imageRendering: 'pixelated' }}
            />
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
                  {hoverState.victoryPointsTotal ? ` · ${hoverState.victoryPointsTotal} VP` : ''}
                </div>
              </div>
            </div>
          )}

          {/* Mode Legend */}
          {mapMode !== 'political' && (
            <div className="pointer-events-none absolute right-4 top-4 rounded-xl border border-slate-700/80 bg-slate-900/90 px-3 py-2 text-[11px] text-slate-200 shadow-lg backdrop-blur-xs">
              {mapMode === 'diplomacy' ? (
                <div className="space-y-1">
                  <div className="font-semibold text-amber-300">
                    Права/претензії: {diplomacyTag || '—'}
                  </div>
                  <div className="flex items-center gap-1.5">
                    <span className="h-2.5 w-2.5 rounded-xs bg-emerald-500" /> Національні (Core)
                  </div>
                  <div className="flex items-center gap-1.5">
                    <span className="h-2.5 w-2.5 rounded-xs bg-amber-500" /> Претензії (Claim)
                  </div>
                  <div className="flex items-center gap-1.5">
                    <span className="h-2.5 w-2.5 rounded-xs bg-sky-400" /> Окуповано / без Core
                  </div>
                </div>
              ) : (
                <div className="flex items-center gap-2">
                  <span className="text-slate-400">Режим:</span>
                  <span className="font-semibold text-amber-300">
                    {MAP_MODES.find((m) => m.id === mapMode)?.label}
                  </span>
                </div>
              )}
            </div>
          )}

          {/* Selected State Bar */}
          {activeState && (
            <div className="absolute bottom-4 left-4 right-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-500/40 bg-slate-900/95 px-4 py-2.5 shadow-2xl backdrop-blur-xs">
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
                    {(activeState.claims?.length || 0) > 0 && (
                      <> · Претензії: {activeState.claims?.join(', ')}</>
                    )}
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
          <div className="w-96 shrink-0 overflow-y-auto border-l border-slate-800 bg-slate-900/90 p-4">
            <div className="mb-3 flex items-center justify-between gap-2">
              <div className="min-w-0">
                <h4 className="truncate text-sm font-bold text-white">
                  #{editState.id} — {editState.locName}
                </h4>
                <div className="truncate font-mono text-[10px] text-slate-400">{editState.file}</div>
              </div>
              <button
                disabled={savingState}
                onClick={handleSave}
                className="inline-flex shrink-0 items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-60"
              >
                <Save className="h-3.5 w-3.5" /> {savingState ? '...' : 'Зберегти'}
              </button>
            </div>

            {saveMsg && (
              <div className="mb-3 flex items-center gap-1 rounded-lg bg-emerald-500/15 px-2.5 py-1.5 text-xs text-emerald-300">
                <CheckCircle2 className="h-3.5 w-3.5" /> {saveMsg}
              </div>
            )}

            <div className="space-y-3.5">
              {/* General & Localisation */}
              <div className="space-y-2.5 rounded-xl border border-slate-800 bg-slate-950/60 p-3">
                <div>
                  <label className="mb-1 block text-[11px] text-slate-400">
                    Назва стейту ({editState.nameKey})
                  </label>
                  <input
                    type="text"
                    value={editState.locName}
                    onChange={(e) => setEditState({ ...editState, locName: e.target.value })}
                    className="w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                  />
                </div>

                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="mb-1 block text-[11px] text-slate-400">Власник (owner)</label>
                    <CountrySelect
                      value={editState.owner}
                      onChange={(tag) => setEditState({ ...editState, owner: tag })}
                      countries={countries}
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-[11px] text-slate-400">
                      Контролер (controller)
                    </label>
                    <CountrySelect
                      value={editState.controller || ''}
                      onChange={(tag) => setEditState({ ...editState, controller: tag })}
                      countries={countries}
                      allowEmpty
                      emptyLabel="= Власник"
                    />
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="mb-1 block text-[11px] text-slate-400">Населення</label>
                    <input
                      type="number"
                      min={1}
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

                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="mb-1 block text-[11px] text-slate-400">
                      Локальне постачання
                    </label>
                    <input
                      type="number"
                      step={0.5}
                      min={0}
                      value={editState.local_supplies}
                      onChange={(e) =>
                        setEditState({
                          ...editState,
                          local_supplies: Math.max(0, Number(e.target.value) || 0),
                        })
                      }
                      className="w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-[11px] text-slate-400">
                      Множник слотів будівель
                    </label>
                    <input
                      type="number"
                      step={0.1}
                      min={0}
                      value={editState.buildings_max_level_factor}
                      onChange={(e) =>
                        setEditState({
                          ...editState,
                          buildings_max_level_factor: Math.max(0, Number(e.target.value) || 0),
                        })
                      }
                      className="w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                    />
                  </div>
                </div>

                <div className="flex flex-wrap gap-3 pt-1 text-xs text-slate-300">
                  <label className="flex cursor-pointer items-center gap-1.5">
                    <input
                      type="checkbox"
                      checked={editState.impassable}
                      onChange={(e) =>
                        setEditState({ ...editState, impassable: e.target.checked })
                      }
                      className="rounded border-slate-600 bg-slate-900 text-amber-500"
                    />
                    Непрохідний (impassable)
                  </label>
                  <label className="flex cursor-pointer items-center gap-1.5">
                    <input
                      type="checkbox"
                      checked={editState.set_demilitarized_zone}
                      onChange={(e) =>
                        setEditState({ ...editState, set_demilitarized_zone: e.target.checked })
                      }
                      className="rounded border-slate-600 bg-slate-900 text-amber-500"
                    />
                    Демілітаризована зона
                  </label>
                </div>
              </div>

              {/* Cores & Claims */}
              <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-950/60 p-3">
                <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-200">
                  <Shield className="h-3.5 w-3.5 text-emerald-400" /> Національні права та претензії
                </div>

                {/* Cores */}
                <div>
                  <label className="mb-1 block text-[11px] text-slate-400">
                    Національні провінції / Cores (add_core_of)
                  </label>
                  <div className="mb-1.5 flex flex-wrap gap-1">
                    {editState.cores.map((tag) => (
                      <span
                        key={tag}
                        className="inline-flex items-center gap-1 rounded bg-emerald-500/15 px-1.5 py-0.5 font-mono text-[11px] text-emerald-300"
                      >
                        <CountryFlag tag={tag} size="sm" />
                        {tag}
                        <button
                          type="button"
                          onClick={() =>
                            setEditState({
                              ...editState,
                              cores: editState.cores.filter((t) => t !== tag),
                            })
                          }
                          className="text-emerald-400/70 hover:text-red-400"
                        >
                          <X className="h-3 w-3" />
                        </button>
                      </span>
                    ))}
                  </div>
                  <div className="flex gap-1.5">
                    <div className="flex-1">
                      <CountrySelect
                        value={newCoreTag}
                        onChange={(tag) => {
                          if (tag && !editState.cores.includes(tag)) {
                            setEditState({ ...editState, cores: [...editState.cores, tag] });
                          }
                          setNewCoreTag('');
                        }}
                        countries={countries}
                        allowEmpty
                        emptyLabel="+ Додати Core..."
                      />
                    </div>
                  </div>
                </div>

                {/* Claims */}
                <div>
                  <label className="mb-1 block text-[11px] text-slate-400">
                    Претензії / Claims (add_claim_by)
                  </label>
                  <div className="mb-1.5 flex flex-wrap gap-1">
                    {editState.claims.map((tag) => (
                      <span
                        key={tag}
                        className="inline-flex items-center gap-1 rounded bg-amber-500/15 px-1.5 py-0.5 font-mono text-[11px] text-amber-300"
                      >
                        <CountryFlag tag={tag} size="sm" />
                        {tag}
                        <button
                          type="button"
                          onClick={() =>
                            setEditState({
                              ...editState,
                              claims: editState.claims.filter((t) => t !== tag),
                            })
                          }
                          className="text-amber-400/70 hover:text-red-400"
                        >
                          <X className="h-3 w-3" />
                        </button>
                      </span>
                    ))}
                  </div>
                  <CountrySelect
                    value={newClaimTag}
                    onChange={(tag) => {
                      if (tag && !editState.claims.includes(tag)) {
                        setEditState({ ...editState, claims: [...editState.claims, tag] });
                      }
                      setNewClaimTag('');
                    }}
                    countries={countries}
                    allowEmpty
                    emptyLabel="+ Додати Claim..."
                  />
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

              {/* State Buildings */}
              <div className="space-y-2 rounded-xl border border-slate-800 bg-slate-950/60 p-3">
                <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-200">
                  <Factory className="h-3.5 w-3.5 text-amber-400" /> Будівлі стейту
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

              {/* Victory Points */}
              <div className="space-y-2 rounded-xl border border-slate-800 bg-slate-950/60 p-3">
                <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-200">
                  <Trophy className="h-3.5 w-3.5 text-yellow-400" /> Переможні очки (Victory Points)
                </div>
                {editState.victory_points.length > 0 && (
                  <div className="space-y-1.5">
                    {editState.victory_points.map((vp, idx) => (
                      <div key={`${vp.province}-${idx}`} className="flex items-center gap-2">
                        <span className="min-w-[68px] font-mono text-[11px] text-slate-300">
                          Пров. {vp.province}
                        </span>
                        <input
                          type="number"
                          min={1}
                          value={vp.value}
                          onChange={(e) => {
                            const next = [...editState.victory_points];
                            next[idx] = { ...vp, value: Math.max(1, Number(e.target.value) || 1) };
                            setEditState({ ...editState, victory_points: next });
                          }}
                          className="w-20 rounded border border-slate-700 bg-slate-900 px-2 py-1 text-xs text-yellow-300"
                        />
                        <button
                          type="button"
                          onClick={() =>
                            setEditState({
                              ...editState,
                              victory_points: editState.victory_points.filter((_, i) => i !== idx),
                            })
                          }
                          className="ml-auto rounded p-1 text-slate-400 hover:bg-slate-800 hover:text-red-400"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    ))}
                  </div>
                )}
                {editState.provinces.length > 0 && (
                  <div className="flex items-center gap-1.5 pt-1">
                    <select
                      value={newVpProv}
                      onChange={(e) => setNewVpProv(Number(e.target.value))}
                      className="flex-1 rounded border border-slate-700 bg-slate-900 px-2 py-1 font-mono text-[11px] text-white"
                    >
                      {editState.provinces.map((p) => (
                        <option key={p} value={p}>
                          Пров. {p}
                        </option>
                      ))}
                    </select>
                    <input
                      type="number"
                      min={1}
                      value={newVpVal}
                      onChange={(e) => setNewVpVal(Math.max(1, Number(e.target.value) || 1))}
                      className="w-16 rounded border border-slate-700 bg-slate-900 px-2 py-1 text-xs text-white"
                    />
                    <button
                      type="button"
                      onClick={() => {
                        if (!newVpProv) return;
                        const existsIdx = editState.victory_points.findIndex(
                          (v) => v.province === newVpProv
                        );
                        const next = [...editState.victory_points];
                        if (existsIdx >= 0) next[existsIdx] = { province: newVpProv, value: newVpVal };
                        else next.push({ province: newVpProv, value: newVpVal });
                        setEditState({ ...editState, victory_points: next });
                      }}
                      className="inline-flex items-center gap-1 rounded bg-slate-800 px-2 py-1 text-xs text-yellow-300 hover:bg-slate-700"
                    >
                      <Plus className="h-3.5 w-3.5" />
                    </button>
                  </div>
                )}
              </div>

              {/* Province Buildings */}
              {editState.provinces.length > 0 && (
                <div className="space-y-2 rounded-xl border border-slate-800 bg-slate-950/60 p-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-slate-200">
                      Провінційні будівлі
                    </span>
                    <select
                      value={selectedProvForBld}
                      onChange={(e) => setSelectedProvForBld(e.target.value)}
                      className="rounded border border-slate-700 bg-slate-900 px-2 py-0.5 font-mono text-[11px] text-white"
                    >
                      {editState.provinces.map((p) => (
                        <option key={p} value={String(p)}>
                          Пров. {p}
                          {editState.provinceBuildings[String(p)] ? ' *' : ''}
                        </option>
                      ))}
                    </select>
                  </div>
                  {selectedProvForBld && (
                    <div className="grid grid-cols-2 gap-2">
                      {PROVINCE_BUILDING_LABELS.map(([k, lbl]) => (
                        <div key={k}>
                          <label className="mb-0.5 block text-[10px] text-slate-400">{lbl}</label>
                          <input
                            type="number"
                            min={0}
                            value={editState.provinceBuildings[selectedProvForBld]?.[k] ?? 0}
                            onChange={(e) => {
                              const val = Math.max(0, Number(e.target.value) || 0);
                              const prevProv = editState.provinceBuildings[selectedProvForBld] || {};
                              setEditState({
                                ...editState,
                                provinceBuildings: {
                                  ...editState.provinceBuildings,
                                  [selectedProvForBld]: {
                                    ...prevProv,
                                    [k]: val,
                                  },
                                },
                              });
                            }}
                            className="w-full rounded border border-slate-700 bg-slate-900 px-2 py-1 text-xs text-white"
                          />
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {/* Provinces List */}
              <div className="space-y-1.5 rounded-xl border border-slate-800 bg-slate-950/60 p-3">
                <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-200">
                  <MapIcon className="h-3.5 w-3.5 text-slate-400" /> Провінції (
                  {editState.provinces.length})
                </div>
                <textarea
                  rows={2}
                  value={provincesText}
                  onChange={(e) => setProvincesText(e.target.value)}
                  className="w-full rounded border border-slate-700 bg-slate-900 px-2 py-1 font-mono text-[11px] text-slate-300"
                />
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
