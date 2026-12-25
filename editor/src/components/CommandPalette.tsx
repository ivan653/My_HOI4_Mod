import React, { useEffect, useMemo, useState } from 'react';
import { Search, Command, ArrowRight, X } from 'lucide-react';
import type { ModIndex } from '../types';

export interface CommandEntry {
  id: string;
  label: string;
  sublabel?: string;
  category: string;
  onSelect: () => void;
}

interface CommandPaletteProps {
  open: boolean;
  onClose: () => void;
  modIndex: ModIndex | null;
  onNavigateTab: (tab: string) => void;
  onRefreshIndex: () => void;
}

export const CommandPalette: React.FC<CommandPaletteProps> = ({
  open,
  onClose,
  modIndex,
  onNavigateTab,
  onRefreshIndex,
}) => {
  const [query, setQuery] = useState('');
  const [activeIdx, setActiveIdx] = useState(0);

  useEffect(() => {
    if (open) {
      setQuery('');
      setActiveIdx(0);
    }
  }, [open]);

  const entries = useMemo<CommandEntry[]>(() => {
    const list: CommandEntry[] = [
      { id: 'tab-country', label: 'Країна (1936)', category: 'Вкладки', onSelect: () => onNavigateTab('country') },
      { id: 'tab-focuses', label: 'Дерева фокусів', category: 'Вкладки', onSelect: () => onNavigateTab('focuses') },
      { id: 'tab-events', label: 'Події (Events)', category: 'Вкладки', onSelect: () => onNavigateTab('events') },
      { id: 'tab-decisions', label: 'Рішення та Місії', category: 'Вкладки', onSelect: () => onNavigateTab('decisions') },
      { id: 'tab-scripts', label: 'Нац. духи та Скрипти', category: 'Вкладки', onSelect: () => onNavigateTab('scripts') },
      { id: 'tab-characters', label: 'Персонажі й Прапори', category: 'Вкладки', onSelect: () => onNavigateTab('characters') },
      { id: 'tab-oob', label: 'Армія (OOB)', category: 'Вкладки', onSelect: () => onNavigateTab('oob') },
      { id: 'tab-map', label: 'Карта стейтів', category: 'Вкладки', onSelect: () => onNavigateTab('map') },
      { id: 'tab-loc', label: 'Локалізація (.yml)', category: 'Вкладки', onSelect: () => onNavigateTab('localisation') },
      { id: 'tab-val', label: 'Валідатор моду (HOI4 1.20)', category: 'Вкладки', onSelect: () => onNavigateTab('validator') },
      { id: 'tab-dev', label: 'Dev Tools: Live Logs, Safe Rename, Симуляції', category: 'Вкладки', onSelect: () => onNavigateTab('devtools') },
      { id: 'act-refresh', label: 'Оновити індекс моду', category: 'Дії', onSelect: onRefreshIndex },
    ];

    if (modIndex) {
      for (const c of modIndex.countries) {
        list.push({
          id: `country-${c.tag}`,
          label: `${c.tag} — ${c.name}`,
          sublabel: c.file,
          category: 'Країни',
          onSelect: () => onNavigateTab('country'),
        });
      }
      for (const f of modIndex.focuses) {
        list.push({
          id: `focus-${f.id}`,
          label: f.name || f.id,
          sublabel: f.id,
          category: 'Фокуси',
          onSelect: () => onNavigateTab('focuses'),
        });
      }
      for (const e of modIndex.events) {
        list.push({
          id: `event-${e.id}`,
          label: e.name || e.id,
          sublabel: e.id,
          category: 'Події',
          onSelect: () => onNavigateTab('events'),
        });
      }
      for (const i of modIndex.ideas) {
        list.push({
          id: `idea-${i.id}`,
          label: i.name || i.id,
          sublabel: `${i.id} (${i.category})`,
          category: 'Нац. духи',
          onSelect: () => onNavigateTab('scripts'),
        });
      }
    }
    return list;
  }, [modIndex, onNavigateTab, onRefreshIndex]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return entries.slice(0, 14);
    return entries
      .filter(
        (e) =>
          e.label.toLowerCase().includes(q) ||
          (e.sublabel && e.sublabel.toLowerCase().includes(q)) ||
          e.category.toLowerCase().includes(q)
      )
      .slice(0, 30);
  }, [entries, query]);

  useEffect(() => {
    setActiveIdx(0);
  }, [query]);

  if (!open) return null;

  const runItem = (item?: CommandEntry) => {
    if (!item) return;
    item.onSelect();
    onClose();
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Швидкий пошук та команди"
      onClick={onClose}
      className="fixed inset-0 z-[110] flex items-start justify-center bg-black/70 px-4 pt-[12vh] backdrop-blur-xs"
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-xl overflow-hidden rounded-2xl border border-slate-700 bg-slate-900 shadow-2xl"
      >
        <div className="flex items-center gap-2.5 border-b border-slate-800 px-4 py-3">
          <Search className="h-4 w-4 text-amber-400" />
          <input
            type="text"
            autoFocus
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Escape') onClose();
              else if (e.key === 'ArrowDown') {
                e.preventDefault();
                setActiveIdx((i) => Math.min(filtered.length - 1, i + 1));
              } else if (e.key === 'ArrowUp') {
                e.preventDefault();
                setActiveIdx((i) => Math.max(0, i - 1));
              } else if (e.key === 'Enter') {
                e.preventDefault();
                runItem(filtered[activeIdx]);
              }
            }}
            placeholder="Перейти до вкладки, країни, фокусу, події або дії..."
            className="flex-1 bg-transparent text-sm text-white placeholder-slate-500 focus:outline-none"
          />
          <button
            type="button"
            aria-label="Закрити палітру команд"
            onClick={onClose}
            className="rounded p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="max-h-80 overflow-y-auto p-2">
          {filtered.length === 0 ? (
            <div className="p-6 text-center text-xs text-slate-500">Нічого не знайдено</div>
          ) : (
            filtered.map((item, idx) => (
              <button
                key={item.id}
                type="button"
                onMouseEnter={() => setActiveIdx(idx)}
                onClick={() => runItem(item)}
                className={`flex w-full items-center justify-between gap-2 rounded-xl px-3 py-2 text-left text-xs transition ${
                  idx === activeIdx
                    ? 'bg-amber-500/15 text-amber-200'
                    : 'text-slate-300 hover:bg-slate-800/80'
                }`}
              >
                <div className="min-w-0 flex-1">
                  <div className="truncate font-medium">{item.label}</div>
                  {item.sublabel && (
                    <div className="truncate font-mono text-[10px] text-slate-500">{item.sublabel}</div>
                  )}
                </div>
                <div className="flex shrink-0 items-center gap-2">
                  <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-400">
                    {item.category}
                  </span>
                  <ArrowRight className="h-3.5 w-3.5 opacity-60" />
                </div>
              </button>
            ))
          )}
        </div>

        <div className="flex items-center justify-between border-t border-slate-800 bg-slate-950/60 px-4 py-2 text-[10px] text-slate-500">
          <span className="inline-flex items-center gap-1">
            <Command className="h-3 w-3" /> ↑↓ навігація · Enter вибрати · Esc закрити
          </span>
          <span>Ctrl+K</span>
        </div>
      </div>
    </div>
  );
};
