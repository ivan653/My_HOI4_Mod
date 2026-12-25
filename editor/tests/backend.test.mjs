import test from 'node:test';
import assert from 'node:assert/strict';
import path from 'node:path';
import { parseClausewitz, serializeClausewitz } from '../server/clausewitz.js';
import {
  resolveModPath,
  loadIdeaFiles,
  loadDecisionFiles,
} from '../server/modIndex.js';
import { validateMod } from '../server/validator.js';
import { findUsages, safeRenameId, listDevTools } from '../server/devTools.js';

test('clausewitz: preserves rgb/hsv color blocks on round-trip', () => {
  const src = 'color = rgb { 200 100 50 }\ncolor_ui = hsv { 0.5 0.8 0.9 }';
  const ast = parseClausewitz(src);
  assert.equal(ast.diagnostics.length, 0);
  const out = serializeClausewitz(ast).trim();
  assert.equal(out, src);
});

test('clausewitz: preserves \\n and \\t escapes inside quoted strings', () => {
  const src = 'title = "Hello\\nWorld\\t!"';
  const ast = parseClausewitz(src);
  assert.equal(ast.diagnostics.length, 0);
  const out = serializeClausewitz(ast).trim();
  assert.equal(out, src);
});

test('clausewitz: does not drop key when comment appears between = and value', () => {
  const src = 'key = # inline note\nvalue';
  const ast = parseClausewitz(src);
  assert.equal(ast.diagnostics.length, 0);
  const prop = ast.children.find((c) => c.type === 'prop');
  assert.equal(prop?.key, 'key');
  assert.equal(prop?.value, 'value');
});

test('clausewitz: reports line/col diagnostics for unmatched braces', () => {
  const ast = parseClausewitz('a = {\n  b = 1\n}\n}');
  assert.ok(ast.diagnostics.length >= 1);
  assert.equal(ast.diagnostics[0].line, 4);
});

test('security: resolveModPath blocks path traversal attempts', () => {
  assert.throws(() => resolveModPath('../../etc/passwd'), /Path traversal rejected/);
  assert.throws(() => resolveModPath('../PROJECT_INSTRUCTIONS.md'), /Path traversal rejected/);
  assert.throws(() => resolveModPath('common/../../secret.txt'), /Path traversal rejected/);
  const ok = resolveModPath('common/national_focus/HLS_focus.txt');
  assert.ok(ok.endsWith(path.join('mod', 'common', 'national_focus', 'HLS_focus.txt')));
});

test('modIndex: preserves mobilization_laws categoryProps (law = yes, use_list_view = yes)', () => {
  const ideaFiles = loadIdeaFiles();
  const mp = ideaFiles.find((f) => f.file.includes('_manpower.txt'));
  assert.ok(mp, '_manpower.txt should exist');
  const mob = mp.categories.find((c) => c.category === 'mobilization_laws');
  assert.ok(mob, 'mobilization_laws category should exist');
  assert.ok(mob.categoryProps.some((p) => p.key === 'law' && p.value === 'yes'));
  assert.ok(mob.categoryProps.some((p) => p.key === 'use_list_view' && p.value === 'yes'));
});

test('modIndex: preserves scripted_gui in decision categories', () => {
  const { categories } = loadDecisionFiles();
  const migFile = categories.find((f) => f.categories.some((c) => c.id === 'migration_control_category'));
  assert.ok(migFile, 'migration_control_category should exist');
  const cat = migFile.categories.find((c) => c.id === 'migration_control_category');
  assert.ok(cat.extraChildren.some((c) => c.key === 'scripted_gui'));
});

test('validator: passes with 0 errors and does not false-positive on vanilla manpower laws', () => {
  const res = validateMod();
  assert.equal(res.summary.errors, 0);
  const vanillaFalsePos = res.issues.find((i) => i.itemId === 'disarmed_nation');
  assert.equal(vanillaFalsePos, undefined);
});

test('devTools: findUsages, safeRenameId dry-run, and listDevTools work on real mod', () => {
  const usages = findUsages('HLS_defend_holoskiv');
  assert.ok(usages.total > 0);
  const dry = safeRenameId('HLS_defend_holoskiv', 'HLS_defend_holoskiv_renamed', true);
  assert.equal(dry.dryRun, true);
  assert.ok(dry.totalReplacements > 0);
  const tools = listDevTools();
  assert.ok(tools.some((t) => t.id === 'simulate_hls_crisis' && t.available));
});
