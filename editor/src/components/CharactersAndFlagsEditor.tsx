import React, { useEffect, useMemo, useState } from 'react';
import {
  Users,
  Flag,
  Plus,
  Save,
  Trash2,
  Upload,
  CheckCircle2,
  Search,
  Crown,
  Briefcase,
  Swords,
} from 'lucide-react';
import type { CharacterData, CharacterFile, ModIndex } from '../types';
import { api } from '../api';
import { CountryFlag, CountrySelect, GfxIcon } from './UiHelpers';
import { CROP_SPECS, ImageCropperModal, type CropTargetSpec } from './ImageCropperModal';
import { useCtrlS, useStudio } from './StudioContext';

interface Props {
  modIndex: ModIndex | null;
  onRefreshIndex: () => void;
}

const ADVISOR_SLOTS = [
  { value: 'political_advisor', label: 'Політичний радник (political_advisor)' },
  { value: 'army_chief', label: 'Головнокомандувач армії (army_chief)' },
  { value: 'navy_chief', label: 'Головнокомандувач флоту (navy_chief)' },
  { value: 'air_chief', label: 'Головнокомандувач авіації (air_chief)' },
  { value: 'high_command', label: 'Вище командування (high_command)' },
  { value: 'theorist', label: 'Теоретик (theorist)' },
];

const LEADER_IDEOLOGIES = [
  'oligarchism',
  'conservatism',
  'liberalism',
  'socialism',
  'marxism',
  'leninism',
  'stalinism',
  'anarchist_communism',
  'nazism',
  'fascism_ideology',
  'falangism',
  'despotism',
  'moderatism',
  'centrism',
];

function fileToDataUrl(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
}

export const CharactersAndFlagsEditor: React.FC<Props> = ({ modIndex, onRefreshIndex }) => {
  const { notify, confirmDialog, promptDialog, setTabDirty } = useStudio();
  const [subTab, setSubTab] = useState<'characters' | 'flags'>('characters');

  // Characters state
  const [charFiles, setCharFiles] = useState<CharacterFile[]>([]);
  const [fileIdx, setFileIdx] = useState(0);
  const [charIdx, setCharIdx] = useState(0);
  const [saving, setSaving] = useState(false);
  const [status, setStatus] = useState<string | null>(null);
  const [portraitCacheBust, setPortraitCacheBust] = useState(0);
  const [countryMeta, setCountryMeta] = useState<{
    found: boolean;
    file: string | null;
    ruling_party: string;
    recruited: string[];
  } | null>(null);
  const [rulingParty, setRulingParty] = useState<string>('neutrality');
  const [recruitedSet, setRecruitedSet] = useState<Set<string>>(new Set());

  // Flags state
  const [modFlags, setModFlags] = useState<string[]>([]);
  const [flagSearch, setFlagSearch] = useState('');
  const [uploadTag, setUploadTag] = useState('HLS');
  const [flagBust, setFlagBust] = useState(0);

  // Interactive cropper state
  const [cropJob, setCropJob] = useState<{
    fileUrl: string;
    spec: CropTargetSpec;
    onConfirm: (croppedDataUrl: string) => Promise<void>;
  } | null>(null);

  useEffect(() => {
    api.getCharacters().then(setCharFiles);
    api.getFlags().then((r) => setModFlags(r.flags));
  }, []);

  const curFile = charFiles[fileIdx];
  const curChar = curFile?.characters[charIdx] || null;

  useEffect(() => {
    if (!curFile?.tag) return;
    api.getCountryMeta(curFile.tag).then((meta) => {
      setCountryMeta(meta);
      setRulingParty(meta.ruling_party || 'neutrality');
      setRecruitedSet(new Set(meta.recruited || []));
    });
  }, [curFile?.tag]);

  const updateCurChar = (updater: (c: CharacterData) => CharacterData) => {
    setCharFiles((prev) =>
      prev.map((f, fi) =>
        fi === fileIdx
          ? {
              ...f,
              characters: f.characters.map((c, ci) => (ci === charIdx ? updater(c) : c)),
            }
          : f
      )
    );
  };

  const addCharacterFile = async () => {
    const tag = await promptDialog({
      title: 'Новий файл персонажів',
      message: 'Введіть 3-літерний тег країни (напр. OTN, MLD):',
      defaultValue: 'OTN',
      pattern: /^[A-Za-z0-9]{3}$/,
      patternError: 'Потрібен рівно 3-символьний тег країни',
    });
    if (!tag) return;
    const clean = tag.trim().toUpperCase().slice(0, 3);
    const file = `common/characters/${clean}.txt`;
    setCharFiles((prev) => [...prev, { file, tag: clean, characters: [] }]);
    setFileIdx(charFiles.length);
    setCharIdx(0);
  };

  const addCharacter = () => {
    if (!curFile) return;
    const num = curFile.characters.length + 1;
    const id = `${curFile.tag}_character_${num}`;
    const nextChar: CharacterData = {
      id,
      nameKey: id,
      locName: `Новий персонаж #${num}`,
      locDesc: '',
      portraits: { civilianLarge: '', civilianSmall: '', armyLarge: '', armySmall: '' },
      country_leader: {
        enabled: false,
        ideology: 'oligarchism',
        desc: `${id}_desc`,
        expire: '1965.1.1.1',
        traits: [],
      },
      advisor: {
        enabled: true,
        slot: 'political_advisor',
        idea_token: `${id}_advisor`,
        cost: 150,
        traits: ['silent_workhorse'],
      },
      commander: {
        enabled: false,
        rank: 'corps_commander',
        skill: 2,
        attack_skill: 2,
        defense_skill: 2,
        planning_skill: 2,
        logistics_skill: 2,
        traits: [],
      },
    };
    setCharFiles((prev) =>
      prev.map((f, fi) =>
        fi === fileIdx ? { ...f, characters: [...f.characters, nextChar] } : f
      )
    );
    setCharIdx(curFile.characters.length);
  };

  const handleSaveCharacters = async () => {
    if (!curFile) return;
    setSaving(true);
    setStatus(null);
    try {
      const allIds = curFile.characters.map((c) => c.id);
      const recruitedIds = allIds.filter((id) => recruitedSet.has(id));
      const removeIds = allIds.filter((id) => !recruitedSet.has(id));
      await api.saveCharacters(curFile.file, curFile.characters, {
        tag: curFile.tag,
        recruitedIds,
        removeIds,
        rulingParty: countryMeta?.found ? rulingParty : undefined,
      });
      const locEntries: Record<string, string> = {};
      for (const c of curFile.characters) {
        if (c.locName) locEntries[c.nameKey || c.id] = c.locName;
        if (c.locDesc) locEntries[`${c.id}_desc`] = c.locDesc;
      }
      if (Object.keys(locEntries).length > 0) {
        await api.upsertLocalisation(
          locEntries,
          `localisation/english/${curFile.tag}_characters_l_english.yml`
        );
      }
      setStatus('Персонажів та локалізацію збережено!');
      setTabDirty('characters', false);
      notify('Персонажів та локалізацію збережено!', 'success');
      onRefreshIndex();
    } catch (e) {
      setStatus(`Помилка: ${String(e)}`);
      notify(`Помилка: ${String(e)}`, 'error');
    } finally {
      setSaving(false);
    }
  };

  useCtrlS(handleSaveCharacters, subTab === 'characters' && Boolean(curFile));

  const handlePortraitUpload = async (
    e: React.ChangeEvent<HTMLInputElement>,
    mode: 'large' | 'small'
  ) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file || !curChar || !curFile) return;
    const dataUrl = await fileToDataUrl(file);
    setCropJob({
      fileUrl: dataUrl,
      spec: mode === 'small' ? CROP_SPECS.portrait_small : CROP_SPECS.portrait_large,
      onConfirm: async (croppedDataUrl) => {
        setStatus('Конвертація портрету...');
        try {
          const res = await api.uploadPortrait({
            tag: curFile.tag,
            name: curChar.id.replace(new RegExp(`^${curFile.tag}_`, 'i'), ''),
            mode,
            dataUrl: croppedDataUrl,
          });
          updateCurChar((c) => ({
            ...c,
            portraits: {
              ...c.portraits,
              ...(mode === 'large'
                ? { civilianLarge: res.spriteName, armyLarge: res.spriteName }
                : { civilianSmall: res.spriteName, armySmall: res.spriteName }),
            },
          }));
          setPortraitCacheBust((v) => v + 1);
          setStatus(`Портрет збережено (${res.spriteName})!`);
        } catch (err) {
          setStatus(`Помилка: ${String(err)}`);
        }
      },
    });
  };

  const handleFlagUpload = async (e: React.ChangeEvent<HTMLInputElement>, tag: string) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file || !tag) return;
    const dataUrl = await fileToDataUrl(file);
    setCropJob({
      fileUrl: dataUrl,
      spec: CROP_SPECS.flag,
      onConfirm: async (croppedDataUrl) => {
        setStatus(`Генерація прапора ${tag} (82x52, 41x26, 10x7)...`);
        try {
          await api.uploadFlag(tag, croppedDataUrl);
          const list = await api.getFlags();
          setModFlags(list.flags);
          setFlagBust((v) => v + 1);
          setStatus(`Прапор ${tag} збережено у всіх 3 розмірах!`);
        } catch (err) {
          setStatus(`Помилка: ${String(err)}`);
        }
      },
    });
  };

  const filteredCountries = useMemo(() => {
    const q = flagSearch.toLowerCase();
    return (modIndex?.countries || []).filter(
      (c) => !q || c.tag.toLowerCase().includes(q) || c.name.toLowerCase().includes(q)
    );
  }, [modIndex, flagSearch]);

  return (
    <div className="flex h-full flex-col overflow-hidden">
      {/* Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 bg-slate-900/90 px-4 py-2.5">
        <div className="flex items-center gap-2">
          <button
            onClick={() => {
              setSubTab('characters');
              setStatus(null);
            }}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium ${
              subTab === 'characters'
                ? 'bg-amber-500 text-slate-950'
                : 'bg-slate-800 text-slate-300 hover:bg-slate-700'
            }`}
          >
            <Users className="h-3.5 w-3.5" /> Персонажі, Радники та Портрети
          </button>
          <button
            onClick={() => {
              setSubTab('flags');
              setStatus(null);
            }}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium ${
              subTab === 'flags'
                ? 'bg-amber-500 text-slate-950'
                : 'bg-slate-800 text-slate-300 hover:bg-slate-700'
            }`}
          >
            <Flag className="h-3.5 w-3.5" /> Прапори країн ({modFlags.length})
          </button>
        </div>

        <div className="flex items-center gap-3">
          {status && (
            <span className="inline-flex items-center gap-1 text-xs text-emerald-400">
              <CheckCircle2 className="h-3.5 w-3.5" /> {status}
            </span>
          )}
          {subTab === 'characters' && (
            <button
              onClick={handleSaveCharacters}
              disabled={saving || !curFile}
              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500"
            >
              <Save className="h-3.5 w-3.5" /> Зберегти
            </button>
          )}
        </div>
      </div>

      {/* CHARACTERS TAB */}
      {subTab === 'characters' && (
        <div className="flex flex-1 overflow-hidden">
          <div className="w-72 shrink-0 overflow-y-auto border-r border-slate-800 bg-slate-900/50 p-3">
            <div className="mb-2 flex items-center gap-1.5">
              {curFile && <CountryFlag tag={curFile.tag} size="md" />}
              <select
                value={fileIdx}
                onChange={(e) => {
                  setFileIdx(Number(e.target.value));
                  setCharIdx(0);
                }}
                className="min-w-0 flex-1 rounded-lg border border-slate-700 bg-slate-950 px-2 py-1.5 text-xs text-slate-100"
              >
                {charFiles.map((f, i) => (
                  <option key={f.file} value={i}>
                    [{f.tag}] {f.file} ({f.characters.length})
                  </option>
                ))}
              </select>
            </div>

            <div className="mb-3 flex gap-1.5">
              <button
                onClick={addCharacter}
                disabled={!curFile}
                className="flex flex-1 items-center justify-center gap-1 rounded-lg bg-amber-500 py-1.5 text-xs font-semibold text-slate-950 hover:bg-amber-400"
              >
                <Plus className="h-3.5 w-3.5" /> Персонаж
              </button>
              <button
                onClick={addCharacterFile}
                className="rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs text-slate-200 hover:bg-slate-700"
              >
                + Країна
              </button>
            </div>

            <div className="space-y-1.5">
              {curFile?.characters.map((c, idx) => (
                <button
                  key={`${c.id}-${idx}`}
                  onClick={() => setCharIdx(idx)}
                  className={`flex w-full items-center gap-2.5 rounded-lg border p-2 text-left transition ${
                    idx === charIdx
                      ? 'border-amber-500/60 bg-amber-500/10'
                      : 'border-slate-800 bg-slate-950/60 hover:border-slate-700'
                  }`}
                >
                  <GfxIcon
                    name={c.portraits.civilianLarge || c.portraits.armyLarge}
                    className="h-11 w-9 rounded object-cover"
                  />
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-xs font-semibold text-white">
                      {c.locName || c.id}
                    </div>
                    <div className="mt-0.5 flex flex-wrap gap-1">
                      {c.country_leader.enabled && (
                        <span className="rounded bg-amber-500/20 px-1 py-0.2 text-[9px] text-amber-300">
                          Лідер
                        </span>
                      )}
                      {c.advisor.enabled && (
                        <span className="rounded bg-sky-500/20 px-1 py-0.2 text-[9px] text-sky-300">
                          Радник
                        </span>
                      )}
                      {c.commander.enabled && (
                        <span className="rounded bg-emerald-500/20 px-1 py-0.2 text-[9px] text-emerald-300">
                          Генерал
                        </span>
                      )}
                    </div>
                  </div>
                </button>
              ))}
            </div>
          </div>

          <div className="flex-1 overflow-y-auto p-6">
            {!curChar ? (
              <div className="text-sm text-slate-500">Оберіть або створіть персонажа.</div>
            ) : (
              <div className="mx-auto max-w-4xl space-y-5">
                {/* Portrait & Identity */}
                <div className="flex flex-wrap items-start gap-5 rounded-xl border border-slate-800 bg-slate-900/60 p-4">
                  <div className="flex flex-col items-center gap-2">
                    <div className="overflow-hidden rounded-xl border border-slate-700 bg-slate-950 p-1">
                      <GfxIcon
                        key={portraitCacheBust}
                        name={curChar.portraits.civilianLarge || curChar.portraits.armyLarge}
                        className="h-40 w-30 rounded-lg object-cover"
                      />
                    </div>
                    <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg bg-amber-500/15 px-3 py-1.5 text-[11px] font-medium text-amber-300 hover:bg-amber-500/25">
                      <Upload className="h-3.5 w-3.5" /> Завантажити портрет
                      <input
                        type="file"
                        accept="image/*"
                        className="hidden"
                        onChange={(e) => handlePortraitUpload(e, 'large')}
                      />
                    </label>
                    <label className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1 text-[10px] text-slate-300 hover:bg-slate-700">
                      <Upload className="h-3 w-3" /> Іконка радника (65×67)
                      <input
                        type="file"
                        accept="image/*"
                        className="hidden"
                        onChange={(e) => handlePortraitUpload(e, 'small')}
                      />
                    </label>
                  </div>

                  <div className="min-w-[260px] flex-1 space-y-3">
                    <div className="flex items-center justify-between">
                      <h2 className="text-base font-bold text-white">{curChar.locName || curChar.id}</h2>
                      <button
                        onClick={() => {
                          setCharFiles((prev) =>
                            prev.map((f, fi) =>
                              fi === fileIdx
                                ? { ...f, characters: f.characters.filter((_, i) => i !== charIdx) }
                                : f
                            )
                          );
                          setCharIdx(0);
                        }}
                        className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs text-rose-400 hover:bg-rose-500/10"
                      >
                        <Trash2 className="h-3.5 w-3.5" /> Видалити
                      </button>
                    </div>

                    <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                      <div>
                        <label className="mb-1 block text-[11px] text-slate-400">Ім’я у грі</label>
                        <input
                          type="text"
                          value={curChar.locName}
                          onChange={(e) => updateCurChar((c) => ({ ...c, locName: e.target.value }))}
                          className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white"
                        />
                      </div>
                      <div>
                        <label className="mb-1 block text-[11px] text-slate-400">Технічний ID</label>
                        <input
                          type="text"
                          value={curChar.id}
                          onChange={(e) =>
                            updateCurChar((c) => ({ ...c, id: e.target.value, nameKey: e.target.value }))
                          }
                          className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 font-mono text-xs text-amber-300"
                        />
                      </div>
                      <div className="sm:col-span-2">
                        <label className="mb-1 block text-[11px] text-slate-400">Біографія / Опис</label>
                        <textarea
                          rows={2}
                          value={curChar.locDesc}
                          onChange={(e) => updateCurChar((c) => ({ ...c, locDesc: e.target.value }))}
                          className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-slate-200"
                        />
                      </div>
                    </div>
                  </div>
                </div>

                {/* Role 1: Country Leader */}
                <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <label className="flex items-center gap-2 text-sm font-semibold text-white">
                      <input
                        type="checkbox"
                        checked={curChar.country_leader.enabled}
                        onChange={(e) => {
                          const enabled = e.target.checked;
                          updateCurChar((c) => ({
                            ...c,
                            country_leader: { ...c.country_leader, enabled },
                          }));
                          if (enabled) {
                            setRecruitedSet((prev) => new Set(prev).add(curChar.id));
                          }
                        }}
                      />
                      <Crown className="h-4 w-4 text-amber-400" /> Лідер країни (country_leader)
                    </label>

                    {countryMeta?.found && (
                      <label className="flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 text-[11px] text-emerald-300">
                        <input
                          type="checkbox"
                          checked={recruitedSet.has(curChar.id)}
                          onChange={(e) => {
                            const next = new Set(recruitedSet);
                            if (e.target.checked) next.add(curChar.id);
                            else next.delete(curChar.id);
                            setRecruitedSet(next);
                          }}
                        />
                        Найняти на старті (recruit_character)
                      </label>
                    )}
                  </div>

                  {curChar.country_leader.enabled && (
                    <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-4">
                      <div>
                        <label className="mb-1 block text-[11px] text-slate-400">Під-ідеологія лідера</label>
                        <select
                          value={curChar.country_leader.ideology}
                          onChange={(e) =>
                            updateCurChar((c) => ({
                              ...c,
                              country_leader: { ...c.country_leader, ideology: e.target.value },
                            }))
                          }
                          className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
                        >
                          {LEADER_IDEOLOGIES.map((idg) => (
                            <option key={idg} value={idg}>
                              {idg}
                            </option>
                          ))}
                        </select>
                      </div>
                      {countryMeta?.found && (
                        <div>
                          <label className="mb-1 block text-[11px] text-slate-400">
                            Стартова партія ({curFile?.tag})
                          </label>
                          <select
                            value={rulingParty}
                            onChange={(e) => setRulingParty(e.target.value)}
                            className="w-full rounded-lg border border-amber-500/40 bg-slate-950 px-2.5 py-1.5 text-xs text-amber-200"
                          >
                            <option value="neutrality">neutrality (Нейтралітет)</option>
                            <option value="democratic">democratic (Демократія)</option>
                            <option value="communism">communism (Комунізм)</option>
                            <option value="fascism">fascism (Фашизм)</option>
                          </select>
                        </div>
                      )}
                      <div>
                        <label className="mb-1 block text-[11px] text-slate-400">Дата завершення</label>
                        <input
                          type="text"
                          value={curChar.country_leader.expire}
                          onChange={(e) =>
                            updateCurChar((c) => ({
                              ...c,
                              country_leader: { ...c.country_leader, expire: e.target.value },
                            }))
                          }
                          className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 font-mono text-xs text-white"
                        />
                      </div>
                      <div>
                        <label className="mb-1 block text-[11px] text-slate-400">
                          Риси / Traits (через кому)
                        </label>
                        <input
                          type="text"
                          value={curChar.country_leader.traits.join(', ')}
                          onChange={(e) =>
                            updateCurChar((c) => ({
                              ...c,
                              country_leader: {
                                ...c.country_leader,
                                traits: e.target.value
                                  .split(',')
                                  .map((s) => s.trim())
                                  .filter(Boolean),
                              },
                            }))
                          }
                          placeholder="dictator, popular_figurehead"
                          className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 font-mono text-xs text-amber-200"
                        />
                      </div>
                    </div>
                  )}
                </div>

                {/* Role 2: Political / Military Advisor */}
                <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
                  <label className="flex items-center gap-2 text-sm font-semibold text-white">
                    <input
                      type="checkbox"
                      checked={curChar.advisor.enabled}
                      onChange={(e) =>
                        updateCurChar((c) => ({
                          ...c,
                          advisor: { ...c.advisor, enabled: e.target.checked },
                        }))
                      }
                    />
                    <Briefcase className="h-4 w-4 text-sky-400" /> Радник / Міністр (advisor)
                  </label>
                  {curChar.advisor.enabled && (
                    <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
                      <div>
                        <label className="mb-1 block text-[11px] text-slate-400">Слот радника</label>
                        <select
                          value={curChar.advisor.slot}
                          onChange={(e) =>
                            updateCurChar((c) => ({
                              ...c,
                              advisor: { ...c.advisor, slot: e.target.value },
                            }))
                          }
                          className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
                        >
                          {ADVISOR_SLOTS.map((s) => (
                            <option key={s.value} value={s.value}>
                              {s.label}
                            </option>
                          ))}
                        </select>
                      </div>
                      <div>
                        <label className="mb-1 block text-[11px] text-slate-400">Вартість (PP)</label>
                        <input
                          type="number"
                          value={curChar.advisor.cost}
                          onChange={(e) =>
                            updateCurChar((c) => ({
                              ...c,
                              advisor: { ...c.advisor, cost: Number(e.target.value) || 150 },
                            }))
                          }
                          className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
                        />
                      </div>
                      <div>
                        <label className="mb-1 block text-[11px] text-slate-400">
                          Риси радника (через кому)
                        </label>
                        <input
                          type="text"
                          value={curChar.advisor.traits.join(', ')}
                          onChange={(e) =>
                            updateCurChar((c) => ({
                              ...c,
                              advisor: {
                                ...c.advisor,
                                traits: e.target.value
                                  .split(',')
                                  .map((s) => s.trim())
                                  .filter(Boolean),
                              },
                            }))
                          }
                          placeholder="silent_workhorse, captain_of_industry"
                          className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 font-mono text-xs text-amber-200"
                        />
                      </div>
                    </div>
                  )}
                </div>

                {/* Role 3: General / Field Marshal */}
                <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
                  <label className="flex items-center gap-2 text-sm font-semibold text-white">
                    <input
                      type="checkbox"
                      checked={curChar.commander.enabled}
                      onChange={(e) =>
                        updateCurChar((c) => ({
                          ...c,
                          commander: { ...c.commander, enabled: e.target.checked },
                        }))
                      }
                    />
                    <Swords className="h-4 w-4 text-emerald-400" /> Генерал / Фельдмаршал
                  </label>
                  {curChar.commander.enabled && (
                    <div className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-6">
                      <div className="col-span-2">
                        <label className="mb-1 block text-[11px] text-slate-400">Звання</label>
                        <select
                          value={curChar.commander.rank}
                          onChange={(e) =>
                            updateCurChar((c) => ({
                              ...c,
                              commander: {
                                ...c.commander,
                                rank: e.target.value as 'corps_commander' | 'field_marshal',
                              },
                            }))
                          }
                          className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2 py-1.5 text-xs text-white"
                        >
                          <option value="corps_commander">Генерал (corps_commander)</option>
                          <option value="field_marshal">Фельдмаршал (field_marshal)</option>
                        </select>
                      </div>
                      {(
                        [
                          ['skill', 'Рівень'],
                          ['attack_skill', 'Атака'],
                          ['defense_skill', 'Захист'],
                          ['planning_skill', 'План.'],
                        ] as const
                      ).map(([k, lbl]) => (
                        <div key={k}>
                          <label className="mb-1 block text-[11px] text-slate-400">{lbl}</label>
                          <input
                            type="number"
                            min={1}
                            max={10}
                            value={curChar.commander[k]}
                            onChange={(e) =>
                              updateCurChar((c) => ({
                                ...c,
                                commander: { ...c.commander, [k]: Number(e.target.value) || 1 },
                              }))
                            }
                            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2 py-1.5 text-xs text-white"
                          />
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* FLAGS MANAGER TAB */}
      {subTab === 'flags' && (
        <div className="flex flex-1 flex-col overflow-hidden p-5">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-900/70 p-4">
            <div className="flex flex-wrap items-center gap-2">
              <div className="relative">
                <Search className="absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-500" />
                <input
                  type="text"
                  value={flagSearch}
                  onChange={(e) => setFlagSearch(e.target.value)}
                  placeholder="Пошук країни..."
                  className="rounded-lg border border-slate-700 bg-slate-950 py-1.5 pl-8 pr-3 text-xs text-white"
                />
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <CountrySelect
                value={uploadTag}
                onChange={setUploadTag}
                countries={modIndex?.countries || []}
                className="w-56"
              />
              <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg bg-amber-500 px-3.5 py-1.5 text-xs font-semibold text-slate-950 hover:bg-amber-400">
                <Upload className="h-3.5 w-3.5" /> Завантажити прапор для {uploadTag}
                <input
                  type="file"
                  accept="image/*"
                  className="hidden"
                  onChange={(e) => handleFlagUpload(e, uploadTag)}
                />
              </label>
            </div>
          </div>

          <div className="flex-1 overflow-y-auto">
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5">
              {filteredCountries.map((c) => {
                const hasCustom = modFlags.includes(c.tag);
                return (
                  <div
                    key={`${c.tag}-${flagBust}`}
                    className="flex flex-col items-center rounded-xl border border-slate-800 bg-slate-900/60 p-3 text-center"
                  >
                    <img
                      src={`/api/assets/flag/${c.tag}?v=${flagBust}`}
                      alt={c.tag}
                      className="h-12 w-20 rounded border border-slate-700 object-cover shadow"
                    />
                    <div className="mt-2 font-mono text-xs font-bold text-amber-300">{c.tag}</div>
                    <div className="line-clamp-1 text-[11px] text-slate-300">{c.name}</div>
                    <div className="mt-2 flex items-center gap-1.5">
                      <label className="cursor-pointer rounded bg-slate-800 px-2 py-1 text-[10px] text-slate-200 hover:bg-slate-700">
                        Замінити
                        <input
                          type="file"
                          accept="image/*"
                          className="hidden"
                          onChange={(e) => handleFlagUpload(e, c.tag)}
                        />
                      </label>
                      {hasCustom && (
                        <button
                          onClick={async () => {
                            const ok = await confirmDialog({
                              title: `Видалити прапор ${c.tag}?`,
                              message: 'Буде видалено всі 3 розміри прапора з gfx/flags/.',
                              confirmLabel: 'Видалити',
                              danger: true,
                            });
                            if (!ok) return;
                            await api.deleteFlag(c.tag);
                            setModFlags((prev) => prev.filter((x) => x !== c.tag));
                            setFlagBust((v) => v + 1);
                            notify(`Прапор ${c.tag} видалено`, 'info');
                          }}
                          className="rounded bg-rose-500/15 px-2 py-1 text-[10px] text-rose-300 hover:bg-rose-500/25"
                        >
                          Видалити
                        </button>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      )}

      {cropJob && (
        <ImageCropperModal
          open={Boolean(cropJob)}
          fileUrl={cropJob.fileUrl}
          spec={cropJob.spec}
          onClose={() => setCropJob(null)}
          onConfirm={cropJob.onConfirm}
        />
      )}
    </div>
  );
};
