import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { execFileSync, spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { backupProject, restoreProject, inspectProjectGit, renameWithRetry } from '../dashboard/project-backup.js';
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
  const report = inspectProjectGit(home);
  assert.equal(report.compatible, false);
  assert.ok(report.findings.some(f => f.code === 'external-worktree' && f.severity === 'blocker'));
  assert.throws(() => backupProject(home, path.join(root, 'linked'), { offline: true }), /Disposición Git no recuperable automáticamente/);
  assert.equal(fs.existsSync(path.join(root, 'linked')), false);
});

test('Git inspection is read-only and reports detached HEAD/remotes without exposing URLs', t => {
  const root = fs.realpathSync.native(fs.mkdtempSync(path.join(os.tmpdir(), 'factory-backup-git-inspect-')));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const home = path.join(root, 'project'), target = path.join(home, 'target');
  fs.mkdirSync(path.join(home, 'vault'), { recursive: true });
  fs.writeFileSync(path.join(home, 'factory.psd1'), '@{}');
  fs.mkdirSync(target);
  const git = (...args) => execFileSync('git', ['-C', target, '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid', ...args], { encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] });
  git('init', '-q', '-b', 'main');
  fs.writeFileSync(path.join(target, 'base.txt'), 'Base');
  git('add', '.'); git('commit', '-qm', 'Fixture');
  git('remote', 'add', 'origin', 'https://example.invalid/repo.git');
  git('remote', 'add', 'PrRemote', 'https://example.invalid/pr.git');
  git('checkout', '--detach', 'HEAD');
  const configBefore = fs.readFileSync(path.join(target, '.git', 'config'));
  const headBefore = fs.readFileSync(path.join(target, '.git', 'HEAD'));
  const report = inspectProjectGit(home);
  assert.equal(report.compatible, true);
  assert.equal(report.branch, null);
  assert.deepEqual(report.remotes, ['origin', 'PrRemote']);
  assert.ok(report.findings.some(f => f.code === 'detached-head' && f.severity === 'warning'));
  assert.ok(report.findings.some(f => f.code === 'remotes-preserved'));
  assert.doesNotMatch(JSON.stringify(report), /example\.invalid/);
  assert.deepEqual(fs.readFileSync(path.join(target, '.git', 'config')), configBefore);
  assert.deepEqual(fs.readFileSync(path.join(target, '.git', 'HEAD')), headBefore);
  const cliReport = execFileSync(process.execPath, [fileURLToPath(new URL('../dashboard/project-backup.js', import.meta.url)), 'inspect', home], { encoding: 'utf8' });
  assert.deepEqual(JSON.parse(cliReport).remotes, ['origin', 'PrRemote']);

  const backup = path.join(root, 'backup'), restored = path.join(root, 'restored');
  const created = backupProject(home, backup, { offline: true });
  assert.ok(created.warnings.some(f => f.code === 'detached-head'));
  restoreProject(backup, restored, { offline: true });
  const restoredGit = (...args) => execFileSync('git', ['-C', path.join(restored, 'target'), ...args], { encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] });
  assert.equal(restoredGit('rev-parse', 'HEAD'), git('rev-parse', 'HEAD'));
  assert.deepEqual(restoredGit('remote').trim().split(/\r?\n/), ['PrRemote', 'origin']);
});

test('Git inspection explains external gitdirs and nested repositories without mutating either source', t => {
  const root = fs.realpathSync.native(fs.mkdtempSync(path.join(os.tmpdir(), 'factory-backup-git-layout-')));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const home = path.join(root, 'project'), target = path.join(home, 'target'), external = path.join(root, 'external.git');
  fs.mkdirSync(path.join(home, 'vault'), { recursive: true });
  fs.mkdirSync(target, { recursive: true });
  fs.writeFileSync(path.join(home, 'factory.psd1'), '@{}');
  fs.mkdirSync(external);
  fs.writeFileSync(path.join(target, '.git'), `gitdir: ${external}\n`);
  const pointerBefore = fs.readFileSync(path.join(target, '.git'));
  let report = inspectProjectGit(home);
  assert.equal(report.compatible, false);
  assert.ok(report.findings.some(f => f.code === 'external-gitdir' && /no sigue ni copia almacenes externos/.test(f.message)));
  assert.throws(() => backupProject(home, path.join(root, 'external-backup'), { offline: true }), /Disposición Git no recuperable automáticamente/);
  assert.deepEqual(fs.readFileSync(path.join(target, '.git')), pointerBefore);
  assert.equal(fs.existsSync(path.join(root, 'external-backup')), false);

  fs.rmSync(path.join(target, '.git'));
  const git = (...args) => execFileSync('git', ['-C', target, '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid', ...args], { encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] });
  git('init', '-q', '-b', 'main');
  fs.mkdirSync(path.join(target, 'vendor', 'submodule'), { recursive: true });
  fs.writeFileSync(path.join(target, 'vendor', 'submodule', '.git'), 'gitdir: ../.git/modules/submodule\n');
  report = inspectProjectGit(home);
  assert.equal(report.compatible, false);
  assert.ok(report.findings.some(f => f.code === 'nested-git-repository' && /submódulo/.test(f.message)));
});

test('Git inspection blocks embedded remote credentials, alternates and a non-directory target', t => {
  const root = fs.realpathSync.native(fs.mkdtempSync(path.join(os.tmpdir(), 'factory-backup-git-blockers-')));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const home = path.join(root, 'project'), target = path.join(home, 'target'), gitDir = path.join(target, '.git');
  fs.mkdirSync(path.join(home, 'vault'), { recursive: true });
  fs.mkdirSync(path.join(gitDir, 'objects', 'info'), { recursive: true });
  fs.writeFileSync(path.join(home, 'factory.psd1'), '@{}');
  fs.writeFileSync(path.join(gitDir, 'HEAD'), 'ref: refs/heads/main\n');
  fs.writeFileSync(path.join(gitDir, 'config'), '[remote "origin"]\n\turl = https://super-secret-token@example.invalid/repo.git\n');
  fs.writeFileSync(path.join(gitDir, 'objects', 'info', 'alternates'), 'C:/private/objects\n');
  const configBefore = fs.readFileSync(path.join(gitDir, 'config'));
  const alternatesBefore = fs.readFileSync(path.join(gitDir, 'objects', 'info', 'alternates'));
  let report = inspectProjectGit(home);
  assert.equal(report.compatible, false);
  assert.ok(report.findings.some(f => f.code === 'remote-credentials'));
  assert.ok(report.findings.some(f => f.code === 'git-alternates'));
  assert.doesNotMatch(JSON.stringify(report), /super-secret-token|example\.invalid|C:\/private/);
  assert.deepEqual(fs.readFileSync(path.join(gitDir, 'config')), configBefore);
  assert.deepEqual(fs.readFileSync(path.join(gitDir, 'objects', 'info', 'alternates')), alternatesBefore);
  const cli = spawnSync(process.execPath, [fileURLToPath(new URL('../dashboard/project-backup.js', import.meta.url)), 'inspect', home], { encoding: 'utf8' });
  assert.equal(cli.status, 2);
  assert.doesNotMatch(cli.stdout, /super-secret-token|example\.invalid|C:\/private/);
  assert.equal(JSON.parse(cli.stdout).compatible, false);
  assert.throws(() => backupProject(home, path.join(root, 'credential-backup'), { offline: true }), /Disposición Git no recuperable automáticamente/);

  fs.rmSync(target, { recursive: true, force: true });
  fs.writeFileSync(target, 'not a directory');
  report = inspectProjectGit(home);
  assert.equal(report.compatible, false);
  assert.ok(report.findings.some(f => f.code === 'target-not-directory'));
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

test('the final rename retries transient Windows locks and gives up on real errors', () => {
  const fail = codes => { let n = 0; return { calls: () => n, rename: () => { const code = codes[n++]; if (code) throw Object.assign(new Error(code), { code }); } }; };
  const busy = fail(['EPERM', 'EBUSY']);
  renameWithRetry('a', path.join(os.tmpdir(), 'no-existe-' + process.pid), { delayMs: 1, rename: busy.rename });
  assert.equal(busy.calls(), 3);
  const missing = fail(['ENOENT']);
  assert.throws(() => renameWithRetry('a', 'b', { delayMs: 1, rename: missing.rename }), { code: 'ENOENT' });
  assert.equal(missing.calls(), 1);
  const locked = fail(Array(8).fill('EPERM'));
  assert.throws(() => renameWithRetry('a', path.join(os.tmpdir(), 'no-existe-' + process.pid), { attempts: 3, delayMs: 1, rename: locked.rename }), { code: 'EPERM' });
  assert.equal(locked.calls(), 3);
});
