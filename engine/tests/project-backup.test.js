import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { execFileSync } from 'node:child_process';
import { backupProject, restoreProject } from '../dashboard/project-backup.js';
import { DocumentIndex } from '../dashboard/document-index.js';
import { HistoryIndex } from '../dashboard/history-index.js';

test('offline backup restores sources, histories and budgets, rebuilding the derived index', t => {
  const root = fs.realpathSync.native(fs.mkdtempSync(path.join(os.tmpdir(), 'factory-backup-'))), home = path.join(root, 'project');
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  fs.mkdirSync(path.join(home, 'vault'), { recursive: true });
  fs.mkdirSync(path.join(home, '.factory'), { recursive: true });
  fs.writeFileSync(path.join(home, 'factory.psd1'), '@{}');
  fs.writeFileSync(path.join(home, 'vault', 'nota.md'), '# Nota\nContenido');
  fs.writeFileSync(path.join(home, '.factory', 'budget.json'), '{"version":1,"total":{"calls":3,"costUSD":0.1,"unknown":2},"tasks":{},"pending":{}}');
  fs.mkdirSync(path.join(home, '.factory', 'chat'));
  fs.writeFileSync(path.join(home, '.factory', 'chat', 'abc123.jsonl'), '{"rol":"usuario","texto":"Pregunta"}\n{"rol":"asistente","texto":"Respuesta"}\n');
  fs.writeFileSync(path.join(home, '.factory', 'state.json'), JSON.stringify({ status: 'pausada', task: path.join(home, 'vault', 'nota.md') }));
  let index = new DocumentIndex(home); index.sync(); index.close();
  const backup = path.join(root, 'backup'), restored = path.join(root, 'restored');
  assert.throws(() => backupProject(home, backup), /offline/);
  backupProject(home, backup, { offline: true });
  assert.equal(fs.existsSync(path.join(backup, '.factory', 'documents.sqlite')), false);
  assert.throws(() => backupProject(home, backup, { offline: true }), /existe/);
  restoreProject(backup, restored, { offline: true });
  assert.equal(fs.readFileSync(path.join(restored, 'vault', 'nota.md'), 'utf8'), '# Nota\nContenido');
  assert.equal(JSON.parse(fs.readFileSync(path.join(restored, '.factory', 'state.json'), 'utf8')).task, path.join(restored, 'vault', 'nota.md'));
  assert.equal(JSON.parse(fs.readFileSync(path.join(restored, '.factory', 'budget.json'), 'utf8')).total.calls, 3);
  index = new DocumentIndex(restored);
  try {
    index.sync(); assert.equal(index.search('contenido').total, 1);
    const history = new HistoryIndex(index.db, restored);
    assert.equal(history.conversation('abc123').records.length, 2);
  } finally { index.close(); }
  fs.writeFileSync(path.join(backup, 'vault', 'nota.md'), 'dañado');
  assert.throws(() => restoreProject(backup, path.join(root, 'bad-restore'), { offline: true }), /verificación/);
  assert.equal(fs.existsSync(path.join(root, 'bad-restore')), false);
  assert.throws(() => backupProject(home, path.join(home, 'nested'), { offline: true }), /dentro/);
  fs.writeFileSync(path.join(home, '.factory', 'state.json'), '{"status":"en curso"}');
  assert.throws(() => backupProject(home, path.join(root, 'active'), { offline: true }), /activo/);
});

test('restore rejects traversal and linked Git metadata instead of offering an incomplete recovery', t => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'factory-backup-invalid-'));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const home = path.join(root, 'project'), backup = path.join(root, 'backup');
  fs.mkdirSync(path.join(home, 'vault'), { recursive: true });
  fs.writeFileSync(path.join(home, 'factory.psd1'), '@{}');
  backupProject(home, backup, { offline: true });
  const manifestFile = path.join(backup, 'backup-manifest.json');
  const manifest = JSON.parse(fs.readFileSync(manifestFile, 'utf8'));
  manifest.entries[0].ruta = 'vault/../../fuera.md';
  fs.writeFileSync(manifestFile, JSON.stringify(manifest));
  assert.throws(() => restoreProject(backup, path.join(root, 'restored'), { offline: true }), /Ruta inválida/);
  fs.mkdirSync(path.join(home, 'target', '.git', 'worktrees', 'T-1'), { recursive: true });
  fs.writeFileSync(path.join(home, 'target', '.git', 'worktrees', 'T-1', 'gitdir'), 'ruta externa');
  assert.throws(() => backupProject(home, path.join(root, 'linked'), { offline: true }), /recuperación específica/);
  assert.equal(fs.existsSync(path.join(root, 'linked')), false);
});

test('portable worktrees resume at restored paths without changing any source Git pointers', t => {
  const root = fs.realpathSync.native(fs.mkdtempSync(path.join(os.tmpdir(), 'factory-backup-worktree-')));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const home = path.join(root, 'project'), target = path.join(home, 'target'), worktree = path.join(home, 'work', 'T-1');
  fs.mkdirSync(target, { recursive: true });
  fs.mkdirSync(path.join(home, 'vault'));
  fs.mkdirSync(path.join(home, '.factory'));
  fs.writeFileSync(path.join(home, 'factory.psd1'), '@{}');
  const git = (cwd, ...args) => execFileSync('git', ['-C', cwd, '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid', ...args], { encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] });
  git(target, 'init', '-q', '-b', 'main');
  fs.writeFileSync(path.join(target, 'base.txt'), 'Base');
  git(target, 'add', '.'); git(target, 'commit', '-qm', 'Fixture');
  git(target, 'worktree', 'add', '-q', '-b', 'factory/T-1', worktree);
  fs.writeFileSync(path.join(worktree, 'base.txt'), 'Borrador sin confirmar');
  fs.writeFileSync(path.join(home, '.factory', 'state.json'), JSON.stringify({ status: 'interrumpida', id: 'T-1', nextStage: 'build', worktree }));
  const sourcePointer = fs.readFileSync(path.join(worktree, '.git'), 'utf8');
  const sourceConfig = fs.readFileSync(path.join(target, '.git', 'config'), 'utf8');
  const backup = path.join(root, 'backup'), restored = path.join(root, 'restored');
  backupProject(home, backup, { offline: true });
  restoreProject(backup, restored, { offline: true });
  const restoredWork = path.join(restored, 'work', 'T-1'), restoredTarget = path.join(restored, 'target');
  assert.equal(git(restoredWork, 'branch', '--show-current').trim(), 'factory/T-1');
  assert.match(git(restoredWork, 'status', '--porcelain'), /M base\.txt/);
  assert.equal(git(restoredWork, 'rev-parse', 'HEAD'), git(worktree, 'rev-parse', 'HEAD'));
  assert.ok(!git(restoredTarget, 'worktree', 'list', '--porcelain').includes(home.replace(/\\/g, '/')));
  assert.equal(JSON.parse(fs.readFileSync(path.join(restored, '.factory', 'state.json'), 'utf8')).worktree, restoredWork);
  assert.equal(fs.readFileSync(path.join(worktree, '.git'), 'utf8'), sourcePointer);
  assert.equal(fs.readFileSync(path.join(target, '.git', 'config'), 'utf8'), sourceConfig);
});

test('backup canonicalizes Windows short-name aliases through the native realpath API', t => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'factory-backup-native-'));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const home = path.join(root, 'project'), backup = path.join(root, 'backup');
  fs.mkdirSync(path.join(home, 'vault'), { recursive: true });
  fs.writeFileSync(path.join(home, 'factory.psd1'), '@{}');
  fs.writeFileSync(path.join(home, 'vault', 'note.md'), '# Synthetic');
  fs.mkdirSync(path.join(home, '.factory'));
  fs.writeFileSync(path.join(home, '.factory', 'state.json'), JSON.stringify({ status: 'pausada', task: path.join(home, 'vault', 'note.md') }));
  const native = fs.realpathSync.native;
  const mock = t.mock.method(fs, 'realpathSync', () => { throw new Error('Legacy realpath can preserve 8.3 aliases'); });
  fs.realpathSync.native = native;
  try {
    backupProject(home, backup, { offline: true });
    assert.equal(JSON.parse(fs.readFileSync(path.join(backup, 'backup-manifest.json'))).sourceHome, native(home));
    const restored = path.join(root, 'restored');
    restoreProject(backup, restored, { offline: true });
    assert.equal(JSON.parse(fs.readFileSync(path.join(restored, '.factory', 'state.json'))).task, path.join(native(restored), 'vault', 'note.md'));
  } finally { mock.mock.restore(); }
});

test('adopted vaults become independent copies and cannot contain the backup destination through a junction', t => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'factory-backup-junction-'));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const home = path.join(root, 'project'), vault = path.join(root, 'knowledge'), alias = path.join(root, 'alias');
  fs.mkdirSync(home); fs.mkdirSync(vault);
  fs.writeFileSync(path.join(home, 'factory.psd1'), '@{}');
  fs.writeFileSync(path.join(vault, 'nota.md'), '# Adoptada');
  fs.symlinkSync(vault, path.join(home, 'vault'), 'junction');
  fs.symlinkSync(vault, alias, 'junction');
  assert.throws(() => backupProject(home, path.join(alias, 'nested'), { offline: true }), /dentro/);
  const backup = path.join(root, 'backup'), restored = path.join(root, 'restored');
  backupProject(home, backup, { offline: true }); restoreProject(backup, restored, { offline: true });
  assert.equal(fs.lstatSync(path.join(restored, 'vault')).isSymbolicLink(), false);
  assert.equal(fs.readFileSync(path.join(restored, 'vault', 'nota.md'), 'utf8'), '# Adoptada');
});

test('backup rejects late edits, additions and deletions before publishing any recovery copy', t => {
  const root = fs.realpathSync.native(fs.mkdtempSync(path.join(os.tmpdir(), 'factory-backup-race-')));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  for (const change of ['edit', 'add', 'delete']) {
    const home = path.join(root, change), backup = path.join(root, `${change}-backup`);
    fs.mkdirSync(path.join(home, 'vault'), { recursive: true });
    const first = path.join(home, 'vault', 'a.md'), last = path.join(home, 'vault', 'z.md');
    fs.writeFileSync(path.join(home, 'factory.psd1'), '@{}');
    fs.writeFileSync(first, 'Original');
    fs.writeFileSync(last, 'Last');
    const originalCopy = fs.copyFileSync;
    const mock = t.mock.method(fs, 'copyFileSync', (source, destination, ...args) => {
      originalCopy(source, destination, ...args);
      if (source !== last) return;
      if (change === 'edit') fs.writeFileSync(first, 'Modified');
      else if (change === 'add') fs.writeFileSync(path.join(home, 'vault', 'new.md'), 'Added');
      else fs.unlinkSync(first);
    });
    try { assert.throws(() => backupProject(home, backup, { offline: true }), /cambió durante la copia/); }
    finally { mock.mock.restore(); }
    assert.equal(fs.existsSync(backup), false);
    assert.ok(!fs.readdirSync(root).some(name => name.startsWith(`${change}-backup.partial-`)));
    assert.equal(fs.readFileSync(last, 'utf8'), 'Last');
  }
});
