import fs from 'fs';
import path from 'path';
import {
  parseClausewitz,
  serializeClausewitz,
  stripBom,
  getProp,
  getProps,
  getBlock,
  getBlocks,
} from './clausewitz.js';

export const MOD_ROOT = path.resolve(process.cwd(), '..', 'mod');

export function resolveModPath(relFile) {
  const norm = String(relFile || '').replace(/\\/g, '/').replace(/^\/+/, '');
  if (!norm || norm.includes('\0')) {
    throw new Error('Invalid mod file path');
  }
  const full = path.resolve(MOD_ROOT, norm);
  if (full !== MOD_ROOT && !full.startsWith(MOD_ROOT + path.sep)) {
    throw new Error(`Path traversal rejected: ${relFile}`);
  }
  return full;
}

const astFileCache = new Map();
function parseFileCached(filePath) {
  const stat = fs.statSync(filePath);
  const cached = astFileCache.get(filePath);
  if (cached && cached.mtimeMs === stat.mtimeMs && cached.size === stat.size) {
    return cached.ast;
  }
  const ast = parseClausewitz(fs.readFileSync(filePath, 'utf8'));
  astFileCache.set(filePath, { mtimeMs: stat.mtimeMs, size: stat.size, ast });
  return ast;
}

function ensureDir(dirPath) {
  if (!fs.existsSync(dirPath)) {
    fs.mkdirSync(dirPath, { recursive: true });
  }
}

function listTxtFiles(dirPath) {
  if (!fs.existsSync(dirPath)) return [];
  return fs
    .readdirSync(dirPath, { withFileTypes: true })
    .filter((d) => d.isFile() && d.name.endsWith('.txt'))
    .map((d) => path.join(dirPath, d.name))
    .sort();
}

function listYmlFiles(dirPath) {
  if (!fs.existsSync(dirPath)) return [];
  const results = [];
  for (const entry of fs.readdirSync(dirPath, { withFileTypes: true })) {
    const full = path.join(dirPath, entry.name);
    if (entry.isDirectory()) {
      results.push(...listYmlFiles(full));
    } else if (entry.isFile() && entry.name.endsWith('.yml')) {
      results.push(full);
    }
  }
  return results.sort();
}

export function parseLocalisationFile(filePath) {
  const raw = stripBom(fs.readFileSync(filePath, 'utf8'));
  const lines = raw.split(/\r?\n/);
  let language = 'l_english';
  const entries = {};

  for (const line of lines) {
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith('#')) continue;
    if (/^l_[a-z_]+:$/.test(trimmed)) {
      language = trimmed.slice(0, -1);
      continue;
    }
    const match = trimmed.match(/^([A-Za-z0-9_.\-]+):(\d*)\s+"((?:[^"\\]|\\.)*)"(?:\s*#.*)?$/);
    if (match) {
      const [, key, version, text] = match;
      entries[key] = {
        value: text.replace(/\\n/g, '\n').replace(/\\"/g, '"'),
        version: version || '0',
      };
    }
  }

  return { language, entries };
}

export function writeLocalisationFile(filePath, language, entries) {
  ensureDir(path.dirname(filePath));
  const lines = [`${language}:`];
  for (const [key, item] of Object.entries(entries)) {
    const val = typeof item === 'string' ? item : item.value ?? '';
    const ver = typeof item === 'object' && item.version !== undefined ? item.version : '0';
    const escaped = String(val).replace(/"/g, '\\"').replace(/\r?\n/g, '\\n');
    lines.push(` ${key}:${ver} "${escaped}"`);
  }
  const content = '\ufeff' + lines.join('\n') + '\n';
  fs.writeFileSync(filePath, content, 'utf8');
}

export function loadAllLocalisation(lang = 'english') {
  const dir = path.join(MOD_ROOT, 'localisation', lang);
  const files = listYmlFiles(dir);
  const merged = {};
  const byFile = {};

  for (const f of files) {
    const rel = path.relative(MOD_ROOT, f).replace(/\\/g, '/');
    const parsed = parseLocalisationFile(f);
    byFile[rel] = parsed;
    for (const [k, v] of Object.entries(parsed.entries)) {
      merged[k] = { ...v, file: rel };
    }
  }
  return { merged, byFile };
}

export function getModIndex() {
  const loc = loadAllLocalisation('english');

  // 1. Country tags
  const countries = [];
  for (const f of listTxtFiles(path.join(MOD_ROOT, 'common', 'country_tags'))) {
    const ast = parseClausewitz(fs.readFileSync(f, 'utf8'));
    for (const node of ast.children) {
      if (node.type === 'prop' && /^[A-Z0-9]{3}$/.test(node.key)) {
        countries.push({
          tag: node.key,
          file: String(node.value),
          name: loc.merged[node.key]?.value || loc.merged[`${node.key}_neutral`]?.value || node.key,
        });
      }
    }
  }

  // 2. States (with owner, manpower, cores, claims, category, resources, buildings, VPs)
  const states = [];
  for (const f of listTxtFiles(path.join(MOD_ROOT, 'history', 'states'))) {
    const ast = parseClausewitz(fs.readFileSync(f, 'utf8'));
    const st = getBlock(ast, 'state');
    if (st) {
      const id = getProp(st, 'id');
      const nameKey = getProp(st, 'name');
      const manpower = Number(getProp(st, 'manpower') ?? 0);
      const category = getProp(st, 'state_category') || 'rural';
      const impassable = getProp(st, 'impassable') === 'yes';
      const localSupplies = Number(getProp(st, 'local_supplies') ?? 0);
      const resBlock = getBlock(st, 'resources');
      const resources = {};
      for (const r of ['steel', 'oil', 'aluminium', 'rubber', 'tungsten', 'chromium', 'coal']) {
        const val = Number(getProp(resBlock, r) ?? 0);
        if (val > 0) resources[r] = val;
      }
      const hist = getBlock(st, 'history');
      const owner = getProp(hist, 'owner') || '';
      const controller = getProp(hist, 'controller') || '';
      const demilitarized = getProp(hist, 'set_demilitarized_zone') === 'yes';
      const cores = getProps(hist, 'add_core_of');
      const claims = getProps(hist, 'add_claim_by');
      const bld = getBlock(hist, 'buildings');
      const buildings = {};
      for (const b of [
        'infrastructure',
        'industrial_complex',
        'arms_factory',
        'dockyard',
        'air_base',
        'anti_air_building',
        'radar_station',
        'synthetic_refinery',
        'fuel_silo',
        'rocket_site',
        'nuclear_reactor',
      ]) {
        const val = Number(getProp(bld, b) ?? 0);
        if (val > 0) buildings[b] = val;
      }
      let victoryPointsTotal = 0;
      for (const vpBlock of getBlocks(hist, 'victory_points')) {
        const vals = (vpBlock.children || []).filter((c) => c.type === 'value').map((c) => Number(c.value));
        if (vals.length >= 2 && Number.isFinite(vals[1])) victoryPointsTotal += vals[1];
      }
      const provs = getBlock(st, 'provinces');
      const provinceIds = (provs?.children || []).filter((c) => c.type === 'value').map((c) => Number(c.value));
      states.push({
        id: Number(id),
        key: nameKey,
        name: loc.merged[nameKey]?.value || path.basename(f, '.txt').replace(/^\d+-/, '').replace(/_/g, ' ') || `State ${id}`,
        owner,
        controller,
        manpower,
        category,
        impassable,
        demilitarized,
        localSupplies,
        cores,
        claims,
        resources,
        buildings,
        victoryPointsTotal,
        provincesCount: provinceIds.length,
        provinces: provinceIds,
        file: path.relative(MOD_ROOT, f),
      });
    }
  }
  states.sort((a, b) => a.id - b.id);

  // 3. Characters
  const characters = [];
  for (const f of listTxtFiles(path.join(MOD_ROOT, 'common', 'characters'))) {
    const ast = parseClausewitz(fs.readFileSync(f, 'utf8'));
    const charsBlock = getBlock(ast, 'characters');
    if (charsBlock) {
      for (const node of charsBlock.children) {
        if (node.type === 'block' && node.key) {
          const nameKey = getProp(node, 'name');
          characters.push({
            id: node.key,
            name: loc.merged[nameKey]?.value || loc.merged[node.key]?.value || node.key,
            file: path.relative(MOD_ROOT, f),
          });
        }
      }
    }
  }

  // 4. Ideas
  const ideas = [];
  for (const f of listTxtFiles(path.join(MOD_ROOT, 'common', 'ideas'))) {
    const ast = parseClausewitz(fs.readFileSync(f, 'utf8'));
    const ideasBlock = getBlock(ast, 'ideas');
    if (ideasBlock) {
      for (const cat of ideasBlock.children) {
        if (cat.type === 'block' && cat.key) {
          for (const idea of cat.children) {
            if (idea.type === 'block' && idea.key) {
              ideas.push({
                id: idea.key,
                category: cat.key,
                picture: getProp(idea, 'picture') || '',
                name: loc.merged[idea.key]?.value || idea.key,
                file: path.relative(MOD_ROOT, f),
              });
            }
          }
        }
      }
    }
  }

  // 5. GFX Sprites
  const sprites = [];
  const interfaceDir = path.join(MOD_ROOT, 'interface');
  if (fs.existsSync(interfaceDir)) {
    for (const entry of fs.readdirSync(interfaceDir)) {
      if (!entry.endsWith('.gfx')) continue;
      const ast = parseClausewitz(fs.readFileSync(path.join(interfaceDir, entry), 'utf8'));
      const spriteTypes = getBlock(ast, 'spriteTypes');
      if (spriteTypes) {
        for (const s of spriteTypes.children) {
          if (s.type === 'block' && (s.key === 'spriteType' || s.key === 'SpriteType')) {
            const name = getProp(s, 'name');
            const texturefile = getProp(s, 'texturefile');
            if (name) sprites.push({ name, texturefile, file: entry });
          }
        }
      }
    }
  }

  // 6. Focuses & Events quick index
  const focuses = [];
  for (const f of listTxtFiles(path.join(MOD_ROOT, 'common', 'national_focus'))) {
    const ast = parseClausewitz(fs.readFileSync(f, 'utf8'));
    for (const ft of getBlocks(ast, 'focus_tree')) {
      for (const foc of getBlocks(ft, 'focus')) {
        const id = getProp(foc, 'id');
        if (id) focuses.push({ id, name: loc.merged[id]?.value || id, treeId: getProp(ft, 'id') });
      }
    }
    for (const sf of getBlocks(ast, 'shared_focus')) {
      const id = getProp(sf, 'id');
      if (id) focuses.push({ id, name: loc.merged[id]?.value || id, treeId: 'shared_focus' });
    }
  }

  const events = [];
  for (const f of listTxtFiles(path.join(MOD_ROOT, 'events'))) {
    const ast = parseClausewitz(fs.readFileSync(f, 'utf8'));
    for (const node of ast.children) {
      if (node.type === 'block' && node.key?.endsWith('_event')) {
        const id = getProp(node, 'id');
        const title = getProp(node, 'title');
        if (id) {
          events.push({
            id,
            type: node.key,
            name: loc.merged[title]?.value || title || id,
          });
        }
      }
    }
  }

  return {
    modRoot: MOD_ROOT,
    countries,
    states,
    characters,
    ideas,
    sprites,
    focuses,
    events,
    localisationCount: Object.keys(loc.merged).length,
  };
}

// ============================================================================
// FOCUS TREES
// ============================================================================
const KNOWN_FOCUS_KEYS = new Set([
  'id', 'icon', 'x', 'y', 'relative_position_id', 'cost',
  'prerequisite', 'mutually_exclusive', 'available_if_capitulated',
  'cancel_if_invalid', 'continue_if_invalid', 'search_filters',
  'available', 'bypass', 'select_effect', 'completion_reward', 'ai_will_do',
]);

function parseFocusBlock(foc, loc) {
  const fid = getProp(foc, 'id') || '';
  const prerequisites = getBlocks(foc, 'prerequisite').map((p) => getProps(p, 'focus'));
  const mutuallyExclusive = getBlocks(foc, 'mutually_exclusive').flatMap((m) =>
    getProps(m, 'focus')
  );
  const sfBlock = getBlock(foc, 'search_filters');
  const search_filters = (sfBlock?.children || [])
    .filter((c) => c.type === 'value')
    .map((c) => String(c.value));
  const extraChildren = (foc.children || []).filter(
    (c) => c.type !== 'comment' && c.key && !KNOWN_FOCUS_KEYS.has(c.key)
  );
  return {
    id: fid,
    icon: getProp(foc, 'icon') || 'GFX_goal_generic_construct_civ_factory',
    x: Number(getProp(foc, 'x') ?? 0),
    y: Number(getProp(foc, 'y') ?? 0),
    relative_position_id: getProp(foc, 'relative_position_id') || '',
    cost: Number(getProp(foc, 'cost') ?? 10),
    prerequisites,
    mutually_exclusive: mutuallyExclusive,
    search_filters,
    available_if_capitulated: getProp(foc, 'available_if_capitulated') === 'yes',
    cancel_if_invalid: getProp(foc, 'cancel_if_invalid') !== 'no',
    continue_if_invalid: getProp(foc, 'continue_if_invalid') === 'yes',
    available: getBlock(foc, 'available') || { type: 'block', key: 'available', op: '=', children: [] },
    bypass: getBlock(foc, 'bypass') || { type: 'block', key: 'bypass', op: '=', children: [] },
    select_effect: getBlock(foc, 'select_effect') || { type: 'block', key: 'select_effect', op: '=', children: [] },
    completion_reward: getBlock(foc, 'completion_reward') || { type: 'block', key: 'completion_reward', op: '=', children: [] },
    ai_will_do: getBlock(foc, 'ai_will_do') || {
      type: 'block',
      key: 'ai_will_do',
      op: '=',
      children: [{ type: 'prop', key: 'factor', op: '=', value: '1' }],
    },
    extraChildren,
    locName: loc[fid]?.value || '',
    locDesc: loc[`${fid}_desc`]?.value || '',
  };
}

function serializeFocusBlock(foc, blockKey = 'focus') {
  const fChildren = [
    { type: 'prop', key: 'id', op: '=', value: foc.id },
    { type: 'prop', key: 'icon', op: '=', value: foc.icon || 'GFX_goal_unknown' },
    { type: 'prop', key: 'x', op: '=', value: String(foc.x ?? 0) },
    { type: 'prop', key: 'y', op: '=', value: String(foc.y ?? 0) },
  ];
  if (foc.relative_position_id) {
    fChildren.push({
      type: 'prop',
      key: 'relative_position_id',
      op: '=',
      value: foc.relative_position_id,
    });
  }
  fChildren.push({ type: 'prop', key: 'cost', op: '=', value: String(foc.cost ?? 10) });

  for (const group of foc.prerequisites || []) {
    if (group.length > 0) {
      fChildren.push({
        type: 'block',
        key: 'prerequisite',
        op: '=',
        children: group.map((pid) => ({ type: 'prop', key: 'focus', op: '=', value: pid })),
      });
    }
  }
  if ((foc.mutually_exclusive || []).length > 0) {
    fChildren.push({
      type: 'block',
      key: 'mutually_exclusive',
      op: '=',
      children: foc.mutually_exclusive.map((mid) => ({
        type: 'prop',
        key: 'focus',
        op: '=',
        value: mid,
      })),
    });
  }
  if (foc.available_if_capitulated) {
    fChildren.push({ type: 'prop', key: 'available_if_capitulated', op: '=', value: 'yes' });
  }
  if (foc.cancel_if_invalid === false) {
    fChildren.push({ type: 'prop', key: 'cancel_if_invalid', op: '=', value: 'no' });
  }
  if (foc.continue_if_invalid) {
    fChildren.push({ type: 'prop', key: 'continue_if_invalid', op: '=', value: 'yes' });
  }
  if ((foc.search_filters || []).length > 0) {
    fChildren.push({
      type: 'block',
      key: 'search_filters',
      op: '=',
      children: foc.search_filters.map((sf) => ({ type: 'value', value: sf })),
    });
  }
  if (foc.available?.children?.length > 0) {
    fChildren.push({ ...foc.available, key: 'available', op: '=' });
  }
  if (foc.bypass?.children?.length > 0) {
    fChildren.push({ ...foc.bypass, key: 'bypass', op: '=' });
  }
  if (foc.select_effect?.children?.length > 0) {
    fChildren.push({ ...foc.select_effect, key: 'select_effect', op: '=' });
  }
  if (foc.ai_will_do?.children?.length > 0) {
    fChildren.push({ ...foc.ai_will_do, key: 'ai_will_do', op: '=' });
  }
  if ((foc.extraChildren || []).length > 0) {
    fChildren.push(...foc.extraChildren);
  }
  fChildren.push({
    type: 'block',
    key: 'completion_reward',
    op: '=',
    children: foc.completion_reward?.children || [],
  });

  return { type: 'block', key: blockKey, op: '=', children: fChildren };
}

export function loadFocusTrees() {
  const dir = path.join(MOD_ROOT, 'common', 'national_focus');
  const files = listTxtFiles(dir);
  const loc = loadAllLocalisation('english').merged;
  const result = [];

  for (const f of files) {
    const rel = path.relative(MOD_ROOT, f);
    const raw = fs.readFileSync(f, 'utf8');
    const ast = parseClausewitz(raw);
    const trees = getBlocks(ast, 'focus_tree').map((ft) => {
      const id = getProp(ft, 'id') || 'unnamed_tree';
      const isDefault = getProp(ft, 'default') === 'yes';
      const resetOnCivilwar = getProp(ft, 'reset_on_civilwar') === 'yes';
      const countryBlock = getBlock(ft, 'country');
      const continuousPos = getBlock(ft, 'continuous_focus_position');
      const sharedFocusRefs = getProps(ft, 'shared_focus');
      const focuses = getBlocks(ft, 'focus').map((foc) => parseFocusBlock(foc, loc));

      return {
        id,
        default: isDefault,
        reset_on_civilwar: resetOnCivilwar,
        shared_focuses: sharedFocusRefs,
        country: countryBlock || {
          type: 'block',
          key: 'country',
          op: '=',
          children: [{ type: 'prop', key: 'factor', op: '=', value: '1' }],
        },
        continuous_focus_position: {
          x: Number(getProp(continuousPos, 'x') ?? 50),
          y: Number(getProp(continuousPos, 'y') ?? 1000),
        },
        focuses,
      };
    });

    const sharedBlocks = getBlocks(ast, 'shared_focus');
    if (sharedBlocks.length > 0) {
      const focuses = sharedBlocks.map((foc) => parseFocusBlock(foc, loc));
      trees.push({
        id: focuses[0]?.id || 'shared_focus',
        isShared: true,
        default: false,
        reset_on_civilwar: false,
        country: {
          type: 'block',
          key: 'country',
          op: '=',
          children: [{ type: 'prop', key: 'factor', op: '=', value: '1' }],
        },
        continuous_focus_position: { x: 50, y: 1000 },
        focuses,
      });
    }

    result.push({ file: rel, trees });
  }
  return result;
}

export function saveFocusTreeFile(relFile, trees) {
  const fullPath = resolveModPath(relFile);
  ensureDir(path.dirname(fullPath));

  const rootChildren = [];
  for (const tree of trees) {
    if (tree.isShared) {
      // Deduplicate focuses by id (keep the last/newest definition)
      const dedupedMap = new Map();
      for (const foc of tree.focuses) {
        if (foc.id) dedupedMap.set(foc.id, foc);
      }
      for (const foc of dedupedMap.values()) {
        rootChildren.push(serializeFocusBlock(foc, 'shared_focus'));
      }
      continue;
    }

    const children = [
      { type: 'prop', key: 'id', op: '=', value: tree.id },
      tree.country || {
        type: 'block',
        key: 'country',
        op: '=',
        children: [{ type: 'prop', key: 'factor', op: '=', value: '1' }],
      },
      { type: 'prop', key: 'default', op: '=', value: tree.default ? 'yes' : 'no' },
      {
        type: 'prop',
        key: 'reset_on_civilwar',
        op: '=',
        value: tree.reset_on_civilwar ? 'yes' : 'no',
      },
    ];

    for (const sf of tree.shared_focuses || []) {
      children.push({ type: 'prop', key: 'shared_focus', op: '=', value: sf });
    }

    children.push({
      type: 'block',
      key: 'continuous_focus_position',
      op: '=',
      children: [
        { type: 'prop', key: 'x', op: '=', value: String(tree.continuous_focus_position?.x ?? 50) },
        { type: 'prop', key: 'y', op: '=', value: String(tree.continuous_focus_position?.y ?? 1000) },
      ],
    });

    const dedupedTreeMap = new Map();
    for (const foc of tree.focuses) {
      if (foc.id) dedupedTreeMap.set(foc.id, foc);
    }
    for (const foc of dedupedTreeMap.values()) {
      children.push(serializeFocusBlock(foc, 'focus'));
    }

    rootChildren.push({ type: 'block', key: 'focus_tree', op: '=', children });
  }

  const root = {
    type: 'root',
    children: rootChildren,
  };

  fs.writeFileSync(fullPath, serializeClausewitz(root), 'utf8');
}

// ============================================================================
// EVENTS
// ============================================================================
export function loadEventFiles() {
  const dir = path.join(MOD_ROOT, 'events');
  const files = listTxtFiles(dir);
  const loc = loadAllLocalisation('english').merged;

  return files.map((f) => {
    const rel = path.relative(MOD_ROOT, f);
    const ast = parseClausewitz(fs.readFileSync(f, 'utf8'));
    const namespaces = getProps(ast, 'add_namespace');
    const events = ast.children
      .filter((n) => n.type === 'block' && n.key?.endsWith('_event'))
      .map((ev) => {
        const id = getProp(ev, 'id') || '';
        const title = getProp(ev, 'title') || `${id}.t`;
        const desc = getProp(ev, 'desc') || `${id}.d`;
        const options = getBlocks(ev, 'option').map((opt, idx) => {
          const name = getProp(opt, 'name') || `${id}.a`;
          const aiChance = getBlock(opt, 'ai_chance');
          const restChildren = (opt.children || []).filter(
            (c) => !(c.type === 'prop' && c.key === 'name') && !(c.type === 'block' && c.key === 'ai_chance')
          );
          return {
            name,
            locName: loc[name]?.value || '',
            ai_chance: aiChance || {
              type: 'block',
              key: 'ai_chance',
              op: '=',
              children: [{ type: 'prop', key: 'factor', op: '=', value: '10' }],
            },
            effect: { type: 'block', key: 'effect', op: '=', children: restChildren },
            _idx: idx,
          };
        });

        const KNOWN_EVENT_KEYS = new Set([
          'id', 'title', 'desc', 'picture', 'is_triggered_only', 'hidden',
          'fire_only_once', 'major', 'mean_time_to_happen', 'trigger', 'immediate', 'option',
        ]);
        const extraChildren = (ev.children || []).filter(
          (c) =>
            c.type !== 'comment' &&
            ((c.key && !KNOWN_EVENT_KEYS.has(c.key)) || (c.key === 'desc' && c.type === 'block'))
        );

        return {
          type: ev.key,
          id,
          title,
          desc,
          locTitle: loc[title]?.value || '',
          locDesc: loc[desc]?.value || '',
          picture: getProp(ev, 'picture') || 'GFX_report_event_generic_read_write',
          is_triggered_only: getProp(ev, 'is_triggered_only') === 'yes',
          hidden: getProp(ev, 'hidden') === 'yes',
          fire_only_once: getProp(ev, 'fire_only_once') === 'yes',
          major: getProp(ev, 'major') === 'yes',
          mean_time_to_happen: getBlock(ev, 'mean_time_to_happen') || null,
          trigger: getBlock(ev, 'trigger') || { type: 'block', key: 'trigger', op: '=', children: [] },
          immediate: getBlock(ev, 'immediate') || { type: 'block', key: 'immediate', op: '=', children: [] },
          options,
          extraChildren,
        };
      });

    return { file: rel, namespaces, events };
  });
}

export function saveEventFile(relFile, namespaces, events) {
  const fullPath = resolveModPath(relFile);
  ensureDir(path.dirname(fullPath));

  const children = [];
  for (const ns of namespaces || []) {
    if (ns) children.push({ type: 'prop', key: 'add_namespace', op: '=', value: ns });
  }

  for (const ev of events) {
    const evChildren = [{ type: 'prop', key: 'id', op: '=', value: ev.id }];
    if (!ev.hidden) {
      evChildren.push({ type: 'prop', key: 'title', op: '=', value: ev.title || `${ev.id}.t` });
      evChildren.push({ type: 'prop', key: 'desc', op: '=', value: ev.desc || `${ev.id}.d` });
      if (ev.picture) evChildren.push({ type: 'prop', key: 'picture', op: '=', value: ev.picture });
    }
    if (ev.hidden) evChildren.push({ type: 'prop', key: 'hidden', op: '=', value: 'yes' });
    if (ev.major) evChildren.push({ type: 'prop', key: 'major', op: '=', value: 'yes' });
    if (ev.is_triggered_only) {
      evChildren.push({ type: 'prop', key: 'is_triggered_only', op: '=', value: 'yes' });
    }
    if (ev.fire_only_once) {
      evChildren.push({ type: 'prop', key: 'fire_only_once', op: '=', value: 'yes' });
    }
    if (ev.mean_time_to_happen?.children?.length > 0) {
      evChildren.push({ ...ev.mean_time_to_happen, key: 'mean_time_to_happen', op: '=' });
    }
    if (ev.trigger?.children?.length > 0) {
      evChildren.push({ ...ev.trigger, key: 'trigger', op: '=' });
    }
    if (ev.immediate?.children?.length > 0) {
      evChildren.push({ ...ev.immediate, key: 'immediate', op: '=' });
    }
    if ((ev.extraChildren || []).length > 0) {
      evChildren.push(...ev.extraChildren);
    }
    for (const opt of ev.options || []) {
      const optChildren = [{ type: 'prop', key: 'name', op: '=', value: opt.name }];
      if (opt.ai_chance?.children?.length > 0) {
        optChildren.push({ ...opt.ai_chance, key: 'ai_chance', op: '=' });
      }
      if (opt.effect?.children?.length > 0) {
        optChildren.push(...opt.effect.children);
      }
      evChildren.push({ type: 'block', key: 'option', op: '=', children: optChildren });
    }
    children.push({ type: 'block', key: ev.type || 'country_event', op: '=', children: evChildren });
  }

  fs.writeFileSync(fullPath, serializeClausewitz({ type: 'root', children }), 'utf8');
}

// ============================================================================
// DECISIONS & CATEGORIES
// ============================================================================
export function loadDecisionFiles() {
  const decDir = path.join(MOD_ROOT, 'common', 'decisions');
  const catDir = path.join(decDir, 'categories');
  const loc = loadAllLocalisation('english').merged;

  const KNOWN_CAT_KEYS = new Set(['icon', 'priority', 'allowed', 'visible']);
  const categories = [];
  for (const f of listTxtFiles(catDir)) {
    const rel = path.relative(MOD_ROOT, f);
    const ast = parseFileCached(f);
    const items = ast.children
      .filter((n) => n.type === 'block' && n.key)
      .map((c) => ({
        id: c.key,
        icon: getProp(c, 'icon') || 'generic_political_actions',
        priority: Number(getProp(c, 'priority') ?? 10),
        allowed: getBlock(c, 'allowed') || { type: 'block', key: 'allowed', op: '=', children: [] },
        visible: getBlock(c, 'visible') || { type: 'block', key: 'visible', op: '=', children: [] },
        extraChildren: (c.children || []).filter(
          (ch) => ch.type !== 'comment' && ch.key && !KNOWN_CAT_KEYS.has(ch.key)
        ),
        locName: loc[c.key]?.value || '',
        locDesc: loc[`${c.key}_desc`]?.value || '',
      }));
    categories.push({ file: rel, categories: items });
  }

  const KNOWN_DECISION_KEYS = new Set([
    'icon', 'cost', 'days_remove', 'days_re_enable', 'fire_only_once',
    'is_good', 'days_mission_timeout', 'allowed', 'available', 'visible',
    'target_trigger', 'modifier', 'complete_effect', 'remove_effect',
    'timeout_effect', 'ai_will_do',
  ]);

  const decisionFiles = [];
  for (const f of listTxtFiles(decDir)) {
    const rel = path.relative(MOD_ROOT, f);
    const ast = parseClausewitz(fs.readFileSync(f, 'utf8'));
    const catBlocks = ast.children
      .filter((n) => n.type === 'block' && n.key)
      .map((catBlock) => ({
        category: catBlock.key,
        decisions: (catBlock.children || [])
          .filter((d) => d.type === 'block' && d.key)
          .map((d) => ({
            id: d.key,
            icon: getProp(d, 'icon') || 'generic_operation',
            cost: Number(getProp(d, 'cost') ?? 0),
            days_remove: Number(getProp(d, 'days_remove') ?? 0),
            days_re_enable: Number(getProp(d, 'days_re_enable') ?? 0),
            fire_only_once: getProp(d, 'fire_only_once') === 'yes',
            is_good: getProp(d, 'is_good') !== 'no',
            days_mission_timeout: getProp(d, 'days_mission_timeout')
              ? Number(getProp(d, 'days_mission_timeout'))
              : null,
            allowed: getBlock(d, 'allowed') || { type: 'block', key: 'allowed', op: '=', children: [] },
            available: getBlock(d, 'available') || { type: 'block', key: 'available', op: '=', children: [] },
            visible: getBlock(d, 'visible') || { type: 'block', key: 'visible', op: '=', children: [] },
            target_trigger: getBlock(d, 'target_trigger') || { type: 'block', key: 'target_trigger', op: '=', children: [] },
            modifier: getBlock(d, 'modifier') || { type: 'block', key: 'modifier', op: '=', children: [] },
            complete_effect: getBlock(d, 'complete_effect') || {
              type: 'block',
              key: 'complete_effect',
              op: '=',
              children: [],
            },
            remove_effect: getBlock(d, 'remove_effect') || {
              type: 'block',
              key: 'remove_effect',
              op: '=',
              children: [],
            },
            timeout_effect: getBlock(d, 'timeout_effect') || {
              type: 'block',
              key: 'timeout_effect',
              op: '=',
              children: [],
            },
            ai_will_do: getBlock(d, 'ai_will_do') || {
              type: 'block',
              key: 'ai_will_do',
              op: '=',
              children: [{ type: 'prop', key: 'factor', op: '=', value: '1' }],
            },
            extraChildren: (d.children || []).filter(
              (c) => c.type !== 'comment' && c.key && !KNOWN_DECISION_KEYS.has(c.key)
            ),
            locName: loc[d.key]?.value || '',
            locDesc: loc[`${d.key}_desc`]?.value || '',
          })),
      }));
    decisionFiles.push({ file: rel, groups: catBlocks });
  }

  return { categories, decisionFiles };
}

export function saveDecisionCategoryFile(relFile, categories) {
  const fullPath = resolveModPath(relFile);
  ensureDir(path.dirname(fullPath));
  const root = {
    type: 'root',
    children: categories.map((cat) => {
      const ch = [{ type: 'prop', key: 'icon', op: '=', value: cat.icon || 'generic_political_actions' }];
      if (cat.priority !== undefined) {
        ch.push({ type: 'prop', key: 'priority', op: '=', value: String(cat.priority) });
      }
      if (cat.allowed?.children?.length > 0) ch.push({ ...cat.allowed, key: 'allowed', op: '=' });
      if (cat.visible?.children?.length > 0) ch.push({ ...cat.visible, key: 'visible', op: '=' });
      if ((cat.extraChildren || []).length > 0) ch.push(...cat.extraChildren);
      return { type: 'block', key: cat.id, op: '=', children: ch };
    }),
  };
  fs.writeFileSync(fullPath, serializeClausewitz(root), 'utf8');
}

export function saveDecisionFile(relFile, groups) {
  const fullPath = resolveModPath(relFile);
  ensureDir(path.dirname(fullPath));
  const root = {
    type: 'root',
    children: groups.map((g) => ({
      type: 'block',
      key: g.category,
      op: '=',
      children: g.decisions.map((d) => {
        const ch = [{ type: 'prop', key: 'icon', op: '=', value: d.icon || 'generic_operation' }];
        if (d.cost > 0) ch.push({ type: 'prop', key: 'cost', op: '=', value: String(d.cost) });
        if (d.days_remove > 0) ch.push({ type: 'prop', key: 'days_remove', op: '=', value: String(d.days_remove) });
        if (d.days_re_enable > 0) {
          ch.push({ type: 'prop', key: 'days_re_enable', op: '=', value: String(d.days_re_enable) });
        }
        if (d.fire_only_once) ch.push({ type: 'prop', key: 'fire_only_once', op: '=', value: 'yes' });
        if (d.days_mission_timeout !== null && d.days_mission_timeout !== undefined) {
          ch.push({ type: 'prop', key: 'days_mission_timeout', op: '=', value: String(d.days_mission_timeout) });
          ch.push({ type: 'prop', key: 'is_good', op: '=', value: d.is_good ? 'yes' : 'no' });
        }
        if (d.target_trigger?.children?.length > 0) ch.push({ ...d.target_trigger, key: 'target_trigger', op: '=' });
        if (d.allowed?.children?.length > 0) ch.push({ ...d.allowed, key: 'allowed', op: '=' });
        if (d.available?.children?.length > 0) ch.push({ ...d.available, key: 'available', op: '=' });
        if (d.visible?.children?.length > 0) ch.push({ ...d.visible, key: 'visible', op: '=' });
        if (d.modifier?.children?.length > 0) ch.push({ ...d.modifier, key: 'modifier', op: '=' });
        if (d.complete_effect?.children?.length > 0) {
          ch.push({ ...d.complete_effect, key: 'complete_effect', op: '=' });
        }
        if (d.remove_effect?.children?.length > 0) {
          ch.push({ ...d.remove_effect, key: 'remove_effect', op: '=' });
        }
        if (d.timeout_effect?.children?.length > 0) {
          ch.push({ ...d.timeout_effect, key: 'timeout_effect', op: '=' });
        }
        if (d.ai_will_do?.children?.length > 0) {
          ch.push({ ...d.ai_will_do, key: 'ai_will_do', op: '=' });
        }
        if ((d.extraChildren || []).length > 0) {
          ch.push(...d.extraChildren);
        }
        return { type: 'block', key: d.id, op: '=', children: ch };
      }),
    })),
  };
  fs.writeFileSync(fullPath, serializeClausewitz(root), 'utf8');
}

// ============================================================================
// IDEAS (NATIONAL SPIRITS)
// ============================================================================
export function loadIdeaFiles() {
  const dir = path.join(MOD_ROOT, 'common', 'ideas');
  const loc = loadAllLocalisation('english').merged;

  return listTxtFiles(dir).map((f) => {
    const rel = path.relative(MOD_ROOT, f);
    const ast = parseClausewitz(fs.readFileSync(f, 'utf8'));
    const ideasBlock = getBlock(ast, 'ideas');
    const categories = [];
    if (ideasBlock) {
      for (const cat of ideasBlock.children) {
        if (cat.type === 'block' && cat.key) {
          const items = (cat.children || [])
            .filter((i) => i.type === 'block' && i.key)
            .map((i) => {
              const modBlock = getBlock(i, 'modifier');
              const modifiers = (modBlock?.children || [])
                .filter((m) => m.type === 'prop')
                .map((m) => ({ key: m.key, value: m.value }));
              const KNOWN_IDEA_KEYS = new Set([
                'picture', 'removal_cost', 'allowed', 'allowed_civil_war', 'modifier',
              ]);
              return {
                id: i.key,
                picture: getProp(i, 'picture') || 'generic_goods_red_bonus',
                removal_cost: Number(getProp(i, 'removal_cost') ?? -1),
                allowed: getBlock(i, 'allowed') || {
                  type: 'block',
                  key: 'allowed',
                  op: '=',
                  children: [{ type: 'prop', key: 'always', op: '=', value: 'no' }],
                },
                allowed_civil_war: getBlock(i, 'allowed_civil_war') || {
                  type: 'block',
                  key: 'allowed_civil_war',
                  op: '=',
                  children: [{ type: 'prop', key: 'always', op: '=', value: 'yes' }],
                },
                modifiers,
                extraChildren: (i.children || []).filter(
                  (c) => c.type !== 'comment' && c.key && !KNOWN_IDEA_KEYS.has(c.key)
                ),
                locName: loc[i.key]?.value || '',
                locDesc: loc[`${i.key}_desc`]?.value || '',
              };
            });
          const categoryProps = (cat.children || []).filter((c) => c.type === 'prop');
          categories.push({ category: cat.key, categoryProps, ideas: items });
        }
      }
    }
    return { file: rel, categories };
  });
}

export function saveIdeaFile(relFile, categories) {
  const fullPath = resolveModPath(relFile);
  ensureDir(path.dirname(fullPath));
  const root = {
    type: 'root',
    children: [
      {
        type: 'block',
        key: 'ideas',
        op: '=',
        children: categories.map((cat) => ({
          type: 'block',
          key: cat.category || 'country',
          op: '=',
          children: [
            ...(cat.categoryProps || []),
            ...cat.ideas.map((idea) => {
            const ch = [
              { type: 'prop', key: 'picture', op: '=', value: idea.picture || 'generic_goods_red_bonus' },
              idea.allowed || {
                type: 'block',
                key: 'allowed',
                op: '=',
                children: [{ type: 'prop', key: 'always', op: '=', value: 'no' }],
              },
              idea.allowed_civil_war || {
                type: 'block',
                key: 'allowed_civil_war',
                op: '=',
                children: [{ type: 'prop', key: 'always', op: '=', value: 'yes' }],
              },
              { type: 'prop', key: 'removal_cost', op: '=', value: String(idea.removal_cost ?? -1) },
              {
                type: 'block',
                key: 'modifier',
                op: '=',
                children: (idea.modifiers || []).map((m) => ({
                  type: 'prop',
                  key: m.key,
                  op: '=',
                  value: String(m.value),
                })),
              },
              ...(idea.extraChildren || []),
            ];
            return { type: 'block', key: idea.id, op: '=', children: ch };
          }),
          ],
        })),
      },
    ],
  };
  fs.writeFileSync(fullPath, serializeClausewitz(root), 'utf8');
}

// ============================================================================
// ON_ACTIONS & SCRIPTED TRIGGERS / EFFECTS
// ============================================================================
export function loadOnActions() {
  const dir = path.join(MOD_ROOT, 'common', 'on_actions');
  return listTxtFiles(dir).map((f) => {
    const rel = path.relative(MOD_ROOT, f);
    const ast = parseClausewitz(fs.readFileSync(f, 'utf8'));
    const rootBlock = getBlock(ast, 'on_actions');
    const actions = (rootBlock?.children || [])
      .filter((n) => n.type === 'block' && n.key)
      .map((a) => ({
        hook: a.key,
        effect: getBlock(a, 'effect') || { type: 'block', key: 'effect', op: '=', children: [] },
        random_events: getBlock(a, 'random_events') || null,
      }));
    return { file: rel, actions };
  });
}

export function saveOnActionsFile(relFile, actions) {
  const fullPath = resolveModPath(relFile);
  ensureDir(path.dirname(fullPath));
  const root = {
    type: 'root',
    children: [
      {
        type: 'block',
        key: 'on_actions',
        op: '=',
        children: actions.map((a) => {
          const ch = [];
          if (a.effect?.children?.length > 0) ch.push({ ...a.effect, key: 'effect', op: '=' });
          if (a.random_events?.children?.length > 0) {
            ch.push({ ...a.random_events, key: 'random_events', op: '=' });
          }
          return { type: 'block', key: a.hook, op: '=', children: ch };
        }),
      },
    ],
  };
  fs.writeFileSync(fullPath, serializeClausewitz(root), 'utf8');
}

export function loadScriptedFiles(kind) {
  // kind: 'scripted_triggers' | 'scripted_effects'
  const dir = path.join(MOD_ROOT, 'common', kind);
  return listTxtFiles(dir).map((f) => {
    const rel = path.relative(MOD_ROOT, f);
    const ast = parseClausewitz(fs.readFileSync(f, 'utf8'));
    const items = ast.children
      .filter((n) => n.type === 'block' && n.key)
      .map((b) => ({
        id: b.key,
        body: { type: 'block', key: b.key, op: '=', children: b.children || [] },
      }));
    return { file: rel, items };
  });
}

export function saveScriptedFile(relFile, items) {
  const fullPath = resolveModPath(relFile);
  ensureDir(path.dirname(fullPath));
  const root = {
    type: 'root',
    children: items.map((item) => ({
      type: 'block',
      key: item.id,
      op: '=',
      children: item.body?.children || [],
    })),
  };
  fs.writeFileSync(fullPath, serializeClausewitz(root), 'utf8');
}

// ============================================================================
// CHARACTERS (LEADERS, ADVISORS, GENERALS)
// ============================================================================
export function loadCharacterFiles() {
  const dir = path.join(MOD_ROOT, 'common', 'characters');
  const loc = loadAllLocalisation('english').merged;

  return listTxtFiles(dir).map((f) => {
    const rel = path.relative(MOD_ROOT, f);
    const tagGuess = path.basename(f, '.txt').toUpperCase().slice(0, 3);
    const ast = parseClausewitz(fs.readFileSync(f, 'utf8'));
    const rootBlock = getBlock(ast, 'characters');
    const characters = (rootBlock?.children || [])
      .filter((n) => n.type === 'block' && n.key)
      .map((ch) => {
        const id = ch.key;
        const nameKey = getProp(ch, 'name') || id;
        const portraits = getBlock(ch, 'portraits');
        const civ = getBlock(portraits, 'civilian');
        const army = getBlock(portraits, 'army');
        const leader = getBlock(ch, 'country_leader');
        const advisor = getBlock(ch, 'advisor');
        const corps = getBlock(ch, 'corps_commander') || getBlock(ch, 'field_marshal');

        const getTraitList = (blk) => {
          const tb = getBlock(blk, 'traits');
          return (tb?.children || []).filter((c) => c.type === 'value').map((c) => String(c.value));
        };

        const KNOWN_CHAR_KEYS = new Set([
          'name', 'portraits', 'country_leader', 'corps_commander', 'field_marshal',
        ]);
        let seenFirstAdvisor = false;
        const extraChildren = (ch.children || []).filter((c) => {
          if (c.type === 'comment') return false;
          if (c.key === 'advisor') {
            if (!seenFirstAdvisor) {
              seenFirstAdvisor = true;
              return false;
            }
            return true;
          }
          return Boolean(c.key && !KNOWN_CHAR_KEYS.has(c.key));
        });

        return {
          id,
          nameKey,
          locName: loc[nameKey]?.value || loc[id]?.value || '',
          locDesc: loc[`${id}_desc`]?.value || '',
          extraChildren,
          portraits: {
            civilianLarge: getProp(civ, 'large') || '',
            civilianSmall: getProp(civ, 'small') || '',
            armyLarge: getProp(army, 'large') || '',
            armySmall: getProp(army, 'small') || '',
          },
          country_leader: leader
            ? {
                enabled: true,
                ideology: getProp(leader, 'ideology') || 'oligarchism',
                desc: getProp(leader, 'desc') || `${id}_desc`,
                expire: getProp(leader, 'expire') || '1965.1.1.1',
                traits: getTraitList(leader),
              }
            : {
                enabled: false,
                ideology: 'oligarchism',
                desc: `${id}_desc`,
                expire: '1965.1.1.1',
                traits: [],
              },
          advisor: advisor
            ? {
                enabled: true,
                slot: getProp(advisor, 'slot') || 'political_advisor',
                idea_token: getProp(advisor, 'idea_token') || `${id}_advisor`,
                cost: Number(getProp(advisor, 'cost') ?? 150),
                traits: getTraitList(advisor),
              }
            : {
                enabled: false,
                slot: 'political_advisor',
                idea_token: `${id}_advisor`,
                cost: 150,
                traits: [],
              },
          commander: corps
            ? {
                enabled: true,
                rank: corps.key === 'field_marshal' ? 'field_marshal' : 'corps_commander',
                skill: Number(getProp(corps, 'skill') ?? 2),
                attack_skill: Number(getProp(corps, 'attack_skill') ?? 2),
                defense_skill: Number(getProp(corps, 'defense_skill') ?? 2),
                planning_skill: Number(getProp(corps, 'planning_skill') ?? 2),
                logistics_skill: Number(getProp(corps, 'logistics_skill') ?? 2),
                traits: getTraitList(corps),
              }
            : {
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
      });

    return { file: rel, tag: tagGuess, characters };
  });
}

export function saveCharacterFile(relFile, characters) {
  const fullPath = resolveModPath(relFile);
  ensureDir(path.dirname(fullPath));

  const root = {
    type: 'root',
    children: [
      {
        type: 'block',
        key: 'characters',
        op: '=',
        children: characters.map((c) => {
          const ch = [{ type: 'prop', key: 'name', op: '=', value: c.nameKey || c.id }];
          const portraitChildren = [];
          const civCh = [];
          if (c.portraits?.civilianLarge) {
            civCh.push({ type: 'prop', key: 'large', op: '=', value: c.portraits.civilianLarge });
          }
          if (c.portraits?.civilianSmall) {
            civCh.push({ type: 'prop', key: 'small', op: '=', value: c.portraits.civilianSmall });
          }
          if (civCh.length) {
            portraitChildren.push({ type: 'block', key: 'civilian', op: '=', children: civCh });
          }
          const armyCh = [];
          if (c.portraits?.armyLarge) {
            armyCh.push({ type: 'prop', key: 'large', op: '=', value: c.portraits.armyLarge });
          }
          if (c.portraits?.armySmall) {
            armyCh.push({ type: 'prop', key: 'small', op: '=', value: c.portraits.armySmall });
          }
          if (armyCh.length) {
            portraitChildren.push({ type: 'block', key: 'army', op: '=', children: armyCh });
          }
          if (portraitChildren.length) {
            ch.push({ type: 'block', key: 'portraits', op: '=', children: portraitChildren });
          }

          if (c.country_leader?.enabled) {
            ch.push({
              type: 'block',
              key: 'country_leader',
              op: '=',
              children: [
                { type: 'prop', key: 'ideology', op: '=', value: c.country_leader.ideology || 'oligarchism' },
                { type: 'prop', key: 'desc', op: '=', value: c.country_leader.desc || `${c.id}_desc` },
                {
                  type: 'block',
                  key: 'traits',
                  op: '=',
                  children: (c.country_leader.traits || []).map((t) => ({ type: 'value', value: t })),
                },
                {
                  type: 'prop',
                  key: 'expire',
                  op: '=',
                  value: c.country_leader.expire || '1965.1.1.1',
                  quoted: true,
                },
                { type: 'prop', key: 'id', op: '=', value: '-1' },
              ],
            });
          }

          if (c.advisor?.enabled) {
            ch.push({
              type: 'block',
              key: 'advisor',
              op: '=',
              children: [
                { type: 'prop', key: 'slot', op: '=', value: c.advisor.slot || 'political_advisor' },
                { type: 'prop', key: 'idea_token', op: '=', value: c.advisor.idea_token || `${c.id}_advisor` },
                { type: 'prop', key: 'cost', op: '=', value: String(c.advisor.cost ?? 150) },
                {
                  type: 'block',
                  key: 'traits',
                  op: '=',
                  children: (c.advisor.traits || []).map((t) => ({ type: 'value', value: t })),
                },
              ],
            });
          }

          if (c.commander?.enabled) {
            ch.push({
              type: 'block',
              key: c.commander.rank === 'field_marshal' ? 'field_marshal' : 'corps_commander',
              op: '=',
              children: [
                {
                  type: 'block',
                  key: 'traits',
                  op: '=',
                  children: (c.commander.traits || []).map((t) => ({ type: 'value', value: t })),
                },
                { type: 'prop', key: 'skill', op: '=', value: String(c.commander.skill ?? 2) },
                { type: 'prop', key: 'attack_skill', op: '=', value: String(c.commander.attack_skill ?? 2) },
                { type: 'prop', key: 'defense_skill', op: '=', value: String(c.commander.defense_skill ?? 2) },
                { type: 'prop', key: 'planning_skill', op: '=', value: String(c.commander.planning_skill ?? 2) },
                { type: 'prop', key: 'logistics_skill', op: '=', value: String(c.commander.logistics_skill ?? 2) },
              ],
            });
          }

          if ((c.extraChildren || []).length > 0) {
            ch.push(...c.extraChildren);
          }

          return { type: 'block', key: c.id, op: '=', children: ch };
        }),
      },
    ],
  };

  fs.writeFileSync(fullPath, serializeClausewitz(root), 'utf8');
}

const ALLOWED_DELETE_PREFIXES = [
  'common/national_focus/',
  'events/',
  'common/decisions/',
  'common/ideas/',
  'common/characters/',
  'common/on_actions/',
  'common/scripted_triggers/',
  'common/scripted_effects/',
  'common/dynamic_modifiers/',
  'history/units/',
];

export function deleteModFile(relFile) {
  const norm = String(relFile || '').replace(/\\/g, '/').replace(/^\/+/, '');
  if (!ALLOWED_DELETE_PREFIXES.some((p) => norm.startsWith(p)) || norm.includes('..')) {
    throw new Error('Deleting this file path is not allowed');
  }
  const fullPath = resolveModPath(norm);
  if (fs.existsSync(fullPath)) {
    fs.unlinkSync(fullPath);
  }
}

export function findCountryHistoryFile(tag) {
  const cleanTag = String(tag || '').toUpperCase().replace(/[^A-Z0-9_]/g, '');
  if (!cleanTag) return null;
  const dir = path.join(MOD_ROOT, 'history', 'countries');
  if (!fs.existsSync(dir)) return null;
  const files = fs.readdirSync(dir).filter((f) => f.endsWith('.txt'));
  const match = files.find(
    (f) => f.toUpperCase().startsWith(`${cleanTag} `) || f.toUpperCase().startsWith(`${cleanTag}-`) || f.toUpperCase() === `${cleanTag}.TXT`
  );
  return match ? path.join(dir, match) : null;
}

export function getCountryHistoryMeta(tag) {
  const filePath = findCountryHistoryFile(tag);
  if (!filePath) return { found: false, file: null, ruling_party: 'neutrality', recruited: [] };
  const text = fs.readFileSync(filePath, 'utf8');
  const recruited = [];
  for (const m of text.matchAll(/^\s*recruit_character\s*=\s*([A-Za-z0-9_]+)/gm)) {
    recruited.push(m[1]);
  }
  const rpMatch = text.match(/ruling_party\s*=\s*([A-Za-z0-9_]+)/);
  return {
    found: true,
    file: path.relative(MOD_ROOT, filePath),
    ruling_party: rpMatch ? rpMatch[1] : 'neutrality',
    recruited,
  };
}

export function syncCountryHistory(tag, { recruitedIds = [], removeIds = [], rulingParty = null } = {}) {
  const filePath = findCountryHistoryFile(tag);
  if (!filePath) return null;
  let text = fs.readFileSync(filePath, 'utf8');

  // Remove unchecked recruits if requested
  for (const rid of removeIds) {
    const escaped = String(rid).replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    const re = new RegExp(`^\\s*recruit_character\\s*=\\s*${escaped}\\s*\\r?\\n?`, 'gm');
    text = text.replace(re, '');
  }

  // Add missing recruit_character lines
  const existing = new Set(
    Array.from(text.matchAll(/^\s*recruit_character\s*=\s*([A-Za-z0-9_]+)/gm)).map((m) => m[1])
  );
  const toAdd = recruitedIds.filter((id) => id && !existing.has(id));
  if (toAdd.length > 0) {
    const linesToInsert = toAdd.map((id) => `recruit_character = ${id}`).join('\n');
    const setPoliticsIdx = text.search(/^\s*set_politics\s*=/m);
    if (setPoliticsIdx !== -1) {
      text = text.slice(0, setPoliticsIdx) + linesToInsert + '\n\n' + text.slice(setPoliticsIdx);
    } else {
      text = text.trimEnd() + '\n\n' + linesToInsert + '\n';
    }
  }

  // Update ruling_party if specified
  if (rulingParty) {
    if (/ruling_party\s*=\s*[A-Za-z0-9_]+/.test(text)) {
      text = text.replace(/ruling_party\s*=\s*[A-Za-z0-9_]+/, `ruling_party = ${rulingParty}`);
    }
  }

  fs.writeFileSync(filePath, text, 'utf8');
  return path.relative(MOD_ROOT, filePath);
}

// ============================================================================
// STATE DETAILS & EDITING (history/states/*.txt)
// ============================================================================
export function findStateFile(stateId) {
  const dir = path.join(MOD_ROOT, 'history', 'states');
  if (!fs.existsSync(dir)) return null;
  const prefix = `${Number(stateId)}-`;
  const files = fs.readdirSync(dir).filter((f) => f.endsWith('.txt'));
  const match = files.find((f) => f.startsWith(prefix) || f === `${Number(stateId)}.txt`);
  return match ? path.join(dir, match) : null;
}

export function loadStateDetails(stateId) {
  const filePath = findStateFile(stateId);
  if (!filePath) return null;
  const ast = parseClausewitz(fs.readFileSync(filePath, 'utf8'));
  const st = getBlock(ast, 'state');
  if (!st) return null;
  const hist = getBlock(st, 'history');
  const bld = getBlock(hist, 'buildings');
  const res = getBlock(st, 'resources');
  const provsBlock = getBlock(st, 'provinces');
  const loc = loadAllLocalisation('english').merged;
  const nameKey = getProp(st, 'name') || `STATE_${stateId}`;

  const resources = {};
  for (const r of ['steel', 'oil', 'aluminium', 'rubber', 'tungsten', 'chromium', 'coal']) {
    resources[r] = Number(getProp(res, r) ?? 0);
  }

  const stateBuildingKeys = [
    'infrastructure',
    'industrial_complex',
    'arms_factory',
    'dockyard',
    'air_base',
    'anti_air_building',
    'radar_station',
    'synthetic_refinery',
    'fuel_silo',
    'rocket_site',
    'nuclear_reactor',
  ];
  const buildings = {};
  for (const k of stateBuildingKeys) {
    buildings[k] = Number(getProp(bld, k) ?? 0);
  }

  const provinceBuildings = {};
  if (bld) {
    for (const child of bld.children) {
      if (child.type === 'block' && /^\d+$/.test(child.key || '')) {
        const pid = String(child.key);
        const pb = {};
        for (const pk of ['naval_base', 'bunker', 'coastal_bunker', 'supply_node']) {
          const val = Number(getProp(child, pk) ?? 0);
          if (val > 0) pb[pk] = val;
        }
        if (Object.keys(pb).length > 0) provinceBuildings[pid] = pb;
      }
    }
  }

  const victory_points = [];
  for (const vpBlock of getBlocks(hist, 'victory_points')) {
    const vals = (vpBlock.children || []).filter((c) => c.type === 'value').map((c) => Number(c.value));
    if (vals.length >= 2 && Number.isFinite(vals[0]) && Number.isFinite(vals[1])) {
      victory_points.push({ province: vals[0], value: vals[1] });
    }
  }

  const provinces = (provsBlock?.children || [])
    .filter((c) => c.type === 'value')
    .map((c) => Number(c.value))
    .filter((n) => Number.isFinite(n));

  return {
    id: Number(getProp(st, 'id') ?? stateId),
    file: path.relative(MOD_ROOT, filePath),
    nameKey,
    locName: loc[nameKey]?.value || path.basename(filePath, '.txt').replace(/^\d+-/, '').replace(/_/g, ' '),
    state_category: getProp(st, 'state_category') || 'rural',
    manpower: Number(getProp(st, 'manpower') ?? 0),
    local_supplies: Number(getProp(st, 'local_supplies') ?? 0),
    buildings_max_level_factor: Number(getProp(st, 'buildings_max_level_factor') ?? 1),
    impassable: getProp(st, 'impassable') === 'yes',
    owner: getProp(hist, 'owner') || '',
    controller: getProp(hist, 'controller') || '',
    set_demilitarized_zone: getProp(hist, 'set_demilitarized_zone') === 'yes',
    cores: getProps(hist, 'add_core_of'),
    claims: getProps(hist, 'add_claim_by'),
    provinces,
    buildings,
    provinceBuildings,
    victory_points,
    resources,
  };
}

export function saveStateDetails(stateId, payload) {
  const filePath = findStateFile(stateId);
  if (!filePath) throw new Error(`State #${stateId} file not found`);
  const ast = parseClausewitz(fs.readFileSync(filePath, 'utf8'));
  const st = getBlock(ast, 'state');
  if (!st) throw new Error('Invalid state file');

  const setOrAddProp = (block, key, val) => {
    const existing = block.children.find((c) => c.type === 'prop' && c.key === key);
    if (existing) existing.value = String(val);
    else block.children.push({ type: 'prop', key, op: '=', value: String(val) });
  };
  const removeProp = (block, key) => {
    block.children = block.children.filter((c) => !(c.type === 'prop' && c.key === key));
  };

  if (payload.state_category) setOrAddProp(st, 'state_category', payload.state_category);
  if (payload.manpower !== undefined) setOrAddProp(st, 'manpower', Math.max(1, Number(payload.manpower) || 1));
  if (payload.local_supplies !== undefined) setOrAddProp(st, 'local_supplies', Number(payload.local_supplies || 0).toFixed(1));
  if (payload.buildings_max_level_factor !== undefined) {
    const factor = Number(payload.buildings_max_level_factor);
    if (Number.isFinite(factor) && factor !== 1) {
      setOrAddProp(st, 'buildings_max_level_factor', factor.toFixed(2));
    } else {
      removeProp(st, 'buildings_max_level_factor');
    }
  }
  if (payload.impassable !== undefined) {
    if (payload.impassable) setOrAddProp(st, 'impassable', 'yes');
    else removeProp(st, 'impassable');
  }

  // Provinces list
  if (Array.isArray(payload.provinces) && payload.provinces.length > 0) {
    const cleanProvs = [...new Set(payload.provinces.map((p) => Number(p)).filter((p) => Number.isFinite(p) && p > 0))];
    if (cleanProvs.length > 0) {
      let provsBlock = getBlock(st, 'provinces');
      if (!provsBlock) {
        provsBlock = { type: 'block', key: 'provinces', op: '=', children: [] };
        st.children.push(provsBlock);
      }
      provsBlock.children = cleanProvs.map((p) => ({ type: 'value', value: String(p) }));
    }
  }

  // Resources block
  const resEntries = Object.entries(payload.resources || {}).filter(([, v]) => Number(v) > 0);
  const resIdx = st.children.findIndex((c) => c.type === 'block' && c.key === 'resources');
  if (resEntries.length > 0) {
    const resBlock = {
      type: 'block',
      key: 'resources',
      op: '=',
      children: resEntries.map(([k, v]) => ({ type: 'prop', key: k, op: '=', value: String(Number(v)) })),
    };
    if (resIdx !== -1) st.children[resIdx] = resBlock;
    else st.children.splice(3, 0, resBlock);
  } else if (resIdx !== -1) {
    st.children.splice(resIdx, 1);
  }

  // History block
  let hist = getBlock(st, 'history');
  if (!hist) {
    hist = { type: 'block', key: 'history', op: '=', children: [] };
    st.children.push(hist);
  }
  if (payload.owner !== undefined) setOrAddProp(hist, 'owner', payload.owner);
  if (payload.controller !== undefined) {
    const ctrl = String(payload.controller || '').trim().toUpperCase();
    if (ctrl && ctrl !== payload.owner) setOrAddProp(hist, 'controller', ctrl);
    else removeProp(hist, 'controller');
  }
  if (payload.set_demilitarized_zone !== undefined) {
    if (payload.set_demilitarized_zone) setOrAddProp(hist, 'set_demilitarized_zone', 'yes');
    else removeProp(hist, 'set_demilitarized_zone');
  }

  if (Array.isArray(payload.cores)) {
    hist.children = hist.children.filter((c) => !(c.type === 'prop' && c.key === 'add_core_of'));
    const ownerIdx = hist.children.findIndex((c) => c.type === 'prop' && c.key === 'owner');
    const coreNodes = [...new Set(payload.cores.map((t) => String(t).trim().toUpperCase()).filter(Boolean))]
      .map((tag) => ({ type: 'prop', key: 'add_core_of', op: '=', value: tag }));
    hist.children.splice(ownerIdx >= 0 ? ownerIdx + 1 : 0, 0, ...coreNodes);
  }

  if (Array.isArray(payload.claims)) {
    hist.children = hist.children.filter((c) => !(c.type === 'prop' && c.key === 'add_claim_by'));
    const anchorIdx = hist.children.reduce(
      (acc, c, idx) => (c.type === 'prop' && (c.key === 'owner' || c.key === 'add_core_of') ? idx : acc),
      -1
    );
    const claimNodes = [...new Set(payload.claims.map((t) => String(t).trim().toUpperCase()).filter(Boolean))]
      .map((tag) => ({ type: 'prop', key: 'add_claim_by', op: '=', value: tag }));
    hist.children.splice(anchorIdx >= 0 ? anchorIdx + 1 : 0, 0, ...claimNodes);
  }

  if (Array.isArray(payload.victory_points)) {
    hist.children = hist.children.filter((c) => !(c.type === 'block' && c.key === 'victory_points'));
    for (const vp of payload.victory_points) {
      const prov = Number(vp?.province);
      const val = Number(vp?.value);
      if (Number.isFinite(prov) && prov > 0 && Number.isFinite(val) && val > 0) {
        hist.children.push({
          type: 'block',
          key: 'victory_points',
          op: '=',
          children: [
            { type: 'value', value: String(prov) },
            { type: 'value', value: String(val) },
          ],
        });
      }
    }
  }

  let bld = getBlock(hist, 'buildings');
  if (!bld) {
    bld = { type: 'block', key: 'buildings', op: '=', children: [] };
    hist.children.push(bld);
  }
  for (const [k, v] of Object.entries(payload.buildings || {})) {
    const num = Math.max(0, Number(v) || 0);
    const idx = bld.children.findIndex((c) => c.type === 'prop' && c.key === k);
    if (num > 0 || k === 'infrastructure' || k === 'industrial_complex' || k === 'arms_factory') {
      if (idx !== -1) bld.children[idx].value = String(num);
      else bld.children.push({ type: 'prop', key: k, op: '=', value: String(num) });
    } else if (idx !== -1) {
      bld.children.splice(idx, 1);
    }
  }

  if (payload.provinceBuildings && typeof payload.provinceBuildings === 'object') {
    bld.children = bld.children.filter((c) => !(c.type === 'block' && /^\d+$/.test(c.key || '')));
    for (const [pid, pb] of Object.entries(payload.provinceBuildings)) {
      if (!/^\d+$/.test(pid) || !pb || typeof pb !== 'object') continue;
      const entries = Object.entries(pb).filter(([, val]) => Number(val) > 0);
      if (entries.length > 0) {
        bld.children.push({
          type: 'block',
          key: pid,
          op: '=',
          children: entries.map(([k, val]) => ({
            type: 'prop',
            key: k,
            op: '=',
            value: String(Math.max(0, Number(val) || 0)),
          })),
        });
      }
    }
  }

  fs.writeFileSync(filePath, serializeClausewitz(ast), 'utf8');

  // Update or create localisation name if changed
  if (typeof payload.locName === 'string' && payload.locName.trim()) {
    const nameKey = getProp(st, 'name') || `STATE_${stateId}`;
    const loc = loadAllLocalisation('english');
    const existing = loc.merged[nameKey];
    const nextVal = payload.locName.trim();
    if (!existing || existing.value !== nextVal) {
      const targetRel = existing?.file || 'localisation/english/state_names_l_english.yml';
      const locFile = resolveModPath(targetRel);
      const parsed = fs.existsSync(locFile)
        ? parseLocalisationFile(locFile)
        : { language: 'l_english', entries: {} };
      parsed.entries[nameKey] = {
        value: nextVal,
        version: parsed.entries[nameKey]?.version || '0',
      };
      writeLocalisationFile(locFile, parsed.language, parsed.entries);
    }
  }

  return path.relative(MOD_ROOT, filePath);
}

// ============================================================================
// COUNTRY STARTING HISTORY (history/countries/*.txt)
// ============================================================================
export function loadCountryHistoryFull(tag) {
  const filePath = findCountryHistoryFile(tag);
  if (!filePath) return null;
  const ast = parseClausewitz(fs.readFileSync(filePath, 'utf8'));
  const politics = getBlock(ast, 'set_politics');
  const pops = getBlock(ast, 'set_popularities');
  const ideasBlock = getBlock(ast, 'add_ideas');

  return {
    tag: String(tag).toUpperCase(),
    file: path.relative(MOD_ROOT, filePath),
    capital: Number(getProp(ast, 'capital') ?? 1),
    oob: getProp(ast, 'oob') || '',
    research_slots: Number(getProp(ast, 'set_research_slots') ?? 2),
    stability: Number(getProp(ast, 'set_stability') ?? 0.5),
    war_support: Number(getProp(ast, 'set_war_support') ?? 0.3),
    ruling_party: getProp(politics, 'ruling_party') || 'neutrality',
    last_election: getProp(politics, 'last_election') || '1936.1.1',
    election_frequency: Number(getProp(politics, 'election_frequency') ?? 48),
    elections_allowed: getProp(politics, 'elections_allowed') === 'yes',
    popularities: {
      democratic: Number(getProp(pops, 'democratic') ?? 25),
      neutrality: Number(getProp(pops, 'neutrality') ?? 25),
      communism: Number(getProp(pops, 'communism') ?? 25),
      fascism: Number(getProp(pops, 'fascism') ?? 25),
    },
    ideas: (ideasBlock?.children || []).filter((c) => c.type === 'value').map((c) => String(c.value)),
    recruited_characters: getProps(ast, 'recruit_character'),
  };
}

export function saveCountryHistoryFull(tag, data) {
  const filePath = findCountryHistoryFile(tag);
  if (!filePath) throw new Error(`History file for ${tag} not found`);
  const ast = parseClausewitz(fs.readFileSync(filePath, 'utf8'));

  const setProp = (block, key, value, quoted = false) => {
    const node = block.children.find((c) => c.type === 'prop' && c.key === key);
    if (node) {
      node.value = String(value);
      if (quoted) node.quoted = true;
    } else {
      block.children.unshift({ type: 'prop', key, op: '=', value: String(value), quoted });
    }
  };

  setProp(ast, 'capital', Number(data.capital) || 1);
  if (data.oob !== undefined) setProp(ast, 'oob', data.oob, true);
  setProp(ast, 'set_research_slots', Math.max(1, Number(data.research_slots) || 2));
  setProp(ast, 'set_stability', Number(data.stability ?? 0.5).toFixed(2));
  setProp(ast, 'set_war_support', Number(data.war_support ?? 0.3).toFixed(2));

  // add_ideas
  const ideasIdx = ast.children.findIndex((c) => c.type === 'block' && c.key === 'add_ideas');
  const ideaList = (data.ideas || []).filter(Boolean);
  if (ideaList.length > 0) {
    const blk = {
      type: 'block',
      key: 'add_ideas',
      op: '=',
      children: ideaList.map((id) => ({ type: 'value', value: id })),
    };
    if (ideasIdx !== -1) ast.children[ideasIdx] = blk;
    else ast.children.push(blk);
  } else if (ideasIdx !== -1) {
    ast.children.splice(ideasIdx, 1);
  }

  // set_politics
  let pol = getBlock(ast, 'set_politics');
  if (!pol) {
    pol = { type: 'block', key: 'set_politics', op: '=', children: [] };
    ast.children.push(pol);
  }
  setProp(pol, 'ruling_party', data.ruling_party || 'neutrality');
  setProp(pol, 'last_election', data.last_election || '1936.1.1', true);
  setProp(pol, 'election_frequency', Number(data.election_frequency) || 48);
  setProp(pol, 'elections_allowed', data.elections_allowed ? 'yes' : 'no');

  // set_popularities (preserve any custom ideologies in addition to the 4 core ones)
  let pops = getBlock(ast, 'set_popularities');
  if (!pops) {
    pops = { type: 'block', key: 'set_popularities', op: '=', children: [] };
    ast.children.push(pops);
  }
  const coreIdeologies = new Set(['democratic', 'neutrality', 'communism', 'fascism']);
  const customPops = (pops.children || []).filter(
    (c) => c.type === 'prop' && c.key && !coreIdeologies.has(c.key)
  );
  pops.children = [
    { type: 'prop', key: 'democratic', op: '=', value: String(Number(data.popularities?.democratic ?? 25)) },
    { type: 'prop', key: 'neutrality', op: '=', value: String(Number(data.popularities?.neutrality ?? 25)) },
    { type: 'prop', key: 'communism', op: '=', value: String(Number(data.popularities?.communism ?? 25)) },
    { type: 'prop', key: 'fascism', op: '=', value: String(Number(data.popularities?.fascism ?? 25)) },
    ...customPops,
  ];

  fs.writeFileSync(filePath, serializeClausewitz(ast), 'utf8');
  return path.relative(MOD_ROOT, filePath);
}

// ============================================================================
// DYNAMIC MODIFIERS (common/dynamic_modifiers/*.txt)
// ============================================================================
export function loadDynamicModifiers() {
  const dir = path.join(MOD_ROOT, 'common', 'dynamic_modifiers');
  const loc = loadAllLocalisation('english').merged;
  return listTxtFiles(dir).map((f) => {
    const rel = path.relative(MOD_ROOT, f);
    const ast = parseClausewitz(fs.readFileSync(f, 'utf8'));
    const items = ast.children
      .filter((n) => n.type === 'block' && n.key)
      .map((b) => {
        const icon = getProp(b, 'icon') || '';
        const enable = getBlock(b, 'enable') || {
          type: 'block',
          key: 'enable',
          op: '=',
          children: [{ type: 'prop', key: 'always', op: '=', value: 'yes' }],
        };
        const modifiers = (b.children || [])
          .filter((c) => c.type === 'prop' && c.key !== 'icon')
          .map((c) => ({ key: c.key, value: String(c.value ?? '') }));
        return {
          id: b.key,
          icon,
          enable,
          modifiers,
          locName: loc[b.key]?.value || '',
        };
      });
    return { file: rel, items };
  });
}

export function saveDynamicModifiersFile(relFile, items) {
  const fullPath = resolveModPath(relFile);
  ensureDir(path.dirname(fullPath));
  const root = {
    type: 'root',
    children: items.map((item) => {
      const ch = [];
      if (item.icon) ch.push({ type: 'prop', key: 'icon', op: '=', value: item.icon });
      if (item.enable?.children?.length > 0) ch.push({ ...item.enable, key: 'enable', op: '=' });
      for (const m of item.modifiers || []) {
        if (m.key) ch.push({ type: 'prop', key: m.key, op: '=', value: String(m.value ?? '0') });
      }
      return { type: 'block', key: item.id, op: '=', children: ch };
    }),
  };
  fs.writeFileSync(fullPath, serializeClausewitz(root), 'utf8');
}

// ============================================================================
// OOB & DIVISION TEMPLATES (history/units/*.txt)
// ============================================================================
export function loadOobFiles() {
  const dir = path.join(MOD_ROOT, 'history', 'units');
  return listTxtFiles(dir).map((f) => {
    const rel = path.relative(MOD_ROOT, f);
    const tagGuess = path.basename(f, '.txt').split('_')[0].toUpperCase();
    const ast = parseClausewitz(fs.readFileSync(f, 'utf8'));

    const parseGridUnits = (blk) =>
      (blk?.children || [])
        .filter((c) => c.type === 'block' && c.key)
        .map((u) => ({
          type: u.key,
          x: Number(getProp(u, 'x') ?? 0),
          y: Number(getProp(u, 'y') ?? 0),
        }));

    const KNOWN_TPL_KEYS = new Set(['name', 'division_names_group', 'is_locked', 'priority', 'regiments', 'support']);
    const templates = getBlocks(ast, 'division_template').map((t) => ({
      name: getProp(t, 'name') || 'New Division',
      division_names_group: getProp(t, 'division_names_group') || '',
      is_locked: getProp(t, 'is_locked') === 'yes',
      priority: Number(getProp(t, 'priority') ?? 1),
      regiments: parseGridUnits(getBlock(t, 'regiments')),
      support: parseGridUnits(getBlock(t, 'support')),
      extraChildren: (t.children || []).filter((c) => c.type !== 'comment' && c.key && !KNOWN_TPL_KEYS.has(c.key)),
    }));

    const unitsBlock = getBlock(ast, 'units');
    const KNOWN_DIV_KEYS = new Set([
      'name', 'location', 'division_template',
      'start_experience_factor', 'start_equipment_factor', 'start_manpower_factor',
    ]);
    const divisions = getBlocks(unitsBlock, 'division').map((d) => ({
      name: getProp(d, 'name') || '1st Division',
      location: Number(getProp(d, 'location') ?? 1),
      division_template: getProp(d, 'division_template') || templates[0]?.name || '',
      start_experience_factor: Number(getProp(d, 'start_experience_factor') ?? 0.2),
      start_equipment_factor: Number(getProp(d, 'start_equipment_factor') ?? 1.0),
      start_manpower_factor: getProp(d, 'start_manpower_factor') !== undefined ? Number(getProp(d, 'start_manpower_factor')) : null,
      extraChildren: (d.children || []).filter((c) => c.type !== 'comment' && c.key && !KNOWN_DIV_KEYS.has(c.key)),
    }));

    const extraBlocks = (ast.children || []).filter(
      (c) => c.type !== 'comment' && c.key !== 'division_template' && c.key !== 'units'
    );

    return { file: rel, tag: tagGuess, templates, divisions, extraBlocks };
  });
}

export function saveOobFile(relFile, { templates = [], divisions = [], extraBlocks = [] }) {
  const fullPath = resolveModPath(relFile);
  ensureDir(path.dirname(fullPath));

  const children = [];

  for (const tpl of templates) {
    const tCh = [{ type: 'prop', key: 'name', op: '=', value: tpl.name, quoted: true }];
    if (tpl.division_names_group) {
      tCh.push({ type: 'prop', key: 'division_names_group', op: '=', value: tpl.division_names_group });
    }
    if (tpl.is_locked) tCh.push({ type: 'prop', key: 'is_locked', op: '=', value: 'yes' });
    if (tpl.priority !== undefined && tpl.priority !== 1) {
      tCh.push({ type: 'prop', key: 'priority', op: '=', value: String(tpl.priority) });
    }
    tCh.push({
      type: 'block',
      key: 'regiments',
      op: '=',
      children: (tpl.regiments || []).map((r) => ({
        type: 'block',
        key: r.type,
        op: '=',
        children: [
          { type: 'prop', key: 'x', op: '=', value: String(r.x) },
          { type: 'prop', key: 'y', op: '=', value: String(r.y) },
        ],
      })),
    });
    if ((tpl.support || []).length > 0) {
      tCh.push({
        type: 'block',
        key: 'support',
        op: '=',
        children: tpl.support.map((s) => ({
          type: 'block',
          key: s.type,
          op: '=',
          children: [
            { type: 'prop', key: 'x', op: '=', value: String(s.x) },
            { type: 'prop', key: 'y', op: '=', value: String(s.y) },
          ],
        })),
      });
    }
    if ((tpl.extraChildren || []).length > 0) tCh.push(...tpl.extraChildren);
    children.push({ type: 'block', key: 'division_template', op: '=', children: tCh });
  }

  children.push({
    type: 'block',
    key: 'units',
    op: '=',
    children: divisions.map((d) => {
      const dCh = [
        { type: 'prop', key: 'name', op: '=', value: d.name, quoted: true },
        { type: 'prop', key: 'location', op: '=', value: String(Number(d.location) || 1) },
        { type: 'prop', key: 'division_template', op: '=', value: d.division_template, quoted: true },
        { type: 'prop', key: 'start_experience_factor', op: '=', value: String(d.start_experience_factor ?? 0.2) },
        { type: 'prop', key: 'start_equipment_factor', op: '=', value: String(d.start_equipment_factor ?? 1.0) },
      ];
      if (d.start_manpower_factor !== null && d.start_manpower_factor !== undefined) {
        dCh.push({ type: 'prop', key: 'start_manpower_factor', op: '=', value: String(d.start_manpower_factor) });
      }
      if ((d.extraChildren || []).length > 0) dCh.push(...d.extraChildren);
      return { type: 'block', key: 'division', op: '=', children: dCh };
    }),
  });

  if (extraBlocks.length > 0) children.push(...extraBlocks);

  fs.writeFileSync(fullPath, serializeClausewitz({ type: 'root', children }), 'utf8');
}
