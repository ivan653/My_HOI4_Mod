import React, { useCallback, useEffect, useState } from 'react';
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
} from 'lucide-react';
import { api } from './api';
import type { ModIndex } from './types';
import { FocusEditor } from './components/FocusEditor';
import { EventsEditor } from './components/EventsEditor';
import { DecisionsEditor } from './components/DecisionsEditor';
import { IdeasAndScriptsEditor } from './components/IdeasAndScriptsEditor';
import { CharactersAndFlagsEditor } from './components/CharactersAndFlagsEditor';
import { StateMapExplorer } from './components/StateMapExplorer';
import { CountryHistoryEditor } from './components/CountryHistoryEditor';
import { OobEditor } from './components/OobEditor';
import { LocalisationEditor, ValidatorPanel } from './components/LocalisationAndValidator';
import { GitWidget } from './components/GitWidget';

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
  | 'validator';

export default function App() {
  const [tab, setTab] = useState<TabId>('focuses');
  const [modIndex, setModIndex] = useState<ModIndex | null>(null);
  const [apiError, setApiError] = useState<string | null>(null);
  const [pullVersion, setPullVersion] = useState(0);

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
  ];

  return (
    <div className="flex h-screen w-screen flex-col overflow-hidden bg-slate-950 text-slate-100 md:flex-row">
      {/* Sidebar */}
      <aside className="flex w-full shrink-0 flex-row items-center justify-between border-b border-slate-800 bg-slate-900/95 px-3 py-2 md:w-60 md:flex-col md:items-stretch md:border-b-0 md:border-r md:p-3">
        <div>
          <div className="flex items-center gap-2.5 px-2 py-1.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-amber-500 font-black text-slate-950">
              H4
            </div>
            <div>
              <div className="text-sm font-bold leading-tight text-white">HOI4 Mod Studio</div>
              <div className="text-[10px] text-slate-400">Візуальний редактор 1.20</div>
            </div>
          </div>

          <nav className="mt-2 flex flex-row gap-1 overflow-x-auto md:mt-5 md:flex-col">
            {navItems.map((item) => {
              const Icon = item.icon;
              const active = tab === item.id;
              return (
                <button
                  key={item.id}
                  onClick={() => setTab(item.id)}
                  className={`flex shrink-0 items-center gap-2.5 rounded-xl px-3 py-2 text-xs font-medium transition ${
                    active
                      ? 'bg-amber-500/15 text-amber-300 ring-1 ring-amber-500/30'
                      : 'text-slate-400 hover:bg-slate-800/80 hover:text-slate-100'
                  }`}
                >
                  <Icon className="h-4 w-4 shrink-0" />
                  <span>{item.label}</span>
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
              onClick={refreshIndex}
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
        {tab === 'country' && (
          <CountryHistoryEditor modIndex={modIndex} onRefreshIndex={refreshIndex} />
        )}
        {tab === 'focuses' && <FocusEditor modIndex={modIndex} onRefreshIndex={refreshIndex} />}
        {tab === 'events' && <EventsEditor modIndex={modIndex} onRefreshIndex={refreshIndex} />}
        {tab === 'decisions' && (
          <DecisionsEditor modIndex={modIndex} onRefreshIndex={refreshIndex} />
        )}
        {tab === 'scripts' && (
          <IdeasAndScriptsEditor modIndex={modIndex} onRefreshIndex={refreshIndex} />
        )}
        {tab === 'characters' && (
          <CharactersAndFlagsEditor modIndex={modIndex} onRefreshIndex={refreshIndex} />
        )}
        {tab === 'oob' && <OobEditor modIndex={modIndex} onRefreshIndex={refreshIndex} />}
        {tab === 'map' && (
          <StateMapExplorer modIndex={modIndex} onRefreshIndex={refreshIndex} />
        )}
        {tab === 'localisation' && <LocalisationEditor />}
        {tab === 'validator' && <ValidatorPanel />}
      </main>
    </div>
  );
}
