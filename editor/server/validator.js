import fs from 'fs';
import path from 'path';
import {
  MOD_ROOT,
  getModIndex,
  loadFocusTrees,
  loadEventFiles,
  loadDecisionFiles,
  loadIdeaFiles,
  loadAllLocalisation,
} from './modIndex.js';
import { getVanillaLocalisationKeys } from './assets.js';
import { detectParadoxUserDir } from './hoi4Sync.js';

export function validateMod() {
  const issues = [];
  const index = getModIndex();
  const loc = loadAllLocalisation('english').merged;
  const vanillaLoc = getVanillaLocalisationKeys();
  const hasLoc = (key) => Boolean(loc[key] || vanillaLoc.has(key));

  const trees = loadFocusTrees();
  const eventFiles = loadEventFiles();
  const { categories: catFiles, decisionFiles } = loadDecisionFiles();
  const ideaFiles = loadIdeaFiles();

  // Pre-collect all shared_focus IDs so country trees referencing them don't false-positive
  const sharedFocusIds = new Set();
  for (const tf of trees) {
    for (const tree of tf.trees) {
      if (tree.isShared) {
        for (const foc of tree.focuses) {
          if (foc.id) sharedFocusIds.add(foc.id);
        }
      }
    }
  }

  // 1. Focus trees validation
  let hasDefaultTree = false;
  const allFocusIds = new Set();

  for (const tf of trees) {
    for (const tree of tf.trees) {
      if (tree.default) hasDefaultTree = true;
      const localIds = new Set(tree.focuses.map((f) => f.id));

      for (const foc of tree.focuses) {
        if (!foc.id) {
          issues.push({
            severity: 'error',
            module: 'focuses',
            file: tf.file,
            message: `Фокус без ID у дереві "${tree.id}"`,
          });
          continue;
        }
        if (allFocusIds.has(foc.id)) {
          issues.push({
            severity: 'error',
            module: 'focuses',
            file: tf.file,
            itemId: foc.id,
            message: `Дублікат ID фокусу "${foc.id}"`,
          });
        }
        allFocusIds.add(foc.id);

        if (!hasLoc(foc.id)) {
          issues.push({
            severity: 'warning',
            module: 'localisation',
            file: tf.file,
            itemId: foc.id,
            quickFix: { type: 'create_loc', key: foc.id, defaultValue: foc.id.replace(/_/g, ' ') },
            message: `Відсутня локалізація назви для фокусу "${foc.id}"`,
          });
        }

        for (const group of foc.prerequisites || []) {
          for (const pid of group) {
            if (!localIds.has(pid) && !sharedFocusIds.has(pid)) {
              issues.push({
                severity: 'error',
                module: 'focuses',
                file: tf.file,
                itemId: foc.id,
                message: `Фокус "${foc.id}" посилається на неіснуючий prerequisite "${pid}"`,
              });
            }
          }
        }
        for (const mid of foc.mutually_exclusive || []) {
          if (!localIds.has(mid) && !sharedFocusIds.has(mid)) {
            issues.push({
              severity: 'error',
              module: 'focuses',
              file: tf.file,
              itemId: foc.id,
              message: `Фокус "${foc.id}" посилається на неіснуючий mutually_exclusive "${mid}"`,
            });
          }
        }
        if (foc.relative_position_id && !localIds.has(foc.relative_position_id) && !sharedFocusIds.has(foc.relative_position_id)) {
          issues.push({
            severity: 'error',
            module: 'focuses',
            file: tf.file,
            itemId: foc.id,
            message: `Фокус "${foc.id}" має relative_position_id "${foc.relative_position_id}", якого немає в дереві`,
          });
        }
      }
    }
  }

  if (!hasDefaultTree) {
    issues.push({
      severity: 'error',
      module: 'focuses',
      file: 'common/national_focus/',
      message: 'Жодне дерево фокусів не має default = yes (HOI4 1.20 впаде з SIGSEGV без базового дерева)',
    });
  }

  // 2. Events validation
  const seenEventIds = new Set();
  for (const ef of eventFiles) {
    const nsSet = new Set(ef.namespaces);
    for (const ev of ef.events) {
      if (!ev.id) {
        issues.push({
          severity: 'error',
          module: 'events',
          file: ef.file,
          message: 'Подія без ID',
        });
        continue;
      }
      if (seenEventIds.has(ev.id)) {
        issues.push({
          severity: 'error',
          module: 'events',
          file: ef.file,
          itemId: ev.id,
          message: `Дублікат ID події "${ev.id}"`,
        });
      }
      seenEventIds.add(ev.id);

      const dotIdx = ev.id.indexOf('.');
      if (dotIdx > 0) {
        const ns = ev.id.slice(0, dotIdx);
        if (!nsSet.has(ns)) {
          issues.push({
            severity: 'error',
            module: 'events',
            file: ef.file,
            itemId: ev.id,
            message: `Простір імен "${ns}" не оголошений через add_namespace у файлі ${ef.file}`,
          });
        }
      }

      if (!ev.hidden) {
        if (!hasLoc(ev.title)) {
          issues.push({
            severity: 'warning',
            module: 'localisation',
            file: ef.file,
            itemId: ev.id,
            quickFix: { type: 'create_loc', key: ev.title, defaultValue: ev.title },
            message: `Відсутній переклад заголовку події "${ev.title}"`,
          });
        }
        if ((ev.options || []).length === 0) {
          issues.push({
            severity: 'warning',
            module: 'events',
            file: ef.file,
            itemId: ev.id,
            message: `Видима подія "${ev.id}" не має жодного варіанту відповіді (option)`,
          });
        }
      }
    }
  }

  // 3. Decisions validation (+ custom_cost_text_blocked HOI4 1.20 check)
  const definedCats = new Set();
  for (const cf of catFiles) {
    for (const c of cf.categories) definedCats.add(c.id);
  }
  for (const df of decisionFiles) {
    for (const g of df.groups) {
      if (!definedCats.has(g.category)) {
        issues.push({
          severity: 'warning',
          module: 'decisions',
          file: df.file,
          itemId: g.category,
          message: `Категорія рішень "${g.category}" не знайдена в common/decisions/categories/`,
        });
      }
      for (const d of g.decisions) {
        if (!hasLoc(d.id)) {
          issues.push({
            severity: 'warning',
            module: 'localisation',
            file: df.file,
            itemId: d.id,
            quickFix: { type: 'create_loc', key: d.id, defaultValue: d.id.replace(/_/g, ' ') },
            message: `Відсутня локалізація для рішення "${d.id}"`,
          });
        }
        const customCostNode = (d.extraChildren || []).find(
          (c) => c.type === 'prop' && c.key === 'custom_cost_text'
        );
        if (customCostNode?.value) {
          const blockedKey = `${customCostNode.value}_blocked`;
          if (!hasLoc(blockedKey)) {
            issues.push({
              severity: 'warning',
              module: 'localisation',
              file: df.file,
              itemId: d.id,
              quickFix: { type: 'create_loc', key: blockedKey, defaultValue: loc[customCostNode.value]?.value || blockedKey },
              message: `Рішення "${d.id}" має custom_cost_text="${customCostNode.value}", але відсутній обов'язковий ключ "${blockedKey}"`,
            });
          }
        }
      }
    }
  }

  // 4. Ideas validation (+ mobilization_laws HOI4 1.20 invariant)
  for (const inf of ideaFiles) {
    for (const cat of inf.categories) {
      if (cat.category === 'mobilization_laws') {
        const props = cat.categoryProps || [];
        const hasLaw = props.some((p) => p.key === 'law' && p.value === 'yes');
        const hasListView = props.some((p) => p.key === 'use_list_view' && p.value === 'yes');
        if (!hasLaw || !hasListView) {
          issues.push({
            severity: 'error',
            module: 'ideas',
            file: inf.file,
            itemId: 'mobilization_laws',
            message: 'Категорія mobilization_laws повинна містити law = yes та use_list_view = yes (інакше дивізії видаляться на 1936.01.01.13)',
          });
        }
      }
      for (const idea of cat.ideas) {
        if (!hasLoc(idea.id)) {
          issues.push({
            severity: 'warning',
            module: 'localisation',
            file: inf.file,
            itemId: idea.id,
            quickFix: { type: 'create_loc', key: idea.id, defaultValue: idea.id.replace(/_/g, ' ') },
            message: `Відсутня локалізація для національного духу "${idea.id}"`,
          });
        }
      }
    }
  }

  // 5. HOI4 1.20 Engine Invariants (UTF-8 BOM on .yml, buildings.txt blank lines, descriptor.mod sync)
  const locDir = path.join(MOD_ROOT, 'localisation', 'english');
  if (fs.existsSync(locDir)) {
    for (const entry of fs.readdirSync(locDir)) {
      if (!entry.endsWith('.yml')) continue;
      const full = path.join(locDir, entry);
      try {
        const buf = fs.readFileSync(full);
        if (buf.length < 3 || buf[0] !== 0xef || buf[1] !== 0xbb || buf[2] !== 0xbf) {
          issues.push({
            severity: 'error',
            module: 'localisation',
            file: `localisation/english/${entry}`,
            message: `Файл локалізації "${entry}" не має UTF-8 BOM (HOI4 не прочитає цей файл!)`,
          });
        }
      } catch {
        // ignore
      }
    }
  }

  const buildingsPath = path.join(MOD_ROOT, 'map', 'buildings.txt');
  if (fs.existsSync(buildingsPath)) {
    try {
      const raw = fs.readFileSync(buildingsPath, 'utf8');
      if (/\r?\n\s*\r?\n\s*$/.test(raw)) {
        issues.push({
          severity: 'warning',
          module: 'map',
          file: 'map/buildings.txt',
          message: 'У map/buildings.txt є порожні рядки в кінці файлу (викликає invalid arguments count у HOI4 1.20)',
        });
      }
    } catch {
      // ignore
    }
  }

  // Check replace_path sync between mod/descriptor.mod and Paradox user dir descriptor
  const modDescPath = path.join(MOD_ROOT, 'descriptor.mod');
  const userDescPath = path.join(detectParadoxUserDir(), 'mod', 'my_hoi4_mod.mod');
  if (fs.existsSync(modDescPath) && fs.existsSync(userDescPath)) {
    try {
      const extractReplace = (p) =>
        fs
          .readFileSync(p, 'utf8')
          .split(/\r?\n/)
          .map((l) => l.trim())
          .filter((l) => l.startsWith('replace_path='))
          .sort()
          .join('|');
      if (extractReplace(modDescPath) !== extractReplace(userDescPath)) {
        issues.push({
          severity: 'warning',
          module: 'hoi4_sync',
          file: 'descriptor.mod',
          message: 'Список replace_path у mod/descriptor.mod відрізняється від Paradox User Data/mod/my_hoi4_mod.mod — натисніть «Синхронізувати HOI4»',
        });
      }
    } catch {
      // ignore
    }
  }

  return {
    summary: {
      errors: issues.filter((i) => i.severity === 'error').length,
      warnings: issues.filter((i) => i.severity === 'warning').length,
      countries: index.countries.length,
      states: index.states.length,
      focuses: index.focuses.length,
      events: index.events.length,
      ideas: index.ideas.length,
    },
    issues,
  };
}
