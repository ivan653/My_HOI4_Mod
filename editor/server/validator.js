import {
  getModIndex,
  loadFocusTrees,
  loadEventFiles,
  loadDecisionFiles,
  loadIdeaFiles,
  loadAllLocalisation,
} from './modIndex.js';

export function validateMod() {
  const issues = [];
  const index = getModIndex();
  const loc = loadAllLocalisation('english').merged;
  const trees = loadFocusTrees();
  const eventFiles = loadEventFiles();
  const { categories: catFiles, decisionFiles } = loadDecisionFiles();
  const ideaFiles = loadIdeaFiles();

  // 1. Focus trees validation
  let hasDefaultTree = false;
  const allFocusIds = new Set();
  const treeFocusSets = [];

  for (const tf of trees) {
    for (const tree of tf.trees) {
      if (tree.default) hasDefaultTree = true;
      const localIds = new Set(tree.focuses.map((f) => f.id));
      treeFocusSets.push({ file: tf.file, treeId: tree.id, ids: localIds, focuses: tree.focuses });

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

        if (!loc[foc.id]) {
          issues.push({
            severity: 'warning',
            module: 'localisation',
            file: tf.file,
            itemId: foc.id,
            message: `Відсутня локалізація назви для фокусу "${foc.id}"`,
          });
        }

        for (const group of foc.prerequisites || []) {
          for (const pid of group) {
            if (!localIds.has(pid)) {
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
          if (!localIds.has(mid)) {
            issues.push({
              severity: 'error',
              module: 'focuses',
              file: tf.file,
              itemId: foc.id,
              message: `Фокус "${foc.id}" посилається на неіснуючий mutually_exclusive "${mid}"`,
            });
          }
        }
        if (foc.relative_position_id && !localIds.has(foc.relative_position_id)) {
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
        if (!loc[ev.title]) {
          issues.push({
            severity: 'warning',
            module: 'localisation',
            file: ef.file,
            itemId: ev.id,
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

  // 3. Decisions validation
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
        if (!loc[d.id]) {
          issues.push({
            severity: 'warning',
            module: 'localisation',
            file: df.file,
            itemId: d.id,
            message: `Відсутня локалізація для рішення "${d.id}"`,
          });
        }
      }
    }
  }

  // 4. Ideas validation
  for (const inf of ideaFiles) {
    for (const cat of inf.categories) {
      for (const idea of cat.ideas) {
        if (!loc[idea.id]) {
          issues.push({
            severity: 'warning',
            module: 'localisation',
            file: inf.file,
            itemId: idea.id,
            message: `Відсутня локалізація для національного духу "${idea.id}"`,
          });
        }
      }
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
