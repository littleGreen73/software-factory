// Dashboard local de la factory. Sin dependencias: node dashboard/server.js → http://127.0.0.1:5680
// Lee el estado de los proyectos (Desarrollo y Diseño) y permite CARGAR datos de diseño. Las escrituras son solo-añadir:
// nunca editan ni borran, solo crean ficheros nuevos dentro del proyecto (igual que manda la bóveda con inputs_cliente/).
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { execFile } from 'node:child_process';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { createConsole } from './console.js';
import * as mdStore from './mdstore.js';
import * as motorCfg from './motorcfg.js';
import * as chatStore from './chat.js';
import { diagnostics } from './diagnostics.js';
import { createIndexService } from './index-service.js';
import * as provStore from './proveedores-store.js';
import { checkNew, createProject, loadRequired } from './newproject.js';
import * as tutorialDemo from './tutorial-demo.js';
import { parseStatus, parseTec, compare, listPartes, parteMarkdown, liveSummary, ficha, ordenPrioridad, esManual, normPhase, docTitle, dudaInfo, taskMetadata, traceability, objetos } from './status-lib.js';

const here = path.dirname(fileURLToPath(import.meta.url));
const appVersion = fs.readFileSync(path.join(here, '..', 'VERSION'), 'utf8').trim();
const packageVersion = JSON.parse(fs.readFileSync(path.join(here, '..', 'package.json'), 'utf8')).version;
if (!/^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*)?$/.test(appVersion) || appVersion !== packageVersion) {
  throw new Error('engine/VERSION no coincide con engine/package.json; no se iniciará el dashboard con una versión ambigua.');
}
const PORT = Number(process.env.FACTORY_PORT) || 5680;
const MAX_UPLOAD = 10 * 1024 * 1024;
const PAGE_SIZE = 50;
const MAX_PAGE_SIZE = 100;
const UPLOAD_EXT = new Set(['.md', '.txt', '.csv', '.json', '.pdf', '.docx', '.xlsx', '.pptx', '.png', '.jpg', '.jpeg']);
const JS = 'text/javascript; charset=utf-8';
const STATIC = {
  '/tutorial.js': ['tutorial.js', JS], '/tutorial-model.js': ['tutorial-model.js', JS], '/motor-ui.js': ['motor-ui.js', JS], '/quitar.js': ['quitar.js', JS], '/poll.js': ['poll.js', JS],
  '/': ['index.html', 'text/html; charset=utf-8'], '/index.html': ['index.html', 'text/html; charset=utf-8'],
  '/factory.css': ['factory.css', 'text/css; charset=utf-8'], '/app.js': ['app.js', JS], '/stages.js': ['stages.js', JS], '/nav.js': ['nav.js', JS], '/documentos.js': ['documentos.js', JS], '/chat-ui.js': ['chat-ui.js', JS],
  '/assembly.js': ['assembly.js', JS], '/design.js': ['design.js', JS], '/guide.js': ['guide.js', JS], '/md.js': ['md.js', JS], '/ui.js': ['ui.js', JS], '/estado.js': ['estado.js', JS], '/nuevo.js': ['nuevo.js', JS], '/live.js': ['live.js', JS], '/objetos.js': ['objetos.js', JS], '/ficha.js': ['ficha.js', JS], '/plegables.js': ['plegables.js', JS], '/consola.js': ['consola.js', JS], '/salida.js': ['salida.js', JS], '/proveedores.js': ['proveedores.js', JS], '/provconfig.js': ['provconfig.js', JS], '/editor.js': ['editor.js', JS], '/ia.js': ['ia.js', JS], '/prototipo': ['prototipo/index.html', 'text/html; charset=utf-8'], '/prototipo/apple': ['prototipo/apple.html', 'text/html; charset=utf-8'],
};
const DOCS = {
  bitacora: ['03_Arquitectura_y_Codigo/BITACORA.md', 'Bitácora'],
  log: ['log.md', 'Registro de compilaciones del wiki'],
  status: ['00_STATUS_CLIENTE.md', 'Panel de estado (STATUS)'],
};
// Wiki de la bóveda de conocimiento (solo lectura): cada grupo es un fichero o una carpeta de vault/
const WIKI = {
  indice: { label: 'Índice', file: 'index.md' },
  glosario: { label: 'Glosario', file: 'wiki/glosario.md' },
  temas: { label: 'Temas', dir: 'wiki/temas' },
  contexto: { label: 'Contexto', dir: 'wiki/contexto' },
  lecciones: { label: 'Lecciones', dir: 'wiki/lecciones' },
  reuniones: { label: 'Reuniones', dir: 'wiki/reuniones' },
  dudas: { label: 'Dudas', dir: 'revisar', dudas: true },
};
function positiveInt(value, fallback, label, max = Number.MAX_SAFE_INTEGER) {
  if (value == null || value === '') return fallback;
  const n = Number(value);
  if (!Number.isSafeInteger(n) || n < 1 || n > max) throw new HttpError(400, `${label} no válido`);
  return n;
}
function paginateRows(items, page, limit) {
  const pages = Math.max(1, Math.ceil(items.length / limit));
  const current = Math.min(page, pages);
  const start = (current - 1) * limit;
  return {
    items: items.slice(start, start + limit),
    page: current, pagina: current, pages, paginas: pages, total: items.length,
    desde: items.length ? start + 1 : 0, hasta: Math.min(start + limit, items.length), porPagina: limit,
  };
}
const GUIDES = { uso: ['GUIA_DE_USO.md', 'Guía de uso'], configuracion: ['GUIA_CONFIGURACION.md', 'Guía de configuración'] };

const NAME_OK = /^[A-Za-z0-9][A-Za-z0-9_-]{0,40}$/;
const readAll = p => { try { return fs.readFileSync(p, 'utf8').replace(/^﻿/, ''); } catch { return ''; } };
const readText = (p, max = 4000) => {
  let fd;
  try {
    const size = fs.statSync(p).size, bytes = Math.max(0, Math.ceil(max * 4) + 4);
    if (size <= bytes) {
      const text = readAll(p);
      return text.length > max ? '…' + text.slice(-max) : text;
    }
    fd = fs.openSync(p, 'r');
    const buffer = Buffer.alloc(bytes);
    fs.readSync(fd, buffer, 0, bytes, size - bytes);
    return '…' + buffer.toString('utf8').replace(/^﻿/, '').slice(-max);
  } catch { return ''; }
  finally { if (fd !== undefined) fs.closeSync(fd); }
};
const ls = d => { try { return fs.readdirSync(d); } catch { return []; } };
const listMd = d => ls(d).filter(f => f.endsWith('.md') && !f.startsWith('_'));
const WATCH_PATHS = [
  'factory.psd1', '.factory/state.json', '.factory/logs',
  'vault/00_STATUS_CLIENTE.md',
  'vault/03_Arquitectura_y_Codigo/tasks/pending',
  'vault/03_Arquitectura_y_Codigo/tasks/done',
  'vault/03_Arquitectura_y_Codigo/tasks/blocked',
  'vault/03_Arquitectura_y_Codigo/tasks/waiting',
  'vault/03_Arquitectura_y_Codigo/tasks/discarded',
];
function watchSignature(home) {
  return WATCH_PATHS.map(relative => {
    try { const stat = fs.statSync(path.join(home, relative)); return `${stat.mtimeMs}:${stat.size}`; }
    catch (error) { if (error.code === 'ENOENT') return '-'; throw error; }
  }).join('|');
}
function taskRecordsFromFiles(home, config, states = ['pending', 'done', 'blocked', 'discarded', 'waiting']) {
  const taskRoot = path.join(home, 'vault', '03_Arquitectura_y_Codigo', 'tasks');
  const shared = /SharedVault\s*=\s*\$true/.test(config);
  const project = (config.match(/ProjectName\s*=\s*'([^']*)'/) || [])[1] || '';
  const records = [];
  for (const state of states) {
    const dir = path.join(taskRoot, state);
    let entries;
    try {
      if (fs.lstatSync(dir).isSymbolicLink()) continue;
      entries = fs.readdirSync(dir, { withFileTypes: true });
    } catch (error) {
      if (error.code === 'ENOENT') continue;
      throw error;
    }
    for (const entry of entries.filter(e => e.isFile() && !e.isSymbolicLink() && /\.md$/i.test(e.name) && !e.name.startsWith('_')).sort((a, b) => a.name.localeCompare(b.name, 'en'))) {
      const file = path.join(dir, entry.name), relative = path.relative(path.join(home, 'vault'), file).split(path.sep).join('/');
      const size = fs.statSync(file).size;
      if (size > mdStore.MAX_MD * 4) throw new HttpError(503, `La tarea ${relative} supera el límite indexable; no se puede mostrar una cola completa`);
      const text = fs.readFileSync(file, 'utf8').replace(/^﻿/, '');
      if (text.length > mdStore.MAX_MD) throw new HttpError(503, `La tarea ${relative} supera el límite indexable; no se puede mostrar una cola completa`);
      const record = taskMetadata(entry.name, text, state);
      if (record) records.push(record);
    }
  }
  const excludedTaskIds = new Set(records.filter(r => shared && r.proyecto && r.proyecto !== project).map(r => r.id));
  return { records: records.filter(r => !excludedTaskIds.has(r.id)), excludedTaskIds, shared: shared && !!project, project };
}
function queueFromFiles(home, config) {
  const { records, shared, project } = taskRecordsFromFiles(home, config, ['pending', 'done', 'blocked']);
  const belongs = task => !shared || task.proyecto === project || (!task.proyecto && task.k !== 'pending');
  const names = state => records.filter(task => task.k === state && belongs(task)).map(task => task.archivo);
  return {
    pendientes: names('pending'), hechas: names('done'), bloqueadas: names('blocked'), compartida: shared,
    sinProyecto: shared ? records.filter(task => task.k === 'pending' && !task.proyecto).map(task => task.archivo) : [],
    enEspera: records.filter(task => task.k === 'pending' && task.espera && belongs(task)).map(task => task.archivo),
  };
}
const git = (cwd, ...a) => new Promise(resolve => {
  execFile('git', ['-C', cwd, ...a], { encoding: 'utf8', timeout: 1500, windowsHide: true }, (error, stdout) => {
    if (error) {
      console.warn(`No se pudo consultar Git (${a[0]}): ${error.killed ? 'tiempo agotado' : 'comando fallido'}`);
      resolve('');
    } else resolve(stdout.trim());
  });
});
const today = () => new Date().toISOString().slice(0, 10);
const todayEs = () => today().split('-').reverse().join('/');
const slug = s => String(s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 40) || 'sin-titulo';
const oneLine = (s, n = 120) => String(s || '').replace(/[\r\n]+/g, ' ').trim().slice(0, n);
const yamlStr = s => '"' + oneLine(s).replace(/\\/g, '\\\\').replace(/"/g, "'") + '"';

class HttpError extends Error { constructor(status, msg) { super(msg); this.status = status; } }

export function createServer(opts = {}) {
  const root = opts.root ?? path.resolve(here, '..', '..');
  const registryFile = opts.registryFile ?? process.env.FACTORY_REGISTRY ?? path.join(root, 'engine', 'projects.json');
  const guideDir = opts.guideDir ?? root;
  const token = opts.token ?? crypto.randomBytes(16).toString('hex');
  const documentIndex = createIndexService();
  let listenPort = PORT;

  const projectsRoot = opts.projectsRoot ?? path.join(path.dirname(root), 'factory-projects');
  const engineDir = path.join(root, 'engine');
  const provFile = opts.providersFile ?? process.env.FACTORY_PROVIDERS ?? path.join(engineDir, 'providers.json');
  const consola = createConsole({ engineDir, providersFile: provFile, homeOf: name => homeOf(name), build: opts.consoleBuild });
  const projCtx = () => ({ registry: registry(), projectsRoot, engineDir, registryFile, required: loadRequired(engineDir) });
  const registry = () => { try { return JSON.parse(readAll(registryFile)); } catch { return {}; } };
  const homeOf = name => {
    const h = registry()[name];
    if (!h || !fs.existsSync(h)) throw new HttpError(404, 'Proyecto no registrado');
    return h;
  };
  // Si <proyecto>/vault es una unión a una bóveda adoptada, las rutas que se dan al panel (Abrir en Obsidian, Copiar ruta) deben ser las REALES:
  // Obsidian solo reconoce ficheros dentro de una bóveda que tenga registrada, no a través de la unión.
  // Además, cada objeto con `ruta` dentro de la bóveda recibe `rel` (relativa a la bóveda, con «/»): es lo que el panel envía al editor.
  const realRutas = (obj, home) => {
    const base = path.join(home, 'vault'); let real = base;
    try { real = fs.realpathSync.native(base); } catch { /* aún no existe */ }
    const relDe = v => {
      for (const b of [base, real]) if (v.toLowerCase().startsWith((b + path.sep).toLowerCase())) return v.slice(b.length + 1).split(path.sep).join('/');
      return null;
    };
    const walk = o => {
      if (Array.isArray(o)) return o.map(walk);
      if (o && typeof o === 'object') {
        const out = Object.fromEntries(Object.entries(o).map(([k, v]) => [k, k === 'ruta' && typeof v === 'string' && v.startsWith(base) && real !== base ? real + v.slice(base.length) : walk(v)]));
        if (typeof o.ruta === 'string' && out.rel === undefined) { const r = relDe(o.ruta); if (r) out.rel = r; }
        return out;
      }
      return o;
    };
    return walk(obj);
  };
  const inside = (base, p) => path.resolve(p).startsWith(path.resolve(base) + path.sep);

  // ---------- Desarrollo ----------
  const STATUS_CACHE_MAX_AGE_MS = 10000;
  const statusCache = new Map();
  const statusInFlight = new Map();
  async function status(name, includeGit = true) {
    const home = homeOf(name), config = readAll(path.join(home, 'factory.psd1'));
    const cacheKey = `${name}:${includeGit ? 'git' : 'no-git'}`;
    const signature = watchSignature(home);
    const hit = statusCache.get(cacheKey);
    if (hit && hit.config === config && hit.signature === signature && Date.now() - hit.t < STATUS_CACHE_MAX_AGE_MS) return hit.v;
    const pending = statusInFlight.get(cacheKey);
    if (pending) return pending;
    const running = statusRaw(name, config, includeGit).then(v => {
      statusCache.set(cacheKey, { t: Date.now(), v, config, signature });
      return v;
    }).finally(() => {
      if (statusInFlight.get(cacheKey) === running) statusInFlight.delete(cacheKey);
    });
    statusInFlight.set(cacheKey, running);
    return running;
  }
  async function statusRaw(name, config, includeGit) {
    const home = registry()[name];
    if (!home) return { error: 'Proyecto no registrado' };
    const logs = path.join(home, '.factory', 'logs');
    const vault = path.join(home, 'vault');
    let state = null;
    const stateText = readAll(path.join(home, '.factory', 'state.json'));
    if (stateText.trim()) {
      try { state = JSON.parse(stateText); }
      catch { throw new HttpError(503, 'El estado del motor no es JSON válido; recupera state.json antes de consultar Desarrollo'); }
    }
    const queue = queueFromFiles(home, config);
    const files = ls(logs).filter(f => /^\d{8}-\d{6}-.+\.log$/.test(f)).sort();
    const steps = files.map(f => {
      const m = f.match(/^(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})(\d{2})-(.+)\.log$/);
      const out = readText(path.join(logs, f));
      return { file: f, agent: m[7], hora: `${m[4]}:${m[5]}:${m[6]}`, salida: out, resultado: out.match(/^(SPEC|RESULTADO|VEREDICTO|RIESGO):.*$/gm) || [] };
    });
    const target = path.join(home, 'target');
    const [branches, commits] = includeGit
      ? await Promise.all([
        git(target, 'branch', '--list', 'factory/*'),
        git(target, 'log', '--all', '--oneline', '-n', '8'),
      ])
      : ['', ''];
    let vaultReal = vault; try { vaultReal = fs.realpathSync.native(vault); } catch { /* aún no existe */ }
    return {
      state, steps, vault: vaultReal,
      tests: ls(logs).filter(f => f.endsWith('-tests.log')),
      bloqueos: ls(path.join(vault, 'revisar')).filter(f => f.endsWith('-bloqueada.md')),
      ...queue,
      ramas: branches.split('\n').filter(Boolean),
      commits: commits.split('\n').filter(Boolean),
      bitacora: readText(path.join(vault, '03_Arquitectura_y_Codigo', 'BITACORA.md'), 1500),
      log: readText(path.join(vault, 'log.md'), 800),
    };
  }

  // ---------- Diseño: estado leído de la bóveda ----------
  const taskId = f => (f.match(/^(T-\d+)/) || [])[1] || null;
  async function designStatus(home, requestedPhase = '', pageOptions = {}) {
    const vault = path.join(home, 'vault');
    const reqDir = path.join(vault, '02_Requisitos_y_Consultoria');
    const inDir = path.join(reqDir, 'inputs_cliente');
    const config = readAll(path.join(home, 'factory.psd1'));
    const data = await documentIndex.call(home, 'designData', {
      shared: /SharedVault\s*=\s*\$true/.test(config),
      project: (config.match(/ProjectName\s*=\s*'([^']*)'/) || [])[1] || '',
    });
    const { propuestas, wiki, dudas, statusPlaceholder } = data;
    const inputs = ls(inDir).filter(f => !f.startsWith('.') && f !== 'README_ASSETS.md').map(f => {
      let size = 0; try { size = fs.statSync(path.join(inDir, f)).size; } catch {}
      return { nombre: f, ruta: path.join(inDir, f), size };
    });
    const wikiTotal = Object.values(wiki).reduce((a, b) => a + b, 0);
    const cola = {};
    for (const k of ['pending', 'done', 'blocked', 'discarded']) cola[k] = data.tasks.filter(t => t.k === k).map(t => t.id);
    const enCola = new Set([...cola.pending, ...cola.done, ...cola.blocked, ...cola.discarded]);   // las descartadas no se vuelven a ofrecer en «Enviar a Desarrollo\"
    const sinColaTotal = data.tec.filter(t => !enCola.has(t.id));
    const enEsperaTec = new Map(data.tasks.filter(t => t.k === 'waiting').map(t => [t.id, t.motivoEspera]));

    const st = (ok, wip) => (ok ? 'ok' : wip ? 'wip' : 'empty');
    const summary = (reqs, specs, tec, tecFiles) => {
      const manual = specs.filter(s => !s.factory);
      const sinCola = tec.filter(t => !enCola.has(t.id));
      const stages = {
      propuesta: { estado: st(propuestas.length > 0 && !statusPlaceholder, propuestas.length > 0 || inputs.length > 0), resumen: `${propuestas.length} propuesta(s) · ${inputs.length} fichero(s) de material${statusPlaceholder ? ' · STATUS sin rellenar' : ''}` },
      wiki: { estado: st(inputs.length > 0 && wikiTotal > 0, wikiTotal > 0 || inputs.length > 0), resumen: `${wikiTotal} nota(s) · ${dudas} duda(s) en revisar/` },
      requisitos: { estado: st(reqs.some(r => r.rf > 0), reqs.length > 0), resumen: reqs.length ? `${reqs.length} documento(s) · ${reqs.reduce((a, r) => a + r.rf, 0)} RF` : 'sin documento de requisitos' },
      specs: { estado: st(manual.length > 0 && manual.every(s => s.aprobada), manual.length > 0), resumen: `${manual.filter(s => s.aprobada).length}/${manual.length} aprobadas${specs.length > manual.length ? ` · ${specs.length - manual.length} autogeneradas por la factory` : ''}` },
      arquitectura: { estado: st(tec.length > 0, tecFiles.length > 0), resumen: tec.length ? `${tec.length} tarea(s) en ${tecFiles.length} TEC` : tecFiles.length ? 'TEC sin tareas con el formato del backlog' : 'sin TEC-01' },
      backlog: { estado: st(tec.length > 0 && sinCola.length === 0, tec.length > 0 && sinCola.length < tec.length), resumen: tec.length ? `${tec.length - sinCola.length}/${tec.length} tareas enviadas o descartadas · ${tec.filter(t => cola.discarded.includes(t.id)).length} descartadas (no hechas)` : 'sin tareas que enviar' },
      };
      return stages;
    };
    const orden = ['propuesta', 'wiki', 'requisitos', 'specs', 'arquitectura', 'backlog'];
    const phaseOf = t => normPhase(t.fase) || 'SIN-FASE';
    const tecPhaseById = new Map(data.tec.map(t => [t.id, phaseOf(t)]));
    const taskPhase = t => normPhase(t.origen) || tecPhaseById.get(t.id) || 'SIN-FASE';
    const codes = new Set([
      ...(data.fases || []).map(f => f.codigo).filter(Boolean),
      ...data.reqs.map(phaseOf), ...data.specs.filter(s => !s.factory).map(phaseOf), ...data.tec.map(phaseOf),
      ...data.tecs.flatMap(t => t.fases.length ? t.fases : ['SIN-FASE']),
      ...data.tasks.filter(t => t.k !== 'waiting').map(taskPhase),
    ]);
    const scoped = codigo => {
      const reqs = data.reqs.filter(r => phaseOf(r) === codigo);
      const specs = data.specs.filter(s => phaseOf(s) === codigo);
      const tec = data.tec.filter(t => phaseOf(t) === codigo);
      const tecFiles = data.tecs.filter(t => t.fases.includes(codigo) || (!t.fases.length && codigo === 'SIN-FASE')).map(t => t.nombre);
      return { reqs, specs, tec, tecFiles };
    };
    const fases = [...codes].sort((a, b) => a === 'SIN-FASE' ? 1 : b === 'SIN-FASE' ? -1 : a.localeCompare(b, 'es', { numeric: true })).map(codigo => {
      const docs = scoped(codigo);
      const stages = summary(docs.reqs, docs.specs, docs.tec, docs.tecFiles);
      const declared = data.fases?.find(f => f.codigo === codigo);
      return { codigo, nombre: declared?.nombre || (codigo === 'SIN-FASE' ? 'Sin fase asignada' : codigo), cerrada: declared?.estado === 'done', stages, siguiente: orden.find(k => stages[k].estado !== 'ok') || null };
    });
    if (requestedPhase && !['todas', 'auto'].includes(requestedPhase) && !codes.has(requestedPhase)) throw new HttpError(400, 'La fase de Diseño no existe');
    const fase = requestedPhase === 'auto' ? fases.find(f => !f.cerrada)?.codigo || fases[0]?.codigo || 'todas' : requestedPhase || 'todas';
    const { reqs, specs, tec, tecFiles } = fase === 'todas' ? data : scoped(fase);
    const stages = summary(reqs, specs, tec, tecFiles);
    const sinCola = fase === 'todas' ? sinColaTotal : sinColaTotal.filter(t => phaseOf(t) === fase);
    // Avisos de calidad: documentos, FR y RF sin título (el panel los enlaza por su título)
    const avisosAll = [
      ...[...propuestas, ...reqs, ...specs.filter(s => !s.factory)].filter(x => !x.titulo || x.titulo === x.nombre || x.titulo === x.nombre.replace(/\.md$/i, '')).map(x => ({ tipo: 'doc', texto: `${x.nombre} no tiene título (añade «# Título» o «titulo:» en el frontmatter)`, ruta: x.ruta })),
      ...specs.filter(s => !s.factory && s.frSinTitulo?.length).map(s => ({ tipo: 'fr', texto: `${s.id}: ${s.frSinTitulo.join(', ')} sin título`, ruta: s.ruta })),
      ...reqs.filter(r => r.rfSinTitulo?.length).map(r => ({ tipo: 'rf', texto: `${r.nombre.replace(/\.md$/, '')}: ${r.rfSinTitulo.join(', ')} sin título`, ruta: r.ruta })),
    ];
    const handoffAll = ordenPrioridad(sinCola).map(t => ({ id: t.id, titulo: t.titulo, fase: t.fase, spec: t.spec, specAprobada: t.spec ? !!data.specs.find(s => s.id === t.spec && s.aprobada) : null, hecho: t.hecho, prioridad: t.prioridad, dependeDe: t.dependeDe, enEspera: enEsperaTec.has(t.id), motivoEspera: enEsperaTec.get(t.id) || '', entorno: t.entorno, manual: esManual(t.entorno) }));
    const tecDocsAll = data.tecs.filter(t => tecFiles.includes(t.nombre));
    const limit = pageOptions.limit || PAGE_SIZE, pages = pageOptions.pages || {}, all = !!pageOptions.all;
    const entries = {
      propuestas, reqs, specs, tecDocs: tecDocsAll, tec: tecFiles, dudasLista: data.dudasLista,
      handoff: handoffAll, avisos: avisosAll, inputs,
    };
    const paginacion = {};
    for (const [key, items] of Object.entries(entries)) {
      paginacion[key] = paginateRows(items, all ? 1 : (pages[key] || 1), all ? Math.max(limit, items.length || 1) : limit);
    }
    const visible = key => paginacion[key].items;
    return {
      fase, fases, stages, siguiente: orden.find(k => stages[k].estado !== 'ok') || null, avisos: visible('avisos'), paginacion,
      docs: { propuestas: visible('propuestas'), inputs: visible('inputs'), inputsTotal: inputs.length, reqs: visible('reqs'), specs: visible('specs'), tec: visible('tec'), tecDocs: visible('tecDocs'), wiki, dudas, dudasLista: visible('dudasLista') },
      handoff: visible('handoff'), handoffTotal: handoffAll.length,
      cola: Object.fromEntries([['pendientes', 'pending'], ['hechas', 'done'], ['bloqueadas', 'blocked']].map(([key, state]) => [
        key, data.tasks.filter(t => t.k === state && (fase === 'todas' || taskPhase(t) === fase)).length,
      ])),
    };
  }

  // ---------- Escrituras seguras (solo añadir) ----------
  function checkWrite(req, res) {
    const host = req.headers.host || '';
    if (host !== `127.0.0.1:${listenPort}` && host !== `localhost:${listenPort}`) throw new HttpError(403, 'Host no permitido');
    const origin = req.headers.origin;
    if (origin && origin !== `http://${host}`) throw new HttpError(403, 'Origen no permitido');
    if (req.headers['x-factory-token'] !== token) throw new HttpError(403, 'Token inválido');
    if (!String(req.headers['content-type'] || '').startsWith('application/json')) throw new HttpError(415, 'Se espera JSON');
    res.once('finish', () => {
      estadoCache.clear(); statusCache.clear(); documentIndex.invalidate();
    });
  }
  const readBody = (req, limit) => new Promise((resolve, reject) => {
    const chunks = []; let n = 0;
    req.on('data', c => { n += c.length; if (n > limit) { reject(new HttpError(413, 'Demasiado grande')); req.destroy(); } else chunks.push(c); });
    req.on('end', () => { try { resolve(JSON.parse(Buffer.concat(chunks).toString('utf8') || '{}')); } catch { reject(new HttpError(400, 'JSON inválido')); } });
    req.on('error', reject);
  });
  // flag wx = falla si existe: nunca sobrescribe; si hay colisión, sufijo -2, -3…
  function writeNew(dir, base, ext, data) {
    fs.mkdirSync(dir, { recursive: true });
    for (let i = 1; i < 100; i++) {
      const p = path.join(dir, i === 1 ? `${base}${ext}` : `${base}-${i}${ext}`);
      try { fs.writeFileSync(p, data, { flag: 'wx' }); return p; } catch (e) { if (e.code !== 'EEXIST') throw e; }
    }
    throw new HttpError(409, 'Demasiados duplicados');
  }
  const nextNum = (names, rx, pad) => String(1 + Math.max(0, ...names.map(n => +((n.match(rx) || [])[1] || 0)))).padStart(pad, '0');
  const readTemplate = (vault, relPath) => {
    const p = path.join(vault, relPath);
    if (!fs.existsSync(p)) throw new HttpError(409, `Falta la plantilla ${relPath} en la bóveda`);
    return readAll(p);
  };
  const rel = (home, p) => path.relative(home, p).split(path.sep).join('/');

  function createDoc(home, kind, f) {
    const vault = path.join(home, 'vault');
    const reqDir = path.join(vault, '02_Requisitos_y_Consultoria');
    const tasksDir = path.join(vault, '03_Arquitectura_y_Codigo', 'tasks');
    const titulo = oneLine(f.titulo || f.cliente);
    if (!titulo) throw new HttpError(400, 'Falta el título');
    if (kind === 'propuesta') {
      const dir = path.join(vault, '01_Comercial_y_Propuestas');
      const n = nextNum(ls(dir), /^PROP-(\d+)/, 2);
      const body = readTemplate(vault, '01_Comercial_y_Propuestas/PLANTILLA_PROPUESTA_COMERCIAL.md')
        .replace('[Nombre del Cliente]', () => titulo).replace('[Fecha]', todayEs());
      return writeNew(dir, `PROP-${n}-${slug(titulo)}`, '.md', body);
    }
    if (kind === 'req') {
      if (!/^F\d+[a-z]?$/.test(f.fase || '')) throw new HttpError(400, 'Indica la fase del REQ (F0, F1…)');
      const resultado = oneLine(f.resultado, 1000);
      if (!resultado) throw new HttpError(400, 'Indica el resultado de negocio esperado de esta fase');
      const n = nextNum(ls(reqDir).filter(name => !/PLANTILLA/i.test(name)), new RegExp(`^REQ-${f.fase}-(\\d+)`), 2);
      const body = readTemplate(vault, '02_Requisitos_y_Consultoria/REQ-F1-01_PLANTILLA_REQUISITOS.md')
        .replace('[REQ-F1-01]', `[REQ-${f.fase}-${n}]`).replace('[Nombre del Requisito]', () => titulo)
        .replace(/\*\*Fase(?::\*\*|\*\*:)\s*[^|\r\n]+/, () => `**Fase:** ${f.fase} `)
        .replace(/^\*\*Incremento:\*\*.*$/m, () => `**Incremento:** ${f.fase} · ${titulo}`)
        .replace(/^\*\*Resultado de negocio esperado:\*\*.*\r?\n/m, '')
        .replace(/^#### 1\..*$/m, line => `${line}\n\n**Resultado de negocio esperado:** ${resultado}`);
      return writeNew(reqDir, `REQ-${f.fase}-${n}-${slug(titulo)}-Requisitos`, '.md', body);
    }
    if (kind === 'spec') {
      const dir = path.join(reqDir, 'specs');
      const n = nextNum(ls(dir), /^SPEC-(\d+)/, 3);
      if (f.fase && !/^F\d+[a-z]?$/.test(f.fase)) throw new HttpError(400, 'La fase de la spec no es válida');
      const rf = /^RF-\d+$/.test(f.rf || '') ? f.rf : 'sin RF';
      const body = readTemplate(vault, '02_Requisitos_y_Consultoria/SPEC-01_PLANTILLA_ESPECIFICACIONES.md')
        .replace(/<!--[\s\S]*?-->\s*/, '')
        .replace('# SPEC-NNN · [Nombre de la función]', () => `# SPEC-${n} · ${titulo}`)
        .replace(/\*\*Creada\*\*: DD\/MM\/AAAA · \*\*Revisada\*\*: DD\/MM\/AAAA/, `**Creada**: ${todayEs()} · **Revisada**: ${todayEs()}`)
        .replace(/^\*\*Estado\*\*:.*$/m, '**Estado**: Borrador')
        .replace(/^\*\*Fase\*\*:.*$/m, () => `**Fase**: ${f.fase || 'sin fase asignada'}`)
        .replace(/^\*\*Requisito\*\*:.*$/m, () => `**Requisito**: ${rf}`)
        .replace(/^\*\*Origen\*\*:.*$/m, () => `**Origen**: ${oneLine(f.origen) || 'Panel de Diseño'}`);
      return writeNew(dir, `SPEC-${n}-${slug(titulo)}`, '.md', body);
    }
    if (kind === 'tarea') {
      const names = ['pending', 'done', 'blocked', 'discarded'].flatMap(k => ls(path.join(tasksDir, k)));
      const tecIds = parseTec(vault).map(t => `${t.id}-`);
      const n = nextNum([...names, ...tecIds], /^T-(\d+)/, 3);
      const specRef = /^SPEC-\d+$/.test(f.spec || '') ? f.spec : null;
      const riesgo = f.riesgo === 'alto' ? 'alto' : 'bajo';
      const crit = String(f.criterios || '').split(/\r?\n/).map(s => s.trim()).filter(Boolean).slice(0, 20).map(s => `- [ ] ${oneLine(s, 300)}`).join('\n') || '- [ ] Tests en verde';
      const body = `---\nid: T-${n}\ntitulo: ${yamlStr(titulo)}\nriesgo: ${riesgo}\n${specRef ? `spec: ${specRef}\n` : ''}estado: pendiente\n---\n## Qué se pide\n${String(f.que || titulo).slice(0, 4000)}\n\n## Criterio de «hecho»\n${crit}\n`;
      return writeNew(path.join(tasksDir, 'pending'), `T-${n}-${slug(titulo)}`, '.md', body);
    }
    throw new HttpError(400, 'Tipo de documento desconocido');
  }

  // Simulaci?n (plan antes de una acci?n masiva): las mismas funciones de abajo, sin escribir nada, devuelven lo que har?an
  // Idea adaptada de ericrisco/rsc-harness (MIT): plan con hash antes de una acción masiva; si el estado cambia entre ver el plan y aplicarlo, no se escribe nada.
  const PLAN_OPS = ['descartar', 'restaurar', 'devolver', 'pausar', 'reanudar', 'cerrar', 'handoff'];
  const sha256 = t => crypto.createHash('sha256').update(t).digest('hex');
  function planIds(op, body) {
    const xs = (Array.isArray(body.ids) ? body.ids : []).map(String).filter(i => /^T-\d+$/.test(i));
    return op === 'handoff' ? xs.slice(0, 200) : [...new Set(xs)].slice(0, 300);
  }
  function ejecutarOp(home, op, ids, body) {
    const altos = (Array.isArray(body.altos) ? body.altos : []).filter(i => /^T-\d+$/.test(i)).slice(0, 200);
    if (op === 'handoff') { const quien = String(body.proyecto || body.project || ''); return handoff(home, ids, altos, NAME_OK.test(quien) && registry()[quien] ? quien : ''); }
    return op === 'descartar' ? descartar(home, ids, body.motivo) : op === 'devolver' ? devolver(home, ids) : op === 'cerrar' ? cerrar(home, ids, body.motivo)
      : op === 'pausar' ? enEspera(home, ids, true, body.motivo) : op === 'reanudar' ? enEspera(home, ids, false) : restaurar(home, ids);
  }
  // Huella de lo que toca el plan: ficheros de esas tareas (en todas las carpetas), sus filas del TEC y la tarea en curso
  function huella(home, ids) {
    const tasksDir = path.join(home, 'vault', '03_Arquitectura_y_Codigo', 'tasks'), set = new Set(ids);
    const fich = ['pending', 'blocked', 'done', 'discarded', 'waiting'].flatMap(k => ls(path.join(tasksDir, k)).filter(x => set.has(taskId(x))).map(x => `${k}/${x}:${sha256(readAll(path.join(tasksDir, k, x)))}`)).sort();
    let activa = ''; try { activa = JSON.parse(readAll(path.join(home, '.factory', 'state.json'))).id || ''; } catch { /* sin tarea en curso */ }
    return { fich, tec: parseTec(path.join(home, 'vault')).filter(t => set.has(t.id)).map(t => JSON.stringify(t)).sort(), activa: set.has(activa) ? activa : '' };
  }
  function planDe(home, op, ids, body) {
    let efectos;
    io.dry = true;
    try { efectos = ejecutarOp(home, op, ids, body); } finally { io.dry = false; }
    const motivo = oneLine(body.motivo, 200), altos = op === 'handoff' ? (Array.isArray(body.altos) ? body.altos.map(String).sort() : []) : [];
    const planHash = sha256(JSON.stringify({ op, ids, motivo, altos, efectos, huella: huella(home, ids) }));
    return { op, ids, motivo, efectos, planHash };
  }
  // Acción masiva (más de una tarea): exige el hash del plan que vio la persona; si no coincide, 409 PLAN_CAMBIADO con el plan nuevo y no se escribe nada
  function planCambiado(res, home, op, ids, body) {
    if (ids.length < 2 && !body.planHash) return false;
    const p = planDe(home, op, ids, body);
    if (body.planHash === p.planHash) return false;
    json(res, 409, { error: body.planHash ? 'El estado ha cambiado desde que viste el plan: revísalo de nuevo; no se ha aplicado nada' : 'Acción masiva: revisa y confirma el plan antes de aplicarlo', codigo: 'PLAN_CAMBIADO', plan: p });
    return true;
  }
  const io = { dry: false,
    rm: p => { if (!io.dry) fs.unlinkSync(p); }, md: (p, o) => { if (!io.dry) fs.mkdirSync(p, o); }, wf: (p, d, o) => { if (!io.dry) fs.writeFileSync(p, d, o); },
    wn: (dir, base, ext, data) => io.dry ? path.join(dir, base + ext) : writeNew(dir, base, ext, data) };
  function handoff(home, ids, altos, proyecto = '') {
    const vault = path.join(home, 'vault');
    const tec = parseTec(vault);
    const tasksDir = path.join(vault, '03_Arquitectura_y_Codigo', 'tasks');
    const enCola = new Set(['pending', 'done', 'blocked', 'discarded'].flatMap(k => ls(path.join(tasksDir, k))).map(taskId).filter(Boolean));
    const creadas = [], omitidas = [];
    for (const id of ids) {
      const t = tec.find(x => x.id === id);
      if (!t) { omitidas.push({ id, motivo: 'no está en el TEC' }); continue; }
      if (enCola.has(id)) { omitidas.push({ id, motivo: 'ya está en la cola' }); continue; }
      const body = `---\nid: ${t.id}\ntitulo: ${yamlStr(t.titulo)}\nriesgo: ${altos.includes(id) ? 'alto' : 'bajo'}\n${t.entorno ? `entorno: ${oneLine(t.entorno, 20)}\n` : ''}${proyecto ? `proyecto: ${proyecto}\n` : ''}${t.spec ? `spec: ${t.spec}\n` : ''}${/\bhotfix\b/i.test(t.labels) ? 'tipo: hotfix\n' : ''}${/\burgente\b/i.test(t.labels) ? 'prioridad: urgente\n' : ''}estado: pendiente\norigen: ${yamlStr(`${t.tec} · ${t.fase}`)}\n---\n## Qué se pide\n${oneLine(t.titulo, 300)}\n\n(Etiquetas: ${oneLine(t.labels, 80) || '—'} · Depende de: ${oneLine(t.depende, 80) || '—'} · RF: ${oneLine(t.rf, 80) || '—'})\n\n## Criterio de «hecho»\n- [ ] ${oneLine(t.hecho, 300) || 'Tests en verde'}\n`;
      creadas.push(rel(home, io.wn(path.join(tasksDir, 'pending'), `${t.id}-${slug(t.titulo)}`, '.md', body)));
      for (const m of ls(path.join(tasksDir, 'waiting')).filter(x => taskId(x) === id)) io.rm(path.join(tasksDir, 'waiting', m));   // si estaba en espera, enviarla la reanuda
      enCola.add(id);
    }
    return { creadas, omitidas };
  }

  // Descartar / restaurar tareas: se mueven a tasks/discarded/ (el motor no mira esa carpeta). Una tarea del TEC que nunca se envió deja un
  // fichero de marca (stub: true), así no vuelve a salir en «Enviar a Desarrollo»; restaurar lo borra. Nunca se toca el TEC ni una tarea hecha o en curso.
  function descartar(home, ids, motivo) {
    const vault = path.join(home, 'vault'), tasksDir = path.join(vault, '03_Arquitectura_y_Codigo', 'tasks'), dir = path.join(tasksDir, 'discarded');
    const stateFile = path.join(home, '.factory', 'state.json');
    let activa = '';
    if (fs.existsSync(stateFile)) {
      try { activa = JSON.parse(readAll(stateFile)).id || ''; }
      catch { throw new HttpError(503, 'state.json no válido: no se puede comprobar si hay una tarea en curso'); }
    }
    const tec = parseTec(vault), hoy = today(), why = oneLine(motivo, 200);
    const hechas = [], omitidas = [];
    for (const id of ids) {
      if (id === activa) { omitidas.push({ id, motivo: 'se está ejecutando ahora' }); continue; }
      const donde = ['pending', 'blocked', 'done', 'discarded'].map(k => ({ k, f: ls(path.join(tasksDir, k)).find(x => x.endsWith('.md') && !x.startsWith('_') && taskId(x) === id) })).find(x => x.f);
      if (donde?.k === 'done') { omitidas.push({ id, motivo: 'ya está hecha' }); continue; }
      if (donde?.k === 'discarded') { omitidas.push({ id, motivo: 'ya estaba descartada' }); continue; }
      io.md(dir, { recursive: true });
      if (donde) {
        const origen = path.join(tasksDir, donde.k, donde.f);
        let txt = readAll(origen);
        const marca = `descartada: ${hoy}\nmotivo: ${yamlStr(why)}\n`;
        txt = /^---\n[\s\S]*?\n---/.test(txt.replace(/\r\n/g, '\n'))
          ? txt.replace(/\r\n/g, '\n').replace(/^estado:.*$/m, 'estado: descartada').replace(/^---\n([\s\S]*?)\n---/, (m, h) => `---\n${h.replace(/^estado:.*\n?/m, '')}\nestado: descartada\n${marca}---`)
          : `---\nid: ${id}\nestado: descartada\n${marca}---\n${txt}`;
        const destino = io.wn(dir, donde.f.replace(/\.md$/, ''), '.md', txt);
        io.rm(origen);
        hechas.push({ id, desde: donde.k, fichero: rel(home, destino) });
      } else {
        const t = tec.find(x => x.id === id);
        if (!t) { omitidas.push({ id, motivo: 'no está en el TEC ni en la cola' }); continue; }
        for (const m of ls(path.join(tasksDir, 'waiting')).filter(x => taskId(x) === id)) io.rm(path.join(tasksDir, 'waiting', m));
        const txt = `---\nid: ${t.id}\ntitulo: ${yamlStr(t.titulo)}\nestado: descartada\nstub: true\norigen: ${yamlStr(`${t.tec} · ${t.fase}`)}\ndescartada: ${hoy}\nmotivo: ${yamlStr(why)}\n---\nTarea del TEC descartada: no se envía a la factory. Para volver a ofrecerla, restáurala desde el panel (o borra este fichero).\n`;
        hechas.push({ id, desde: 'TEC', fichero: rel(home, io.wn(dir, `${t.id}-${slug(t.titulo)}`, '.md', txt)) });
      }
    }
    if (!io.dry) { estadoCache.clear(); statusCache.clear(); }
    return { descartadas: hechas, omitidas };
  }
  // Devolver al backlog: saca de la cola una tarea que viene del TEC y que aún no se ha ejecutado; vuelve a «Sin enviar» y a la lista de «Enviar a Desarrollo».
  // El fichero de la cola no se borra: se guarda en vault/archivo/ con la fecha (las notas sustituidas nunca se borran).
  function devolver(home, ids) {
    const vault = path.join(home, 'vault'), pend = path.join(vault, '03_Arquitectura_y_Codigo', 'tasks', 'pending'), dest = path.join(vault, 'archivo');
    let activa = ''; try { activa = JSON.parse(readAll(path.join(home, '.factory', 'state.json'))).id || ''; } catch { /* sin tarea en curso */ }
    const enTec = new Set(parseTec(vault).map(t => t.id));
    const hechas = [], omitidas = [];
    for (const id of ids) {
      if (id === activa) { omitidas.push({ id, motivo: 'se está ejecutando ahora' }); continue; }
      const f = ls(pend).find(x => x.endsWith('.md') && !x.startsWith('_') && taskId(x) === id);
      if (!f) { omitidas.push({ id, motivo: 'no está en la cola' }); continue; }
      if (!enTec.has(id)) { omitidas.push({ id, motivo: 'no viene del TEC (no se podría volver a enviar): usa «Descartar»' }); continue; }
      io.md(dest, { recursive: true });
      const guardada = io.wn(dest, `${today()}-${f.replace(/\.md$/, '')}`, '.md', readAll(path.join(pend, f)));
      io.rm(path.join(pend, f));
      hechas.push({ id, archivo: rel(home, guardada) });
    }
    if (!io.dry) { estadoCache.clear(); statusCache.clear(); }
    return { devueltas: hechas, omitidas };
  }
  // Poner en espera / reanudar: la tarea sigue en tasks/pending/ con `en_espera: true` en su cabecera; el motor (next) no la toma hasta que se reanude.
  function enEspera(home, ids, poner, motivo) {
    const pend = path.join(home, 'vault', '03_Arquitectura_y_Codigo', 'tasks', 'pending');
    let activa = ''; try { activa = JSON.parse(readAll(path.join(home, '.factory', 'state.json'))).id || ''; } catch { /* sin tarea en curso */ }
    const why = oneLine(motivo, 200), hechas = [], omitidas = [];
    const tasksDir = path.join(home, 'vault', '03_Arquitectura_y_Codigo', 'tasks'), espDir = path.join(tasksDir, 'waiting');
    for (const id of ids) {
      if (id === activa) { omitidas.push({ id, motivo: 'se está ejecutando ahora' }); continue; }
      const f = ls(pend).find(x => x.endsWith('.md') && !x.startsWith('_') && taskId(x) === id);
      if (!f) {
        // Aún no se ha enviado: la «espera» es una marca (stub) en tasks/waiting/; «Enviar a Desarrollo» la deja sin marcar y, al enviarla, se borra
        const marca = ls(espDir).find(x => x.endsWith('.md') && taskId(x) === id);
        if (!poner) { if (!marca) { omitidas.push({ id, motivo: 'no estaba en espera' }); continue; } io.rm(path.join(espDir, marca)); hechas.push({ id }); continue; }
        if (marca) { omitidas.push({ id, motivo: 'ya estaba en espera' }); continue; }
        const t = parseTec(path.join(home, 'vault')).find(x => x.id === id);
        const otra = ['done', 'blocked', 'discarded'].some(k => ls(path.join(tasksDir, k)).some(x => taskId(x) === id));
        if (!t || otra) { omitidas.push({ id, motivo: t ? 'ya está hecha, bloqueada o descartada' : 'no está en la cola ni en el TEC' }); continue; }
        io.md(espDir, { recursive: true });
        io.wn(espDir, `${t.id}-${slug(t.titulo)}`, '.md', `---\nid: ${t.id}\ntitulo: ${yamlStr(t.titulo)}\nestado: en espera\nstub: true\nen_espera: true\nen_espera_motivo: ${yamlStr(why)}\norigen: ${yamlStr(`${t.tec} · ${t.fase}`)}\n---\nTarea del TEC en espera: no se ofrece marcada en «Enviar a Desarrollo». Para quitarle la espera, reanúdala desde el panel (o borra este fichero).\n`);
        hechas.push({ id }); continue;
      }
      const fich = path.join(pend, f);
      let txt = readAll(fich).replace(/\r\n/g, '\n');
      const ya = /^en_espera:\s*(true|si|sí)\b/mi.test(txt);
      if (poner === ya) { omitidas.push({ id, motivo: poner ? 'ya estaba en espera' : 'no estaba en espera' }); continue; }
      if (poner) {
        const marca = `en_espera: true\nen_espera_motivo: ${yamlStr(why)}`;
        txt = /^---\n[\s\S]*?\n---/.test(txt) ? txt.replace(/^---\n([\s\S]*?)\n---/, (m, h) => `---\n${h}\n${marca}\n---`) : `---\nid: ${id}\n${marca}\n---\n${txt}`;
      } else txt = txt.replace(/^en_espera(_motivo)?:.*\n?/gm, '');
      io.wf(fich, txt, 'utf8');
      hechas.push({ id });
    }
    if (!io.dry) { estadoCache.clear(); statusCache.clear(); }
    return { [poner ? 'enEspera' : 'reanudadas']: hechas, omitidas };
  }
  // Marcar como hecha a mano: la tarea se hizo fuera de la factory (a mano, con otra herramienta). Pasa a tasks/done/ con `cierre: manual`, así cuenta como hecha
  // en su spec y en el avance, sale de la cola y de «Enviar a Desarrollo» y el motor no la ejecuta. Una tarea del TEC sin enviar deja una marca (stub) en done/.
  function cerrar(home, ids, nota) {
    const vault = path.join(home, 'vault'), tasksDir = path.join(vault, '03_Arquitectura_y_Codigo', 'tasks'), done = path.join(tasksDir, 'done');
    let activa = ''; try { activa = JSON.parse(readAll(path.join(home, '.factory', 'state.json'))).id || ''; } catch { /* sin tarea en curso */ }
    const tec = parseTec(vault), hoy = today(), why = oneLine(nota, 200), hechas = [], omitidas = [];
    for (const id of ids) {
      if (id === activa) { omitidas.push({ id, motivo: 'se está ejecutando ahora' }); continue; }
      const donde = ['pending', 'blocked', 'done', 'discarded'].map(k => ({ k, f: ls(path.join(tasksDir, k)).find(x => x.endsWith('.md') && !x.startsWith('_') && taskId(x) === id) })).find(x => x.f);
      if (donde?.k === 'done') { omitidas.push({ id, motivo: 'ya estaba hecha' }); continue; }
      if (donde?.k === 'discarded') { omitidas.push({ id, motivo: 'está descartada: restáurala primero' }); continue; }
      io.md(done, { recursive: true });
      const marca = `estado: hecha\ncierre: manual\ncerrada: ${hoy}\nnota: ${yamlStr(why)}\n`;
      if (donde) {
        const origen = path.join(tasksDir, donde.k, donde.f);
        const txt = readAll(origen).replace(/\r\n/g, '\n');
        const nuevo = /^---\n[\s\S]*?\n---/.test(txt)
          ? txt.replace(/^---\n([\s\S]*?)\n---/, (m, h) => `---\n${h.replace(/^(estado|en_espera|en_espera_motivo):.*\n?/gm, '').replace(/\n+$/, '')}\n${marca}---`)
          : `---\nid: ${id}\n${marca}---\n${txt}`;
        io.wn(done, donde.f.replace(/\.md$/, ''), '.md', nuevo);
        io.rm(origen);
      } else {
        const t = tec.find(x => x.id === id);
        if (!t) { omitidas.push({ id, motivo: 'no está en el TEC ni en la cola' }); continue; }
        for (const m of ls(path.join(tasksDir, 'waiting')).filter(x => taskId(x) === id)) io.rm(path.join(tasksDir, 'waiting', m));
        io.wn(done, `${t.id}-${slug(t.titulo)}`, '.md', `---\nid: ${t.id}\ntitulo: ${yamlStr(t.titulo)}\nstub: true\norigen: ${yamlStr(`${t.tec} · ${t.fase}`)}\n${marca}---\nTarea del TEC hecha a mano, fuera de la factory.\n`);
      }
      hechas.push({ id });
    }
    if (!io.dry) { estadoCache.clear(); statusCache.clear(); }
    return { cerradas: hechas, omitidas };
  }
  function restaurar(home, ids) {
    const tasksDir = path.join(home, 'vault', '03_Arquitectura_y_Codigo', 'tasks'), dir = path.join(tasksDir, 'discarded');
    const hechas = [], omitidas = [];
    for (const id of ids) {
      const f = ls(dir).find(x => x.endsWith('.md') && taskId(x) === id);
      if (!f) { omitidas.push({ id, motivo: 'no está descartada' }); continue; }
      const origen = path.join(dir, f);
      const txt = readAll(origen).replace(/\r\n/g, '\n');
      if (/^stub:\s*true/m.test(txt)) { io.rm(origen); hechas.push({ id, a: 'TEC' }); continue; }   // nunca se envió: vuelve a «Enviar a Desarrollo»
      const limpio = txt.replace(/^estado:.*$/m, 'estado: pendiente').replace(/^descartada:.*\n/m, '').replace(/^motivo:.*\n/m, '');
      io.md(path.join(tasksDir, 'pending'), { recursive: true });
      io.wn(path.join(tasksDir, 'pending'), f.replace(/\.md$/, ''), '.md', limpio);
      io.rm(origen);
      hechas.push({ id, a: 'pending' });
    }
    if (!io.dry) { estadoCache.clear(); statusCache.clear(); }
    return { restauradas: hechas, omitidas };
  }

  function upload(home, f) {
    const ext = path.extname(String(f.filename || '')).toLowerCase();
    if (!UPLOAD_EXT.has(ext)) throw new HttpError(400, `Extensión no permitida (${[...UPLOAD_EXT].join(' ')})`);
    const buf = Buffer.from(String(f.contentBase64 || ''), 'base64');
    if (!buf.length) throw new HttpError(400, 'Fichero vacío');
    if (buf.length > MAX_UPLOAD) throw new HttpError(413, 'Máximo 10 MB');
    const base = slug(path.basename(String(f.filename), ext));
    return writeNew(path.join(home, 'vault', '02_Requisitos_y_Consultoria', 'inputs_cliente'), `${today()}_${base}`, ext, buf);
  }

  // ---------- Estado: auditoría dual (declarado en el STATUS vs real según Git y tareas) ----------
  const estadoCache = new Map();
  const estadoInFlight = new Map();
  async function estado(home) {
    const config = readAll(path.join(home, 'factory.psd1'));
    const hit = estadoCache.get(home);
    if (hit && hit.config === config && Date.now() - hit.t < 2000) return hit.v;
    const pending = estadoInFlight.get(home);
    if (pending) return pending;
    const running = (async () => {
      if (hit && hit.config !== config) {
        await documentIndex.call(home, 'sync');
        estadoCache.delete(home);
      }
      const vault = path.join(home, 'vault');
      const status = parseStatus(readAll(path.join(vault, '00_STATUS_CLIENTE.md')));
      const consumo = await documentIndex.call(home, 'usage');
      let state = null;
      const stateText = readAll(path.join(home, '.factory', 'state.json'));
      if (stateText.trim()) {
        try { state = JSON.parse(stateText); }
        catch { throw new HttpError(503, 'El estado del motor no es JSON válido; recupera state.json antes de consultar las tareas'); }
      }
      const project = (config.match(/ProjectName\s*=\s*'([^']*)'/) || [])[1] || '';
      const model = await documentIndex.call(home, 'projectModel', status, consumo, state, { shared: /SharedVault\s*=\s*\$true/.test(config), project });
      const auditoria = model.auditoria;
      const comparativa = compare(status, auditoria);
      const partes = listPartes(vault);
      const sinAplicar = partes.filter(x => !x.aplicado);
      const faseActiva = status.faseActiva || status.fases.find(f => f.estado === 'active')?.nombre || '';
      const resumen = {
        faseActiva, pct: status.total?.pct ?? auditoria.global.pct, pctTecnico: auditoria.global.pct,
        horasTec: { hechas: auditoria.global.horasHechas, total: auditoria.global.horasTotal },
        horasAnotadas: partes.reduce((a, x) => a + x.horas, 0), semaforo: comparativa.semaforo,
        partesSinAplicar: sinAplicar.length, desactualizado: comparativa.desactualizado, plantilla: status.plantilla,
      };
      resumen.huecos = model.traza.resumen.huecos;
      const v = { status, auditoria, comparativa, partes, resumen, traza: model.traza, consumo, objetos: model.objetos };
      estadoCache.set(home, { t: Date.now(), v, config });
      return v;
    })().finally(() => {
      if (estadoInFlight.get(home) === running) estadoInFlight.delete(home);
    });
    estadoInFlight.set(home, running);
    return running;
  }
  async function createParte(home, f) {
    const notas = String(f.notas || '').slice(0, 8000);
    const horas = f.horas === undefined || f.horas === '' ? 0 : Number(f.horas);
    if (!Number.isFinite(horas) || horas < 0 || horas > 200) throw new HttpError(400, 'Las horas deben estar entre 0 y 200');
    const fase = String(f.fase || '');
    if (fase && !/^F\d+[a-z]?$/i.test(fase)) throw new HttpError(400, 'Fase no válida');
    if (!notas.trim() && !horas) throw new HttpError(400, 'Escribe alguna nota o las horas');
    estadoCache.delete(home);
    const e = await estado(home);
    estadoCache.delete(home);
    const md = parteMarkdown({ fecha: today(), notas, horas, fase }, e.status, e.auditoria, e.comparativa);
    return writeNew(path.join(home, 'vault', '03_Arquitectura_y_Codigo', 'partes'), `${today()}-parte`, '.md', md);
  }

  // ---------- Servidor ----------
  const json = (res, code, obj) => { res.writeHead(code, { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store' }); res.end(JSON.stringify(obj)); };
  const server = http.createServer(async (req, res) => {
    try {
      const u = new URL(req.url, 'http://localhost');
      if (req.method === 'GET') {
        if (STATIC[u.pathname]) {
          const [file, type] = STATIC[u.pathname];
          let body = fs.readFileSync(path.join(here, file), 'utf8');
          if (file === 'index.html') body = body.replace('__TOKEN__', token);
          res.writeHead(200, { 'content-type': type, 'cache-control': 'no-store' });
          return res.end(body);
        }
        if (u.pathname === '/api/projects') return json(res, 200, Object.keys(registry()));
        if (u.pathname === '/api/tutorial/demo') {
          const h = registry()[tutorialDemo.DEMO], ok = !!h && tutorialDemo.esDemo(h);
          let marca = null; if (ok) { try { marca = JSON.parse(readAll(path.join(h, '.factory', 'tutorial-demo.json'))); } catch { /* sin marca legible */ } }
          return json(res, 200, { existe: ok, motor: marca?.motor ?? 0, etapas: tutorialDemo.MOTOR, ocupado: tutorialDemo.ocupacion() });
        }
        if (u.pathname === '/api/health') return json(res, 200, { application: 'software-factory-local', version: appVersion, node: process.version });
        if (u.pathname === '/api/watch') return json(res, 200, { signature: watchSignature(homeOf(u.searchParams.get('project'))) });
        if (u.pathname === '/api/diagnostics') {
          try { return json(res, 200, await diagnostics()); }
          catch { throw new HttpError(503, 'No se pudo completar el diagnóstico de herramientas. Comprueba que PowerShell está disponible y vuelve a intentarlo.'); }
        }
        if (u.pathname === '/api/status') return json(res, 200, await status(u.searchParams.get('project'), u.searchParams.get('git') !== '0'));
        if (u.pathname === '/api/console/actions') return json(res, 200, { acciones: consola.actions(NAME_OK.test(u.searchParams.get('project') || '') ? u.searchParams.get('project') : ''), actual: consola.current() });
        if (u.pathname === '/api/chat/lista' || u.pathname === '/api/chat') {
          const h = homeOf(u.searchParams.get('project'));
          try {
            if (u.pathname.endsWith('/lista')) return json(res, 200, await documentIndex.call(h, 'conversations', u.searchParams.get('offset') ?? 0, u.searchParams.get('limit') ?? 30));
            const r = await documentIndex.call(h, 'conversation', u.searchParams.get('id'), u.searchParams.get('before'), u.searchParams.get('limit') ?? 40);
            return json(res, 200, {
              ...chatStore.prepararMensajes(h, r.id, r.records, new Set(r.applied), r.historyVersion),
              before: r.before, historyVersion: r.historyVersion,
            });
          }
          catch (e) { if (e instanceof chatStore.ChatError) throw new HttpError(e.status, e.message); throw e; }
        }
        if (['/api/md/backlinks', '/api/md/buscar', '/api/md/resolver', '/api/md/indice'].includes(u.pathname)) {
          const h = homeOf(u.searchParams.get('project'));
          const offset = u.searchParams.get('offset') ?? 0, limit = u.searchParams.get('limit') ?? 200;
          try {
            const result = u.pathname.endsWith('/backlinks') ? await documentIndex.call(h, 'backlinks', u.searchParams.get('ruta'), offset, limit)
              : u.pathname.endsWith('/resolver') ? await documentIndex.call(h, 'resolveWiki', u.searchParams.get('nombre'))
              : u.pathname.endsWith('/indice') ? await documentIndex.call(h, 'sync')
              : await documentIndex.call(h, 'search', u.searchParams.get('q'), offset, limit);
            return json(res, 200, result);
          }
          catch (e) { if (e instanceof mdStore.MdError) throw new HttpError(e.status, e.message); throw e; }
        }
        if (u.pathname === '/api/md' || u.pathname === '/api/md/lista') {
          const h = homeOf(u.searchParams.get('project'));
          try { return json(res, 200, u.pathname === '/api/md' ? mdStore.leer(h, u.searchParams.get('ruta')) : await documentIndex.call(h, 'list', u.searchParams.get('offset') ?? 0, u.searchParams.get('limit') ?? 200)); }
          catch (e) { if (e instanceof mdStore.MdError) throw new HttpError(e.status, e.message); throw e; }
        }
        if (u.pathname === '/api/console/job') return json(res, 200, consola.poll(u.searchParams.get('id'), u.searchParams.get('desde')));
        if (u.pathname === '/api/objetos') {
          const nombre = u.searchParams.get('project'), h = homeOf(nombre), cfg = readAll(path.join(h, 'factory.psd1'));
          const scope = taskRecordsFromFiles(h, cfg);
          const status = parseStatus(readAll(path.join(h, 'vault', '00_STATUS_CLIENTE.md')));
          let state = null;
          const stateText = readAll(path.join(h, '.factory', 'state.json'));
          if (stateText.trim()) {
            try { state = JSON.parse(stateText); }
            catch { throw new HttpError(503, 'El estado del motor no es JSON válido; recupera state.json antes de consultar las tareas'); }
          }
          const consumption = await documentIndex.call(h, 'usage');
          const source = { taskRecords: () => scope.records, excludedTaskIds: scope.excludedTaskIds };
          const traza = traceability(h, status, source);
          const o = objetos(h, traza, consumption, state, source);
          o.compartida = scope.shared;
          if (o.compartida) o.tareas = o.tareas.filter(t => !t.proyecto || t.proyecto === scope.project);
          const kind = u.searchParams.get('kind'), all = u.searchParams.get('all') === '1';
          if (!kind) return json(res, 200, realRutas(o, h)); // API existente: respuesta completa para clientes anteriores
          if (!['specs', 'tareas'].includes(kind)) throw new HttpError(400, 'Tipo de objetos no válido');
          const fase = u.searchParams.get('fase') || '';
          const sourceItems = o[kind];
          const phaseItems = sourceItems.filter(x => !fase || (x.fase || 'SIN-FASE') === fase);
          if (all) {
            o[kind] = phaseItems;
            o[kind === 'specs' ? 'tareas' : 'specs'] = [];
            return json(res, 200, realRutas(o, h));
          }
          const filtro = u.searchParams.get('filtro') || 'todas';
          const porFiltro = kind === 'specs'
            ? {
              todas: x => true, Borrador: x => x.etapa === 'Borrador', Aprobada: x => x.etapa === 'Aprobada',
              'En cola': x => x.etapa === 'En cola', 'En desarrollo': x => x.etapa === 'En desarrollo', Implementada: x => x.etapa === 'Implementada',
            }
            : {
              todas: x => x.etapa !== 'Descartada', 'Sin enviar': x => x.etapa === 'Sin enviar',
              'En cola': x => x.etapa === 'En cola', 'En espera': x => x.etapa === 'En espera',
              'En curso': x => ['Spec', 'Build', 'Review', 'Tests', 'Cierre'].includes(x.etapa),
              Bloqueada: x => x.etapa === 'Bloqueada', Hecha: x => x.etapa === 'Hecha', Descartada: x => x.etapa === 'Descartada',
            };
          if (!porFiltro[filtro]) throw new HttpError(400, 'Filtro de objetos no válido');
          const q = u.searchParams.get('q') || '';
          if (q.length > 200) throw new HttpError(400, 'Búsqueda demasiado larga');
          const query = q.trim().toLocaleLowerCase('es');
          const counts = Object.fromEntries(Object.entries(porFiltro).map(([key, match]) => [key, phaseItems.filter(match).length]));
          let selected = phaseItems.filter(porFiltro[filtro]).filter(it => !query || [it.id, it.titulo, it.fase, it.spec, it.etapa, (it.rf || []).join(' ')].join(' ').toLocaleLowerCase('es').includes(query));
          if (u.searchParams.get('agrupar') === '1') {
            const order = new Map((o.fases || []).map((f, i) => [f.codigo, i]));
            selected = [...selected].sort((a, b) => {
              const ak = a.fase || '', bk = b.fase || '';
              return (order.get(ak) ?? 999) - (order.get(bk) ?? 999) || String(a.id).localeCompare(String(b.id), 'es', { numeric: true });
            });
          }
          const porPagina = positiveInt(u.searchParams.get('limite'), PAGE_SIZE, 'Límite', MAX_PAGE_SIZE);
          const pagina = positiveInt(u.searchParams.get('pagina'), 1, 'Página');
          const page = paginateRows(selected, pagina, porPagina);
          const paginacion = {
            ...page, baseTotal: phaseItems.length, filtros: counts,
            acciones: kind === 'tareas' ? {
              descartadas: phaseItems.filter(t => t.descartada).length,
              pausar: ['En cola', 'Sin enviar'].includes(filtro) ? phaseItems.filter(t => t.etapa === filtro && !t.vuelta).length : 0,
              reanudar: filtro === 'En espera' ? phaseItems.filter(t => t.etapa === 'En espera').length : 0,
              devolver: filtro === 'En cola' ? phaseItems.filter(t => t.etapa === 'En cola' && t.origen === 'TEC' && !t.vuelta).length : 0,
            } : {},
          };
          o[kind] = page.items;
          o[kind === 'specs' ? 'tareas' : 'specs'] = [];
          o.paginacion = paginacion;
          return json(res, 200, realRutas(o, h));
        }
        if (u.pathname === '/api/ficha') {
          const h = homeOf(u.searchParams.get('project')), kind = u.searchParams.get('kind'), id = u.searchParams.get('id') || '';
          if (!['task', 'spec'].includes(kind) || !(kind === 'task' ? /^T-\d+$/ : /^SPEC-\d+$/).test(id)) throw new HttpError(400, 'Registro no válido');
          const e = await estado(h);
          const runs = kind === 'task' ? await documentIndex.call(h, 'taskRuns', id) : null;
          const f = ficha(h, kind, id, e.objetos, e.traza, runs);
          if (!f) throw new HttpError(404, 'No existe ese registro');
          return json(res, 200, realRutas(f, h));
        }
        if (u.pathname === '/api/proveedores/config') {
          const cfg = readAll(path.join(homeOf(u.searchParams.get('project')), 'factory.psd1'));
          const propios = provStore.listar(provFile);
          const mapa = k => { const m = cfg.match(new RegExp(`^\\s*${k}\\s*=\\s*@\\{([^}]*)\\}`, 'm')); const o = {}; if (m) for (const x of m[1].matchAll(/(\w+)\s*=\s*'([^']*)'/g)) o[x[1]] = x[2]; return o; };
          const lista = (cfg.match(/^\s*ProviderFallback\s*=\s*@\(([^)]*)\)/m) || [])[1] || '';
          return json(res, 200, { proveedor: (cfg.match(/^\s*Provider\s*=\s*'([^']*)'/m) || [])[1] || 'claude', porRol: mapa('Providers'), respaldo: [...lista.matchAll(/'([^']*)'/g)].map(x => x[1]), modelosRespaldo: mapa('ProviderModels'), modelos: mapa('Models'), propios, adaptadores: provStore.ADAPTADORES, integrados: provStore.INTEGRADOS, limites: provStore.leerLimites(cfg) });
        }
        if (u.pathname === '/api/live') { const h = homeOf(u.searchParams.get('project')); return json(res, 200, liveSummary(h, await documentIndex.call(h, 'live'))); }
        if (u.pathname === '/api/design') {
          const h = homeOf(u.searchParams.get('project'));
          const pageOptions = { all: u.searchParams.get('all') === '1', limit: positiveInt(u.searchParams.get('limite'), PAGE_SIZE, 'Límite', MAX_PAGE_SIZE), pages: {} };
          for (const key of ['propuestas', 'reqs', 'specs', 'tecDocs', 'tec', 'dudasLista', 'handoff', 'avisos', 'inputs']) {
            pageOptions.pages[key] = positiveInt(u.searchParams.get(`p_${key}`), 1, `Página ${key}`);
          }
          return json(res, 200, realRutas(await designStatus(h, u.searchParams.get('fase') || '', pageOptions), h));
        }
        if (u.pathname === '/api/estado') { const h = homeOf(u.searchParams.get('project')); return json(res, 200, realRutas(await estado(h), h)); }
        if (u.pathname === '/api/doc') {
          const d = DOCS[u.searchParams.get('doc')];
          if (!d) throw new HttpError(404, 'Documento desconocido');
          const home = homeOf(u.searchParams.get('project'));
          return json(res, 200, { titulo: d[1], markdown: readAll(path.join(home, 'vault', ...d[0].split('/'))).slice(0, 400000) });
        }
        if (u.pathname === '/api/wiki') {
          const g = WIKI[u.searchParams.get('grupo')];
          if (!g) throw new HttpError(404, 'Grupo del wiki desconocido');
          const vault = path.join(homeOf(u.searchParams.get('project')), 'vault');
          // Cada página por separado (frontmatter aparte) para que el visor la pinte con su cabecera y su botón Editar
          const pagina = rel => {
            const txt = readAll(path.join(vault, ...rel.split('/'))), fm = txt.match(/^---\r?\n([\s\S]*?)\r?\n---\r?\n?/);
            const campos = fm ? [...fm[1].matchAll(/^([A-Za-z_áéíóúñ-]+):\s*(.*)$/gm)].map(m => [m[1], m[2].trim()]) : [];
            return { rel, nombre: rel.split('/').pop().replace(/\.md$/, ''), titulo: docTitle(txt, rel.split('/').pop()), fm: campos, markdown: (fm ? txt.slice(fm[0].length) : txt).slice(0, 200000), ...(g.dudas ? dudaInfo(txt, rel.split('/').pop()) : {}) };
          };
          if (g.file) { const p = pagina(g.file); return json(res, 200, { titulo: g.label, total: 1, markdown: readAll(path.join(vault, ...g.file.split('/'))).slice(0, 400000), paginas: [p] }); }
          const dir = path.join(vault, ...g.dir.split('/'));
          const pages = listMd(dir).filter(f => !g.dudas || !f.endsWith('-bloqueada.md')).sort();
          const md = pages.map(f => `## ${f.replace(/\.md$/, '')}\n\n${readAll(path.join(dir, f)).replace(/^#{1,2}\s/gm, '### ').trim()}`).join('\n\n---\n\n');
          return json(res, 200, { titulo: `${g.label} (${pages.length})`, total: pages.length, markdown: md.slice(0, 400000), carpeta: g.dir, paginas: pages.slice(0, 200).map(f => pagina(`${g.dir}/${f}`)) });
        }
        if (u.pathname === '/api/guide') {
          const g = GUIDES[u.searchParams.get('doc')];
          if (!g) throw new HttpError(404, 'Guía desconocida');
          return json(res, 200, { titulo: g[1], markdown: readAll(path.join(guideDir, g[0])) });
        }
        if (u.pathname.startsWith('/api/motor/')) {
          const op = u.pathname.slice('/api/motor/'.length);
          try {
            if (op === 'lista') return json(res, 200, motorCfg.listar(root));
            if (op === 'leer') return json(res, 200, motorCfg.leer(root, { tipo: u.searchParams.get('tipo'), rel: u.searchParams.get('rel') }));
            if (op === 'replica') {
              const reg = registry();
              return json(res, 200, Object.keys(reg).filter(n => fs.existsSync(reg[n])).map(n => ({ proyecto: n, ficheros: motorCfg.estadoReplica(root, reg[n]) })));
            }
          } catch (e) { if (e instanceof motorCfg.MotorError) throw new HttpError(e.status, e.message); throw e; }
        }
        throw new HttpError(404, 'No encontrado');
      }
      if (req.method === 'POST' && ['/api/proveedores/guardar', '/api/proveedores/borrar', '/api/proveedores/asignar', '/api/proveedores/proteger', '/api/proveedores/limites'].includes(u.pathname)) {
        checkWrite(req, res);
        const body = await readBody(req, 16 * 1024);
        if (u.pathname.endsWith('/limites')) return json(res, 200, { limites: provStore.guardarLimites(path.join(homeOf(body.project), 'factory.psd1'), body.limites || {}) });
        if (u.pathname.endsWith('/proteger')) return json(res, 200, await provStore.protegerExistentes(provFile));
        if (u.pathname.endsWith('/guardar')) return json(res, 200, { nombre: await provStore.alta(provFile, body) });
        if (u.pathname.endsWith('/borrar')) { await provStore.baja(provFile, String(body.nombre || '')); return json(res, 200, { ok: true }); }
        provStore.asignar(path.join(homeOf(body.project), 'factory.psd1'), body, [...provStore.INTEGRADOS, ...Object.keys(provStore.leer(provFile))]);
        return json(res, 200, { ok: true });
      }
      if (req.method === 'POST' && (u.pathname === '/api/projects/check' || u.pathname === '/api/projects/new')) {
        checkWrite(req, res);
        const body = await readBody(req, 16 * 1024);
        if (u.pathname.endsWith('/check')) return json(res, 200, checkNew(body, projCtx()));
        return json(res, 201, await createProject(body, projCtx()));
      }
      if (req.method === 'POST' && u.pathname === '/api/projects/quitar') {
        checkWrite(req, res);
        const body = await readBody(req, 4096);
        const name = String(body.name || '');
        const reg = registry();
        if (!Object.hasOwn(reg, name)) throw new HttpError(404, 'Proyecto no registrado');
        if (body.confirmar !== true) throw new HttpError(400, 'Falta la confirmación');
        const stateText = readAll(path.join(reg[name], '.factory', 'state.json'));
        if (stateText) {
          let s = null; try { s = JSON.parse(stateText); } catch { throw new HttpError(503, 'state.json no válido: no se puede comprobar si el motor trabaja en este proyecto'); }
          if (s && s.status && !['pausada', 'interrumpida'].includes(s.status)) throw new HttpError(409, 'El motor está trabajando en este proyecto: espera o págalo antes de quitarlo');
        }
        const copia = `${registryFile}.bak-${Date.now()}`;
        fs.copyFileSync(registryFile, copia);
        const { [name]: quitado, ...resto } = reg;
        const tmp = `${registryFile}.tmp`;
        fs.writeFileSync(tmp, JSON.stringify(resto, null, 2)); fs.renameSync(tmp, registryFile);
        estadoCache.clear(); statusCache.clear(); documentIndex.invalidate();
        return json(res, 200, { ok: true, nombre: name, carpeta: quitado, copiaRegistro: copia });
      }
      if (req.method === 'POST' && u.pathname === '/api/chat/aplicar') {
        checkWrite(req, res);
        const body = await readBody(req, 4096);
        try {
          const home = homeOf(body.project);
          const proposal = await documentIndex.call(home, 'proposal', body.id, body.msg);
          return json(res, 200, chatStore.aplicar(home, body, proposal));
        }
        catch (e) { if (e instanceof chatStore.ChatError) throw new HttpError(e.status, e.message); throw e; }
      }
      if (req.method === 'POST' && u.pathname === '/api/wiki/resolver-duda') {
        checkWrite(req, res);
        const body = await readBody(req, 4096);
        try { return json(res, 200, mdStore.resolverDuda(homeOf(body.project), body)); }
        catch (e) { if (e instanceof mdStore.MdError) throw new HttpError(e.status, e.message); throw e; }
      }
      if (u.pathname.startsWith('/api/motor/')) {
        const op = u.pathname.slice('/api/motor/'.length);
        try {
          if (req.method === 'POST' && op === 'guardar') { checkWrite(req, res); return json(res, 200, motorCfg.guardar(root, await readBody(req, 400000))); }
          if (req.method === 'POST' && op === 'replicar') { checkWrite(req, res); const b = await readBody(req, 65536); return json(res, 200, motorCfg.replicar(root, homeOf(b.project), b)); }
        } catch (e) { if (e instanceof motorCfg.MotorError) throw new HttpError(e.status, e.message); throw e; }
      }
      if (req.method === 'POST' && ['/api/specs/estado', '/api/tareas/campo'].includes(u.pathname)) {
        checkWrite(req, res);
        const body = await readBody(req, 4096);
        try {
          const r = u.pathname === '/api/specs/estado' ? mdStore.cambiarEstadoSpec(homeOf(body.project), body) : mdStore.cambiarCampoTarea(homeOf(body.project), body);
          estadoCache.clear(); statusCache.clear(); documentIndex.invalidate();
          return json(res, 200, r);
        } catch (e) { if (e instanceof mdStore.MdError) throw new HttpError(e.status, e.message); throw e; }
      }
      if (req.method === 'POST' && ['/api/md/nuevo', '/api/md/duplicar', '/api/md/renombrar'].includes(u.pathname)) {
        checkWrite(req, res);
        const body = await readBody(req, mdStore.MAX_MD * 2 + 4096);
        const home = homeOf(body.project), op = u.pathname.split('/').pop();
        try { return json(res, op === 'nuevo' ? 201 : 200, mdStore[op](home, body)); }
        catch (e) { if (e instanceof mdStore.MdError) throw new HttpError(e.status, e.message); throw e; }
      }
      if (req.method === 'POST' && (u.pathname === '/api/md/guardar' || u.pathname === '/api/md/crear')) {
        checkWrite(req, res);
        const body = await readBody(req, mdStore.MAX_MD * 2 + 4096);
        const home = homeOf(body.project);
        try { return json(res, u.pathname.endsWith('/crear') ? 201 : 200, u.pathname.endsWith('/crear') ? mdStore.crear(home, body) : mdStore.guardar(home, body)); }
        catch (e) { if (e instanceof mdStore.MdError) throw new HttpError(e.status, e.message); throw e; }
      }
      if (req.method === 'POST' && ['/api/console/start', '/api/console/stop', '/api/console/preview'].includes(u.pathname)) {
        checkWrite(req, res);
        const body = await readBody(req, 8 * 1024);
        if (u.pathname.endsWith('/stop')) return json(res, 200, consola.stop());
        if (u.pathname.endsWith('/preview')) return json(res, 200, await consola.preview(body));
        return json(res, 202, { id: consola.start(body) });
      }
      if (req.method === 'POST' && (u.pathname === '/api/tareas/descartar' || u.pathname === '/api/tareas/restaurar' || u.pathname === '/api/tareas/devolver' || u.pathname === '/api/tareas/pausar' || u.pathname === '/api/tareas/reanudar' || u.pathname === '/api/tareas/cerrar')) {
        checkWrite(req, res);
        const body = await readBody(req, 32 * 1024);
        const home = homeOf(body.project);
        const ids = [...new Set((Array.isArray(body.ids) ? body.ids : []).filter(i => /^T-\d+$/.test(String(i))))].slice(0, 300);
        if (!ids.length) throw new HttpError(400, 'Indica al menos una tarea (T-nnn)');
        if (u.pathname.endsWith('/descartar')) {
          if (body.confirmar !== true) throw new HttpError(400, 'Confirma expresamente el descarte; puede cambiar el avance de una fase abierta');
          if (typeof body.motivo !== 'string' || !oneLine(body.motivo, 200).trim() || body.motivo.trim().length > 200) throw new HttpError(400, 'El descarte necesita un motivo (1–200 caracteres)');
        }
        const op = u.pathname.split('/').pop();
        if (planCambiado(res, home, op, ids, body)) return;
        return json(res, 200, ejecutarOp(home, op, ids, body));
      }
      if (req.method === 'POST' && u.pathname === '/api/plan') {
        checkWrite(req, res);
        const body = await readBody(req, 32 * 1024);
        const op = String(body.op || '');
        if (!PLAN_OPS.includes(op)) throw new HttpError(400, 'Acción desconocida');
        const ids = planIds(op, body);
        if (!ids.length) throw new HttpError(400, 'Indica al menos una tarea (T-nnn)');
        return json(res, 200, planDe(homeOf(body.project), op, ids, body));
      }
      if (req.method === 'POST' && u.pathname === '/api/estado/parte') {
        checkWrite(req, res);
        const body = await readBody(req, 64 * 1024);
        const home = homeOf(body.project);
        return json(res, 201, { creado: rel(home, await createParte(home, body)) });
      }
      if (req.method === 'POST' && u.pathname.startsWith('/api/design/')) {
        checkWrite(req, res);
        const body = await readBody(req, Math.ceil(MAX_UPLOAD * 1.4) + 4096);
        const home = homeOf(body.project);
        const action = u.pathname.slice('/api/design/'.length);
        if (action === 'upload') return json(res, 201, { creado: rel(home, upload(home, body)) });
        if (action === 'new') {
          const p = createDoc(home, body.kind, body.fields || {});
          if (!inside(home, p)) throw new HttpError(400, 'Ruta fuera del proyecto');
          return json(res, 201, { creado: rel(home, p) });
        }
        if (action === 'handoff') {
          const ids = planIds('handoff', body);
          if (planCambiado(res, home, 'handoff', ids, body)) return;
          return json(res, 201, ejecutarOp(home, 'handoff', ids, body));
        }
        throw new HttpError(404, 'Acción desconocida');
      }
      if (req.method === 'POST' && ['/api/tutorial/demo', '/api/tutorial/demo/borrar', '/api/tutorial/simular'].includes(u.pathname)) {
        checkWrite(req, res);
        const body = await readBody(req, 4096);
        const ctx = { root, projectsRoot, registryFile, forget: home => documentIndex.forget(home) };
        try {
          if (u.pathname === '/api/tutorial/demo') { const r = await tutorialDemo.crear(ctx); statusCache.clear(); estadoCache.clear(); return json(res, 201, r); }
          if (u.pathname.endsWith('/borrar')) { const r = await tutorialDemo.borrar(ctx); statusCache.clear(); estadoCache.clear(); return json(res, 200, r); }
          const home = homeOf(tutorialDemo.DEMO);
          if (!tutorialDemo.esDemo(home)) throw new HttpError(403, 'La simulación solo funciona en el demo del tutorial');
          return json(res, 200, await tutorialDemo.simular(home, String(body.etapa || '')));
        } catch (e) { if (e instanceof tutorialDemo.DemoError) throw new HttpError(e.status, e.message); throw e; }
      }
      throw new HttpError(405, 'Método no permitido');
    } catch (e) {
      json(res, e.status || 500, { error: e.status ? e.message : 'Error interno', ...(e.checks ? { comprobacion: e.checks } : {}) });
    }
  });
  let indexClosing;
  const closeIndex = () => indexClosing ||= documentIndex.close();
  server.on('close', () => { void closeIndex(); });
  const listen = (port = PORT) => new Promise(resolve => server.listen(port, '127.0.0.1', () => { listenPort = server.address().port; resolve(listenPort); }));
  const close = async () => {
    await new Promise((resolve, reject) => server.close(e => e ? reject(e) : resolve()));
    await closeIndex();
  };
  // Arranque: el primer índice de cada proyecto cuesta 1–1,5 s (worker SQLite + sincronización). Se calcula en segundo plano,
  // de uno en uno y solo leyendo, para que la primera vista que abra la persona ya lo tenga listo.
  const precalentar = async () => {
    for (const [nombre, home] of Object.entries(registry())) {
      if (nombre === tutorialDemo.DEMO || !home || !fs.existsSync(home)) continue;
      try { await estado(home); } catch { /* se informará al abrir ese proyecto */ }
    }
  };
  return { server, token, listen, designStatus, estado, status, close, precalentar };
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const app = createServer();
  app.listen(PORT).then(p => { console.log(`Dashboard en http://127.0.0.1:${p}`); void app.precalentar(); });
}
