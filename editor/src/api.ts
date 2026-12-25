import type {
  AstNode,
  CharacterFile,
  DecisionsPayload,
  EventFile,
  FocusFile,
  GitStatus,
  IdeaFile,
  ModIndex,
  OnActionFile,
  ScriptedFile,
  ValidationResult,
} from './types';

async function request<T>(url: string, options?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `HTTP ${res.status}`);
  }
  return res.json();
}

export const api = {
  getIndex: () => request<ModIndex>('/api/index'),

  parseClausewitz: (code: string) =>
    request<{ ast: AstNode }>('/api/clausewitz/parse', {
      method: 'POST',
      body: JSON.stringify({ code }),
    }),

  serializeClausewitz: (ast: AstNode) =>
    request<{ code: string }>('/api/clausewitz/serialize', {
      method: 'POST',
      body: JSON.stringify({ ast }),
    }),

  getFocuses: () => request<FocusFile[]>('/api/focuses'),
  saveFocuses: (file: string, trees: FocusFile['trees']) =>
    request<{ ok: boolean }>('/api/focuses/save', {
      method: 'POST',
      body: JSON.stringify({ file, trees }),
    }),

  getEvents: () => request<EventFile[]>('/api/events'),
  saveEvents: (file: string, namespaces: string[], events: EventFile['events']) =>
    request<{ ok: boolean }>('/api/events/save', {
      method: 'POST',
      body: JSON.stringify({ file, namespaces, events }),
    }),

  getDecisions: () => request<DecisionsPayload>('/api/decisions'),
  saveDecisionCategories: (file: string, categories: DecisionsPayload['categories'][0]['categories']) =>
    request<{ ok: boolean }>('/api/decisions/categories/save', {
      method: 'POST',
      body: JSON.stringify({ file, categories }),
    }),
  saveDecisions: (file: string, groups: DecisionsPayload['decisionFiles'][0]['groups']) =>
    request<{ ok: boolean }>('/api/decisions/save', {
      method: 'POST',
      body: JSON.stringify({ file, groups }),
    }),

  getIdeas: () => request<IdeaFile[]>('/api/ideas'),
  saveIdeas: (file: string, categories: IdeaFile['categories']) =>
    request<{ ok: boolean }>('/api/ideas/save', {
      method: 'POST',
      body: JSON.stringify({ file, categories }),
    }),

  getOnActions: () => request<OnActionFile[]>('/api/on_actions'),
  saveOnActions: (file: string, actions: OnActionFile['actions']) =>
    request<{ ok: boolean }>('/api/on_actions/save', {
      method: 'POST',
      body: JSON.stringify({ file, actions }),
    }),

  getScripted: (kind: 'scripted_triggers' | 'scripted_effects') =>
    request<ScriptedFile[]>(`/api/scripted/${kind}`),
  saveScripted: (kind: 'scripted_triggers' | 'scripted_effects', file: string, items: ScriptedFile['items']) =>
    request<{ ok: boolean }>(`/api/scripted/${kind}/save`, {
      method: 'POST',
      body: JSON.stringify({ file, items }),
    }),

  getLocalisation: (lang = 'english') =>
    request<{
      merged: Record<string, { value: string; version: string; file: string }>;
      byFile: Record<string, { language: string; entries: Record<string, { value: string; version: string }> }>;
    }>(`/api/localisation?lang=${encodeURIComponent(lang)}`),

  upsertLocalisation: (
    entries: Record<string, string | null>,
    file = 'localisation/english/editor_generated_l_english.yml',
    lang = 'english'
  ) =>
    request<{ ok: boolean; file: string }>('/api/localisation/upsert', {
      method: 'POST',
      body: JSON.stringify({ lang, file, entries }),
    }),

  validateMod: () => request<ValidationResult>('/api/validate'),

  getCharacters: () => request<CharacterFile[]>('/api/characters'),
  getCountryMeta: (tag: string) =>
    request<{ found: boolean; file: string | null; ruling_party: string; recruited: string[] }>(
      `/api/characters/country-meta/${encodeURIComponent(tag)}`
    ),
  saveCharacters: (
    file: string,
    characters: CharacterFile['characters'],
    historySync?: { tag: string; recruitedIds: string[]; removeIds: string[]; rulingParty?: string }
  ) =>
    request<{ ok: boolean }>('/api/characters/save', {
      method: 'POST',
      body: JSON.stringify({ file, characters, ...historySync }),
    }),

  getFlags: () => request<{ flags: string[] }>('/api/flags'),
  uploadFlag: (tag: string, dataUrl: string) =>
    request<{ ok: boolean; tag: string }>('/api/flags/upload', {
      method: 'POST',
      body: JSON.stringify({ tag, dataUrl }),
    }),
  deleteFlag: (tag: string) =>
    request<{ ok: boolean }>(`/api/flags/${encodeURIComponent(tag)}`, { method: 'DELETE' }),

  uploadPortrait: (payload: { tag: string; name: string; mode: 'large' | 'small'; dataUrl: string }) =>
    request<{ ok: boolean; spriteName: string; texturefile: string }>('/api/portraits/upload', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  deleteFile: (file: string) =>
    request<{ ok: boolean }>('/api/files', {
      method: 'DELETE',
      body: JSON.stringify({ file }),
    }),

  listIcons: (prefix = '', search = '', limit = 120) =>
    request<{ icons: { name: string; source: 'mod' | 'vanilla' }[] }>(
      `/api/assets/icons?prefix=${encodeURIComponent(prefix)}&search=${encodeURIComponent(search)}&limit=${limit}`
    ),

  getStateCentroids: (rebuild = false) =>
    request<{
      width: number;
      height: number;
      states: Record<string, { cx: number; cy: number; bbox: [number, number, number, number]; owner: string }>;
    }>(`/api/assets/state-centroids${rebuild ? '?rebuild=1' : ''}`),

  getAllModifiers: () =>
    request<{
      modifiers: { key: string; label: string; category: string; defaultValue: string }[];
    }>('/api/modifiers'),

  getGitStatus: () => request<GitStatus>('/api/git/status'),
  setupGit: (payload: { remoteUrl?: string; userName?: string; userEmail?: string; token?: string }) =>
    request<GitStatus>('/api/git/setup', { method: 'POST', body: JSON.stringify(payload) }),
  pullGit: () => request<GitStatus>('/api/git/pull', { method: 'POST' }),
  syncGit: (message?: string) =>
    request<GitStatus>('/api/git/sync', { method: 'POST', body: JSON.stringify({ message }) }),
  loginGit: () => request<GitStatus>('/api/git/login', { method: 'POST' }),
  resolveGit: (mode: 'reset_to_remote' | 'keep_mine') =>
    request<GitStatus>('/api/git/resolve', { method: 'POST', body: JSON.stringify({ mode }) }),
  setGitAutoSync: (enabled: boolean) =>
    request<{ autoSyncEnabled: boolean }>('/api/git/auto-sync', {
      method: 'POST',
      body: JSON.stringify({ enabled }),
    }),

  getStateDetails: (id: number) => request<import('./types').StateDetails>(`/api/states/${id}`),
  saveStateDetails: (id: number, payload: Record<string, unknown>) =>
    request<{ ok: boolean; file: string }>(`/api/states/${id}`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  getCountryHistory: (tag: string) =>
    request<{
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
    }>(`/api/country-history/${encodeURIComponent(tag)}`),
  saveCountryHistory: (tag: string, payload: Record<string, unknown>) =>
    request<{ ok: boolean; file: string }>(`/api/country-history/${encodeURIComponent(tag)}`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  getDynamicModifiers: () =>
    request<
      {
        file: string;
        items: {
          id: string;
          icon: string;
          enable: AstNode;
          modifiers: { key: string; value: string }[];
          locName: string;
        }[];
      }[]
    >('/api/dynamic_modifiers'),
  saveDynamicModifiers: (file: string, items: unknown[]) =>
    request<{ ok: boolean }>('/api/dynamic_modifiers/save', {
      method: 'POST',
      body: JSON.stringify({ file, items }),
    }),

  getOobFiles: () =>
    request<
      {
        file: string;
        tag: string;
        templates: {
          name: string;
          division_names_group: string;
          is_locked: boolean;
          priority: number;
          regiments: { type: string; x: number; y: number }[];
          support: { type: string; x: number; y: number }[];
          extraChildren?: AstNode[];
        }[];
        divisions: {
          name: string;
          location: number;
          division_template: string;
          start_experience_factor: number;
          start_equipment_factor: number;
          start_manpower_factor: number | null;
          extraChildren?: AstNode[];
        }[];
        extraBlocks?: AstNode[];
      }[]
    >('/api/oob'),
  saveOobFile: (file: string, payload: { templates: unknown[]; divisions: unknown[]; extraBlocks?: unknown[] }) =>
    request<{ ok: boolean }>('/api/oob/save', {
      method: 'POST',
      body: JSON.stringify({ file, ...payload }),
    }),

  getHoi4SyncStatus: () =>
    request<{
      enabled: boolean;
      mode: 'link' | 'copy';
      targetModDir: string;
      descriptorName: string;
      descriptorExists: boolean;
      targetDirExists: boolean;
      lastSyncAt: string | null;
      lastError: string | null;
    }>('/api/hoi4-sync/status'),
  updateHoi4SyncConfig: (patch: { enabled?: boolean; mode?: 'link' | 'copy'; targetModDir?: string }) =>
    request<{
      enabled: boolean;
      mode: 'link' | 'copy';
      targetModDir: string;
      descriptorName: string;
      descriptorExists: boolean;
      targetDirExists: boolean;
      lastSyncAt: string | null;
      lastError: string | null;
    }>('/api/hoi4-sync/config', { method: 'POST', body: JSON.stringify(patch) }),
  runHoi4Sync: () =>
    request<{
      enabled: boolean;
      mode: 'link' | 'copy';
      targetModDir: string;
      descriptorName: string;
      descriptorExists: boolean;
      targetDirExists: boolean;
      lastSyncAt: string | null;
      lastError: string | null;
    }>('/api/hoi4-sync/run', { method: 'POST' }),

  // Dev Tools Hub
  getHoi4Logs: (file = 'error.log', maxLines = 400) =>
    request<{
      found: boolean;
      path: string;
      fileName: string;
      updatedAt: string | null;
      totalLines: number;
      counts: { error: number; warning: number; map: number; script: number; loc: number; gfx: number };
      entries: {
        lineNumber: number;
        severity: 'error' | 'warning';
        category: string;
        text: string;
        file: string | null;
        fileLine: number | null;
      }[];
    }>(`/api/devtools/logs?file=${encodeURIComponent(file)}&maxLines=${maxLines}`),

  findUsages: (q: string) =>
    request<{
      query: string;
      total: number;
      matches: { file: string; line: number; preview: string }[];
    }>(`/api/devtools/usages?q=${encodeURIComponent(q)}`),

  safeRenameId: (oldId: string, newId: string, dryRun = true) =>
    request<{
      oldId: string;
      newId: string;
      dryRun: boolean;
      totalReplacements: number;
      affectedFiles: { file: string; count: number }[];
    }>('/api/devtools/rename', {
      method: 'POST',
      body: JSON.stringify({ oldId, newId, dryRun }),
    }),

  listDevScripts: () =>
    request<{
      tools: {
        id: string;
        name: string;
        description: string;
        script: string;
        category: string;
        available: boolean;
      }[];
    }>('/api/devtools/scripts'),

  runDevScript: (id: string) =>
    request<{
      ok: boolean;
      toolId: string;
      durationMs: number;
      stdout: string;
      stderr: string;
    }>(`/api/devtools/scripts/${encodeURIComponent(id)}/run`, { method: 'POST' }),
};
