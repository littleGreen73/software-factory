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
// Antivirus/indexers briefly lock freshly copied files on Windows; retry the final rename a few times.
export function renameWithRetry(from, to, { attempts = 8, delayMs = 250, rename = fs.renameSync } = {}) {
  for (let i = 1; ; i++) {
    try { return rename(from, to); }
    catch (error) {
      if (i >= attempts || !['EPERM', 'EBUSY', 'EACCES'].includes(error.code) || fs.existsSync(to)) throw error;
      Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, delayMs * i);
    }
  }
}
const cache = rel => /^\.factory\/documents\.sqlite(?:-journal|-wal|-shm)?$/.test(rel) || rel === '.factory/budget.lock';
function rewrite(file, text) {
  // Windows denies "w" on hidden Git pointer files; update the existing handle instead.
  const fd = fs.openSync(file, 'r+');
  try { fs.writeFileSync(fd, text); fs.ftruncateSync(fd, Buffer.byteLength(text)); }
  finally { fs.closeSync(fd); }
}
function files(root, { allowSymlinks = false } = {}) {
  const out = [];
  function walk(dir, rel) {
    for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
      const name = rel ? `${rel}/${e.name}` : e.name, abs = path.join(dir, e.name);
      if (e.isSymbolicLink()) {
        if (allowSymlinks) out.push({ rel: name, abs, symlink: true });
        else throw new Error(`No se puede copiar el enlace ${name}; usa un proyecto sin enlaces internos`);
        continue;
      }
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
function projectSources(home, { allowSymlinks = false } = {}) {
  const members = [], directories = [], roots = [];
  for (const name of ['vault', '.factory', 'target', 'work', 'factory.psd1']) {
    const source = path.join(home, name);
    if (!fs.existsSync(source)) continue;
    if (fs.lstatSync(source).isSymbolicLink() && name !== 'vault') throw new Error(`Raíz enlazada no soportada: ${name}`);
    const real = fs.realpathSync.native(source), directory = fs.statSync(real).isDirectory();
    roots.push({ name, real, directory });
    if (directory) directories.push(name);
    for (const member of directory ? files(real, { allowSymlinks }) : [{ rel: '', abs: real }]) {
      const rel = `${name}${member.rel ? `/${member.rel}` : ''}`;
      if (!cache(rel)) members.push({ rel, abs: member.abs, ...(member.symlink ? { symlink: true } : {}) });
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
function gitFinding(code, severity, ruta, message, action) {
  return { code, severity, ruta, message, action };
}
function inspectSources(home, sources) {
  const findings = [], entries = sources.members.map(member => ({ ruta: member.rel }));
  const symlinks = new Set(sources.members.filter(member => member.symlink).map(member => member.rel));
  const targetRoot = sources.roots.find(root => root.name === 'target');
  const gitDir = path.join(home, 'target', '.git');
  let branch = null, remotes = [];
  if (targetRoot && !targetRoot.directory) {
    findings.push(gitFinding('target-not-directory', 'blocker', 'target', 'target existe, pero no es una carpeta de trabajo.', 'Revisa la configuración del proyecto y conserva el destino actual; no se sustituirá automáticamente.'));
  } else if (targetRoot) {
    const stat = fs.existsSync(gitDir) ? fs.lstatSync(gitDir) : null;
    if (!stat) {
      findings.push(gitFinding('git-metadata-missing', 'warning', 'target', 'target no contiene metadata .git; se copiarán sus archivos, pero no se podrá reanudar como repositorio.', 'Conserva el repositorio original y revisa manualmente si target debía ser un clon.'));
    } else if (stat.isSymbolicLink()) {
      findings.push(gitFinding('linked-git-metadata', 'blocker', 'target/.git', 'La metadata Git es un enlace y queda fuera del inventario portable.', 'No copies ni repares el puntero automáticamente. Respalda primero el almacén Git real y verifica la relación con target.'));
    } else if (stat.isFile()) {
      const pointer = fs.readFileSync(gitDir, 'utf8').trim().match(/^gitdir:\s*(.+)$/i);
      findings.push(gitFinding('external-gitdir', 'blocker', 'target/.git', pointer
        ? 'target/.git es un puntero a un gitdir; esta herramienta no sigue ni copia almacenes externos.'
        : 'target/.git no es un directorio Git ni un puntero válido.',
      'Identifica y respalda por separado el gitdir y su worktree; verifica ambos antes de intentar una restauración. No ejecutes git worktree repair automáticamente.'));
    } else if (stat.isDirectory()) {
      const configFile = path.join(gitDir, 'config'), headFile = path.join(gitDir, 'HEAD');
      const config = fs.existsSync(configFile) ? fs.readFileSync(configFile, 'utf8') : '';
      const head = fs.existsSync(headFile) ? fs.readFileSync(headFile, 'utf8').trim() : '';
      branch = head.match(/^ref:\s*refs\/heads\/(.+)$/i)?.[1] || null;
      if (!head || (!branch && !/^[0-9a-f]{40,64}$/i.test(head))) {
        findings.push(gitFinding('invalid-head', 'blocker', 'target/.git/HEAD', 'HEAD está ausente o no tiene un formato de referencia Git reconocible.', 'Conserva el repositorio original y recupera su referencia con una persona antes de restaurar.'));
      } else if (!branch) {
        findings.push(gitFinding('detached-head', 'warning', 'target/.git/HEAD', 'El repo objetivo está en detached HEAD; el backup conserva ese commit sin crear ni cambiar ramas.', 'Antes de ejecutar tareas tras restaurar, revisa el commit y crea manualmente una rama si corresponde.'));
      }
      const remotePattern = /^\[remote\s+"([^"]+)"\]\s*$/gmi;
      remotes = [...config.matchAll(remotePattern)].map(match => match[1]);
      if (remotes.length) findings.push(gitFinding('remotes-preserved', 'warning', 'target/.git/config', `Se conservarán los remotos configurados (${remotes.join(', ')}); las URL no se muestran.`, 'Comprueba manualmente los destinos antes de publicar desde la copia restaurada.'));
      if (/^\s*url\s*=\s*\S+:\/\/[^/\s@]+@/mi.test(config)) {
        findings.push(gitFinding('remote-credentials', 'blocker', 'target/.git/config', 'Una URL de remoto parece contener credenciales; el backup no las copiará ni mostrará.', 'Retira manualmente las credenciales embebidas y configúralas mediante el gestor de credenciales antes del backup.'));
      }
      if (/^\s*worktree\s*=/mi.test(config)) findings.push(gitFinding('explicit-core-worktree', 'blocker', 'target/.git/config', 'El repositorio declara core.worktree explícito y puede depender de una ruta externa.', 'Respalda conjuntamente la metadata y el worktree real; no cambies core.worktree automáticamente.'));
      if (/^\s*bare\s*=\s*true\s*$/mi.test(config)) findings.push(gitFinding('bare-repository', 'blocker', 'target/.git/config', 'target apunta a un repositorio bare; el motor espera un worktree utilizable.', 'Conserva el bare repo y consulta a una persona antes de crear o enlazar otro worktree.'));
    }
  }
  for (const entry of entries) {
    if (symlinks.has(entry.ruta) && !entry.ruta.endsWith('/.git')) {
      findings.push(gitFinding('linked-path', 'blocker', entry.ruta, 'La ruta es un enlace y no forma parte de una copia portable segura.', 'Revisa el destino del enlace y prepara una copia independiente; no se seguirá automáticamente.'));
    }
    if (/^target\/.+\/\.git(?:\/|$)/.test(entry.ruta)) {
      findings.push(gitFinding('nested-git-repository', 'blocker', entry.ruta, 'Se detectó un repositorio anidado o submódulo fuera del layout Git soportado.', 'Respalda por separado cada repositorio y confirma manualmente cómo deben enlazarse tras restaurar.'));
      break;
    }
    if (/^target\/\.git\/objects\/info\/alternates$/.test(entry.ruta)) {
      findings.push(gitFinding('git-alternates', 'blocker', entry.ruta, 'El almacén Git depende de objetos externos mediante alternates.', 'Respalda también el almacén alternativo y verifica todos los objetos antes de restaurar.'));
    }
    if (/^target\/\.git\/commondir$/.test(entry.ruta)) {
      findings.push(gitFinding('git-commondir', 'blocker', entry.ruta, 'El repositorio comparte metadata Git fuera de su carpeta .git.', 'Respalda conjuntamente el directorio común y cada worktree; no se reescribirá el puntero.'));
    }
  }
  let links = [];
  try { links = gitLinks(home, entries); }
  catch (error) {
    const known = new Set(findings.map(f => f.code));
    if (!known.has('external-worktree') && /worktree|worktrees/i.test(error.message)) {
      findings.push(gitFinding('external-worktree', 'blocker', 'work', 'Hay referencias de worktree ausentes, externas o incoherentes.', 'Conserva juntos el worktree y la metadata común; revisa las rutas antes de restaurar.'));
    } else if (!findings.some(f => f.severity === 'blocker')) {
      findings.push(gitFinding('unsupported-git-layout', 'blocker', 'target/.git', 'El layout Git no coincide con los formatos portables admitidos.', 'No se ha escrito nada. Usa una copia Git-aware validada por una persona; no se ejecuta git repair ni se cambian remotos.'));
    }
  }
  return { compatible: !findings.some(f => f.severity === 'blocker'), branch, remotes, findings, links };
}
export function inspectProjectGit(projectHome) {
  const home = fs.realpathSync.native(projectHome);
  for (const name of ['vault', '.factory', 'target', 'work', 'factory.psd1']) {
    const source = path.join(home, name);
    if (fs.existsSync(source) && fs.lstatSync(source).isSymbolicLink() && name !== 'vault') {
      return { compatible: false, branch: null, remotes: [], links: [], findings: [gitFinding(
        'linked-project-root', 'blocker', name, `La raíz ${name} es un enlace y no se puede describir como copia independiente.`,
        'Revisa su destino y prepara una copia independiente de los datos; no se seguirá ni alterará el enlace.',
      )] };
    }
  }
  try { return inspectSources(home, projectSources(home, { allowSymlinks: true })); }
  catch (error) {
    return { compatible: false, branch: null, remotes: [], links: [], findings: [gitFinding(
      'unreadable-project-layout', 'blocker', '.', error.message,
      'No se modificó el proyecto. Revisa manualmente el layout y los permisos antes de preparar una copia.',
    )] };
  }
}
function assertPortableGitLayout(report) {
  const blockers = report.findings.filter(f => f.severity === 'blocker');
  if (!blockers.length) return;
  throw new Error(`Disposición Git no recuperable automáticamente; no se escribió la copia:\n${blockers.map(f => `- ${f.ruta}: ${f.message} Acción segura: ${f.action}`).join('\n')}`);
}
export function backupProject(home, destination, { offline = false } = {}) {
  const requestedHome = path.resolve(home);
  home = fs.realpathSync.native(home); assertOffline(home, offline);
  const dest = newDestination(home, destination);
  const sources = projectSources(home), { directories } = sources;
  for (const root of sources.roots) {
    if (inside(root.real, dest)) throw new Error('El destino no puede estar dentro de una raíz del proyecto');
  }
  const inspection = inspectSources(home, sources);
  assertPortableGitLayout(inspection);
  const staging = `${dest}.partial-${crypto.randomUUID()}`;
  fs.mkdirSync(staging);
  let success = false;
  try {
    const entries = [];
    for (const member of sources.members) {
      const target = path.join(staging, ...member.rel.split('/')), before = fs.statSync(member.abs);
      fs.mkdirSync(path.dirname(target), { recursive: true }); fs.copyFileSync(member.abs, target);
      const digest = hash(target), after = fs.statSync(member.abs);
      if (before.size !== after.size || before.mtimeMs !== after.mtimeMs || digest !== hash(member.abs)) throw new Error('El proyecto cambió durante la copia; detén todos sus escritores y repite');
      entries.push({ ruta: member.rel, bytes: after.size, sha256: digest });
    }
    if (!entries.some(e => e.ruta === 'factory.psd1')) throw new Error('No se ha encontrado factory.psd1');
    fs.writeFileSync(path.join(staging, 'backup-manifest.json'), JSON.stringify({ version: 1, createdAt: new Date().toISOString(), sourceHome: home, sourceHomeAlias: requestedHome, sourceVault: fs.existsSync(path.join(home, 'vault')) ? fs.realpathSync.native(path.join(home, 'vault')) : null, derivedIndexIncluded: false, directories, gitLinks: inspection.links, gitInspection: { branch: inspection.branch, remotes: inspection.remotes, findings: inspection.findings.filter(f => f.severity === 'warning') }, entries }, null, 2));
    assertOffline(home, offline);
    const finalSources = projectSources(home);
    if (JSON.stringify(finalSources) !== JSON.stringify(sources)) throw new Error('El proyecto cambió durante la copia; detén todos sus escritores y repite');
    for (let i = 0; i < entries.length; i++) {
      const source = finalSources.members[i].abs, entry = entries[i];
      if (fs.statSync(source).size !== entry.bytes || hash(source) !== entry.sha256) throw new Error('El proyecto cambió durante la copia; detén todos sus escritores y repite');
    }
    renameWithRetry(staging, dest); success = true;
    return { destination: dest, files: entries.length, warnings: inspection.findings.filter(f => f.severity === 'warning') };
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
    renameWithRetry(staging, dest); success = true;
    return { destination: dest, files: manifest.entries.length, registerManually: true };
  } finally { if (!success) fs.rmSync(staging, { recursive: true, force: true }); }
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const [, , command, source, destination, flag] = process.argv;
  try {
    if (command === 'inspect' && source && !destination && flag === undefined) {
      const report = inspectProjectGit(source);
      console.log(JSON.stringify(report, null, 2));
      if (!report.compatible) process.exitCode = 2;
    } else {
      if (!['backup', 'restore'].includes(command) || !source || !destination || flag !== '--offline') throw new Error('Uso: node engine\\dashboard\\project-backup.js inspect PROYECTO | backup|restore ORIGEN DESTINO --offline');
      console.log(JSON.stringify(command === 'backup' ? backupProject(source, destination, { offline: true }) : restoreProject(source, destination, { offline: true }), null, 2));
    }
  } catch (e) { console.error(e.message); process.exitCode = 1; }
}
