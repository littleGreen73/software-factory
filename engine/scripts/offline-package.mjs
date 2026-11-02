import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { fileURLToPath } from 'node:url';

const ROOT_FILES = new Set(['LICENSE', 'README.md', 'GUIA_DE_USO.md', 'GUIA_CONFIGURACION.md', 'GUIA_DISTRIBUCION.md', 'Abrir dashboard.bat', 'Instalar acceso directo.ps1', 'engine/VERSION', 'engine/package.json', 'engine/vault-required.json']);
const REQUIRED = [...ROOT_FILES].filter(name => name !== 'GUIA_DISTRIBUCION.md').concat('engine/dashboard/server.js', 'engine/scripts/open-dashboard.ps1', 'engine/scripts/factory.ps1', 'engine/scripts/engine-queue.ps1', 'engine/scripts/api-runner.mjs', 'engine/prompts/builder.md', 'template/factory.psd1');
const hash = data => crypto.createHash('sha256').update(data).digest('hex');
const manifestName = 'factory-package.json';
function versionParts(version) {
  const match = typeof version === 'string' && version.match(/^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-([a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)*))?$/);
  if (!match || match[4]?.split('.').some(part => /^\d+$/.test(part) && part.length > 1 && part.startsWith('0'))) throw new Error('Versión del motor no válida');
  return { core: match.slice(1, 4).map(BigInt), pre: match[4]?.split('.') ?? [] };
}
function compareVersions(left, right) {
  const a = versionParts(left), b = versionParts(right);
  for (let i = 0; i < 3; i++) if (a.core[i] !== b.core[i]) return a.core[i] > b.core[i] ? 1 : -1;
  if (!a.pre.length || !b.pre.length) return Number(!a.pre.length) - Number(!b.pre.length);
  for (let i = 0; i < Math.max(a.pre.length, b.pre.length); i++) {
    if (a.pre[i] === undefined) return -1;
    if (b.pre[i] === undefined) return 1;
    if (a.pre[i] === b.pre[i]) continue;
    const an = /^\d+$/.test(a.pre[i]), bn = /^\d+$/.test(b.pre[i]);
    if (an !== bn) return an ? -1 : 1;
    return (an ? BigInt(a.pre[i]) > BigInt(b.pre[i]) : a.pre[i] > b.pre[i]) ? 1 : -1;
  }
  return 0;
}
const validPath = p => typeof p === 'string' && !p.includes('\\') && !p.includes(':') && p.split('/').every(s => s && s !== '.' && s !== '..') && !path.isAbsolute(p);
function allowed(p) {
  if (ROOT_FILES.has(p)) return true;
  if (/^\.github\/skills\/sube-conocimiento\/(?:SKILL|README)\.md$/.test(p)) return true;
  if (/^engine\/dashboard\/(?:[^/]+\/)*[^/]+\.(?:js|css|html|svg)$/.test(p)) return true;
  if (/^engine\/scripts\/[^/]+\.(?:ps1|mjs)$/.test(p)) return true;
  if (/^engine\/prompts\/[^/]+\.md$/.test(p)) return true;
  return /^template\/(?:[^/]+\/)*(?:[^/]+\.(?:md|psd1)|\.gitignore)$/.test(p);
}
function inventory(root, sourceOnly = false) {
  if (fs.lstatSync(root).isSymbolicLink()) throw new Error('No se admite una raíz enlazada');
  const out = [];
  function walk(dir, prefix = '') {
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      const rel = prefix ? `${prefix}/${entry.name}` : entry.name;
      if (sourceOnly && ['.git', '.factory', 'node_modules'].includes(entry.name)) continue;
      if (entry.isSymbolicLink()) throw new Error(`El paquete no admite enlaces: ${rel}`);
      if (entry.isDirectory()) walk(path.join(dir, entry.name), rel);
      else if (entry.isFile()) out.push(rel);
      else throw new Error(`Tipo de archivo no soportado: ${rel}`);
    }
  }
  walk(root);
  return out.sort();
}
function newDestination(destination, source) {
  const dest = path.resolve(destination), from = path.resolve(source);
  const relative = path.relative(from, dest);
  if (!relative || (!relative.startsWith('..' + path.sep) && relative !== '..' && !path.isAbsolute(relative))) throw new Error('El destino debe estar fuera de la carpeta de origen');
  if (fs.existsSync(dest)) throw new Error('El destino ya existe; no se sobrescriben instalaciones ni datos');
  return dest;
}
function publishDirectory(destination, populate) {
  const parent = path.dirname(destination);
  fs.mkdirSync(parent, { recursive: true });
  const staging = fs.mkdtempSync(path.join(parent, '.factory-package-'));
  try {
    populate(staging);
    if (fs.existsSync(destination)) throw new Error('El destino apareció durante la operación; no se sobrescribe');
    fs.renameSync(staging, destination);
  } finally { fs.rmSync(staging, { recursive: true, force: true }); }
}
export function buildPackage(source, destination) {
  if (fs.lstatSync(source).isSymbolicLink()) throw new Error('El origen no puede ser una raíz enlazada');
  const dest = newDestination(destination, source);
  const files = [];
  for (const name of ROOT_FILES) if (!fs.statSync(path.join(source, ...name.split('/'))).isFile()) throw new Error(`Falta ${name}`);
  const roots = ['engine/dashboard', 'engine/scripts', 'engine/prompts', 'template'];
  if (fs.existsSync(path.join(source, '.github', 'skills', 'sube-conocimiento'))) {
    if (fs.lstatSync(path.join(source, '.github')).isSymbolicLink() || fs.lstatSync(path.join(source, '.github', 'skills')).isSymbolicLink()) throw new Error('Las skills no pueden venir de directorios enlazados');
    roots.push('.github/skills/sube-conocimiento');
  }
  const selected = new Set(ROOT_FILES);
  if (fs.lstatSync(path.join(source, 'engine')).isSymbolicLink()) throw new Error('El motor no puede ser un enlace');
  for (const dir of roots) for (const name of inventory(path.join(source, ...dir.split('/')), true)) {
    const rel = `${dir}/${name}`;
    if (allowed(rel)) selected.add(rel);
  }
  const version = JSON.parse(fs.readFileSync(path.join(source, 'engine', 'package.json'), 'utf8')).version;
  const engineVersion = fs.readFileSync(path.join(source, 'engine', 'VERSION'), 'utf8').trim();
  for (const name of REQUIRED) if (!selected.has(name)) throw new Error(`Paquete incompleto: falta ${name}`);
  versionParts(version);
  if (engineVersion !== version) throw new Error('engine/VERSION no coincide con engine/package.json');
  let manifestSha256;
  publishDirectory(dest, staging => {
    for (const name of [...selected].sort()) {
      const src = path.join(source, ...name.split('/'));
      if (fs.lstatSync(src).isSymbolicLink()) throw new Error(`El paquete no admite enlaces: ${name}`);
      const data = fs.readFileSync(src), target = path.join(staging, ...name.split('/'));
      fs.mkdirSync(path.dirname(target), { recursive: true });
      fs.writeFileSync(target, data, { flag: 'wx' });
      files.push({ path: name, bytes: data.length, sha256: hash(data) });
    }
    const manifest = JSON.stringify({ format: 1, application: 'software-factory-local', version, nodeMajor: 24, files }, null, 2) + '\n';
    fs.writeFileSync(path.join(staging, manifestName), manifest, { flag: 'wx' });
    manifestSha256 = hash(manifest);
  });
  return { version, files: files.length, manifestSha256 };
}
function readManifest(folder, expectedSha256) {
  if (!/^[a-f0-9]{64}$/i.test(expectedSha256 || '')) throw new Error('Se requiere el SHA-256 del manifiesto obtenido de una fuente de confianza');
  if (fs.lstatSync(folder).isSymbolicLink()) throw new Error('El paquete no admite una raíz enlazada');
  const manifestFile = path.join(folder, manifestName);
  if (fs.lstatSync(manifestFile).isSymbolicLink()) throw new Error('El manifiesto no puede ser un enlace');
  const raw = fs.readFileSync(manifestFile);
  if (hash(raw) !== expectedSha256.toLowerCase()) throw new Error('El manifiesto no coincide con el SHA-256 esperado');
  const manifest = JSON.parse(raw.toString('utf8'));
  if (manifest.format !== 1 || manifest.application !== 'software-factory-local' || manifest.nodeMajor !== 24 || !Array.isArray(manifest.files) || !manifest.files.length) throw new Error('Manifiesto no compatible');
  versionParts(manifest.version);
  const names = new Set([manifestName]);
  for (const file of manifest.files) {
    if (!validPath(file.path) || !allowed(file.path) || names.has(file.path)) throw new Error('Ruta no permitida o duplicada en el manifiesto');
    if (!Number.isSafeInteger(file.bytes) || file.bytes < 0 || !/^[a-f0-9]{64}$/.test(file.sha256 || '')) throw new Error('Metadatos de archivo no válidos');
    names.add(file.path);
  }
  for (const name of REQUIRED) if (!names.has(name)) throw new Error(`Paquete incompleto: falta ${name}`);
  return manifest;
}
function verifyPayload(folder, manifest) {
  for (const file of manifest.files) {
    const data = fs.readFileSync(path.join(folder, ...file.path.split('/')));
    if (data.length !== file.bytes || hash(data) !== file.sha256) throw new Error(`Archivo modificado o incompleto: ${file.path}`);
  }
  if (JSON.parse(fs.readFileSync(path.join(folder, 'engine', 'package.json'), 'utf8')).version !== manifest.version
    || fs.readFileSync(path.join(folder, 'engine', 'VERSION'), 'utf8').trim() !== manifest.version) throw new Error('La versión del manifiesto no coincide con el motor');
}
export function verifyPackage(folder, expectedSha256) {
  const manifest = readManifest(folder, expectedSha256), actual = inventory(folder);
  const names = new Set([manifestName, ...manifest.files.map(f => f.path)]);
  verifyPayload(folder, manifest);
  if (actual.length !== names.size || actual.some(p => !names.has(p))) throw new Error('El paquete contiene archivos no declarados');
  return manifest;
}
export function installPackage(folder, destination, expectedSha256) {
  const manifest = verifyPackage(folder, expectedSha256);
  const dest = newDestination(destination, folder);
  publishDirectory(dest, staging => {
    for (const file of manifest.files) {
      const data = fs.readFileSync(path.join(folder, ...file.path.split('/')));
      if (data.length !== file.bytes || hash(data) !== file.sha256) throw new Error('El paquete cambió durante la instalación');
      const target = path.join(staging, ...file.path.split('/'));
      fs.mkdirSync(path.dirname(target), { recursive: true });
      fs.writeFileSync(target, data, { flag: 'wx' });
    }
    fs.writeFileSync(path.join(staging, manifestName), fs.readFileSync(path.join(folder, manifestName)), { flag: 'wx' });
    verifyPackage(staging, expectedSha256);
  });
  return { version: manifest.version, files: manifest.files.length };
}
export function prepareUpdate(current, folder, destination, currentSha256, nextSha256, { offline = false } = {}) {
  if (offline !== true) throw new Error('Detén el panel y todos los escritores y confirma el modo offline antes de preparar la actualización');
  const dest = newDestination(destination, current);
  newDestination(destination, folder);
  const previous = readManifest(current, currentSha256), next = verifyPackage(folder, nextSha256);
  if (compareVersions(next.version, previous.version) < 0) throw new Error('No se prepara una versión anterior sobre datos actuales; restaura una copia compatible y usa la instalación anterior');
  const all = inventory(current);
  verifyPayload(current, previous);
  const payload = new Set([manifestName, ...previous.files.map(f => f.path)]);
  const nextPayload = new Set([manifestName, ...next.files.map(f => f.path)]);
  const preserved = all.filter(name => !payload.has(name));
  for (const name of preserved) {
    if (nextPayload.has(name) || [...nextPayload].some(p => p.startsWith(name + '/') || name.startsWith(p + '/'))) throw new Error(`Los datos locales colisionan con la nueva aplicación: ${name}`);
  }
  const snapshots = all.map(name => {
    const data = fs.readFileSync(path.join(current, ...name.split('/')));
    return { name, bytes: data.length, sha256: hash(data) };
  });
  const byName = new Map(snapshots.map(file => [file.name, file]));
  const assertUnchanged = () => {
    const now = inventory(current);
    if (now.length !== all.length || now.some((name, i) => name !== all[i])) throw new Error('La instalación cambió durante la copia; detén sus escritores');
    for (const file of snapshots) {
      const data = fs.readFileSync(path.join(current, ...file.name.split('/')));
      if (data.length !== file.bytes || hash(data) !== file.sha256) throw new Error('Los datos cambiaron durante la copia; detén sus escritores');
    }
  };
  publishDirectory(dest, staging => {
    for (const file of next.files) {
      const data = fs.readFileSync(path.join(folder, ...file.path.split('/')));
      if (data.length !== file.bytes || hash(data) !== file.sha256) throw new Error('El paquete cambió durante la actualización');
      const target = path.join(staging, ...file.path.split('/'));
      fs.mkdirSync(path.dirname(target), { recursive: true });
      fs.writeFileSync(target, data, { flag: 'wx' });
    }
    fs.writeFileSync(path.join(staging, manifestName), fs.readFileSync(path.join(folder, manifestName)), { flag: 'wx' });
    for (const name of preserved) {
      const file = byName.get(name);
      const data = fs.readFileSync(path.join(current, ...name.split('/')));
      if (data.length !== file.bytes || hash(data) !== file.sha256) throw new Error('Los datos cambiaron durante la copia');
      const target = path.join(staging, ...name.split('/'));
      fs.mkdirSync(path.dirname(target), { recursive: true });
      fs.writeFileSync(target, data, { flag: 'wx' });
    }
    assertUnchanged();
    const manifest = readManifest(staging, nextSha256);
    verifyPayload(staging, manifest);
    for (const name of preserved) {
      const original = byName.get(name), copied = fs.readFileSync(path.join(staging, ...name.split('/')));
      if (hash(copied) !== original.sha256) throw new Error('La copia local no coincide con el original');
    }
  });
  return {
    previousVersion: previous.version, version: next.version, preservedFiles: preserved.length,
    activated: false,
    recovery: 'La instalación anterior permanece intacta. No ejecutes ambas versiones a la vez; volver al motor anterior no revierte datos externos ni migraciones posteriores.',
  };
}
export function signPackage(folder, expectedSha256, privateKey) {
  verifyPackage(folder, expectedSha256);
  const key = crypto.createPrivateKey(privateKey);
  if (key.asymmetricKeyType !== 'ed25519') throw new Error('La firma requiere una clave Ed25519');
  const raw = fs.readFileSync(path.join(folder, manifestName));
  if (hash(raw) !== expectedSha256.toLowerCase()) throw new Error('El manifiesto cambió antes de firmar');
  return crypto.sign(null, raw, key).toString('base64');
}
export function verifySignedPackage(folder, signature, publicKey) {
  const key = crypto.createPublicKey(publicKey);
  if (key.asymmetricKeyType !== 'ed25519') throw new Error('La verificación requiere una clave pública Ed25519');
  if (typeof signature !== 'string' || !/^[A-Za-z0-9+/]{86}==$/.test(signature.trim())) throw new Error('Firma Ed25519 no válida');
  const file = path.join(folder, manifestName);
  if (fs.lstatSync(file).isSymbolicLink()) throw new Error('El manifiesto no puede ser un enlace');
  const raw = fs.readFileSync(file);
  if (!crypto.verify(null, raw, key, Buffer.from(signature.trim(), 'base64'))) throw new Error('La firma no corresponde al manifiesto y a la clave de confianza');
  const manifestSha256 = hash(raw), manifest = verifyPackage(folder, manifestSha256);
  return { version: manifest.version, files: manifest.files.length, manifestSha256 };
}
export function uninstallPackage(folder, expectedSha256, { offline = false } = {}) {
  if (offline !== true) throw new Error('Detén el panel y los escritores y confirma el modo offline antes de desinstalar');
  const manifest = readManifest(folder, expectedSha256), remove = [], retained = [];
  for (const file of manifest.files) {
    const segments = file.path.split('/');
    let target = folder, missing = false;
    for (const segment of segments) {
      target = path.join(target, segment);
      let stat;
      try { stat = fs.lstatSync(target); } catch (e) { if (e.code !== 'ENOENT') throw e; missing = true; break; }
      if (stat.isSymbolicLink()) throw new Error('No se desinstala a través de enlaces; conserva los datos y revisa la instalación');
    }
    if (missing) continue;
    const stat = fs.lstatSync(target);
    if (!stat.isFile()) throw new Error(`Archivo de instalación sustituido por otro tipo: ${file.path}`);
    const data = fs.readFileSync(target);
    if (data.length !== file.bytes || hash(data) !== file.sha256) retained.push(file.path);
    else remove.push({ target, file });
  }
  for (const { target, file } of remove) {
    const data = fs.readFileSync(target);
    if (fs.lstatSync(target).isSymbolicLink() || data.length !== file.bytes || hash(data) !== file.sha256) throw new Error('La instalación cambió durante la desinstalación; no continúes con escritores activos');
    fs.unlinkSync(target);
  }
  return { version: manifest.version, removed: remove.length, retained, preserved: 'Registro, credenciales, proyectos, archivos no declarados y manifiesto conservados; no se eliminan carpetas ni accesos directos.' };
}
if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try {
    const [action, source, destination, digest, extra, nextDigest, offline] = process.argv.slice(2);
    let result;
    if (action === 'build' && source && destination && !digest) result = buildPackage(source, destination);
    else if (action === 'verify' && source && destination && !digest) { const m = verifyPackage(source, destination); result = { version: m.version, files: m.files.length }; }
    else if (action === 'install' && source && destination && digest) result = installPackage(source, destination, digest);
    else if (action === 'uninstall' && source && destination && digest === '--offline') result = uninstallPackage(source, destination, { offline: true });
    else if (action === 'prepare-update' && source && destination && digest && extra && nextDigest && offline === '--offline') result = prepareUpdate(source, destination, digest, extra, nextDigest, { offline: true });
    else if (action === 'sign' && source && destination && digest && extra) {
      const signatureFile = newDestination(extra, source);
      const signature = signPackage(source, destination, fs.readFileSync(digest));
      fs.writeFileSync(signatureFile, signature + '\n', { flag: 'wx' });
      result = { signed: true };
    } else if (action === 'verify-signed' && source && destination && digest && !extra) result = verifySignedPackage(source, fs.readFileSync(destination, 'utf8'), fs.readFileSync(digest));
    else throw new Error('Uso: offline-package.mjs build origen destino | verify paquete sha256 | install paquete destino sha256 | uninstall instalacion sha256 --offline | sign paquete sha256 clave-privada firma-externa | verify-signed paquete firma-externa clave-publica-confiable | prepare-update instalacion paquete destino sha256-actual sha256-nuevo --offline');
    console.log(JSON.stringify(result));
  } catch (e) { console.error(e.message); process.exitCode = 1; }
}
