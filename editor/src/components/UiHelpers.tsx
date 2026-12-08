import React, { useEffect, useMemo, useState } from 'react';
import { Search, X, Sparkles, ArrowUpDown, Plus, ChevronDown } from 'lucide-react';
import type { AstNode, ModIndex } from '../types';
import { api } from '../api';
import { ALL_HOI4_MODIFIERS, MODIFIER_CATEGORIES, type ModifierDef } from '../data/hoi4Modifiers';

export const CountryFlag: React.FC<{
  tag?: string | null;
  size?: 'xs' | 'sm' | 'md' | 'lg';
  className?: string;
}> = ({ tag, size = 'sm', className = '' }) => {
  if (!tag) return null;
  const dims =
    size === 'xs'
      ? 'h-3.5 w-5'
      : size === 'sm'
      ? 'h-4 w-6'
      : size === 'md'
      ? 'h-6 w-9'
      : 'h-10 w-16';
  return (
    <img
      src={`/api/assets/flag/${encodeURIComponent(tag)}`}
      alt={tag}
      title={tag}
      loading="lazy"
      className={`inline-block shrink-0 rounded-[2px] border border-slate-700/80 object-cover shadow-xs ${dims} ${className}`}
    />
  );
};

export const GfxIcon: React.FC<{
  name?: string | null;
  className?: string;
  fallback?: React.ReactNode;
}> = ({ name, className = 'h-9 w-9', fallback }) => {
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    setFailed(false);
  }, [name]);

  if (!name || failed) {
    return (
      <div
        className={`flex shrink-0 items-center justify-center rounded-md border border-slate-700/70 bg-slate-800/80 text-amber-400/70 ${className}`}
      >
        {fallback || <Sparkles className="h-4 w-4" />}
      </div>
    );
  }

  return (
    <img
      src={`/api/assets/gfx/${encodeURIComponent(name)}`}
      alt={name}
      loading="lazy"
      onError={() => setFailed(true)}
      className={`shrink-0 object-contain ${className}`}
    />
  );
};

export function guessTagFromString(
  text: string,
  countries: { tag: string; name: string }[] = []
): string | null {
  if (!text) return null;
  const upper = text.toUpperCase();
  const known = new Set(countries.map((c) => c.tag.toUpperCase()));
  const tokens = upper.split(/[^A-Z0-9]+/).filter(Boolean);
  for (const tok of tokens) {
    if (tok.length === 3 && known.has(tok)) return tok;
  }
  return null;
}

export const CountrySelect: React.FC<{
  value: string;
  onChange: (tag: string) => void;
  countries: { tag: string; name: string }[];
  placeholder?: string;
  allowEmpty?: boolean;
  emptyLabel?: string;
  className?: string;
}> = ({
  value,
  onChange,
  countries,
  placeholder = 'Оберіть країну...',
  allowEmpty = false,
  emptyLabel = 'Усі країни',
  className = '',
}) => {
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState('');

  const selected = countries.find((c) => c.tag === value);
  const filtered = useMemo(() => {
    const q = search.toLowerCase();
    return countries.filter(
      (c) => !q || c.tag.toLowerCase().includes(q) || c.name.toLowerCase().includes(q)
    );
  }, [countries, search]);

  return (
    <div className={`relative ${className}`}>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="flex w-full items-center justify-between gap-2 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-left text-xs text-slate-100 hover:border-slate-600"
      >
        <span className="flex min-w-0 items-center gap-2">
          {value ? (
            <>
              <CountryFlag tag={value} size="sm" />
              <span className="truncate font-medium">
                {selected ? `${selected.tag} — ${selected.name}` : value}
              </span>
            </>
          ) : (
            <span className="text-slate-400">{allowEmpty ? emptyLabel : placeholder}</span>
          )}
        </span>
        <ChevronDown className="h-3.5 w-3.5 shrink-0 text-slate-400" />
      </button>

      {open && (
        <div className="absolute left-0 top-full z-50 mt-1 w-72 overflow-hidden rounded-xl border border-slate-700 bg-slate-900 shadow-2xl">
          <div className="border-b border-slate-800 p-2">
            <div className="relative">
              <Search className="absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-500" />
              <input
                type="text"
                autoFocus
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Пошук країни або тегу..."
                className="w-full rounded-md border border-slate-700 bg-slate-950 py-1.5 pl-8 pr-2 text-xs text-white focus:border-amber-500 focus:outline-none"
              />
            </div>
          </div>
          <div className="max-h-60 overflow-y-auto p-1">
            {allowEmpty && (
              <button
                type="button"
                onClick={() => {
                  onChange('');
                  setOpen(false);
                }}
                className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-xs text-slate-300 hover:bg-slate-800"
              >
                {emptyLabel}
              </button>
            )}
            {filtered.map((c) => (
              <button
                key={c.tag}
                type="button"
                onClick={() => {
                  onChange(c.tag);
                  setOpen(false);
                  setSearch('');
                }}
                className={`flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-xs transition ${
                  c.tag === value
                    ? 'bg-amber-500/20 text-amber-200'
                    : 'text-slate-200 hover:bg-slate-800'
                }`}
              >
                <CountryFlag tag={c.tag} size="sm" />
                <span className="font-mono text-[11px] text-amber-300">{c.tag}</span>
                <span className="truncate">{c.name}</span>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};

export const IconPickerModal: React.FC<{
  open: boolean;
  onClose: () => void;
  onSelect: (iconName: string) => void;
  defaultPrefix?: string;
}> = ({ open, onClose, onSelect, defaultPrefix = 'GFX_goal' }) => {
  const [prefix, setPrefix] = useState(defaultPrefix);
  const [search, setSearch] = useState('');
  const [icons, setIcons] = useState<{ name: string; source: 'mod' | 'vanilla' }[]>([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!open) return;
    setLoading(true);
    const timer = setTimeout(() => {
      api
        .listIcons(prefix, search, 120)
        .then((res) => setIcons(res.icons))
        .finally(() => setLoading(false));
    }, 150);
    return () => clearTimeout(timer);
  }, [open, prefix, search]);

  if (!open) return null;

  const tabs = [
    { id: 'GFX_goal', label: 'Фокуси (goal)' },
    { id: 'GFX_focus', label: 'Фокуси (focus)' },
    { id: 'GFX_idea', label: 'Ідеї / Духи' },
    { id: 'GFX_decision', label: 'Рішення' },
    { id: 'GFX_report_event', label: 'Події' },
    { id: 'GFX_portrait', label: 'Портрети' },
    { id: '', label: 'Усі спрайти' },
  ];

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-xs">
      <div className="flex max-h-[85vh] w-full max-w-4xl flex-col overflow-hidden rounded-2xl border border-slate-700 bg-slate-900 shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-800 px-4 py-3">
          <h3 className="text-sm font-bold text-white">Вибір іконки (GFX з моду та ваніли)</h3>
          <button onClick={onClose} className="rounded p-1 text-slate-400 hover:text-white">
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="space-y-2 border-b border-slate-800 p-3">
          <div className="flex flex-wrap gap-1.5">
            {tabs.map((t) => (
              <button
                key={t.id}
                onClick={() => setPrefix(t.id)}
                className={`rounded-lg px-2.5 py-1 text-xs font-medium ${
                  prefix === t.id
                    ? 'bg-amber-500 text-slate-950'
                    : 'bg-slate-800 text-slate-300 hover:bg-slate-700'
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>
          <div className="relative">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
            <input
              type="text"
              autoFocus
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Пошук іконки (напр. industry, army, infantry, factory, democracy)..."
              className="w-full rounded-lg border border-slate-700 bg-slate-950 py-2 pl-9 pr-3 text-xs text-white focus:border-amber-500 focus:outline-none"
            />
          </div>
        </div>

        <div className="flex-1 overflow-y-auto p-4">
          {loading ? (
            <div className="py-12 text-center text-xs text-slate-400">Завантаження іконок...</div>
          ) : (
            <div className="grid grid-cols-3 gap-2.5 sm:grid-cols-5 md:grid-cols-6">
              {icons.map((ic) => (
                <button
                  key={ic.name}
                  onClick={() => {
                    onSelect(ic.name);
                    onClose();
                  }}
                  className="group flex flex-col items-center rounded-xl border border-slate-800 bg-slate-950/70 p-2 text-center transition hover:border-amber-500/60 hover:bg-slate-800"
                >
                  <GfxIcon name={ic.name} className="h-12 w-12" />
                  <span className="mt-1.5 line-clamp-2 break-all font-mono text-[9px] text-slate-400 group-hover:text-amber-200">
                    {ic.name.replace(/^GFX_(goal_|focus_|idea_|decision_)?/, '')}
                  </span>
                </button>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

export const ModifierPickerModal: React.FC<{
  open: boolean;
  onClose: () => void;
  onSelect: (key: string, defaultValue: string) => void;
}> = ({ open, onClose, onSelect }) => {
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState<string>('ALL');
  const [sortBy, setSortBy] = useState<'category' | 'label' | 'key'>('category');
  const [customKey, setCustomKey] = useState('');
  const [vanillaMods, setVanillaMods] = useState<
    { key: string; label: string; category: string; defaultValue: string }[]
  >([]);

  useEffect(() => {
    if (!open || vanillaMods.length > 0) return;
    api.getAllModifiers().then((res) => setVanillaMods(res.modifiers || [])).catch(() => {});
  }, [open, vanillaMods.length]);

  const mergedAll = useMemo(() => {
    const map = new Map<string, { key: string; label: string; category: string; defaultValue: string }>();
    for (const v of vanillaMods) map.set(v.key, v);
    for (const m of ALL_HOI4_MODIFIERS) map.set(m.key, m);
    return Array.from(map.values());
  }, [vanillaMods]);

  const categories = useMemo(() => {
    const set = new Set<string>(MODIFIER_CATEGORIES.filter((c) => c !== 'Змінні (Variables)'));
    for (const m of mergedAll) set.add(m.category);
    return Array.from(set);
  }, [mergedAll]);

  const list = useMemo(() => {
    const q = search.toLowerCase();
    let items = mergedAll.filter(
      (m) =>
        (category === 'ALL' || m.category === category) &&
        (!q ||
          m.label.toLowerCase().includes(q) ||
          m.key.toLowerCase().includes(q) ||
          m.category.toLowerCase().includes(q))
    );
    if (sortBy === 'label') items = [...items].sort((a, b) => a.label.localeCompare(b.label, 'uk'));
    if (sortBy === 'key') items = [...items].sort((a, b) => a.key.localeCompare(b.key));
    return items.slice(0, 300);
  }, [mergedAll, search, category, sortBy]);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-xs">
      <div className="flex max-h-[85vh] w-full max-w-3xl flex-col overflow-hidden rounded-2xl border border-slate-700 bg-slate-900 shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-800 px-4 py-3">
          <div>
            <h3 className="text-sm font-bold text-white">
              Усі модифікатори та змінні HOI4 ({list.length})
            </h3>
            <p className="text-[11px] text-slate-400">
              Пошук, фільтр за категорією, сортування або додавання власної змінної
            </p>
          </div>
          <button onClick={onClose} className="rounded p-1 text-slate-400 hover:text-white">
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="space-y-2.5 border-b border-slate-800 p-3">
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative flex-1">
              <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
              <input
                type="text"
                autoFocus
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Пошук модифікатора (напр. атака, фабрики, стабільність, research)..."
                className="w-full rounded-lg border border-slate-700 bg-slate-950 py-2 pl-9 pr-3 text-xs text-white focus:border-amber-500 focus:outline-none"
              />
            </div>

            <button
              type="button"
              onClick={() =>
                setSortBy((s) => (s === 'category' ? 'label' : s === 'label' ? 'key' : 'category'))
              }
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-300 hover:text-white"
            >
              <ArrowUpDown className="h-3.5 w-3.5 text-amber-400" />
              Сорт.: {sortBy === 'category' ? 'Категорія' : sortBy === 'label' ? 'Назва (А-Я)' : 'Код (A-Z)'}
            </button>
          </div>

          <div className="flex flex-wrap gap-1">
            <button
              onClick={() => setCategory('ALL')}
              className={`rounded-md px-2 py-1 text-[11px] font-medium ${
                category === 'ALL'
                  ? 'bg-amber-500 text-slate-950'
                  : 'bg-slate-800 text-slate-300 hover:bg-slate-700'
              }`}
            >
              Усі
            </button>
            {categories.map((cat) => (
              <button
                key={cat}
                onClick={() => setCategory(cat)}
                className={`rounded-md px-2 py-1 text-[11px] font-medium ${
                  category === cat
                    ? 'bg-amber-500 text-slate-950'
                    : 'bg-slate-800 text-slate-300 hover:bg-slate-700'
                }`}
              >
                {cat}
              </button>
            ))}
          </div>
        </div>

        <div className="flex-1 overflow-y-auto p-3">
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            {list.map((m) => (
              <button
                key={m.key}
                onClick={() => {
                  onSelect(m.key, m.defaultValue);
                  onClose();
                }}
                className="flex flex-col items-start rounded-xl border border-slate-800 bg-slate-950/70 p-2.5 text-left transition hover:border-amber-500/60 hover:bg-slate-800"
              >
                <div className="flex w-full items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-slate-100">{m.label}</span>
                  <span className="shrink-0 rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-amber-300">
                    {m.category}
                  </span>
                </div>
                <span className="mt-0.5 font-mono text-[10px] text-slate-400">
                  {m.key} = {m.defaultValue}
                </span>
              </button>
            ))}
          </div>
        </div>

        {/* Custom Modifier / Variable footer */}
        <div className="flex items-center gap-2 border-t border-slate-800 bg-slate-950/80 p-3">
          <input
            type="text"
            value={customKey}
            onChange={(e) => setCustomKey(e.target.value)}
            placeholder="Або введіть власний модифікатор / змінну (напр. custom_modifier_token)..."
            className="flex-1 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 font-mono text-xs text-amber-200 focus:border-amber-500 focus:outline-none"
          />
          <button
            type="button"
            disabled={!customKey.trim()}
            onClick={() => {
              onSelect(customKey.trim(), '0.05');
              setCustomKey('');
              onClose();
            }}
            className="inline-flex items-center gap-1 rounded-lg bg-amber-500 px-3 py-1.5 text-xs font-semibold text-slate-950 disabled:opacity-40"
          >
            <Plus className="h-3.5 w-3.5" /> Додати
          </button>
        </div>
      </div>
    </div>
  );
};

export interface EffectBadge {
  text: string;
  tone: 'amber' | 'emerald' | 'sky' | 'rose' | 'violet';
}

export function summarizeAstEffects(ast?: AstNode, modIndex?: ModIndex | null): EffectBadge[] {
  if (!ast?.children?.length) return [];
  const badges: EffectBadge[] = [];

  const visit = (nodes: AstNode[]) => {
    for (const n of nodes) {
      if (badges.length >= 4) return;
      if (n.type === 'prop') {
        const val = String(n.value ?? '');
        const num = Number(val);
        if (n.key === 'add_political_power') {
          badges.push({ text: `${num >= 0 ? '+' : ''}${val} PP`, tone: num >= 0 ? 'amber' : 'rose' });
        } else if (n.key === 'add_stability') {
          const pct = Math.round(num * 100);
          badges.push({ text: `${pct >= 0 ? '+' : ''}${pct}% Стаб.`, tone: pct >= 0 ? 'emerald' : 'rose' });
        } else if (n.key === 'add_war_support') {
          const pct = Math.round(num * 100);
          badges.push({ text: `${pct >= 0 ? '+' : ''}${pct}% Підтр.`, tone: pct >= 0 ? 'amber' : 'rose' });
        } else if (n.key === 'add_manpower') {
          badges.push({ text: `${num >= 0 ? '+' : ''}${val} Рекр.`, tone: 'emerald' });
        } else if (n.key === 'army_experience') {
          badges.push({ text: `+${val} Досв. армії`, tone: 'amber' });
        } else if (n.key === 'add_ideas') {
          const idea = modIndex?.ideas.find((i) => i.id === val);
          badges.push({ text: `+Дух: ${idea?.name || val}`, tone: 'violet' });
        } else if (n.key === 'remove_ideas') {
          badges.push({ text: `-Дух: ${val}`, tone: 'rose' });
        } else if (n.key === 'transfer_state') {
          const st = modIndex?.states.find((s) => String(s.id) === val);
          badges.push({ text: `Стейт: ${st?.name || '#' + val}`, tone: 'sky' });
        } else if (n.key === 'set_country_flag') {
          badges.push({ text: `Прапор: ${val}`, tone: 'sky' });
        }
      } else if (n.type === 'block') {
        if (n.key === 'country_event' || n.key === 'news_event') {
          const id = (n.children || []).find((c) => c.key === 'id')?.value;
          badges.push({ text: `Подія: ${id || '...'}`, tone: 'sky' });
        } else if (n.key === 'add_building_construction') {
          const btype = (n.children || []).find((c) => c.key === 'type')?.value;
          const lvl = (n.children || []).find((c) => c.key === 'level')?.value || '1';
          const short =
            btype === 'industrial_complex'
              ? 'Цив. фабр.'
              : btype === 'arms_factory'
              ? 'Військ. зав.'
              : btype === 'infrastructure'
              ? 'Інфра'
              : String(btype || 'Будівля');
          badges.push({ text: `+${lvl} ${short}`, tone: 'emerald' });
        } else if (n.key === 'set_variable' || n.key === 'add_to_variable') {
          const v = (n.children || []).find((c) => c.key === 'var')?.value;
          badges.push({ text: `Змінна: ${v || '...'}`, tone: 'violet' });
        } else if (n.children?.length) {
          visit(n.children);
        }
      }
    }
  };

  visit(ast.children);
  return badges;
}
