import React, { useEffect, useState } from 'react';
import { Plus, Save, Trash2, CheckCircle2, FilePlus2, Newspaper, EyeOff, Image as ImageIcon } from 'lucide-react';
import type { EventData, EventFile, ModIndex } from '../types';
import { api } from '../api';
import { ScriptBuilder } from './ScriptBuilder';
import { CountryFlag, GfxIcon, IconPickerModal, guessTagFromString } from './UiHelpers';
import { useCtrlS, useStudio } from './StudioContext';

interface EventsEditorProps {
  modIndex: ModIndex | null;
  onRefreshIndex: () => void;
}

export const EventsEditor: React.FC<EventsEditorProps> = ({ modIndex, onRefreshIndex }) => {
  const { notify, confirmDialog, promptDialog, setTabDirty } = useStudio();
  const [files, setFiles] = useState<EventFile[]>([]);
  const [fileIdx, setFileIdx] = useState(0);
  const [selectedIdx, setSelectedIdx] = useState(0);
  const [saving, setSaving] = useState(false);
  const [status, setStatus] = useState<string | null>(null);
  const [picPickerOpen, setPicPickerOpen] = useState(false);

  useEffect(() => {
    api.getEvents().then((data) => {
      setFiles(data);
    });
  }, []);

  const currentFile = files[fileIdx];
  const currentEvent = currentFile?.events[selectedIdx] || null;
  const currentFileTag = guessTagFromString(currentFile?.file || '', modIndex?.countries);

  const updateCurrentFile = (updater: (ef: EventFile) => EventFile) => {
    setTabDirty('events', true);
    setFiles((prev) => prev.map((f, i) => (i === fileIdx ? updater(f) : f)));
  };

  const updateCurrentEvent = (updater: (ev: EventData) => EventData) => {
    updateCurrentFile((ef) => ({
      ...ef,
      events: ef.events.map((ev, i) => (i === selectedIdx ? updater(ev) : ev)),
    }));
  };

  const addEvent = () => {
    if (!currentFile) return;
    const ns = currentFile.namespaces[0] || 'mod_events';
    const nextNum = currentFile.events.length + 1;
    const id = `${ns}.${nextNum}`;
    const newEv: EventData = {
      type: 'country_event',
      id,
      title: `${id}.t`,
      desc: `${id}.d`,
      locTitle: `Нова подія #${nextNum}`,
      locDesc: 'Опис події для гравця...',
      picture: 'GFX_report_event_generic_read_write',
      is_triggered_only: true,
      hidden: false,
      fire_only_once: false,
      major: false,
      mean_time_to_happen: null,
      trigger: { type: 'block', key: 'trigger', op: '=', children: [] },
      immediate: { type: 'block', key: 'immediate', op: '=', children: [] },
      options: [
        {
          name: `${id}.a`,
          locName: 'Зрозуміло',
          ai_chance: {
            type: 'block',
            key: 'ai_chance',
            op: '=',
            children: [{ type: 'prop', key: 'factor', op: '=', value: '10' }],
          },
          effect: { type: 'block', key: 'effect', op: '=', children: [] },
        },
      ],
    };
    updateCurrentFile((ef) => ({
      ...ef,
      namespaces: ef.namespaces.length ? ef.namespaces : [ns],
      events: [...ef.events, newEv],
    }));
    setSelectedIdx(currentFile.events.length);
  };

  const createNewFile = async () => {
    const ns = await promptDialog({
      title: 'Новий файл подій',
      message: 'Введіть простір імен (namespace), напр. hls_story:',
      defaultValue: 'hls_story',
      pattern: /^[a-zA-Z0-9_]+$/,
      patternError: 'Дозволені лише латиниця, цифри та _',
    });
    if (!ns) return;
    const clean = ns.trim().replace(/[^a-zA-Z0-9_]/g, '');
    const newFile: EventFile = {
      file: `events/${clean}.txt`,
      namespaces: [clean],
      events: [],
    };
    setFiles((prev) => [...prev, newFile]);
    setFileIdx(files.length);
    setSelectedIdx(0);
  };

  const handleSave = async () => {
    if (!currentFile) return;
    setSaving(true);
    setStatus(null);
    try {
      await api.saveEvents(currentFile.file, currentFile.namespaces, currentFile.events);
      const locEntries: Record<string, string> = {};
      for (const ev of currentFile.events) {
        if (!ev.hidden) {
          if (ev.locTitle) locEntries[ev.title] = ev.locTitle;
          if (ev.locDesc) locEntries[ev.desc] = ev.locDesc;
          for (const opt of ev.options) {
            if (opt.locName) locEntries[opt.name] = opt.locName;
          }
        }
      }
      if (Object.keys(locEntries).length > 0) {
        const base = currentFile.file.split(/[\\/]/).pop()?.replace(/\.txt$/i, '') || 'events';
        await api.upsertLocalisation(locEntries, `localisation/english/${base}_l_english.yml`);
      }
      setStatus('Події та локалізацію збережено!');
      setTabDirty('events', false);
      notify('Події та локалізацію збережено!', 'success');
      onRefreshIndex();
    } catch (e) {
      setStatus(`Помилка: ${String(e)}`);
      notify(`Помилка: ${String(e)}`, 'error');
    } finally {
      setSaving(false);
    }
  };

  useCtrlS(handleSave, Boolean(currentFile));

  return (
    <div className="flex h-full flex-col overflow-hidden">
      {/* Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 bg-slate-900/90 px-4 py-2.5">
        <div className="flex flex-wrap items-center gap-2">
          {currentFileTag && <CountryFlag tag={currentFileTag} size="md" />}
          <select
            value={fileIdx}
            onChange={(e) => {
              setFileIdx(Number(e.target.value));
              setSelectedIdx(0);
            }}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-slate-100"
          >
            {files.map((f, i) => {
              const t = guessTagFromString(f.file, modIndex?.countries);
              return (
                <option key={f.file} value={i}>
                  {t ? `[${t}] ` : ''}
                  {f.file} ({f.events.length})
                </option>
              );
            })}
          </select>

          <button
            onClick={createNewFile}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs text-slate-200 hover:bg-slate-700"
          >
            <FilePlus2 className="h-3.5 w-3.5" />
            Новий файл
          </button>

          {currentFile && (
            <button
              onClick={async () => {
                const ok = await confirmDialog({
                  title: 'Видалити файл подій?',
                  message: `Файл "${currentFile.file}" буде видалено з mod/.`,
                  confirmLabel: 'Видалити',
                  danger: true,
                });
                if (!ok) return;
                await api.deleteFile(currentFile.file);
                setFiles((prev) => prev.filter((_, i) => i !== fileIdx));
                setFileIdx(0);
                setSelectedIdx(0);
                notify(`Видалено ${currentFile.file}`, 'info');
                onRefreshIndex();
              }}
              className="inline-flex items-center rounded-lg border border-rose-500/30 bg-rose-500/10 px-2 py-1.5 text-xs text-rose-300 hover:bg-rose-500/20"
              title="Видалити файл подій"
            >
              <Trash2 className="h-3.5 w-3.5" />
            </button>
          )}

          <button
            onClick={addEvent}
            disabled={!currentFile}
            className="inline-flex items-center gap-1.5 rounded-lg bg-amber-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-amber-400"
          >
            <Plus className="h-3.5 w-3.5" />
            Нова подія
          </button>
        </div>

        <div className="flex items-center gap-3">
          {status && (
            <span className="inline-flex items-center gap-1 text-xs text-emerald-400">
              <CheckCircle2 className="h-3.5 w-3.5" />
              {status}
            </span>
          )}
          <button
            onClick={handleSave}
            disabled={saving || !currentFile}
            className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500"
          >
            <Save className="h-3.5 w-3.5" />
            {saving ? 'Збереження...' : 'Зберегти'}
          </button>
        </div>
      </div>

      {/* Body */}
      <div className="flex flex-1 overflow-hidden">
        {/* Left List */}
        <div className="w-72 shrink-0 overflow-y-auto border-r border-slate-800 bg-slate-900/50 p-3">
          <div className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            Події у файлі ({currentFile?.events.length || 0})
          </div>
          <div className="space-y-1.5">
            {currentFile?.events.map((ev, idx) => (
              <button
                key={`${ev.id}-${idx}`}
                onClick={() => setSelectedIdx(idx)}
                className={`flex w-full flex-col rounded-lg border px-3 py-2 text-left transition ${
                  idx === selectedIdx
                    ? 'border-amber-500/60 bg-amber-500/10'
                    : 'border-slate-800 bg-slate-950/60 hover:border-slate-700'
                }`}
              >
                <div className="flex items-center justify-between gap-1">
                  <span className="truncate text-xs font-semibold text-white">
                    {ev.hidden ? `(Прихована) ${ev.id}` : ev.locTitle || ev.id}
                  </span>
                  {ev.hidden ? (
                    <EyeOff className="h-3.5 w-3.5 shrink-0 text-slate-400" />
                  ) : (
                    <Newspaper className="h-3.5 w-3.5 shrink-0 text-amber-400" />
                  )}
                </div>
                <span className="mt-0.5 truncate font-mono text-[10px] text-slate-400">
                  {ev.id} · {ev.type}
                </span>
              </button>
            ))}
          </div>
        </div>

        {/* Event Editor */}
        <div className="flex-1 overflow-y-auto p-6">
          {!currentEvent ? (
            <div className="text-sm text-slate-500">Оберіть або створіть подію.</div>
          ) : (
            <div className="mx-auto max-w-4xl space-y-5">
              <div className="flex items-center justify-between">
                <h2 className="text-base font-bold text-white">{currentEvent.id}</h2>
                <button
                  onClick={() => {
                    updateCurrentFile((ef) => ({
                      ...ef,
                      events: ef.events.filter((_, i) => i !== selectedIdx),
                    }));
                    setSelectedIdx(0);
                  }}
                  className="inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-xs text-rose-400 hover:bg-rose-500/10"
                >
                  <Trash2 className="h-3.5 w-3.5" /> Видалити подію
                </button>
              </div>

              {/* Meta */}
              <div className="grid grid-cols-1 gap-3 rounded-xl border border-slate-800 bg-slate-900/60 p-4 sm:grid-cols-3">
                <div>
                  <label className="mb-1 block text-[11px] text-slate-400">ID події</label>
                  <input
                    type="text"
                    value={currentEvent.id}
                    onChange={(e) => updateCurrentEvent((ev) => ({ ...ev, id: e.target.value }))}
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 font-mono text-xs text-amber-300"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-[11px] text-slate-400">Тип події</label>
                  <select
                    value={currentEvent.type}
                    onChange={(e) => updateCurrentEvent((ev) => ({ ...ev, type: e.target.value }))}
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
                  >
                    <option value="country_event">Подія країни (country_event)</option>
                    <option value="news_event">Газетна новина (news_event)</option>
                    <option value="state_event">Подія стейту (state_event)</option>
                    <option value="unit_leader_event">Подія генерала (unit_leader_event)</option>
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-[11px] text-slate-400">Картинка (GFX)</label>
                  <div className="flex items-center gap-1.5">
                    <GfxIcon name={currentEvent.picture} className="h-8 w-12 rounded border border-slate-700 bg-slate-950" />
                    <input
                      type="text"
                      value={currentEvent.picture}
                      onChange={(e) =>
                        updateCurrentEvent((ev) => ({ ...ev, picture: e.target.value }))
                      }
                      className="min-w-0 flex-1 rounded-lg border border-slate-700 bg-slate-950 px-2 py-1.5 font-mono text-[11px] text-slate-200"
                    />
                    <button
                      type="button"
                      onClick={() => setPicPickerOpen(true)}
                      className="rounded-lg bg-amber-500/15 p-1.5 text-amber-300 hover:bg-amber-500/25"
                      title="Галерея картинок подій"
                    >
                      <ImageIcon className="h-4 w-4" />
                    </button>
                  </div>
                </div>

                <div className="col-span-full flex flex-wrap gap-4 pt-1 text-xs text-slate-200">
                  <label className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={currentEvent.is_triggered_only}
                      onChange={(e) =>
                        updateCurrentEvent((ev) => ({
                          ...ev,
                          is_triggered_only: e.target.checked,
                        }))
                      }
                      className="rounded border-slate-700 bg-slate-950 text-amber-500"
                    />
                    Викликається лише вручну (is_triggered_only)
                  </label>
                  <label className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={currentEvent.hidden}
                      onChange={(e) =>
                        updateCurrentEvent((ev) => ({ ...ev, hidden: e.target.checked }))
                      }
                    />
                    Прихована подія (hidden)
                  </label>
                  <label className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={currentEvent.fire_only_once}
                      onChange={(e) =>
                        updateCurrentEvent((ev) => ({ ...ev, fire_only_once: e.target.checked }))
                      }
                    />
                    Лише 1 раз (fire_only_once)
                  </label>
                  <label className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={currentEvent.major}
                      onChange={(e) =>
                        updateCurrentEvent((ev) => ({ ...ev, major: e.target.checked }))
                      }
                    />
                    Важлива для світу (major)
                  </label>
                </div>
              </div>

              {/* Localisation */}
              {!currentEvent.hidden && (
                <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/60 p-4">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                    Текст події (Локалізація)
                  </h3>
                  <div>
                    <label className="mb-1 block text-[11px] text-slate-400">
                      Заголовок ({currentEvent.title})
                    </label>
                    <input
                      type="text"
                      value={currentEvent.locTitle}
                      onChange={(e) =>
                        updateCurrentEvent((ev) => ({ ...ev, locTitle: e.target.value }))
                      }
                      className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-[11px] text-slate-400">
                      Опис ({currentEvent.desc})
                    </label>
                    <textarea
                      rows={4}
                      value={currentEvent.locDesc}
                      onChange={(e) =>
                        updateCurrentEvent((ev) => ({ ...ev, locDesc: e.target.value }))
                      }
                      className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-200"
                    />
                  </div>
                </div>
              )}

              {/* Trigger & Immediate */}
              <ScriptBuilder
                title="Умова спрацювання (trigger)"
                mode="trigger"
                ast={currentEvent.trigger}
                onChange={(next) => updateCurrentEvent((ev) => ({ ...ev, trigger: next }))}
                modIndex={modIndex}
              />

              <ScriptBuilder
                title="Миттєвий ефект при появі події (immediate)"
                mode="effect"
                ast={currentEvent.immediate}
                onChange={(next) => updateCurrentEvent((ev) => ({ ...ev, immediate: next }))}
                modIndex={modIndex}
              />

              {/* Options */}
              {!currentEvent.hidden && (
                <div className="space-y-3">
                  <div className="flex items-center justify-between">
                    <h3 className="text-sm font-semibold text-white">
                      Варіанти відповідей ({currentEvent.options.length})
                    </h3>
                    <button
                      onClick={() => {
                        const letter = String.fromCharCode(97 + currentEvent.options.length);
                        updateCurrentEvent((ev) => ({
                          ...ev,
                          options: [
                            ...ev.options,
                            {
                              name: `${ev.id}.${letter}`,
                              locName: `Варіант ${letter.toUpperCase()}`,
                              ai_chance: {
                                type: 'block',
                                key: 'ai_chance',
                                op: '=',
                                children: [{ type: 'prop', key: 'factor', op: '=', value: '10' }],
                              },
                              effect: { type: 'block', key: 'effect', op: '=', children: [] },
                            },
                          ],
                        }));
                      }}
                      className="inline-flex items-center gap-1 rounded-lg bg-amber-500/15 px-3 py-1 text-xs font-medium text-amber-300 hover:bg-amber-500/25"
                    >
                      <Plus className="h-3.5 w-3.5" /> Додати кнопку вибору
                    </button>
                  </div>

                  {currentEvent.options.map((opt, oi) => (
                    <div
                      key={oi}
                      className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/70 p-4"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-1 flex-wrap items-center gap-2">
                          <input
                            type="text"
                            value={opt.locName}
                            onChange={(e) =>
                              updateCurrentEvent((ev) => ({
                                ...ev,
                                options: ev.options.map((o, i) =>
                                  i === oi ? { ...o, locName: e.target.value } : o
                                ),
                              }))
                            }
                            placeholder="Текст на кнопці..."
                            className="min-w-[220px] flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs font-medium text-white"
                          />
                          <input
                            type="text"
                            value={opt.name}
                            onChange={(e) =>
                              updateCurrentEvent((ev) => ({
                                ...ev,
                                options: ev.options.map((o, i) =>
                                  i === oi ? { ...o, name: e.target.value } : o
                                ),
                              }))
                            }
                            className="w-36 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 font-mono text-[11px] text-slate-400"
                          />
                        </div>
                        <button
                          onClick={() =>
                            updateCurrentEvent((ev) => ({
                              ...ev,
                              options: ev.options.filter((_, i) => i !== oi),
                            }))
                          }
                          className="rounded p-1 text-slate-500 hover:bg-rose-500/10 hover:text-rose-400"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>

                      <ScriptBuilder
                        title="Ефект при виборі"
                        mode="effect"
                        ast={opt.effect}
                        onChange={(next) =>
                          updateCurrentEvent((ev) => ({
                            ...ev,
                            options: ev.options.map((o, i) =>
                              i === oi ? { ...o, effect: next } : o
                            ),
                          }))
                        }
                        modIndex={modIndex}
                        compact
                      />
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      </div>
      <IconPickerModal
        open={picPickerOpen}
        onClose={() => setPicPickerOpen(false)}
        defaultPrefix="GFX_report_event"
        onSelect={(name) => updateCurrentEvent((ev) => ({ ...ev, picture: name }))}
      />
    </div>
  );
};
