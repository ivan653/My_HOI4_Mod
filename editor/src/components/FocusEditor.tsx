import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  Plus,
  Save,
  Trash2,
  ZoomIn,
  ZoomOut,
  Maximize2,
  Link2,
  AlertTriangle,
  CheckCircle2,
  FilePlus2,
  Copy,
  Image as ImageIcon,
  Undo2,
  Redo2,
  Crosshair,
} from 'lucide-react';
import type { AstNode, FocusFile, FocusNodeData, FocusTreeData, ModIndex } from '../types';
import { api } from '../api';
import { ScriptBuilder } from './ScriptBuilder';
import { useStudio } from './StudioContext';
import {
  CountryFlag,
  GfxIcon,
  IconPickerModal,
  guessTagFromString,
  summarizeAstEffects,
} from './UiHelpers';

interface FocusEditorProps {
  modIndex: ModIndex | null;
  onRefreshIndex: () => void;
}

const CELL_W = 124;
const CELL_H = 128;
const NODE_W = 228;
const NODE_H = 98;

function detectTreeTag(file: string, tree?: FocusTreeData, countries?: ModIndex['countries']): string | null {
  const findTag = (node?: AstNode): string | null => {
    if (!node) return null;
    if (node.type === 'prop' && node.key === 'tag' && node.value) return String(node.value);
    for (const c of node.children || []) {
      const r = findTag(c);
      if (r) return r;
    }
    return null;
  };
  return findTag(tree?.country) || guessTagFromString(`${file} ${tree?.id || ''}`, countries || []);
}

function resolvePositions(focuses: FocusNodeData[]): Map<string, { absX: number; absY: number }> {
  const byId = new Map(focuses.map((f) => [f.id, f]));
  const memo = new Map<string, { absX: number; absY: number }>();

  const compute = (id: string, visiting = new Set<string>()): { absX: number; absY: number } => {
    if (memo.has(id)) return memo.get(id)!;
    const foc = byId.get(id);
    if (!foc) return { absX: 0, absY: 0 };
    if (visiting.has(id)) return { absX: foc.x, absY: foc.y };
    visiting.add(id);

    let absX = foc.x;
    let absY = foc.y;
    if (foc.relative_position_id && byId.has(foc.relative_position_id)) {
      const parent = compute(foc.relative_position_id, visiting);
      absX += parent.absX;
      absY += parent.absY;
    }
    const res = { absX, absY };
    memo.set(id, res);
    return res;
  };

  for (const f of focuses) compute(f.id);
  return memo;
}

const BADGE_COLORS = {
  amber: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  emerald: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  sky: 'bg-sky-500/15 text-sky-300 border-sky-500/30',
  rose: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
  violet: 'bg-violet-500/15 text-violet-300 border-violet-500/30',
};

export const FocusEditor: React.FC<FocusEditorProps> = ({ modIndex, onRefreshIndex }) => {
  const { notify, confirmDialog, promptDialog, setTabDirty } = useStudio();
  const [files, setFiles] = useState<FocusFile[]>([]);
  const [fileIdx, setFileIdx] = useState(0);
  const [treeIdx, setTreeIdx] = useState(0);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [multiSelectedIds, setMultiSelectedIds] = useState<Set<string>>(() => new Set());
  const [saving, setSaving] = useState(false);
  const [dirty, setDirty] = useState(false);
  const [iconPickerOpen, setIconPickerOpen] = useState(false);

  useEffect(() => {
    setTabDirty('focuses', dirty);
  }, [dirty, setTabDirty]);

  // Undo / Redo history for current tree focuses
  const [undoStack, setUndoStack] = useState<FocusTreeData[]>([]);
  const [redoStack, setRedoStack] = useState<FocusTreeData[]>([]);
  const cleanUndoDepth = useRef(0);

  // Pan & zoom state
  const [pan, setPan] = useState({ x: 80, y: 60 });
  const [zoom, setZoom] = useState(1);
  const canvasRef = useRef<HTMLDivElement | null>(null);
  const draggingCanvas = useRef<{ startX: number; startY: number; origX: number; origY: number } | null>(null);
  const draggingNode = useRef<{
    id: string;
    startX: number;
    startY: number;
    origPositions: Map<string, { x: number; y: number }>;
    pushedUndo?: boolean;
  } | null>(null);

  // Drag-to-connect prerequisite state
  const [connecting, setConnecting] = useState<{ fromId: string; x: number; y: number } | null>(null);

  const loadFiles = () => {
    api.getFocuses().then((data) => {
      setFiles(data);
      if (data[0]?.trees[0]?.focuses[0]) {
        setSelectedId((prev) => prev || data[0].trees[0].focuses[0].id);
      }
    });
  };

  useEffect(() => {
    loadFiles();
  }, []);

  useEffect(() => {
    if (!dirty) return;
    const onBeforeUnload = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = '';
    };
    window.addEventListener('beforeunload', onBeforeUnload);
    return () => window.removeEventListener('beforeunload', onBeforeUnload);
  }, [dirty]);

  const currentFile = files[fileIdx];
  const currentTree = currentFile?.trees[treeIdx];
  const selectedFocus = currentTree?.focuses.find((f) => f.id === selectedId) || null;
  const currentTreeTag = detectTreeTag(currentFile?.file || '', currentTree, modIndex?.countries);

  // Index all shared focus branches across all files (root ID + bounding box + focuses)
  const sharedBranches = useMemo(() => {
    const out: {
      id: string;
      file: string;
      name: string;
      minX: number;
      maxX: number;
      minY: number;
      maxY: number;
      focuses: FocusNodeData[];
      positions: Map<string, { absX: number; absY: number }>;
    }[] = [];
    for (const f of files) {
      for (const t of f.trees) {
        if (!t.isShared || t.focuses.length === 0) continue;
        const pos = resolvePositions(t.focuses);
        let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
        for (const p of pos.values()) {
          if (p.absX < minX) minX = p.absX;
          if (p.absX > maxX) maxX = p.absX;
          if (p.absY < minY) minY = p.absY;
          if (p.absY > maxY) maxY = p.absY;
        }
        const root = t.focuses.find((foc) => !foc.prerequisites?.length) || t.focuses[0];
        out.push({
          id: root.id,
          file: f.file,
          name: root.locName || root.id,
          minX: Number.isFinite(minX) ? minX : 0,
          maxX: Number.isFinite(maxX) ? maxX : 0,
          minY: Number.isFinite(minY) ? minY : 0,
          maxY: Number.isFinite(maxY) ? maxY : 0,
          focuses: t.focuses,
          positions: pos,
        });
      }
    }
    return out;
  }, [files]);

  const positions = useMemo(
    () => (currentTree ? resolvePositions(currentTree.focuses) : new Map()),
    [currentTree]
  );

  // Detect overlapping grid coordinates (absX, absY)
  const collidingIds = useMemo(() => {
    const counts = new Map<string, string[]>();
    for (const [id, p] of positions.entries()) {
      const k = `${p.absX},${p.absY}`;
      const arr = counts.get(k) || [];
      arr.push(id);
      counts.set(k, arr);
    }
    const res = new Set<string>();
    for (const arr of counts.values()) {
      if (arr.length > 1) arr.forEach((id) => res.add(id));
    }
    return res;
  }, [positions]);

  const pushUndoSnapshot = () => {
    if (!currentTree) return;
    setUndoStack((prev) => [...prev.slice(-39), structuredClone(currentTree)]);
    setRedoStack([]);
  };

  const updateCurrentTree = (updater: (tree: FocusTreeData) => FocusTreeData, recordUndo = true) => {
    if (recordUndo && currentTree) {
      pushUndoSnapshot();
    }
    setDirty(true);
    setFiles((prev) =>
      prev.map((f, fi) =>
        fi === fileIdx
          ? {
              ...f,
              trees: f.trees.map((t, ti) => (ti === treeIdx ? updater(t) : t)),
            }
          : f
      )
    );
  };

  const handleUndo = () => {
    if (undoStack.length === 0 || !currentTree) return;
    const prevTree = undoStack[undoStack.length - 1];
    const nextUndoLen = undoStack.length - 1;
    setRedoStack((r) => [...r, structuredClone(currentTree)]);
    setUndoStack((u) => u.slice(0, -1));
    setDirty(nextUndoLen !== cleanUndoDepth.current);
    setFiles((prev) =>
      prev.map((f, fi) =>
        fi === fileIdx
          ? { ...f, trees: f.trees.map((t, ti) => (ti === treeIdx ? prevTree : t)) }
          : f
      )
    );
  };

  const handleRedo = () => {
    if (redoStack.length === 0 || !currentTree) return;
    const nextTree = redoStack[redoStack.length - 1];
    const nextUndoLen = undoStack.length + 1;
    setUndoStack((u) => [...u, structuredClone(currentTree)]);
    setRedoStack((r) => r.slice(0, -1));
    setDirty(nextUndoLen !== cleanUndoDepth.current);
    setFiles((prev) =>
      prev.map((f, fi) =>
        fi === fileIdx
          ? { ...f, trees: f.trees.map((t, ti) => (ti === treeIdx ? nextTree : t)) }
          : f
      )
    );
  };

  const centerOnFocus = (focusId: string) => {
    const p = positions.get(focusId);
    const rect = canvasRef.current?.getBoundingClientRect();
    if (!p || !rect) return;
    const worldX = p.absX * CELL_W + NODE_W / 2;
    const worldY = p.absY * CELL_H + NODE_H / 2;
    setPan({
      x: rect.width / 2 - worldX * zoom,
      y: rect.height / 2 - worldY * zoom,
    });
    setSelectedId(focusId);
  };

  const updateSelectedFocus = (updater: (foc: FocusNodeData) => FocusNodeData) => {
    if (!selectedId) return;
    updateCurrentTree((tree) => ({
      ...tree,
      focuses: tree.focuses.map((foc) => (foc.id === selectedId ? updater(foc) : foc)),
    }));
  };

  const addNewFocus = () => {
    if (!currentTree) return;
    const existingIds = new Set(currentTree.focuses.map((f) => f.id));
    let n = currentTree.focuses.length + 1;
    while (existingIds.has(`${currentTree.id}_focus_${n}`)) {
      n++;
    }
    const newId = `${currentTree.id}_focus_${n}`;
    const newFocus: FocusNodeData = {
      id: newId,
      icon: 'GFX_goal_generic_construct_civ_factory',
      x: selectedFocus ? 0 : 2,
      y: selectedFocus ? 1 : 1,
      relative_position_id: selectedFocus ? selectedFocus.id : '',
      cost: 10,
      prerequisites: selectedFocus ? [[selectedFocus.id]] : [],
      mutually_exclusive: [],
      available_if_capitulated: false,
      cancel_if_invalid: true,
      continue_if_invalid: false,
      available: { type: 'block', key: 'available', op: '=', children: [] },
      bypass: { type: 'block', key: 'bypass', op: '=', children: [] },
      select_effect: { type: 'block', key: 'select_effect', op: '=', children: [] },
      completion_reward: {
        type: 'block',
        key: 'completion_reward',
        op: '=',
        children: [{ type: 'prop', key: 'add_political_power', op: '=', value: '50' }],
      },
      ai_will_do: {
        type: 'block',
        key: 'ai_will_do',
        op: '=',
        children: [{ type: 'prop', key: 'factor', op: '=', value: '1' }],
      },
      locName: `Новий фокус ${n}`,
      locDesc: '',
    };
    updateCurrentTree((tree) => ({ ...tree, focuses: [...tree.focuses, newFocus] }));
    setSelectedId(newId);
  };

  const cloneSelectedFocus = () => {
    if (!currentTree || !selectedFocus) return;
    const copy: FocusNodeData = structuredClone(selectedFocus);
    copy.id = `${selectedFocus.id}_copy_${currentTree.focuses.length + 1}`;
    copy.x = selectedFocus.x + 2;
    copy.locName = `${selectedFocus.locName || selectedFocus.id} (копія)`;
    updateCurrentTree((tree) => ({ ...tree, focuses: [...tree.focuses, copy] }));
    setSelectedId(copy.id);
  };

  const createNewTreeFile = async () => {
    const tag = await promptDialog({
      title: 'Нове дерево фокусів',
      message: 'Введіть 3-літерний тег країни (напр. HLS, KSR, OKC):',
      defaultValue: 'HLS',
      pattern: /^[A-Za-z0-9_]{2,10}$/,
      patternError: 'Дозволені лише латиниця, цифри та _',
    });
    if (!tag) return;
    const clean = tag.trim().replace(/[^a-zA-Z0-9_]/g, '');
    const file = `common/national_focus/${clean}_focus.txt`;
    const newTree: FocusTreeData = {
      id: `${clean.toLowerCase()}_focus_tree`,
      default: false,
      reset_on_civilwar: false,
      country: {
        type: 'block',
        key: 'country',
        op: '=',
        children: [
          { type: 'prop', key: 'factor', op: '=', value: '0' },
          {
            type: 'block',
            key: 'modifier',
            op: '=',
            children: [
              { type: 'prop', key: 'add', op: '=', value: '10' },
              { type: 'prop', key: 'tag', op: '=', value: clean.toUpperCase() },
            ],
          },
        ],
      },
      continuous_focus_position: { x: 50, y: 1000 },
      focuses: [],
    };
    setFiles((prev) => [...prev, { file, trees: [newTree] }]);
    setFileIdx(files.length);
    setTreeIdx(0);
    setSelectedId(null);
  };

  const createNewSharedBranch = async () => {
    const raw = await promptDialog({
      title: 'Нова спільна гілка (shared_focus)',
      message: 'Введіть назву гілки (напр. roshen_economy або air_reform):',
      defaultValue: 'shared_branch',
      pattern: /^[A-Za-z0-9_]+$/,
      patternError: 'Використовуйте лише латиницю, цифри та _',
    });
    if (!raw) return;
    const clean = raw.trim().replace(/[^a-zA-Z0-9_]/g, '').toLowerCase();
    const rootId = `SHARED_${clean.toUpperCase()}_start`;
    const xStr = await promptDialog({
      title: 'Початкова координата X',
      message: 'Координата X на загальному полотні (напр. 26):',
      defaultValue: '26',
      pattern: /^-?\d+$/,
      patternError: 'Введіть ціле число',
    });
    const startX = Number(xStr) || 26;
    const file = `common/national_focus/shared_${clean}.txt`;
    const newTree: FocusTreeData = {
      id: rootId,
      isShared: true,
      default: false,
      reset_on_civilwar: false,
      country: { type: 'block', key: 'country', op: '=', children: [{ type: 'prop', key: 'factor', op: '=', value: '1' }] },
      continuous_focus_position: { x: 50, y: 1000 },
      focuses: [
        {
          id: rootId,
          icon: 'GFX_goal_generic_construct_civ_factory',
          x: startX,
          y: 0,
          relative_position_id: '',
          cost: 5,
          prerequisites: [],
          mutually_exclusive: [],
          search_filters: [],
          available_if_capitulated: false,
          cancel_if_invalid: true,
          continue_if_invalid: false,
          available: { type: 'block', key: 'available', op: '=', children: [] },
          bypass: { type: 'block', key: 'bypass', op: '=', children: [] },
          select_effect: { type: 'block', key: 'select_effect', op: '=', children: [] },
          completion_reward: { type: 'block', key: 'completion_reward', op: '=', children: [{ type: 'prop', key: 'add_political_power', op: '=', value: '50' }] },
          ai_will_do: { type: 'block', key: 'ai_will_do', op: '=', children: [{ type: 'prop', key: 'factor', op: '=', value: '1' }] },
          locName: `Спільна гілка: ${clean}`,
          locDesc: '',
        },
      ],
    };
    setFiles((prev) => [...prev, { file, trees: [newTree] }]);
    setFileIdx(files.length);
    setTreeIdx(0);
    setSelectedId(rootId);
  };

  const deleteCurrentFile = async () => {
    if (!currentFile) return;
    const ok = await confirmDialog({
      title: 'Видалити файл дерева фокусів?',
      message: `Файл "${currentFile.file}" буде остаточно видалено з mod/.`,
      confirmLabel: 'Видалити',
      danger: true,
    });
    if (!ok) return;
    await api.deleteFile(currentFile.file);
    const next = files.filter((_, i) => i !== fileIdx);
    setFiles(next);
    setFileIdx(0);
    setTreeIdx(0);
    setSelectedId(next[0]?.trees[0]?.focuses[0]?.id || null);
    notify(`Видалено ${currentFile.file}`, 'info');
    onRefreshIndex();
  };

  const handleSave = async () => {
    if (!currentFile) return;
    setSaving(true);
    try {
      await api.saveFocuses(currentFile.file, currentFile.trees);
      const locEntries: Record<string, string> = {};
      for (const t of currentFile.trees) {
        for (const f of t.focuses) {
          if (f.locName) locEntries[f.id] = f.locName;
          if (f.locDesc) locEntries[`${f.id}_desc`] = f.locDesc;
        }
      }
      if (Object.keys(locEntries).length > 0) {
        const base = currentFile.file.split(/[\\/]/).pop()?.replace(/\.txt$/i, '') || 'focuses';
        await api.upsertLocalisation(locEntries, `localisation/english/${base}_l_english.yml`);
      }
      setDirty(false);
      cleanUndoDepth.current = undoStack.length;
      notify('Дерево фокусів і локалізацію збережено!', 'success');
      onRefreshIndex();
    } catch (e) {
      notify(`Помилка збереження: ${String(e)}`, 'error');
    } finally {
      setSaving(false);
    }
  };

  // Keyboard shortcuts: Ctrl+S (Save), Ctrl+Z / Ctrl+Shift+Z (Undo/Redo)
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
        e.preventDefault();
        handleSave();
      } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z' && !e.shiftKey) {
        const tag = (e.target as HTMLElement)?.tagName;
        if (tag === 'INPUT' || tag === 'TEXTAREA') return;
        e.preventDefault();
        handleUndo();
      } else if ((e.ctrlKey || e.metaKey) && (e.key.toLowerCase() === 'y' || (e.key.toLowerCase() === 'z' && e.shiftKey))) {
        const tag = (e.target as HTMLElement)?.tagName;
        if (tag === 'INPUT' || tag === 'TEXTAREA') return;
        e.preventDefault();
        handleRedo();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  });

  const handleCanvasMouseDown = (e: React.MouseEvent) => {
    if ((e.target as HTMLElement).closest('[data-focus-node]')) return;
    draggingCanvas.current = {
      startX: e.clientX,
      startY: e.clientY,
      origX: pan.x,
      origY: pan.y,
    };
  };

  const handleCanvasMouseMove = (e: React.MouseEvent) => {
    if (connecting && canvasRef.current) {
      const rect = canvasRef.current.getBoundingClientRect();
      setConnecting({
        ...connecting,
        x: (e.clientX - rect.left - pan.x) / zoom,
        y: (e.clientY - rect.top - pan.y) / zoom,
      });
      return;
    }
    if (draggingCanvas.current) {
      const dx = e.clientX - draggingCanvas.current.startX;
      const dy = e.clientY - draggingCanvas.current.startY;
      setPan({ x: draggingCanvas.current.origX + dx, y: draggingCanvas.current.origY + dy });
    } else if (draggingNode.current && currentTree) {
      const dx = (e.clientX - draggingNode.current.startX) / zoom;
      const dy = (e.clientY - draggingNode.current.startY) / zoom;
      const stepX = Math.round(dx / CELL_W);
      const stepY = Math.round(dy / CELL_H);
      const origPositions = draggingNode.current.origPositions;
      let changed = false;
      for (const [id, orig] of origPositions.entries()) {
        const cur = currentTree.focuses.find((f) => f.id === id);
        if (cur && (cur.x !== orig.x + stepX || cur.y !== orig.y + stepY)) {
          changed = true;
          break;
        }
      }
      if (changed) {
        const recordUndo = !draggingNode.current.pushedUndo;
        draggingNode.current.pushedUndo = true;
        updateCurrentTree(
          (tree) => ({
            ...tree,
            focuses: tree.focuses.map((f) => {
              const orig = origPositions.get(f.id);
              return orig ? { ...f, x: orig.x + stepX, y: orig.y + stepY } : f;
            }),
          }),
          recordUndo
        );
      }
    }
  };

  const handleCanvasMouseUp = () => {
    draggingCanvas.current = null;
    draggingNode.current = null;
    setConnecting(null);
  };

  const handleCanvasWheel = (e: React.WheelEvent) => {
    if (!canvasRef.current) return;
    const rect = canvasRef.current.getBoundingClientRect();
    const mouseX = e.clientX - rect.left;
    const mouseY = e.clientY - rect.top;
    const delta = e.deltaY < 0 ? 0.1 : -0.1;
    const nextZoom = Math.min(1.8, Math.max(0.35, Number((zoom + delta).toFixed(2))));
    if (nextZoom === zoom) return;
    const worldX = (mouseX - pan.x) / zoom;
    const worldY = (mouseY - pan.y) / zoom;
    setZoom(nextZoom);
    setPan({
      x: mouseX - worldX * nextZoom,
      y: mouseY - worldY * nextZoom,
    });
  };

  return (
    <div className="flex h-full flex-col overflow-hidden">
      {/* Top Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 bg-slate-900/90 px-4 py-2.5">
        <div className="flex flex-wrap items-center gap-2">
          {currentTreeTag && <CountryFlag tag={currentTreeTag} size="md" />}
          <select
            value={fileIdx}
            onChange={(e) => {
              const idx = Number(e.target.value);
              setFileIdx(idx);
              setTreeIdx(0);
              setSelectedId(files[idx]?.trees[0]?.focuses[0]?.id || null);
            }}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-slate-100"
          >
            {files.map((f, i) => {
              const tag = detectTreeTag(f.file, f.trees[0], modIndex?.countries);
              return (
                <option key={f.file} value={i}>
                  {tag ? `[${tag}] ` : ''}
                  {f.file} ({f.trees[0]?.focuses.length || 0} фокусів)
                </option>
              );
            })}
          </select>

          <button
            onClick={createNewTreeFile}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs text-slate-200 hover:bg-slate-700"
          >
            <FilePlus2 className="h-3.5 w-3.5" />
            Нове дерево
          </button>

          <button
            onClick={createNewSharedBranch}
            className="inline-flex items-center gap-1.5 rounded-lg border border-sky-500/30 bg-sky-500/10 px-2.5 py-1.5 text-xs text-sky-300 hover:bg-sky-500/20"
            title="Створити спільну гілку (shared_focus)"
          >
            <Plus className="h-3.5 w-3.5" />
            Нова спільна гілка
          </button>

          {currentFile && !currentTree?.default && (
            <button
              onClick={deleteCurrentFile}
              className="inline-flex items-center gap-1 rounded-lg border border-rose-500/30 bg-rose-500/10 px-2.5 py-1.5 text-xs text-rose-300 hover:bg-rose-500/20"
              title="Видалити файл дерева"
            >
              <Trash2 className="h-3.5 w-3.5" />
            </button>
          )}

          <button
            onClick={addNewFocus}
            disabled={!currentTree}
            className="inline-flex items-center gap-1.5 rounded-lg bg-amber-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-amber-400 disabled:opacity-40"
          >
            <Plus className="h-3.5 w-3.5" />
            Додати фокус
          </button>

          {currentTree && !currentTree.isShared && (
            <div className="flex flex-wrap items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-950 px-2 py-1">
              <span className="text-[10px] font-semibold text-slate-400">Спільні гілки:</span>
              {(currentTree.shared_focuses || []).map((sf) => (
                <span
                  key={sf}
                  className="inline-flex items-center gap-1 rounded bg-sky-500/20 px-1.5 py-0.5 font-mono text-[10px] text-sky-200"
                >
                  {sf}
                  <button
                    onClick={() =>
                      updateCurrentTree((t) => ({
                        ...t,
                        shared_focuses: (t.shared_focuses || []).filter((x) => x !== sf),
                      }))
                    }
                    className="hover:text-white"
                  >
                    ×
                  </button>
                </span>
              ))}
              <select
                value=""
                onChange={(e) => {
                  if (!e.target.value) return;
                  const val = e.target.value;
                  updateCurrentTree((t) => ({
                    ...t,
                    shared_focuses: Array.from(new Set([...(t.shared_focuses || []), val])),
                  }));
                }}
                className="rounded bg-slate-900 px-1.5 py-0.5 text-[11px] text-sky-300 focus:outline-none"
              >
                <option value="">+ Підключити...</option>
                {sharedBranches
                  .filter((b) => !(currentTree.shared_focuses || []).includes(b.id))
                  .map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.name} ({b.id}, x={b.minX}..{b.maxX})
                    </option>
                  ))}
              </select>
            </div>
          )}
        </div>

        <div className="flex items-center gap-2">
          {multiSelectedIds.size > 1 && (
            <button
              type="button"
              onClick={() => setMultiSelectedIds(new Set())}
              title="Клікніть щоб скинути мультивиділення (Shift+Click для додавання)"
              className="inline-flex items-center gap-1 rounded-lg border border-sky-500/40 bg-sky-500/15 px-2 py-1 text-[11px] font-medium text-sky-300"
            >
              Виділено: {multiSelectedIds.size} ×
            </button>
          )}
          {collidingIds.size > 0 && (
            <span className="inline-flex items-center gap-1 rounded-lg border border-rose-500/40 bg-rose-500/15 px-2 py-1 text-[11px] font-medium text-rose-300">
              <AlertTriangle className="h-3 w-3" /> Колізія координат ({collidingIds.size})
            </span>
          )}

          {currentTree && currentTree.focuses.length > 0 && (
            <select
              aria-label="Перейти до фокусу"
              value=""
              onChange={(e) => {
                if (e.target.value) centerOnFocus(e.target.value);
              }}
              className="hidden max-w-[170px] rounded-lg border border-slate-700 bg-slate-950 px-2 py-1.5 text-[11px] text-slate-300 xl:block"
            >
              <option value="">🎯 Знайти фокус...</option>
              {currentTree.focuses.map((f) => (
                <option key={f.id} value={f.id}>
                  {f.locName || f.id}
                </option>
              ))}
            </select>
          )}

          <div className="flex items-center rounded-lg border border-slate-700 bg-slate-950">
            <button
              type="button"
              aria-label="Скасувати (Ctrl+Z)"
              title="Скасувати (Ctrl+Z)"
              disabled={undoStack.length === 0}
              onClick={handleUndo}
              className="p-1.5 text-slate-300 hover:text-white disabled:opacity-30"
            >
              <Undo2 className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              aria-label="Повторити (Ctrl+Shift+Z)"
              title="Повторити (Ctrl+Shift+Z)"
              disabled={redoStack.length === 0}
              onClick={handleRedo}
              className="border-l border-slate-800 p-1.5 text-slate-300 hover:text-white disabled:opacity-30"
            >
              <Redo2 className="h-3.5 w-3.5" />
            </button>
          </div>

          <div className="flex items-center rounded-lg border border-slate-700 bg-slate-950">
            <button
              type="button"
              aria-label="Зменшити масштаб"
              onClick={() => setZoom((z) => Math.max(0.35, Number((z - 0.1).toFixed(2))))}
              className="p-1.5 text-slate-400 hover:text-white"
            >
              <ZoomOut className="h-3.5 w-3.5" />
            </button>
            <span className="px-2 font-mono text-xs text-slate-300">{Math.round(zoom * 100)}%</span>
            <button
              type="button"
              aria-label="Збільшити масштаб"
              onClick={() => setZoom((z) => Math.min(1.8, Number((z + 0.1).toFixed(2))))}
              className="p-1.5 text-slate-400 hover:text-white"
            >
              <ZoomIn className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              aria-label="Скинути камеру"
              onClick={() => {
                setPan({ x: 80, y: 60 });
                setZoom(1);
              }}
              className="border-l border-slate-800 p-1.5 text-slate-400 hover:text-white"
              title="Скинути камеру"
            >
              <Maximize2 className="h-3.5 w-3.5" />
            </button>
          </div>

          <button
            type="button"
            onClick={handleSave}
            disabled={saving || !currentFile}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-xs font-semibold text-white disabled:opacity-50 ${
              dirty ? 'bg-amber-600 hover:bg-amber-500' : 'bg-emerald-600 hover:bg-emerald-500'
            }`}
          >
            <Save className="h-3.5 w-3.5" />
            {saving ? 'Збереження...' : dirty ? 'Зберегти •' : 'Зберегти'}
          </button>
        </div>
      </div>

      {/* Main Split: Canvas + Inspector */}
      <div className="flex flex-1 overflow-hidden">
        {/* Interactive Canvas */}
        <div
          ref={canvasRef}
          className="canvas-grid relative flex-1 cursor-grab overflow-hidden bg-slate-950 active:cursor-grabbing"
          onMouseDown={handleCanvasMouseDown}
          onMouseMove={handleCanvasMouseMove}
          onMouseUp={handleCanvasMouseUp}
          onMouseLeave={handleCanvasMouseUp}
          onWheel={handleCanvasWheel}
        >
          <div
            style={{
              transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})`,
              transformOrigin: '0 0',
            }}
            className="relative h-full w-full"
          >
            {/* SVG Edges */}
            <svg className="pointer-events-none absolute -left-[2000px] -top-[2000px] h-[6000px] w-[6000px] overflow-visible">
              <g transform="translate(2000, 2000)">
                {currentTree?.focuses.map((foc) => {
                  const p = positions.get(foc.id);
                  if (!p) return null;
                  const cx = p.absX * CELL_W + NODE_W / 2;
                  const cy = p.absY * CELL_H;

                  return (
                    <React.Fragment key={foc.id}>
                      {(foc.prerequisites || []).map((group, gi) =>
                        group.map((pid) => {
                          const pp = positions.get(pid);
                          if (!pp) return null;
                          const px = pp.absX * CELL_W + NODE_W / 2;
                          const py = pp.absY * CELL_H + NODE_H;
                          const midY = (py + cy) / 2;
                          return (
                            <path
                              key={`${foc.id}-pre-${gi}-${pid}`}
                              d={`M ${px} ${py} C ${px} ${midY}, ${cx} ${midY}, ${cx} ${cy}`}
                              fill="none"
                              stroke={group.length > 1 ? '#38bdf8' : '#f59e0b'}
                              strokeWidth={2}
                              strokeDasharray={group.length > 1 ? '5,4' : undefined}
                              opacity={0.75}
                            />
                          );
                        })
                      )}
                      {(foc.mutually_exclusive || []).map((mid) => {
                        if (foc.id > mid) return null;
                        const mp = positions.get(mid);
                        if (!mp) return null;
                        const mx = mp.absX * CELL_W + NODE_W / 2;
                        const my = mp.absY * CELL_H + NODE_H / 2;
                        return (
                          <line
                            key={`${foc.id}-me-${mid}`}
                            x1={cx}
                            y1={cy + NODE_H / 2}
                            x2={mx}
                            y2={my}
                            stroke="#f43f5e"
                            strokeWidth={2}
                            strokeDasharray="4,4"
                            opacity={0.85}
                          />
                        );
                      })}
                    </React.Fragment>
                  );
                })}
                {/* Live Drag-to-Connect Preview Line */}
                {connecting && (() => {
                  const sp = positions.get(connecting.fromId);
                  if (!sp) return null;
                  const sx = sp.absX * CELL_W + NODE_W / 2;
                  const sy = sp.absY * CELL_H + NODE_H;
                  return (
                    <line
                      x1={sx}
                      y1={sy}
                      x2={connecting.x}
                      y2={connecting.y}
                      stroke="#fbbf24"
                      strokeWidth={2.5}
                      strokeDasharray="6,4"
                    />
                  );
                })()}
              </g>
            </svg>

            {/* Reserved Zones + Preview Nodes for ALL attached Shared Focus Branches */}
            {(currentTree?.shared_focuses || []).map((sfId) => {
              const info = sharedBranches.find((b) => b.id === sfId);
              const minX = info ? info.minX : 12;
              const maxX = info ? info.maxX : 24;
              const minY = info ? info.minY : 0;
              const maxY = info ? info.maxY : 5;
              return (
                <React.Fragment key={sfId}>
                  <div
                    style={{
                      left: minX * CELL_W,
                      top: minY * CELL_H,
                      width: (maxX - minX) * CELL_W + NODE_W,
                      height: (maxY - minY) * CELL_H + NODE_H,
                    }}
                    className="pointer-events-none absolute rounded-2xl border-2 border-dashed border-sky-500/35 bg-sky-500/5 p-3"
                  >
                    <span className="rounded bg-sky-500/20 px-2 py-1 text-xs font-semibold text-sky-300">
                      {sfId} (x = {minX}..{maxX}, y = {minY}..{maxY})
                    </span>
                  </div>
                  {info?.focuses.map((sf) => {
                    const sp = info.positions.get(sf.id) || { absX: sf.x, absY: sf.y };
                    return (
                      <div
                        key={`ghost-${sfId}-${sf.id}`}
                        style={{
                          left: sp.absX * CELL_W,
                          top: sp.absY * CELL_H,
                          width: NODE_W,
                          minHeight: NODE_H,
                        }}
                        className="pointer-events-none absolute flex select-none items-start gap-2 rounded-xl border border-sky-500/30 bg-slate-900/55 p-2.5 opacity-65"
                      >
                        <GfxIcon name={sf.icon} className="h-9 w-9 rounded bg-slate-950/60 p-0.5" />
                        <div className="min-w-0 flex-1">
                          <div className="truncate text-[11px] font-semibold text-sky-200">
                            {sf.locName || sf.id}
                          </div>
                          <div className="truncate font-mono text-[9px] text-sky-400/70">
                            {sf.id}
                          </div>
                        </div>
                      </div>
                    );
                  })}
                </React.Fragment>
              );
            })}

            {/* Focus Nodes with Real GFX Icons + Reward Summary Badges */}
            {currentTree?.focuses.map((foc) => {
              const p = positions.get(foc.id) || { absX: foc.x, absY: foc.y };
              const isSelected = foc.id === selectedId;
              const isMultiSelected = multiSelectedIds.has(foc.id);
              const isColliding = collidingIds.has(foc.id);
              const rewards = summarizeAstEffects(foc.completion_reward, modIndex);
              return (
                <div
                  key={foc.id}
                  data-focus-node
                  onMouseDown={(e) => {
                    e.stopPropagation();
                    let activeSet = new Set(multiSelectedIds);
                    if (e.shiftKey) {
                      if (activeSet.has(foc.id)) activeSet.delete(foc.id);
                      else activeSet.add(foc.id);
                      setMultiSelectedIds(activeSet);
                    } else if (!activeSet.has(foc.id)) {
                      activeSet = new Set([foc.id]);
                      setMultiSelectedIds(activeSet);
                    }
                    setSelectedId(foc.id);

                    const origPositions = new Map<string, { x: number; y: number }>();
                    const idsToMove = activeSet.has(foc.id) ? activeSet : new Set([foc.id]);
                    for (const f of currentTree?.focuses || []) {
                      if (idsToMove.has(f.id)) origPositions.set(f.id, { x: f.x, y: f.y });
                    }
                    draggingNode.current = {
                      id: foc.id,
                      startX: e.clientX,
                      startY: e.clientY,
                      origPositions,
                      pushedUndo: false,
                    };
                  }}
                  onMouseUp={(e) => {
                    if (connecting && connecting.fromId !== foc.id) {
                      e.stopPropagation();
                      const parentId = connecting.fromId;
                      updateCurrentTree((t) => ({
                        ...t,
                        focuses: t.focuses.map((f) => {
                          if (f.id !== foc.id) return f;
                          const already = (f.prerequisites || []).some((g) => g.includes(parentId));
                          if (already) return f;
                          return { ...f, prerequisites: [...(f.prerequisites || []), [parentId]] };
                        }),
                      }));
                      notify(`Зв’язано: ${parentId} → ${foc.id}`, 'success');
                      setConnecting(null);
                    }
                  }}
                  style={{
                    left: p.absX * CELL_W,
                    top: p.absY * CELL_H,
                    width: NODE_W,
                    minHeight: NODE_H,
                  }}
                  className={`group absolute flex select-none flex-col justify-between rounded-xl border p-2.5 shadow-xl transition-shadow ${
                    isColliding
                      ? 'border-rose-500 bg-rose-950/50 ring-2 ring-rose-500/40'
                      : isSelected
                      ? 'border-amber-400 bg-slate-800/95 ring-2 ring-amber-400/30'
                      : isMultiSelected
                      ? 'border-sky-400 bg-slate-800/90 ring-2 ring-sky-400/30'
                      : 'border-slate-700 bg-slate-900/95 hover:border-slate-500'
                  }`}
                >
                  <div className="flex items-start gap-2.5">
                    <GfxIcon name={foc.icon} className="h-11 w-11 rounded-lg bg-slate-950/60 p-0.5" />
                    <div className="min-w-0 flex-1">
                      <div className="flex items-start justify-between gap-1">
                        <div className="truncate text-xs font-bold text-white">
                          {foc.locName || foc.id}
                        </div>
                        <span className="shrink-0 rounded bg-amber-500/15 px-1.5 py-0.5 text-[10px] font-semibold text-amber-300">
                          {foc.cost * 7}д
                        </span>
                      </div>
                      <div className="truncate font-mono text-[10px] text-slate-400">{foc.id}</div>
                    </div>
                  </div>

                  {/* Visual Reward Summary Chips */}
                  <div className="mt-2 flex flex-wrap gap-1">
                    {rewards.length > 0 ? (
                      rewards.map((b, i) => (
                        <span
                          key={i}
                          className={`truncate max-w-[100px] rounded border px-1.5 py-0.5 text-[9px] font-medium ${BADGE_COLORS[b.tone]}`}
                        >
                          {b.text}
                        </span>
                      ))
                    ) : (
                      <span className="text-[10px] italic text-slate-500">Без нагород</span>
                    )}
                  </div>

                  {/* Drag-to-connect handle (bottom center) */}
                  <button
                    type="button"
                    aria-label={`Провести prerequisite від ${foc.id}`}
                    title="Потягніть до іншого фокусу, щоб додати prerequisite"
                    onMouseDown={(e) => {
                      e.stopPropagation();
                      if (!canvasRef.current) return;
                      const rect = canvasRef.current.getBoundingClientRect();
                      setConnecting({
                        fromId: foc.id,
                        x: (e.clientX - rect.left - pan.x) / zoom,
                        y: (e.clientY - rect.top - pan.y) / zoom,
                      });
                    }}
                    className="absolute -bottom-2 left-1/2 h-3.5 w-3.5 -translate-x-1/2 cursor-crosshair rounded-full border-2 border-amber-400 bg-slate-950 opacity-0 transition-opacity group-hover:opacity-100 hover:scale-125"
                  />
                </div>
              );
            })}
          </div>

          {/* Interactive Minimap */}
          {currentTree && currentTree.focuses.length > 0 && (() => {
            let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
            for (const p of positions.values()) {
              if (p.absX < minX) minX = p.absX;
              if (p.absX > maxX) maxX = p.absX;
              if (p.absY < minY) minY = p.absY;
              if (p.absY > maxY) maxY = p.absY;
            }
            const spanX = Math.max(4, maxX - minX + 2);
            const spanY = Math.max(4, maxY - minY + 2);
            const mapW = 156;
            const mapH = 96;
            return (
              <div
                onClick={(e) => {
                  e.stopPropagation();
                  const r = e.currentTarget.getBoundingClientRect();
                  const nx = (e.clientX - r.left) / mapW;
                  const ny = (e.clientY - r.top) / mapH;
                  const worldX = (minX - 0.5 + nx * spanX) * CELL_W + NODE_W / 2;
                  const worldY = (minY - 0.5 + ny * spanY) * CELL_H + NODE_H / 2;
                  const cr = canvasRef.current?.getBoundingClientRect();
                  if (cr) {
                    setPan({ x: cr.width / 2 - worldX * zoom, y: cr.height / 2 - worldY * zoom });
                  }
                }}
                title="Мінімапа дерева (клікніть для переходу)"
                className="absolute bottom-3 right-3 h-24 w-[156px] cursor-pointer overflow-hidden rounded-xl border border-slate-700/90 bg-slate-900/90 shadow-xl backdrop-blur-xs"
              >
                <div className="flex items-center gap-1 border-b border-slate-800 px-2 py-0.5 text-[9px] font-semibold text-slate-400">
                  <Crosshair className="h-2.5 w-2.5 text-amber-400" /> Мінімапа ({currentTree.focuses.length})
                </div>
                <div className="relative h-[76px] w-full">
                  {currentTree.focuses.map((f) => {
                    const p = positions.get(f.id) || { absX: f.x, absY: f.y };
                    const left = ((p.absX - minX + 0.5) / spanX) * 100;
                    const top = ((p.absY - minY + 0.5) / spanY) * 100;
                    return (
                      <div
                        key={f.id}
                        style={{ left: `${left}%`, top: `${top}%` }}
                        className={`absolute h-1.5 w-2.5 -translate-x-1/2 -translate-y-1/2 rounded-[2px] ${
                          f.id === selectedId ? 'bg-amber-400' : 'bg-slate-400/70'
                        }`}
                      />
                    );
                  })}
                </div>
              </div>
            );
          })()}

          {/* Canvas Legend */}
          <div className="pointer-events-none absolute bottom-3 left-3 flex flex-wrap gap-3 rounded-lg border border-slate-800 bg-slate-900/85 px-3 py-1.5 text-[11px] text-slate-300 backdrop-blur-xs">
            <span className="flex items-center gap-1.5">
              <span className="h-0.5 w-4 bg-amber-400" /> Обов’язково (AND)
            </span>
            <span className="flex items-center gap-1.5">
              <span className="h-0.5 w-4 border-t-2 border-dashed border-sky-400" /> Альтернатива (OR)
            </span>
            <span className="flex items-center gap-1.5">
              <span className="h-0.5 w-4 border-t-2 border-dashed border-rose-500" /> Взаємовиключно
            </span>
            <span className="text-slate-500">· Потягніть ● знизу вузла для зв’язку</span>
          </div>
        </div>

        {/* Right Inspector */}
        <div className="w-full max-w-[460px] overflow-y-auto border-l border-slate-800 bg-slate-900/70 p-4">
          {!selectedFocus ? (
            <div className="flex h-full flex-col items-center justify-center text-center text-sm text-slate-500">
              <AlertTriangle className="mb-2 h-8 w-8 text-slate-600" />
              Оберіть фокус на полотні або натисніть «Додати фокус».
            </div>
          ) : (
            <div className="space-y-4">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <GfxIcon name={selectedFocus.icon} className="h-9 w-9" />
                  <h3 className="text-sm font-bold text-white">Налаштування фокусу</h3>
                </div>
                <div className="flex items-center gap-1">
                  <button
                    onClick={cloneSelectedFocus}
                    className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs text-slate-300 hover:bg-slate-800"
                    title="Клонувати фокус"
                  >
                    <Copy className="h-3.5 w-3.5" /> Копія
                  </button>
                  <button
                    onClick={() => {
                      const idToRemove = selectedFocus.id;
                      updateCurrentTree((t) => ({
                        ...t,
                        focuses: t.focuses
                          .filter((f) => f.id !== idToRemove)
                          .map((f) => ({
                            ...f,
                            relative_position_id:
                              f.relative_position_id === idToRemove ? '' : f.relative_position_id,
                            prerequisites: (f.prerequisites || [])
                              .map((g) => g.filter((pid) => pid !== idToRemove))
                              .filter((g) => g.length > 0),
                            mutually_exclusive: (f.mutually_exclusive || []).filter(
                              (mid) => mid !== idToRemove
                            ),
                          })),
                      }));
                      setSelectedId(null);
                    }}
                    className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs text-rose-400 hover:bg-rose-500/10"
                  >
                    <Trash2 className="h-3.5 w-3.5" /> Видалити
                  </button>
                </div>
              </div>

              {/* Localisation */}
              <div className="space-y-2 rounded-xl border border-slate-800 bg-slate-950/60 p-3">
                <div>
                  <label className="mb-1 block text-[11px] font-medium text-slate-400">
                    Назва у грі (Локалізація)
                  </label>
                  <input
                    type="text"
                    value={selectedFocus.locName}
                    onChange={(e) => updateSelectedFocus((f) => ({ ...f, locName: e.target.value }))}
                    className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-sm text-white focus:border-amber-500 focus:outline-none"
                    placeholder="Наприклад: Індустріалізація Галичини"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-[11px] font-medium text-slate-400">
                    Опис у грі
                  </label>
                  <textarea
                    rows={2}
                    value={selectedFocus.locDesc}
                    onChange={(e) => updateSelectedFocus((f) => ({ ...f, locDesc: e.target.value }))}
                    className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-slate-200 focus:border-amber-500 focus:outline-none"
                    placeholder="Художній опис фокусу..."
                  />
                </div>
              </div>

              {/* Core Fields */}
              <div className="grid grid-cols-2 gap-2.5">
                <div className="col-span-2">
                  <label className="mb-1 block text-[11px] text-slate-400">Технічний ID</label>
                  <input
                    type="text"
                    value={selectedFocus.id}
                    onChange={(e) => {
                      const nextId = e.target.value;
                      const oldId = selectedFocus.id;
                      updateCurrentTree((t) => ({
                        ...t,
                        focuses: t.focuses.map((f) => (f.id === oldId ? { ...f, id: nextId } : f)),
                      }));
                      setSelectedId(nextId);
                    }}
                    className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 font-mono text-xs text-amber-300"
                  />
                </div>

                {/* Visual Icon Picker */}
                <div className="col-span-2">
                  <label className="mb-1 block text-[11px] text-slate-400">Іконка фокусу (GFX)</label>
                  <div className="flex items-center gap-2">
                    <GfxIcon name={selectedFocus.icon} className="h-10 w-10 rounded-lg border border-slate-700 bg-slate-950 p-1" />
                    <input
                      type="text"
                      value={selectedFocus.icon}
                      onChange={(e) => updateSelectedFocus((f) => ({ ...f, icon: e.target.value }))}
                      className="flex-1 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-2 font-mono text-[11px] text-slate-200"
                    />
                    <button
                      type="button"
                      onClick={() => setIconPickerOpen(true)}
                      className="inline-flex items-center gap-1 rounded-lg bg-amber-500/15 px-3 py-2 text-xs font-medium text-amber-300 hover:bg-amber-500/25"
                    >
                      <ImageIcon className="h-3.5 w-3.5" /> Галерея
                    </button>
                  </div>
                </div>

                <div>
                  <label className="mb-1 block text-[11px] text-slate-400">
                    Тривалість ({selectedFocus.cost * 7} днів)
                  </label>
                  <input
                    type="number"
                    min={1}
                    value={selectedFocus.cost}
                    onChange={(e) =>
                      updateSelectedFocus((f) => ({ ...f, cost: Number(e.target.value) || 1 }))
                    }
                    className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-white"
                  />
                </div>

                <div>
                  <label className="mb-1 block text-[11px] text-slate-400">Відносно фокусу</label>
                  <select
                    value={selectedFocus.relative_position_id}
                    onChange={(e) =>
                      updateSelectedFocus((f) => ({ ...f, relative_position_id: e.target.value }))
                    }
                    className="w-full rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-xs text-slate-100"
                  >
                    <option value="">(Абсолютні X/Y)</option>
                    {currentTree?.focuses
                      .filter((f) => f.id !== selectedFocus.id)
                      .map((f) => (
                        <option key={f.id} value={f.id}>
                          {f.locName || f.id}
                        </option>
                      ))}
                  </select>
                </div>

                <div>
                  <label className="mb-1 block text-[11px] text-slate-400">Координата X</label>
                  <input
                    type="number"
                    value={selectedFocus.x}
                    onChange={(e) =>
                      updateSelectedFocus((f) => ({ ...f, x: Number(e.target.value) || 0 }))
                    }
                    className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-white"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-[11px] text-slate-400">Координата Y</label>
                  <input
                    type="number"
                    value={selectedFocus.y}
                    onChange={(e) =>
                      updateSelectedFocus((f) => ({ ...f, y: Number(e.target.value) || 0 }))
                    }
                    className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-white"
                  />
                </div>
              </div>

              {/* Prerequisites & Mutually Exclusive */}
              <div className="space-y-2 rounded-xl border border-slate-800 bg-slate-950/60 p-3">
                <div className="flex items-center justify-between">
                  <span className="flex items-center gap-1.5 text-xs font-semibold text-slate-200">
                    <Link2 className="h-3.5 w-3.5 text-amber-400" /> Попередні фокуси
                  </span>
                  <button
                    onClick={() =>
                      updateSelectedFocus((f) => ({
                        ...f,
                        prerequisites: [...(f.prerequisites || []), []],
                      }))
                    }
                    className="text-[11px] text-amber-300 hover:underline"
                  >
                    + Група (І)
                  </button>
                </div>

                {(selectedFocus.prerequisites || []).map((group, gi) => (
                  <div key={gi} className="rounded-lg border border-slate-800 bg-slate-900 p-2">
                    <div className="mb-1.5 flex items-center justify-between text-[10px] text-slate-400">
                      <span>Група #{gi + 1} (АБО всередині)</span>
                      <button
                        onClick={() =>
                          updateSelectedFocus((f) => ({
                            ...f,
                            prerequisites: f.prerequisites.filter((_, i) => i !== gi),
                          }))
                        }
                        className="text-rose-400 hover:underline"
                      >
                        Видалити групу
                      </button>
                    </div>
                    <div className="flex flex-wrap gap-1">
                      {group.map((pid) => (
                        <span
                          key={pid}
                          className="inline-flex items-center gap-1 rounded bg-amber-500/15 px-2 py-0.5 text-[11px] text-amber-200"
                        >
                          {pid}
                          <button
                            onClick={() =>
                              updateSelectedFocus((f) => ({
                                ...f,
                                prerequisites: f.prerequisites.map((g, i) =>
                                  i === gi ? g.filter((x) => x !== pid) : g
                                ),
                              }))
                            }
                          >
                            ×
                          </button>
                        </span>
                      ))}
                      <select
                        value=""
                        onChange={(e) => {
                          if (!e.target.value) return;
                          const val = e.target.value;
                          updateSelectedFocus((f) => ({
                            ...f,
                            prerequisites: f.prerequisites.map((g, i) =>
                              i === gi && !g.includes(val) ? [...g, val] : g
                            ),
                          }));
                        }}
                        className="rounded border border-slate-700 bg-slate-950 px-1.5 py-0.5 text-[11px] text-slate-300"
                      >
                        <option value="">+ фокус...</option>
                        {currentTree?.focuses
                          .filter((f) => f.id !== selectedFocus.id)
                          .map((f) => (
                            <option key={f.id} value={f.id}>
                              {f.locName || f.id}
                            </option>
                          ))}
                      </select>
                    </div>
                  </div>
                ))}

                <div className="pt-1">
                  <label className="mb-1 block text-[11px] text-slate-400">
                    Взаємовиключні фокуси (симетрично A ↔ B)
                  </label>
                  <div className="flex flex-wrap gap-1">
                    {selectedFocus.mutually_exclusive.map((mid) => (
                      <span
                        key={mid}
                        className="inline-flex items-center gap-1 rounded bg-rose-500/15 px-2 py-0.5 text-[11px] text-rose-200"
                      >
                        {mid}
                        <button
                          onClick={() => {
                            const curId = selectedFocus.id;
                            updateCurrentTree((t) => ({
                              ...t,
                              focuses: t.focuses.map((f) => {
                                if (f.id === curId) {
                                  return {
                                    ...f,
                                    mutually_exclusive: f.mutually_exclusive.filter((x) => x !== mid),
                                  };
                                }
                                if (f.id === mid) {
                                  return {
                                    ...f,
                                    mutually_exclusive: f.mutually_exclusive.filter((x) => x !== curId),
                                  };
                                }
                                return f;
                              }),
                            }));
                          }}
                        >
                          ×
                        </button>
                      </span>
                    ))}
                    <select
                      value=""
                      onChange={(e) => {
                        if (!e.target.value) return;
                        const val = e.target.value;
                        const curId = selectedFocus.id;
                        updateCurrentTree((t) => ({
                          ...t,
                          focuses: t.focuses.map((f) => {
                            if (f.id === curId && !f.mutually_exclusive.includes(val)) {
                              return { ...f, mutually_exclusive: [...f.mutually_exclusive, val] };
                            }
                            if (f.id === val && !f.mutually_exclusive.includes(curId)) {
                              return { ...f, mutually_exclusive: [...f.mutually_exclusive, curId] };
                            }
                            return f;
                          }),
                        }));
                      }}
                      className="rounded border border-slate-700 bg-slate-950 px-1.5 py-0.5 text-[11px] text-slate-300"
                    >
                      <option value="">+ взаємовиключний...</option>
                      {currentTree?.focuses
                        .filter((f) => f.id !== selectedFocus.id)
                        .map((f) => (
                          <option key={f.id} value={f.id}>
                            {f.locName || f.id}
                          </option>
                        ))}
                    </select>
                  </div>
                </div>

                {/* Search Filters */}
                <div className="pt-2">
                  <label className="mb-1 block text-[11px] text-slate-400">
                    Фільтри пошуку в грі (search_filters)
                  </label>
                  <div className="flex flex-wrap gap-1">
                    {[
                      ['FOCUS_FILTER_POLITICAL', 'Політика'],
                      ['FOCUS_FILTER_INDUSTRY', 'Економіка'],
                      ['FOCUS_FILTER_STABILITY', 'Стабільність'],
                      ['FOCUS_FILTER_WAR_SUPPORT', 'Війна'],
                      ['FOCUS_FILTER_MANPOWER', 'Рекрути'],
                      ['FOCUS_FILTER_RESEARCH', 'Наука'],
                      ['FOCUS_FILTER_ANNEXATION', 'Експансія'],
                    ].map(([code, lbl]) => {
                      const active = (selectedFocus.search_filters || []).includes(code);
                      return (
                        <button
                          key={code}
                          type="button"
                          onClick={() =>
                            updateSelectedFocus((f) => {
                              const prev = f.search_filters || [];
                              return {
                                ...f,
                                search_filters: active
                                  ? prev.filter((x) => x !== code)
                                  : [...prev, code],
                              };
                            })
                          }
                          className={`rounded px-2 py-0.5 text-[10px] font-medium transition ${
                            active
                              ? 'bg-amber-500/25 text-amber-200 ring-1 ring-amber-500/40'
                              : 'bg-slate-900 text-slate-400 hover:bg-slate-800'
                          }`}
                        >
                          {lbl}
                        </button>
                      );
                    })}
                  </div>
                </div>
              </div>

              {/* Script Builders */}
              <ScriptBuilder
                title="Нагорода за виконання (completion_reward)"
                mode="effect"
                ast={selectedFocus.completion_reward}
                onChange={(next) =>
                  updateSelectedFocus((f) => ({ ...f, completion_reward: next }))
                }
                modIndex={modIndex}
                compact
              />

              <ScriptBuilder
                title="Умова доступності (available)"
                mode="trigger"
                ast={selectedFocus.available}
                onChange={(next) => updateSelectedFocus((f) => ({ ...f, available: next }))}
                modIndex={modIndex}
                compact
              />

              <ScriptBuilder
                title="Умова пропуску (bypass)"
                mode="trigger"
                ast={selectedFocus.bypass}
                onChange={(next) => updateSelectedFocus((f) => ({ ...f, bypass: next }))}
                modIndex={modIndex}
                compact
              />
            </div>
          )}
        </div>
      </div>

      <IconPickerModal
        open={iconPickerOpen}
        onClose={() => setIconPickerOpen(false)}
        defaultPrefix="GFX_goal"
        onSelect={(iconName) => updateSelectedFocus((f) => ({ ...f, icon: iconName }))}
      />
    </div>
  );
};
