import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import crypto from 'node:crypto';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { buildPackage, verifyPackage, installPackage, uninstallPackage, signPackage, verifySignedPackage, prepareUpdate } from '../scripts/offline-package.mjs';
import { backupProject, restoreProject } from '../dashboard/project-backup.js';

function fixture(t) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'factory-package-'));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const source = path.join(root, 'source');
  const put = (name, data) => {
    const file = path.join(source, ...name.split('/'));
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, data);
  };
  for (const name of ['LICENSE', 'README.md', 'GUIA_DE_USO.md', 'GUIA_CONFIGURACION.md', 'GUIA_DISTRIBUCION.md', 'Abrir dashboard.bat', 'Instalar acceso directo.ps1', 'engine/vault-required.json', 'engine/VERSION', 'engine/dashboard/server.js', 'engine/scripts/open-dashboard.ps1', 'engine/scripts/factory.ps1', 'engine/scripts/engine-queue.ps1', 'engine/scripts/api-runner.mjs', 'engine/prompts/builder.md', 'template/factory.psd1']) put(name, `fixture: ${name}`);
  put('engine/VERSION', '0.2.0-beta.1\n');
  put('engine/package.json', '{"version":"0.2.0-beta.1","type":"module"}');
  for (const name of ['engine/projects.json', 'engine/providers.json', 'engine/scripts/.env', 'template/.factory/state.json', 'template/.git/config']) put(name, 'PRIVATE-MUST-NOT-SHIP');
  return { root, source, put, bundle: path.join(root, 'bundle'), installed: path.join(root, 'installed') };
}
test('offline package excludes private data, verifies hashes and installs without executing scripts', t => {
  const f = fixture(t), built = buildPackage(f.source, f.bundle);
  assert.equal(built.version, '0.2.0-beta.1');
  const manifest = verifyPackage(f.bundle, built.manifestSha256);
  assert.equal(manifest.files.length, built.files);
  assert.ok(manifest.files.some(r => r.path === 'LICENSE'));
  assert.ok(manifest.files.some(r => r.path === 'engine/VERSION'));
  assert.ok(manifest.files.some(r => r.path === 'engine/scripts/api-runner.mjs'));
  assert.ok(!manifest.files.some(r => /providers|projects|\.env|\.factory|\.git\//.test(r.path)));
  assert.equal(installPackage(f.bundle, f.installed, built.manifestSha256).version, built.version);
  assert.deepEqual(verifyPackage(f.installed, built.manifestSha256), manifest);
  assert.equal(fs.readFileSync(path.join(f.installed, 'LICENSE'), 'utf8'), 'fixture: LICENSE');
  assert.throws(() => installPackage(f.bundle, f.installed, built.manifestSha256), /ya existe/);
  assert.throws(() => buildPackage(f.source, path.join(f.source, 'nested')), /fuera/);
});

test('engine version file and package metadata must match before distribution', t => {
  const f = fixture(t);
  f.put('engine/VERSION', '0.2.0-beta.2\n');
  assert.throws(() => buildPackage(f.source, f.bundle), /VERSION no coincide/);
  assert.equal(fs.existsSync(f.bundle), false);
});
test('modified files, unknown files, altered manifests and missing trust digest fail explicitly', t => {
  const f = fixture(t), { manifestSha256 } = buildPackage(f.source, f.bundle);
  assert.throws(() => verifyPackage(f.bundle), /fuente de confianza/);
  assert.throws(() => verifyPackage(f.bundle, '0'.repeat(64)), /manifiesto/);
  fs.writeFileSync(path.join(f.bundle, 'extra.txt'), 'extra');
  assert.throws(() => verifyPackage(f.bundle, manifestSha256), /no declarados/);
  fs.rmSync(path.join(f.bundle, 'extra.txt'));
  fs.mkdirSync(path.join(f.bundle, '.factory'));
  fs.writeFileSync(path.join(f.bundle, '.factory', 'private.json'), '{}');
  assert.throws(() => verifyPackage(f.bundle, manifestSha256), /no declarados/);
  fs.rmSync(path.join(f.bundle, '.factory'), { recursive: true });
  fs.writeFileSync(path.join(f.bundle, 'README.md'), 'tampered');
  assert.throws(() => installPackage(f.bundle, f.installed, manifestSha256), /modificado/);
  assert.equal(fs.existsSync(f.installed), false);
});
test('traversal paths and duplicate records are rejected even with a matching manifest digest', t => {
  const f = fixture(t);
  buildPackage(f.source, f.bundle);
  const file = path.join(f.bundle, 'factory-package.json'), original = JSON.parse(fs.readFileSync(file));
  for (const entry of [{ path: '../README.md' }, original.files[0]]) {
    const raw = JSON.stringify({ ...original, files: [...original.files, entry] });
    fs.writeFileSync(file, raw);
    const digest = crypto.createHash('sha256').update(raw).digest('hex');
    assert.throws(() => verifyPackage(f.bundle, digest), /Ruta no permitida o duplicada/);
  }
});
test('source links and incomplete bundles are refused without modifying destination', t => {
  const f = fixture(t);
  fs.rmSync(path.join(f.source, 'engine', 'dashboard', 'server.js'));
  assert.throws(() => buildPackage(f.source, f.bundle), /incompleto/);
  assert.equal(fs.existsSync(f.bundle), false);
  f.put('engine/dashboard/server.js', 'fixture');
  fs.mkdirSync(path.join(f.root, 'outside'));
  fs.symlinkSync(path.join(f.root, 'outside'), path.join(f.source, 'template', 'linked'), process.platform === 'win32' ? 'junction' : 'dir');
  assert.throws(() => buildPackage(f.source, f.bundle), /enlaces/);
  assert.equal(fs.existsSync(f.bundle), false);
});

test('offline uninstall removes only unchanged payload files, preserving private and modified data', t => {
  const f = fixture(t), built = buildPackage(f.source, f.bundle);
  installPackage(f.bundle, f.installed, built.manifestSha256);
  const registry = path.join(f.installed, 'engine', 'projects.json'), changed = path.join(f.installed, 'README.md');
  fs.writeFileSync(registry, '{"mine":"C:\\\\private-project"}');
  fs.writeFileSync(changed, 'user modifications');
  assert.throws(() => uninstallPackage(f.installed, built.manifestSha256), /offline/);
  const result = uninstallPackage(f.installed, built.manifestSha256, { offline: true });
  assert.equal(result.removed, built.files - 1);
  assert.deepEqual(result.retained, ['README.md']);
  assert.equal(fs.readFileSync(changed, 'utf8'), 'user modifications');
  assert.equal(fs.readFileSync(registry, 'utf8'), '{"mine":"C:\\\\private-project"}');
  assert.ok(fs.existsSync(path.join(f.installed, 'factory-package.json')));
  assert.equal(fs.existsSync(path.join(f.installed, 'engine', 'dashboard', 'server.js')), false);
  assert.equal(uninstallPackage(f.installed, built.manifestSha256, { offline: true }).removed, 0);
});

test('uninstall refuses directory links before deleting any payload file', t => {
  const f = fixture(t), built = buildPackage(f.source, f.bundle);
  installPackage(f.bundle, f.installed, built.manifestSha256);
  const dashboard = path.join(f.installed, 'engine', 'dashboard'), outside = path.join(f.root, 'outside');
  fs.renameSync(dashboard, outside);
  fs.symlinkSync(outside, dashboard, process.platform === 'win32' ? 'junction' : 'dir');
  assert.throws(() => uninstallPackage(f.installed, built.manifestSha256, { offline: true }), /enlaces/);
  assert.ok(fs.existsSync(path.join(f.installed, 'README.md')));
  assert.ok(fs.existsSync(path.join(outside, 'server.js')));
});

test('detached Ed25519 signature uses a trusted external public key and still verifies payload hashes', t => {
  const f = fixture(t), built = buildPackage(f.source, f.bundle);
  const keys = crypto.generateKeyPairSync('ed25519');
  const privatePem = keys.privateKey.export({ type: 'pkcs8', format: 'pem' });
  const publicPem = keys.publicKey.export({ type: 'spki', format: 'pem' });
  const signature = signPackage(f.bundle, built.manifestSha256, privatePem);
  assert.equal(verifySignedPackage(f.bundle, signature, publicPem).manifestSha256, built.manifestSha256);
  const wrongKey = crypto.generateKeyPairSync('ed25519').publicKey.export({ type: 'spki', format: 'pem' });
  assert.throws(() => verifySignedPackage(f.bundle, signature, wrongKey), /firma no corresponde/);
  fs.writeFileSync(path.join(f.bundle, 'README.md'), 'tampered payload');
  assert.throws(() => verifySignedPackage(f.bundle, signature, publicPem), /modificado/);
  assert.throws(() => signPackage(f.bundle, built.manifestSha256, privatePem), /modificado/);
  assert.throws(() => verifySignedPackage(f.bundle, 'invalid', publicPem), /Firma Ed25519/);
});

test('side-by-side offline update preserves local configuration and leaves the previous version intact', t => {
  const f = fixture(t), first = buildPackage(f.source, f.bundle);
  installPackage(f.bundle, f.installed, first.manifestSha256);
  const registry = path.join(f.installed, 'engine', 'projects.json');
  const providers = path.join(f.installed, 'engine', 'providers.json');
  fs.writeFileSync(registry, '{"mine":"C:\\\\external-project"}');
  fs.writeFileSync(providers, '{"encrypted":"synthetic-dpapi-blob"}');
  fs.mkdirSync(path.join(f.installed, 'local-data'));
  fs.writeFileSync(path.join(f.installed, 'local-data', 'note.md'), 'user knowledge');
  f.put('engine/package.json', '{"version":"0.3.0-beta.1","type":"module","license":"MIT"}');
  f.put('engine/VERSION', '0.3.0-beta.1\n');
  f.put('engine/dashboard/server.js', 'updated fixture server');
  const bundle = path.join(f.root, 'next-bundle'), destination = path.join(f.root, 'next-install');
  const next = buildPackage(f.source, bundle);
  assert.throws(() => prepareUpdate(f.installed, bundle, destination, first.manifestSha256, next.manifestSha256), /offline/);
  const result = prepareUpdate(f.installed, bundle, destination, first.manifestSha256, next.manifestSha256, { offline: true });
  assert.equal(result.activated, false);
  assert.equal(result.previousVersion, first.version);
  assert.equal(result.version, next.version);
  assert.equal(result.preservedFiles, 3);
  assert.equal(fs.readFileSync(path.join(destination, 'engine', 'projects.json'), 'utf8'), fs.readFileSync(registry, 'utf8'));
  assert.equal(fs.readFileSync(path.join(destination, 'engine', 'providers.json'), 'utf8'), fs.readFileSync(providers, 'utf8'));
  assert.equal(fs.readFileSync(path.join(destination, 'local-data', 'note.md'), 'utf8'), 'user knowledge');
  assert.equal(fs.readFileSync(path.join(f.installed, 'engine', 'dashboard', 'server.js'), 'utf8'), 'fixture: engine/dashboard/server.js');
  assert.equal(fs.readFileSync(path.join(destination, 'engine', 'dashboard', 'server.js'), 'utf8'), 'updated fixture server');
  assert.throws(() => prepareUpdate(f.installed, bundle, destination, first.manifestSha256, next.manifestSha256, { offline: true }), /ya existe/);
});

test('update refuses modified application files and private-data collisions without publishing a destination', t => {
  const f = fixture(t), first = buildPackage(f.source, f.bundle);
  installPackage(f.bundle, f.installed, first.manifestSha256);
  f.put('engine/dashboard/new.js', 'new application file');
  const bundle = path.join(f.root, 'next-bundle'), destination = path.join(f.root, 'next-install');
  const next = buildPackage(f.source, bundle);
  fs.writeFileSync(path.join(f.installed, 'engine', 'dashboard', 'new.js'), 'local user file');
  assert.throws(() => prepareUpdate(f.installed, bundle, destination, first.manifestSha256, next.manifestSha256, { offline: true }), /colisionan/);
  assert.equal(fs.existsSync(destination), false);
  fs.rmSync(path.join(f.installed, 'engine', 'dashboard', 'new.js'));
  fs.writeFileSync(path.join(f.installed, 'README.md'), 'user modified application docs');
  assert.throws(() => prepareUpdate(f.installed, bundle, destination, first.manifestSha256, next.manifestSha256, { offline: true }), /modificado/);
  assert.equal(fs.existsSync(destination), false);
  assert.equal(fs.readFileSync(path.join(f.installed, 'README.md'), 'utf8'), 'user modified application docs');
});

test('interrupted update removes only its staging copy and retains the original installation', t => {
  const f = fixture(t), first = buildPackage(f.source, f.bundle);
  installPackage(f.bundle, f.installed, first.manifestSha256);
  const next = path.join(f.root, 'next-install');
  fs.writeFileSync(path.join(f.installed, 'engine', 'projects.json'), '{"fixture":"C:\\\\external"}');
  const write = fs.writeFileSync;
  try {
    fs.writeFileSync = (file, ...args) => {
      if (String(file).includes('.factory-package-') && String(file).endsWith('projects.json')) throw new Error('simulated disk failure');
      return write(file, ...args);
    };
    assert.throws(() => prepareUpdate(f.installed, f.bundle, next, first.manifestSha256, first.manifestSha256, { offline: true }), /simulated disk failure/);
  } finally { fs.writeFileSync = write; }
  assert.equal(fs.existsSync(next), false);
  assert.equal(fs.readdirSync(f.root).some(name => name.startsWith('.factory-package-')), false);
  assert.equal(fs.readFileSync(path.join(f.installed, 'engine', 'projects.json'), 'utf8'), '{"fixture":"C:\\\\external"}');
  assert.ok(fs.existsSync(path.join(f.installed, 'engine', 'dashboard', 'server.js')));
});

test('real portable update starts the installed dashboard with copied fixture registry and MIT notice', async t => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'factory-real-update-'));
  const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
  let app;
  try {
    const bundle = path.join(root, 'bundle'), current = path.join(root, 'current'), next = path.join(root, 'next');
    const built = buildPackage(repo, bundle);
    const manifest = verifyPackage(bundle, built.manifestSha256);
    const requiredVault = JSON.parse(fs.readFileSync(path.join(repo, 'engine', 'vault-required.json'), 'utf8'));
    for (const name of requiredVault.files) assert.ok(manifest.files.some(file => file.path === `template/vault/${name}`), `Missing installed vault file: ${name}`);
    for (const name of ['builder', 'reviewer', 'spec_writer', 'triaje', 'documentation', 'release_manager', 'knowledge_curator']) assert.ok(manifest.files.some(file => file.path === `engine/prompts/${name}.md`));
    assert.ok(manifest.files.some(file => file.path === 'engine/scripts/optional-agents.ps1'));
    assert.ok(manifest.files.some(file => file.path === 'engine/scripts/api-runner.mjs'));
    assert.ok(manifest.files.some(file => file.path === 'template/vault/03_Arquitectura_y_Codigo/AGENTES_OPCIONALES.md'));
    assert.ok(manifest.files.some(file => file.path === '.github/skills/sube-conocimiento/SKILL.md'));
    installPackage(bundle, current, built.manifestSha256);
    const releaseSource = path.join(root, 'release-source'), releaseBundle = path.join(root, 'release-bundle');
    installPackage(bundle, releaseSource, built.manifestSha256);
    const releaseMetadata = path.join(releaseSource, 'engine', 'package.json');
    const metadata = JSON.parse(fs.readFileSync(releaseMetadata, 'utf8'));
    metadata.version = '0.2.0-beta.2';
    fs.writeFileSync(releaseMetadata, JSON.stringify(metadata));
    fs.writeFileSync(path.join(releaseSource, 'engine', 'VERSION'), '0.2.0-beta.2\n');
    const release = buildPackage(releaseSource, releaseBundle);
    const project = path.join(root, 'external-project');
    fs.mkdirSync(project);
    fs.cpSync(path.join(repo, 'template', 'vault'), path.join(project, 'vault'), { recursive: true });
    fs.writeFileSync(path.join(project, 'factory.psd1'), "@{\n ProjectName='fixture'\n Provider='codex'\n}\n");
    fs.mkdirSync(path.join(project, '.factory', 'chat'), { recursive: true });
    fs.writeFileSync(path.join(project, 'vault', 'recovery.md'), '# Before update\nOriginal');
    const chat = '{"rol":"usuario","texto":"Before update"}\n';
    const budget = '{"version":1,"total":{"calls":3,"costUSD":0.1,"unknown":0},"tasks":{},"pending":{}}';
    fs.writeFileSync(path.join(project, '.factory', 'chat', 'fixture.jsonl'), chat);
    fs.writeFileSync(path.join(project, '.factory', 'budget.json'), budget);
    const backup = path.join(root, 'project-backup'), restored = path.join(root, 'restored-project');
    backupProject(project, backup, { offline: true });
    fs.writeFileSync(path.join(current, 'engine', 'projects.json'), JSON.stringify({ fixture: project }));
    fs.writeFileSync(path.join(current, 'engine', 'providers.json'), '{}');
    prepareUpdate(current, releaseBundle, next, built.manifestSha256, release.manifestSha256, { offline: true });
    const { createServer } = await import(pathToFileURL(path.join(next, 'engine', 'dashboard', 'server.js')));
    app = createServer({ root: next, consoleBuild: () => { throw new Error('Real agent execution forbidden in test'); } });
    const port = await app.listen(0), base = `http://127.0.0.1:${port}`;
    const health = await fetch(`${base}/api/health`).then(r => r.json());
    assert.equal(health.version, release.version);
    for (const route of ['/tutorial.js', '/documentos.js', '/api/projects', '/api/design?project=fixture', '/api/md/lista?project=fixture']) {
      const response = await fetch(base + route);
      assert.equal(response.status, 200, route);
      await response.text();
    }
    const config = await fetch(`${base}/api/proveedores/config?project=fixture`).then(r => r.json());
    assert.equal(config.proveedor, 'codex');
    assert.match(fs.readFileSync(path.join(next, 'LICENSE'), 'utf8'), /MIT License/);
    assert.equal(fs.readFileSync(path.join(current, 'engine', 'projects.json'), 'utf8'), JSON.stringify({ fixture: project }));
    await app.close(); app = null;
    fs.writeFileSync(path.join(project, 'vault', 'recovery.md'), '# Simulated incompatible change');
    fs.writeFileSync(path.join(project, '.factory', 'budget.json'), '{"incompatible":true}');
    fs.appendFileSync(path.join(project, '.factory', 'chat', 'fixture.jsonl'), '{"newSchema":true}\n');
    restoreProject(backup, restored, { offline: true });
    assert.equal(fs.readFileSync(path.join(restored, 'vault', 'recovery.md'), 'utf8'), '# Before update\nOriginal');
    assert.equal(fs.readFileSync(path.join(restored, '.factory', 'budget.json'), 'utf8'), budget);
    assert.equal(fs.readFileSync(path.join(restored, '.factory', 'chat', 'fixture.jsonl'), 'utf8'), chat);
    assert.match(fs.readFileSync(path.join(project, 'vault', 'recovery.md'), 'utf8'), /incompatible/);
    fs.writeFileSync(path.join(current, 'engine', 'projects.json'), JSON.stringify({ fixture: restored }));
    const { createServer: createPreviousServer } = await import(pathToFileURL(path.join(current, 'engine', 'dashboard', 'server.js')));
    app = createPreviousServer({ root: current, consoleBuild: () => { throw new Error('Real agent execution forbidden in recovery test'); } });
    const recoveryBase = `http://127.0.0.1:${await app.listen(0)}`;
    assert.equal((await fetch(`${recoveryBase}/api/health`).then(r => r.json())).version, built.version);
    const recoveredDocs = await fetch(`${recoveryBase}/api/md/lista?project=fixture`).then(r => r.json());
    assert.ok(JSON.stringify(recoveredDocs).includes('recovery.md'));
    assert.equal((await fetch(`${recoveryBase}/api/proveedores/config?project=fixture`).then(r => r.json())).proveedor, 'codex');
  } finally {
    if (app) await app.close();
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test('update rejects downgrades and invalid version metadata without publishing a destination', t => {
  const f = fixture(t), built = buildPackage(f.source, f.bundle);
  installPackage(f.bundle, f.installed, built.manifestSha256);
  for (const version of ['0.1.9', '0.2.0-alpha', '0.2.0-beta.0']) {
    f.put('engine/package.json', JSON.stringify({ version }));
    f.put('engine/VERSION', `${version}\n`);
    const folder = path.join(f.root, `release-${version}`), target = path.join(f.root, `update-${version}`);
    const release = buildPackage(f.source, folder);
    assert.throws(() => prepareUpdate(f.installed, folder, target, built.manifestSha256, release.manifestSha256, { offline: true }), /versión anterior/);
    assert.equal(fs.existsSync(target), false);
  }
  for (const version of ['0.2.0-beta.2', '0.2.0-beta.10', '0.2.0', '0.10.0']) {
    f.put('engine/package.json', JSON.stringify({ version }));
    f.put('engine/VERSION', `${version}\n`);
    const folder = path.join(f.root, `release-${version}`), target = path.join(f.root, `update-${version}`);
    const release = buildPackage(f.source, folder);
    assert.equal(prepareUpdate(f.installed, folder, target, built.manifestSha256, release.manifestSha256, { offline: true }).version, version);
  }
  f.put('engine/package.json', '{"version":"01.2.0"}');
  f.put('engine/VERSION', '01.2.0\n');
  assert.throws(() => buildPackage(f.source, path.join(f.root, 'invalid')), /Versión/);
  const file = path.join(f.bundle, 'factory-package.json'), manifest = JSON.parse(fs.readFileSync(file, 'utf8'));
  manifest.version = '9.0.0';
  const raw = JSON.stringify(manifest), digest = crypto.createHash('sha256').update(raw).digest('hex');
  fs.writeFileSync(file, raw);
  assert.throws(() => verifyPackage(f.bundle, digest), /no coincide con el motor/);
});
