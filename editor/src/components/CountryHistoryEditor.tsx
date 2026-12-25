import React, { useEffect, useState } from 'react';
import { Save, CheckCircle2, MapPin, Landmark, Trash2, Sparkles } from 'lucide-react';
import type { ModIndex } from '../types';
import { api } from '../api';
import { CountryFlag, CountrySelect, GfxIcon } from './UiHelpers';
import { StateMapExplorer } from './StateMapExplorer';
import { useCtrlS, useStudio } from './StudioContext';

interface Props {
  modIndex: ModIndex | null;
  onRefreshIndex: () => void;
}

export const CountryHistoryEditor: React.FC<Props> = ({ modIndex, onRefreshIndex }) => {
  const { notify, setTabDirty } = useStudio();
  const [selectedTag, setSelectedTag] = useState('OTN');
  const [data, setData] = useState<{
    tag: string;
    file: string;
    capital: number;
    oob: string;
    research_slots: number;
    stability: number;
    war_support: number;
    ruling_party: string;
    last_election: string;
    election_frequency: number;
    elections_allowed: boolean;
    popularities: { democratic: number; neutrality: number; communism: number; fascism: number };
    ideas: string[];
    recruited_characters: string[];
  } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [status, setStatus] = useState<string | null>(null);
  const [mapOpen, setMapOpen] = useState(false);

  useEffect(() => {
    if (!selectedTag) return;
    setError(null);
    setStatus(null);
    api
      .getCountryHistory(selectedTag)
      .then((res) => setData(res))
      .catch(() => {
        setData(null);
        setError(`Файл історії для країни ${selectedTag} не знайдено у mod/history/countries/`);
      });
  }, [selectedTag]);

  const popSum = data
    ? data.popularities.democratic +
      data.popularities.neutrality +
      data.popularities.communism +
      data.popularities.fascism
    : 100;

  const handleSave = async () => {
    if (!data) return;
    setSaving(true);
    setStatus(null);
    try {
      await api.saveCountryHistory(data.tag, data);
      setStatus(`Збережено у ${data.file}!`);
      setTabDirty('country', false);
      notify(`Країну ${data.tag} збережено`, 'success');
      onRefreshIndex();
    } catch (e) {
      setStatus(`Помилка: ${String(e)}`);
      notify(`Помилка: ${String(e)}`, 'error');
    } finally {
      setSaving(false);
    }
  };

  useCtrlS(handleSave, Boolean(data));

  return (
    <div className="flex h-full flex-col overflow-hidden">
      {/* Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 bg-slate-900/90 px-4 py-2.5">
        <div className="flex items-center gap-3">
          <Landmark className="h-4 w-4 text-amber-400" />
          <span className="text-xs font-semibold text-slate-200">Стартові налаштування (1936):</span>
          <CountrySelect
            value={selectedTag}
            onChange={setSelectedTag}
            countries={modIndex?.countries || []}
            className="w-64"
          />
        </div>

        <div className="flex items-center gap-3">
          {status && (
            <span className="inline-flex items-center gap-1 text-xs text-emerald-400">
              <CheckCircle2 className="h-3.5 w-3.5" /> {status}
            </span>
          )}
          <button
            onClick={handleSave}
            disabled={saving || !data}
            className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-40"
          >
            <Save className="h-3.5 w-3.5" /> Зберегти
          </button>
        </div>
      </div>

      {/* Body */}
      <div className="flex-1 overflow-y-auto p-6">
        {error ? (
          <div className="mx-auto max-w-2xl rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-300">
            {error}
          </div>
        ) : !data ? (
          <div className="text-sm text-slate-400">Завантаження...</div>
        ) : (
          <div className="mx-auto max-w-4xl space-y-5">
            {/* Country Header */}
            <div className="flex items-center gap-4 rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <CountryFlag tag={data.tag} size="lg" />
              <div>
                <h2 className="text-base font-bold text-white">
                  {modIndex?.countries.find((c) => c.tag === data.tag)?.name || data.tag} ({data.tag})
                </h2>
                <div className="font-mono text-xs text-slate-400">{data.file}</div>
              </div>
            </div>

            {/* Core Parameters */}
            <div className="grid grid-cols-1 gap-4 rounded-xl border border-slate-800 bg-slate-900/60 p-4 sm:grid-cols-3">
              <div>
                <label className="mb-1 block text-[11px] text-slate-400">Столиця (State ID)</label>
                <div className="flex gap-1.5">
                  <input
                    type="number"
                    value={data.capital}
                    onChange={(e) => setData({ ...data, capital: Number(e.target.value) || 1 })}
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 font-mono text-xs text-amber-300"
                  />
                  <button
                    type="button"
                    onClick={() => setMapOpen(true)}
                    className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-amber-500/40 bg-amber-500/10 px-2.5 py-1.5 text-xs text-amber-300 hover:bg-amber-500/20"
                  >
                    <MapPin className="h-3.5 w-3.5" /> Карта
                  </button>
                </div>
              </div>

              <div>
                <label className="mb-1 block text-[11px] text-slate-400">Слоти досліджень</label>
                <input
                  type="number"
                  min={1}
                  max={6}
                  value={data.research_slots}
                  onChange={(e) =>
                    setData({ ...data, research_slots: Number(e.target.value) || 2 })
                  }
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
                />
              </div>

              <div>
                <label className="mb-1 block text-[11px] text-slate-400">Файл армії (OOB)</label>
                <input
                  type="text"
                  value={data.oob}
                  onChange={(e) => setData({ ...data, oob: e.target.value })}
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 font-mono text-xs text-slate-200"
                />
              </div>

              <div>
                <label className="mb-1 block text-[11px] text-slate-400">
                  Стабільність: {Math.round(data.stability * 100)}%
                </label>
                <input
                  type="range"
                  min={0}
                  max={1}
                  step={0.05}
                  value={data.stability}
                  onChange={(e) => setData({ ...data, stability: Number(e.target.value) })}
                  className="w-full accent-emerald-500"
                />
              </div>

              <div>
                <label className="mb-1 block text-[11px] text-slate-400">
                  Підтримка війни: {Math.round(data.war_support * 100)}%
                </label>
                <input
                  type="range"
                  min={0}
                  max={1}
                  step={0.05}
                  value={data.war_support}
                  onChange={(e) => setData({ ...data, war_support: Number(e.target.value) })}
                  className="w-full accent-amber-500"
                />
              </div>
            </div>

            {/* Politics & Popularities */}
            <div className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <h3 className="text-sm font-semibold text-white">Політика та популярність партій</h3>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
                <div>
                  <label className="mb-1 block text-[11px] text-slate-400">Правляча партія</label>
                  <select
                    value={data.ruling_party}
                    onChange={(e) => setData({ ...data, ruling_party: e.target.value })}
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-amber-200"
                  >
                    <option value="democratic">Демократія (democratic)</option>
                    <option value="neutrality">Нейтралітет (neutrality)</option>
                    <option value="communism">Комунізм (communism)</option>
                    <option value="fascism">Фашизм (fascism)</option>
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-[11px] text-slate-400">Останні вибори</label>
                  <input
                    type="text"
                    value={data.last_election}
                    onChange={(e) => setData({ ...data, last_election: e.target.value })}
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 font-mono text-xs text-white"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-[11px] text-slate-400">Період виборів (міс.)</label>
                  <input
                    type="number"
                    value={data.election_frequency}
                    onChange={(e) =>
                      setData({ ...data, election_frequency: Number(e.target.value) || 48 })
                    }
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
                  />
                </div>
                <div className="flex items-end pb-1.5">
                  <label className="flex items-center gap-2 text-xs text-slate-200">
                    <input
                      type="checkbox"
                      checked={data.elections_allowed}
                      onChange={(e) =>
                        setData({ ...data, elections_allowed: e.target.checked })
                      }
                    />
                    Вибори дозволені
                  </label>
                </div>
              </div>

              {/* Popularity bar */}
              <div>
                <div className="mb-1.5 flex items-center justify-between text-xs">
                  <span className="text-slate-400">Розподіл популярності</span>
                  <span
                    className={`font-mono font-bold ${
                      popSum === 100 ? 'text-emerald-400' : 'text-rose-400'
                    }`}
                  >
                    Сума: {popSum}% {popSum !== 100 && '(має бути 100%)'}
                  </span>
                </div>
                <div className="mb-3 flex h-3 overflow-hidden rounded-full bg-slate-800">
                  <div style={{ width: `${data.popularities.democratic}%` }} className="bg-sky-500" />
                  <div style={{ width: `${data.popularities.neutrality}%` }} className="bg-slate-400" />
                  <div style={{ width: `${data.popularities.communism}%` }} className="bg-rose-600" />
                  <div style={{ width: `${data.popularities.fascism}%` }} className="bg-amber-600" />
                </div>
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                  {(
                    [
                      ['democratic', 'Демократія', 'text-sky-400'],
                      ['neutrality', 'Нейтралітет', 'text-slate-300'],
                      ['communism', 'Комунізм', 'text-rose-400'],
                      ['fascism', 'Фашизм', 'text-amber-400'],
                    ] as const
                  ).map(([k, lbl, cls]) => (
                    <div key={k}>
                      <label className={`mb-1 block text-[11px] font-medium ${cls}`}>{lbl} (%)</label>
                      <input
                        type="number"
                        min={0}
                        max={100}
                        value={data.popularities[k]}
                        onChange={(e) =>
                          setData({
                            ...data,
                            popularities: {
                              ...data.popularities,
                              [k]: Math.max(0, Math.min(100, Number(e.target.value) || 0)),
                            },
                          })
                        }
                        className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
                      />
                    </div>
                  ))}
                </div>
              </div>
            </div>

            {/* Starting Ideas */}
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="mb-3 flex items-center justify-between">
                <h3 className="flex items-center gap-1.5 text-sm font-semibold text-white">
                  <Sparkles className="h-4 w-4 text-amber-400" /> Стартові національні духи ({data.ideas.length})
                </h3>
                <select
                  value=""
                  onChange={(e) => {
                    if (!e.target.value) return;
                    const id = e.target.value;
                    if (!data.ideas.includes(id)) {
                      setData({ ...data, ideas: [...data.ideas, id] });
                    }
                  }}
                  className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-amber-300"
                >
                  <option value="">+ Додати національний дух...</option>
                  {(modIndex?.ideas || []).map((idea) => (
                    <option key={idea.id} value={idea.id}>
                      {idea.name} ({idea.id})
                    </option>
                  ))}
                </select>
              </div>

              {data.ideas.length === 0 ? (
                <div className="text-xs text-slate-500">Немає стартових національних духів.</div>
              ) : (
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  {data.ideas.map((id) => {
                    const info = modIndex?.ideas.find((i) => i.id === id);
                    return (
                      <div
                        key={id}
                        className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/70 px-3 py-2"
                      >
                        <div className="flex items-center gap-2">
                          <GfxIcon name={id} className="h-7 w-7" />
                          <div>
                            <div className="text-xs font-semibold text-white">{info?.name || id}</div>
                            <div className="font-mono text-[10px] text-slate-400">{id}</div>
                          </div>
                        </div>
                        <button
                          onClick={() =>
                            setData({ ...data, ideas: data.ideas.filter((x) => x !== id) })
                          }
                          className="rounded p-1 text-slate-500 hover:text-rose-400"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </div>
        )}
      </div>

      {mapOpen && data && (
        <StateMapExplorer
          modal
          modIndex={modIndex}
          selectedStateId={data.capital}
          onClose={() => setMapOpen(false)}
          onPickState={(st) => {
            setData({ ...data, capital: st.id });
            setMapOpen(false);
          }}
        />
      )}
    </div>
  );
};
