// Edición del motor desde Configuración: prompts de agentes y skills (globales, los leen todos los proyectos)
// y documentos maestros de la plantilla de bóveda (se copian al crear el proyecto; aquí se replican con diff y confirmación).
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';

export class MotorError extends Error { constructor(status, msg) { super(msg); this.status = status; } }
const MAX = 200000;
const hash = s => crypto.createHash('sha256').update(s).digest('hex');
const rd = p => fs.readFileSync(p, 'utf8');
const MANIFEST = path.join('.factory', 'template-manifest.json');

function walkMd(dir, base = dir, out = []) {
  if (!fs.existsSync(dir)) return out;
  for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    const p = path.join(dir, e.name);
    if (e.isDirectory()) { if (!/^(\.|archivo$)/.test(e.name)) walkMd(p, base, out); }
    else if (/\.md$/i.test(e.name)) out.push(path.relative(base, p).split(path.sep).join('/'));
  }
  return out.sort();
}

// Tipos editables y su carpeta base; el nombre relativo nunca puede salir de ella
function destino(root, tipo, rel) {
  const base = { prompt: path.join(root, 'engine', 'prompts'), skill: path.join(root, '.github', 'skills'), plantilla: path.join(root, 'template', 'vault') }[tipo];
  if (!base) throw new MotorError(400, 'Tipo no editable');
  if (typeof rel !== 'string' || !/\.md$/i.test(rel) || rel.includes('..') || path.isAbsolute(rel)) throw new MotorError(400, 'Ruta no válida');
  const p = path.resolve(base, rel);
  if (!p.startsWith(path.resolve(base) + path.sep)) throw new MotorError(400, 'Ruta fuera del motor');
  return { base, p };
}

export function listar(root) {
  return {
    prompts: walkMd(path.join(root, 'engine', 'prompts')).filter(f => f !== 'CHANGELOG.md'),
    skills: walkMd(path.join(root, '.github', 'skills')),
    plantilla: walkMd(path.join(root, 'template', 'vault')),
  };
}

export function leer(root, { tipo, rel }) {
  const { p } = destino(root, tipo, rel);
  if (!fs.existsSync(p)) throw new MotorError(404, 'No existe');
  const markdown = rd(p);
  return { tipo, rel, markdown, version: hash(markdown) };
}

export function guardar(root, { tipo, rel, markdown, version }) {
  const { p } = destino(root, tipo, rel);
  if (typeof markdown !== 'string' || markdown.length > MAX) throw new MotorError(400, 'Contenido no válido');
  const antes = fs.existsSync(p) ? rd(p) : null;
  if (antes !== null && version && version !== hash(antes)) throw new MotorError(409, 'El fichero cambió mientras lo editabas: recárgalo');
  if (antes !== null) {
    const bak = path.join(root, '.factory', 'engine-backups');
    fs.mkdirSync(bak, { recursive: true });
    fs.writeFileSync(path.join(bak, `${Date.now()}-${tipo}-${rel.replace(/[\\/]/g, '__')}`), antes);
  }
  fs.mkdirSync(path.dirname(p), { recursive: true });
  fs.writeFileSync(p, markdown);
  return { ok: true, version: hash(markdown), replica: tipo === 'plantilla' ? 'Plantilla guardada: usa «Replicar a proyectos» para llevarla a los existentes.' : 'Aplica a todos los proyectos sin replicar.' };
}

const manifest = home => { try { return JSON.parse(rd(path.join(home, MANIFEST))); } catch { return {}; } };

const cacheReplica = new Map();
const firmaFs = f => { try { const s = fs.statSync(f); return `${s.mtimeMs}:${s.size}`; } catch { return '-'; } };
// nuevo | igual | actualizable (el proyecto no lo tocó desde la última réplica) | personalizado (lo cambió el proyecto)
export function estadoReplica(root, home) {
  const tpl = path.join(root, 'template', 'vault'), vault = path.join(home, 'vault');
  const rels = walkMd(tpl);
  // sin cambios de fecha/tamaño en plantilla, proyecto y manifiesto se reutiliza el resultado anterior
  const firma = [firmaFs(path.join(home, MANIFEST)), ...rels.map(r => `${r}|${firmaFs(path.join(tpl, r))}|${firmaFs(path.join(vault, r))}`)].join(';');
  const key = `${root}|${home}`, c = cacheReplica.get(key);
  if (c?.firma === firma) return c.res;
  const man = manifest(home);
  const res = rels.map(rel => {
    const t = hash(rd(path.join(tpl, rel))), pf = path.join(vault, rel);
    if (!fs.existsSync(pf)) return { rel, estado: 'nuevo' };
    const h = hash(rd(pf));
    if (h === t) return { rel, estado: 'igual' };
    return { rel, estado: man[rel] && man[rel] === h ? 'actualizable' : 'personalizado' };
  });
  cacheReplica.set(key, { firma, res });
  return res;
}

// Replica los ficheros pedidos; los «personalizado» solo se pisan con sobrescribirPersonalizados explícito. Siempre con backup.
export function replicar(root, home, { ficheros, sobrescribirPersonalizados, confirmar }) {
  if (confirmar !== true) throw new MotorError(400, 'Falta la confirmación');
  if (!Array.isArray(ficheros) || !ficheros.length) throw new MotorError(400, 'No hay ficheros que replicar');
  const tpl = path.join(root, 'template', 'vault'), vault = path.join(home, 'vault'), man = manifest(home);
  const estados = Object.fromEntries(estadoReplica(root, home).map(e => [e.rel, e.estado]));
  const hechos = [], omitidos = [];
  for (const rel of ficheros) {
    const st = estados[rel];
    if (!st || st === 'igual' || (st === 'personalizado' && !sobrescribirPersonalizados)) { omitidos.push(rel); continue; }
    const dst = path.join(vault, rel);
    if (fs.existsSync(dst)) {
      const bak = path.join(home, '.factory', 'md-backups');
      fs.mkdirSync(bak, { recursive: true });
      fs.copyFileSync(dst, path.join(bak, `${Date.now()}-replica-${rel.replace(/[\\/]/g, '__')}`));
    }
    fs.mkdirSync(path.dirname(dst), { recursive: true });
    const txt = rd(path.join(tpl, rel));
    fs.writeFileSync(dst, txt);
    man[rel] = hash(txt); hechos.push(rel);
  }
  fs.mkdirSync(path.join(home, '.factory'), { recursive: true });
  fs.writeFileSync(path.join(home, MANIFEST), JSON.stringify(man, null, 2));
  return { replicados: hechos, omitidos };
}
