// Offline backups only: the caller must stop the dashboard and all project writers first.
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { pathToFileURL } from 'node:url';

const hash = file => {
  const fd = fs.openSync(file, 'r'), h = crypto.createHash('sha256'), buffer = Buffer.alloc(65536);
  try { let n; while ((n = fs.readSync(fd, buffer, 0, buffer.length, null))) h.update(buffer.subarray(0, n)); }
  finally { fs.closeSync(fd); }
  return h.digest('hex');
};
const inside = (parent, child) => {
  const rel = path.relative(parent, child);
  return rel === '' || (!path.isAbsolute(rel) && rel !== '..' && !rel.startsWith(`..${path.sep}`));
};
const cache = rel => /^\.factory\/documents\.sqlite(?:-journal|-wal|-shm)?$/.test(rel) || rel === '.factory/budget.lock';
function rewrite(file, text) {
  // Windows denies "w" on hidden Git pointer files; update the existing handle instead.
  const fd = fs.openSync(file, 'r+');
  try { fs.writeFileSync(fd, text); fs.ftruncateSync(fd, Buffer.byteLength(text)); }
  finally { fs.closeSync(fd); }
}
function files(root) {
  const out = [];
  function walk(dir, rel) {
    for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
      const name = rel ? `${rel}/${e.name}` : e.name, abs = path.join(dir, e.name);
      if (e.isSymbolicLink()) throw new Error(`No se puede copiar el enlace ${name}; usa un proyecto sin enlaces internos`);
      if (cache(name)) continue;
      if (e.isDirectory()) walk(abs, name);
      else if (e.isFile()) out.push({ rel: name, abs });
      else throw new Error(`Tipo de archivo no soportado: ${name}`);
    }
  }
  walk(root, ''); return out;
}
function assertOffline(home, offline) {
  if (offline !== true) throw new Error('Detén el dashboard y todos los escritores del proyecto; confirma con --offline');
  const file = path.join(home, '.factory', 'state.json');
  if (fs.existsSync(file)) {
    const state = JSON.parse(fs.readFileSync(file, 'utf8').replace(/^\uFEFF/, ''));
    if (!['pausada', 'interrumpida'].includes(state.status)) throw new Error('El proyecto tiene estado de ejecución activo. Páusalo antes de copiar');
  }
}
function projectSources(home) {
  const members = [], directories = [], roots = [];
  for (const name of ['vault', '.factory', 'target', 'work', 'factory.psd1']) {
    const source = path.join(home, name);
    if (!fs.existsSync(source)) continue;
    if (fs.lstatSync(source).isSymbolicLink() && name !== 'vault') throw new Error(`Raíz enlazada no soportada: ${name}`);
    const real = fs.realpathSync.native(source), directory = fs.statSync(real).isDirectory();
    roots.push({ name, real, directory });
    if (directory) directories.push(name);
    for (const member of directory ? files(real) : [{ rel: '', abs: real }]) {
      const rel = `${name}${member.rel ? `/${member.rel}` : ''}`;
      if (!cache(rel)) members.push({ rel, abs: member.abs });
    }
  }
  members.sort((a, b) => a.rel.localeCompare(b.rel));
  return { members, directories, roots };
}
function newDestination(source, destination) {
  const src = fs.realpathSync.native(source), requested = path.resolve(destination);
  const dest = path.join(fs.realpathSync.native(path.dirname(requested)), path.basename(requested));
  if (inside(src, dest)) throw new Error('El destino no puede estar dentro del origen');
  if (fs.existsSync(dest)) throw new Error('El destino ya existe; nunca se sobrescribe');
  return dest;
}
function gitLinks(home, entries) {
  const links = [], ids = new Set(), git = path.join(home, 'target', '.git');
  const paths = new Set(entries.map(e => e.ruta));
  if (paths.has('target/.git') || paths.has('target/.git/objects/info/alternates') || paths.has('target/.git/commondir')) throw new Error('El repositorio usa un almacén Git externo; requiere recuperación específica');
  for (const entry of entries) {
    if (/\/\.git\/(?:config|worktrees\/[^/]+\/config\.worktree)$/.test(entry.ruta) && /^\s*worktree\s*=/mi.test(fs.readFileSync(path.join(home, ...entry.ruta.split('/')), 'utf8'))) throw new Error('core.worktree explícito requiere recuperación específica');
    if (/\/\.git\/(?:objects\/info\/alternates|commondir)$/.test(entry.ruta) || /\/\.git\/worktrees\//.test(entry.ruta) && !entry.ruta.startsWith('target/.git/worktrees/')) throw new Error('Almacén Git externo o secundario no soportado; requiere recuperación específica');
  }
  for (const entry of entries) {
    if (!/^work\/[^/]+\/\.git$/.test(entry.ruta)) continue;
    const pointer = fs.readFileSync(path.join(home, ...entry.ruta.split('/')), 'utf8').trim().match(/^gitdir:\s*(.+)$/);
    if (!pointer) throw new Error('Puntero de worktree Git no válido');
    const metadata = fs.realpathSync.native(path.resolve(home, path.dirname(entry.ruta), pointer[1]));
    const id = path.basename(metadata), expected = path.join(git, 'worktrees', id);
    if (!fs.existsSync(expected) || path.relative(fs.realpathSync.native(expected), metadata) !== '' || !paths.has(`target/.git/worktrees/${id}/gitdir`) || !paths.has(`target/.git/worktrees/${id}/commondir`)) throw new Error('El worktree apunta fuera del repositorio copiado; requiere recuperación específica');
    const back = fs.readFileSync(path.join(metadata, 'gitdir'), 'utf8').trim();
    const common = fs.readFileSync(path.join(metadata, 'commondir'), 'utf8').trim();
    if (path.relative(fs.realpathSync.native(path.resolve(metadata, back)), path.join(home, ...entry.ruta.split('/'))) !== '' || path.relative(fs.realpathSync.native(path.resolve(metadata, common)), git) !== '' || ids.has(id)) throw new Error('Los enlaces Git no son coherentes; no se crea una copia incompleta');
    ids.add(id);
    const relative = `target/.git/worktrees/${id}`;
    links.push({ file: entry.ruta, target: relative, prefix: 'gitdir: ' }, { file: `${relative}/gitdir`, target: entry.ruta, prefix: '' }, { file: `${relative}/commondir`, target: 'target/.git', prefix: '' });
  }
  for (const entry of entries) {
    const m = entry.ruta.match(/^target\/\.git\/worktrees\/([^/]+)\//);
    if (m && !ids.has(m[1])) throw new Error('Hay worktrees externos o ausentes; requieren recuperación específica');
    if (entry.ruta.endsWith('/.git') && !links.some(l => l.file === entry.ruta)) throw new Error('Submódulo o worktree anidado/externo no soportado');
  }
  return links;
}
export function backupProject(home, destination, { offline = false } = {}) {
  const requestedHome = path.resolve(home);
  home = fs.realpathSync.native(home); assertOffline(home, offline);
  const dest = newDestination(home, destination);
  const staging = `${dest}.partial-${crypto.randomUUID()}`;
  fs.mkdirSync(staging);
  let success = false;
  try {
    const sources = projectSources(home), { directories } = sources, entries = [];
    for (const root of sources.roots) {
      if (inside(root.real, dest)) throw new Error('El destino no puede estar dentro de una raíz del proyecto');
    }
    for (const member of sources.members) {
      const target = path.join(staging, ...member.rel.split('/')), before = fs.statSync(member.abs);
      fs.mkdirSync(path.dirname(target), { recursive: true }); fs.copyFileSync(member.abs, target);
      const digest = hash(target), after = fs.statSync(member.abs);
      if (before.size !== after.size || before.mtimeMs !== after.mtimeMs || digest !== hash(member.abs)) throw new Error('El proyecto cambió durante la copia; detén todos sus escritores y repite');
      entries.push({ ruta: member.rel, bytes: after.size, sha256: digest });
    }
    if (!entries.some(e => e.ruta === 'factory.psd1')) throw new Error('No se ha encontrado factory.psd1');
    const links = gitLinks(home, entries);
    fs.writeFileSync(path.join(staging, 'backup-manifest.json'), JSON.stringify({ version: 1, createdAt: new Date().toISOString(), sourceHome: home, sourceHomeAlias: requestedHome, sourceVault: fs.existsSync(path.join(home, 'vault')) ? fs.realpathSync.native(path.join(home, 'vault')) : null, derivedIndexIncluded: false, directories, gitLinks: links, entries }, null, 2));
    assertOffline(home, offline);
    const finalSources = projectSources(home);
    if (JSON.stringify(finalSources) !== JSON.stringify(sources)) throw new Error('El proyecto cambió durante la copia; detén todos sus escritores y repite');
    for (let i = 0; i < entries.length; i++) {
      const source = finalSources.members[i].abs, entry = entries[i];
      if (fs.statSync(source).size !== entry.bytes || hash(source) !== entry.sha256) throw new Error('El proyecto cambió durante la copia; detén todos sus escritores y repite');
    }
    fs.renameSync(staging, dest); success = true;
    return { destination: dest, files: entries.length };
  } finally { if (!success) fs.rmSync(staging, { recursive: true, force: true }); }
}
export function restoreProject(backup, destination, { offline = false } = {}) {
  if (offline !== true) throw new Error('Confirma que los escritores están detenidos con --offline');
  backup = fs.realpathSync.native(backup);
  const dest = newDestination(backup, destination);
  const manifestFile = path.join(backup, 'backup-manifest.json');
  if (!fs.lstatSync(manifestFile).isFile() || fs.lstatSync(manifestFile).isSymbolicLink()) throw new Error('El manifiesto debe ser un archivo normal, no un enlace');
  const manifest = JSON.parse(fs.readFileSync(manifestFile, 'utf8'));
  if (manifest.version !== 1 || !Array.isArray(manifest.entries)) throw new Error('Manifiesto no soportado');
  const members = files(backup), allowed = new Set(members.map(f => f.rel)), seen = new Set();
  for (const entry of manifest.entries) {
    if (typeof entry.ruta !== 'string' || entry.ruta.includes('\\') || entry.ruta.split('/').some(p => !p || p === '.' || p === '..') || !/^(vault\/|\.factory\/|target\/|work\/|factory\.psd1$)/.test(entry.ruta) || !allowed.has(entry.ruta) || seen.has(entry.ruta)) throw new Error('Ruta inválida o duplicada en la copia');
    seen.add(entry.ruta);
    const source = path.join(backup, ...entry.ruta.split('/'));
    if (fs.statSync(source).size !== entry.bytes || hash(source) !== entry.sha256) throw new Error(`La copia no supera la verificación: ${entry.ruta}`);
  }
  if (!seen.has('factory.psd1')) throw new Error('La copia no contiene la configuración del proyecto');
  const directories = manifest.directories ?? ['vault', '.factory'];
  if (!Array.isArray(directories) || directories.some(d => !['vault', '.factory', 'target', 'work'].includes(d))) throw new Error('Directorios no válidos en la copia');
  const links = manifest.gitLinks ?? [];
  if (!Array.isArray(links) || links.some(l => !l || !seen.has(l.file) || !/^(work\/[^/]+\/\.git|target\/\.git\/worktrees\/[^/]+\/(gitdir|commondir))$/.test(l.file) || typeof l.target !== 'string' || /[\\:]/.test(l.target) || !/^(work\/[^/]+\/\.git|target\/\.git(?:\/worktrees\/[^/]+)?)$/.test(l.target) || l.target.split('/').some(p => p === '.' || p === '..') || !['', 'gitdir: '].includes(l.prefix))) throw new Error('Enlaces Git no válidos en la copia');
  if (seen.has('target/.git') || seen.has('target/.git/objects/info/alternates') || seen.has('target/.git/commondir') || [...seen].some(file => /^(work\/[^/]+\/\.git|target\/\.git\/worktrees\/[^/]+\/(gitdir|commondir))$/.test(file) && !links.some(l => l.file === file))) throw new Error('La copia no describe todos sus enlaces Git');
  const staging = `${dest}.partial-${crypto.randomUUID()}`;
  fs.mkdirSync(staging);
  let success = false;
  try {
    for (const dir of directories) fs.mkdirSync(path.join(staging, dir), { recursive: true });
    for (const entry of manifest.entries) {
      const target = path.join(staging, ...entry.ruta.split('/'));
      fs.mkdirSync(path.dirname(target), { recursive: true });
      fs.copyFileSync(path.join(backup, ...entry.ruta.split('/')), target);
      if (hash(target) !== entry.sha256) throw new Error('La copia cambió durante la restauración');
    }
    for (const link of links) {
      if (!fs.existsSync(path.join(staging, ...link.target.split('/')))) throw new Error('Falta el destino de un enlace Git');
      rewrite(path.join(staging, ...link.file.split('/')), `${link.prefix}${path.join(dest, ...link.target.split('/'))}\n`);
    }
    const stateFile = path.join(staging, '.factory', 'state.json');
    if (fs.existsSync(stateFile)) {
      const state = JSON.parse(fs.readFileSync(stateFile, 'utf8').replace(/^\uFEFF/, ''));
      for (const key of ['task', 'worktree']) {
        const value = state[key];
        if (typeof value !== 'string' || !path.isAbsolute(value)) continue;
        if (manifest.sourceVault && inside(manifest.sourceVault, value)) state[key] = path.join(dest, 'vault', path.relative(manifest.sourceVault, value));
        else if (manifest.sourceHome && inside(manifest.sourceHome, value)) state[key] = path.join(dest, path.relative(manifest.sourceHome, value));
        else if (typeof manifest.sourceHomeAlias === 'string' && path.isAbsolute(manifest.sourceHomeAlias) && inside(manifest.sourceHomeAlias, value)) state[key] = path.join(dest, path.relative(manifest.sourceHomeAlias, value));
        else throw new Error(`El estado contiene una ruta externa no recuperable: ${key}`);
      }
      rewrite(stateFile, JSON.stringify(state, null, 2));
    }
    fs.renameSync(staging, dest); success = true;
    return { destination: dest, files: manifest.entries.length, registerManually: true };
  } finally { if (!success) fs.rmSync(staging, { recursive: true, force: true }); }
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const [, , command, source, destination, flag] = process.argv;
  try {
    if (!['backup', 'restore'].includes(command) || !source || !destination || flag !== '--offline') throw new Error('Uso: node engine\\dashboard\\project-backup.js backup|restore ORIGEN DESTINO --offline');
    console.log(JSON.stringify(command === 'backup' ? backupProject(source, destination, { offline: true }) : restoreProject(source, destination, { offline: true }), null, 2));
  } catch (e) { console.error(e.message); process.exitCode = 1; }
}
