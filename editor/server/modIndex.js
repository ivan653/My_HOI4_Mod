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
    const match = trimmed.match(/^([A-Za-z0-9_.\-]+):(\d*)\s+"(.*)"$/);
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
    const rel = path.relative(MOD_ROOT, f);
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

  // 2. States (with owner, manpower, cores, category)
  const states = [];
  for (const f of listTxtFiles(path.join(MOD_ROOT, 'history', 'states'))) {
    const ast = parseClausewitz(fs.readFileSync(f, 'utf8'));
    const st = getBlock(ast, 'state');
    if (st) {
      const id = getProp(st, 'id');
      const nameKey = getProp(st, 'name');
      const manpower = Number(getProp(st, 'manpower') ?? 0);
      const category = getProp(st, 'state_category') || 'rural';
      const hist = getBlock(st, 'history');
      const owner = getProp(hist, 'owner') || '';
      const cores = getProps(hist, 'add_core_of');
      const provs = getBlock(st, 'provinces');
      const provincesCount = (provs?.children || []).filter((c) => c.type === 'value').length;
      states.push({
        id: Number(id),
        key: nameKey,
        name: loc.merged[nameKey]?.value || path.basename(f, '.txt').replace(/^\d+-/, '').replace(/_/g, ' ') || `State ${id}`,
        owner,
        manpower,
        category,
        cores,
        provincesCount,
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
function parseFocusBlock(foc, loc) {
  const fid = getProp(foc, 'id') || '';
  const prerequisites = getBlocks(foc, 'prerequisite').map((p) => getProps(p, 'focus'));
  const mutuallyExclusive = getBlocks(foc, 'mutually_exclusive').flatMap((m) =>
    getProps(m, 'focus')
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
  const fullPath = path.join(MOD_ROOT, relFile);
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

    for (const foc of tree.focuses) {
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
        };
      });

    return { file: rel, namespaces, events };
  });
}

export function saveEventFile(relFile, namespaces, events) {
  const fullPath = path.join(MOD_ROOT, relFile);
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

  const categories = [];
  for (const f of listTxtFiles(catDir)) {
    const rel = path.relative(MOD_ROOT, f);
    const ast = parseClausewitz(fs.readFileSync(f, 'utf8'));
    const items = ast.children
      .filter((n) => n.type === 'block' && n.key)
      .map((c) => ({
        id: c.key,
        icon: getProp(c, 'icon') || 'generic_political_actions',
        priority: Number(getProp(c, 'priority') ?? 10),
        allowed: getBlock(c, 'allowed') || { type: 'block', key: 'allowed', op: '=', children: [] },
        visible: getBlock(c, 'visible') || { type: 'block', key: 'visible', op: '=', children: [] },
        locName: loc[c.key]?.value || '',
        locDesc: loc[`${c.key}_desc`]?.value || '',
      }));
    categories.push({ file: rel, categories: items });
  }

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
            locName: loc[d.key]?.value || '',
            locDesc: loc[`${d.key}_desc`]?.value || '',
          })),
      }));
    decisionFiles.push({ file: rel, groups: catBlocks });
  }

  return { categories, decisionFiles };
}

export function saveDecisionCategoryFile(relFile, categories) {
  const fullPath = path.join(MOD_ROOT, relFile);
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
      return { type: 'block', key: cat.id, op: '=', children: ch };
    }),
  };
  fs.writeFileSync(fullPath, serializeClausewitz(root), 'utf8');
}

export function saveDecisionFile(relFile, groups) {
  const fullPath = path.join(MOD_ROOT, relFile);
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
        if (d.allowed?.children?.length > 0) ch.push({ ...d.allowed, key: 'allowed', op: '=' });
        if (d.available?.children?.length > 0) ch.push({ ...d.available, key: 'available', op: '=' });
        if (d.visible?.children?.length > 0) ch.push({ ...d.visible, key: 'visible', op: '=' });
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
                locName: loc[i.key]?.value || '',
                locDesc: loc[`${i.key}_desc`]?.value || '',
              };
            });
          categories.push({ category: cat.key, ideas: items });
        }
      }
    }
    return { file: rel, categories };
  });
}

export function saveIdeaFile(relFile, categories) {
  const fullPath = path.join(MOD_ROOT, relFile);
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
          children: cat.ideas.map((idea) => {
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
            ];
            return { type: 'block', key: idea.id, op: '=', children: ch };
          }),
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
  const fullPath = path.join(MOD_ROOT, relFile);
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
  const fullPath = path.join(MOD_ROOT, relFile);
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

        return {
          id,
          nameKey,
          locName: loc[nameKey]?.value || loc[id]?.value || '',
          locDesc: loc[`${id}_desc`]?.value || '',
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
  const fullPath = path.join(MOD_ROOT, relFile);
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
];

export function deleteModFile(relFile) {
  const norm = String(relFile || '').replace(/\\/g, '/').replace(/^\/+/, '');
  if (!ALLOWED_DELETE_PREFIXES.some((p) => norm.startsWith(p)) || norm.includes('..')) {
    throw new Error('Deleting this file path is not allowed');
  }
  const fullPath = path.join(MOD_ROOT, norm);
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
    const re = new RegExp(`^\\s*recruit_character\\s*=\\s*${rid}\\s*\\r?\\n?`, 'gm');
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
