import React, { Suspense, lazy, useCallback, useEffect, useState } from 'react';
import {
  Network,
  Newspaper,
  Scale,
  Sparkles,
  Languages,
  ShieldCheck,
  RefreshCw,
  Users,
  Map as MapIcon,
  Landmark,
  Swords,
  Terminal,
  Search,
} from 'lucide-react';
import { api } from './api';
import type { ModIndex } from './types';
import { GitWidget } from './components/GitWidget';
import { ErrorBoundary } from './components/ErrorBoundary';
import { StudioProvider, useStudio } from './components/StudioContext';
import { CommandPalette } from './components/CommandPalette';

// Code-split heavy editors for faster initial load
const FocusEditor = lazy(() =>
  import('./components/FocusEditor').then((m) => ({ default: m.FocusEditor }))
);
const EventsEditor = lazy(() =>
  import('./components/EventsEditor').then((m) => ({ default: m.EventsEditor }))
);
const DecisionsEditor = lazy(() =>
  import('./components/DecisionsEditor').then((m) => ({ default: m.DecisionsEditor }))
);
const IdeasAndScriptsEditor = lazy(() =>
  import('./components/IdeasAndScriptsEditor').then((m) => ({ default: m.IdeasAndScriptsEditor }))
);
const CharactersAndFlagsEditor = lazy(() =>
  import('./components/CharactersAndFlagsEditor').then((m) => ({
    default: m.CharactersAndFlagsEditor,
  }))
);
const StateMapExplorer = lazy(() =>
  import('./components/StateMapExplorer').then((m) => ({ default: m.StateMapExplorer }))
);
const CountryHistoryEditor = lazy(() =>
  import('./components/CountryHistoryEditor').then((m) => ({ default: m.CountryHistoryEditor }))
);
const OobEditor = lazy(() =>
  import('./components/OobEditor').then((m) => ({ default: m.OobEditor }))
);
const LocalisationEditor = lazy(() =>
  import('./components/LocalisationAndValidator').then((m) => ({ default: m.LocalisationEditor }))
);
const ValidatorPanel = lazy(() =>
  import('./components/LocalisationAndValidator').then((m) => ({ default: m.ValidatorPanel }))
);
const DevToolsHub = lazy(() =>
  import('./components/DevToolsHub').then((m) => ({ default: m.DevToolsHub }))
);

type TabId =
  | 'country'
  | 'focuses'
  | 'events'
  | 'decisions'
  | 'scripts'
  | 'characters'
  | 'oob'
  | 'map'
  | 'localisation'
  | 'validator'
  | 'devtools';

const TabFallback = () => (
  <div className="flex h-full items-center justify-center bg-slate-950 text-xs text-slate-400">
    Завантаження модуля...
  </div>
);

function AppShell() {
  const { dirtyTabs } = useStudio();
  const [tab, setTab] = useState<TabId>('focuses');
  // Keep visited tabs mounted so switching tabs never loses unsaved edits
  const [mountedTabs, setMountedTabs] = useState<Set<TabId>>(() => new Set(['focuses']));
  const [modIndex, setModIndex] = useState<ModIndex | null>(null);
  const [apiError, setApiError] = useState<string | null>(null);
  const [pullVersion, setPullVersion] = useState(0);
  const [paletteOpen, setPaletteOpen] = useState(false);

  const navigateTab = useCallback((next: string) => {
    const id = next as TabId;
    setTab(id);
    setMountedTabs((prev) => {
      if (prev.has(id)) return prev;
      const copy = new Set(prev);
      copy.add(id);
      return copy;
    });
  }, []);

  const refreshIndex = useCallback(() => {
    api
      .getIndex()
      .then((idx) => {
        setModIndex(idx);
        setApiError(null);
      })
      .catch((e) => setApiError(String(e)));
  }, []);

  useEffect(() => {
    refreshIndex();
  }, [refreshIndex]);

  // Global Ctrl+K / Cmd+K Command Palette shortcut
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setPaletteOpen((v) => !v);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  const navItems: { id: TabId; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
    { id: 'country', label: 'Країна (1936)', icon: Landmark },
    { id: 'focuses', label: 'Фокуси', icon: Network },
    { id: 'events', label: 'Події', icon: Newspaper },
    { id: 'decisions', label: 'Рішення', icon: Scale },
    { id: 'scripts', label: 'Духи та Скрипти', icon: Sparkles },
    { id: 'characters', label: 'Персонажі й Прапори', icon: Users },
    { id: 'oob', label: 'Армія (OOB)', icon: Swords },
    { id: 'map', label: 'Карта стейтів', icon: MapIcon },
    { id: 'localisation', label: 'Локалізація', icon: Languages },
    { id: 'validator', label: 'Перевірка моду', icon: ShieldCheck },
    { id: 'devtools', label: 'Dev Tools & Логи', icon: Terminal },
  ];

  const renderPanel = (id: TabId, label: string, content: React.ReactNode) => {
    if (!mountedTabs.has(id)) return null;
    return (
      <div key={id} className={tab === id ? 'h-full' : 'hidden'}>
        <ErrorBoundary name={label}>
          <Suspense fallback={<TabFallback />}>{content}</Suspense>
        </ErrorBoundary>
      </div>
    );
  };

  return (
    <div className="flex h-screen w-screen flex-col overflow-hidden bg-slate-950 text-slate-100 md:flex-row">
      {/* Sidebar */}
      <aside className="flex w-full shrink-0 flex-row items-center justify-between border-b border-slate-800 bg-slate-900/95 px-3 py-2 md:w-60 md:flex-col md:items-stretch md:border-b-0 md:border-r md:p-3">
        <div className="min-w-0 flex-1 md:flex-none">
          <div className="flex items-center justify-between gap-2 px-2 py-1.5">
            <div className="flex items-center gap-2.5">
              <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-amber-500 font-black text-slate-950">
                H4
              </div>
              <div>
                <div className="text-sm font-bold leading-tight text-white">HOI4 Mod Studio</div>
                <div className="text-[10px] text-slate-400">Візуальний редактор 1.20</div>
              </div>
            </div>
            <button
              type="button"
              aria-label="Швидкий пошук (Ctrl+K)"
              title="Швидкий пошук (Ctrl+K)"
              onClick={() => setPaletteOpen(true)}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-950 px-2 py-1 text-[10px] text-slate-400 hover:border-amber-500/50 hover:text-amber-300"
            >
              <Search className="h-3 w-3" />
              <span className="hidden sm:inline">⌘K</span>
            </button>
          </div>

          <nav aria-label="Основна навігація" className="mt-2 flex flex-row gap-1 overflow-x-auto md:mt-4 md:flex-col">
            {navItems.map((item) => {
              const Icon = item.icon;
              const active = tab === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  aria-current={active ? 'page' : undefined}
                  onClick={() => navigateTab(item.id)}
                  className={`flex shrink-0 items-center gap-2.5 rounded-xl px-3 py-2 text-xs font-medium transition ${
                    active
                      ? 'bg-amber-500/15 text-amber-300 ring-1 ring-amber-500/30'
                      : 'text-slate-400 hover:bg-slate-800/80 hover:text-slate-100'
                  }`}
                >
                  <Icon className="h-4 w-4 shrink-0" />
                  <span className="flex-1 text-left">{item.label}</span>
                  {dirtyTabs[item.id] && (
                    <span
                      title="Є незбережені зміни"
                      className="h-2 w-2 shrink-0 rounded-full bg-amber-400 shadow-[0_0_6px_rgba(251,191,36,0.8)]"
                    />
                  )}
                </button>
              );
            })}
          </nav>
        </div>

        {/* Mod Index & Git Summary */}
        <div className="hidden space-y-2 md:block">
          <GitWidget
            onPulled={() => {
              refreshIndex();
              setPullVersion((v) => v + 1);
            }}
          />
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3 text-[11px] text-slate-400">
            <div className="mb-1.5 flex items-center justify-between">
              <span className="font-semibold text-slate-200">Індекс моду</span>
              <button
                type="button"
                onClick={refreshIndex}
                aria-label="Оновити індекс моду"
                className="rounded p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
                title="Оновити індекс"
              >
                <RefreshCw className="h-3 w-3" />
              </button>
            </div>
            {apiError ? (
              <div className="text-rose-400">API недоступний: {apiError}</div>
            ) : modIndex ? (
              <div className="space-y-0.5">
                <div className="flex justify-between">
                  <span>Країн:</span>
                  <span className="font-mono text-slate-200">{modIndex.countries.length}</span>
                </div>
                <div className="flex justify-between">
                  <span>Стейтів:</span>
                  <span className="font-mono text-slate-200">{modIndex.states.length}</span>
                </div>
                <div className="flex justify-between">
                  <span>Фокусів / Подій:</span>
                  <span className="font-mono text-slate-200">
                    {modIndex.focuses.length} / {modIndex.events.length}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span>Нац. духів:</span>
                  <span className="font-mono text-slate-200">{modIndex.ideas.length}</span>
                </div>
              </div>
            ) : (
              <div>Завантаження...</div>
            )}
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <main key={pullVersion} className="flex-1 overflow-hidden">
        {renderPanel('country', 'Країна (1936)', <CountryHistoryEditor modIndex={modIndex} onRefreshIndex={refreshIndex} />)}
        {renderPanel('focuses', 'Фокуси', <FocusEditor modIndex={modIndex} onRefreshIndex={refreshIndex} />)}
        {renderPanel('events', 'Події', <EventsEditor modIndex={modIndex} onRefreshIndex={refreshIndex} />)}
        {renderPanel('decisions', 'Рішення', <DecisionsEditor modIndex={modIndex} onRefreshIndex={refreshIndex} />)}
        {renderPanel('scripts', 'Духи та Скрипти', <IdeasAndScriptsEditor modIndex={modIndex} onRefreshIndex={refreshIndex} />)}
        {renderPanel('characters', 'Персонажі й Прапори', <CharactersAndFlagsEditor modIndex={modIndex} onRefreshIndex={refreshIndex} />)}
        {renderPanel('oob', 'Армія (OOB)', <OobEditor modIndex={modIndex} onRefreshIndex={refreshIndex} />)}
        {renderPanel('map', 'Карта стейтів', <StateMapExplorer modIndex={modIndex} onRefreshIndex={refreshIndex} />)}
        {renderPanel('localisation', 'Локалізація', <LocalisationEditor />)}
        {renderPanel('validator', 'Перевірка моду', <ValidatorPanel onNavigateTab={navigateTab} />)}
        {renderPanel('devtools', 'Dev Tools & Логи', <DevToolsHub onRefreshIndex={refreshIndex} />)}
      </main>

      <CommandPalette
        open={paletteOpen}
        onClose={() => setPaletteOpen(false)}
        modIndex={modIndex}
        onNavigateTab={navigateTab}
        onRefreshIndex={refreshIndex}
      />
    </div>
  );
}

export default function App() {
  return (
    <StudioProvider>
      <AppShell />
    </StudioProvider>
  );
}
