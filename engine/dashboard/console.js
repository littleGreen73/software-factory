// Consola del panel: ejecuta una LISTA CERRADA de acciones de la factory y deja leer su salida por sondeo. No es una shell:
// no hay texto libre ejecutable, los argumentos se validan y se pasan con spawn (sin shell ni interpolación).
import fs from 'node:fs';
import path from 'node:path';
import { spawn, execFile } from 'node:child_process';
import * as chat from './chat.js';
import { executionPreview, configVersion } from './execution-preview.js';

const NAME_RX = /^[A-Za-z0-9][A-Za-z0-9_-]{0,40}$/;
const REPO_RX = /^[A-Za-z0-9_.-]{1,40}\/[A-Za-z0-9_.-]{1,100}$/;
const LABEL_RX = /^[A-Za-z0-9 _.:-]{1,40}$/;
const AGENTS = ['spec_writer', 'builder', 'reviewer'];
const MAX_LINES = 2000, MAX_LINE = 500;

export class ConsoleError extends Error { constructor(status, msg) { super(msg); this.status = status; } }

// Documentos que el asistente sabe redactar (borrador en pantalla; solo se guarda si la persona lo confirma)
export const DOC_TEMPLATES = {
  'informe-fase': { label: 'Informe de estado de una fase', pide: 'Informe de estado de una fase: objetivo, requisitos, specs, tareas hechas y pendientes, desvíos y riesgos.' },
  'resumen-specs': { label: 'Resumen de specs', pide: 'Resumen de las specs del proyecto: estado, requisito que cubren y tareas asociadas.' },
  'resumen-ejecutivo': { label: 'Resumen ejecutivo del proyecto', pide: 'Resumen ejecutivo del proyecto para una persona de negocio: qué hay hecho, qué falta, bloqueos y próximos pasos.' },
  'bloqueos-riesgos': { label: 'Bloqueos y riesgos', pide: 'Lista priorizada de bloqueos y riesgos abiertos, con su causa y la acción propuesta.' },
};

// Definición de cada acción: lo que ve el panel (campos) y cómo se lanza (build). El panel no puede pedir nada que no esté aquí.
export const ACTIONS = {
  run: {
    label: 'Ejecutar la factory', cuesta: true,
    ayuda: 'Procesa tareas de la cola con agentes reales (gasta cuota). Si hay una tarea a medias, la reanuda.',
    campos: [{ name: 'max', tipo: 'numero', etiqueta: 'Tareas como máximo', min: 1, max: 5, defecto: 1 }],
    build: (c, a) => ({ cmd: 'powershell', args: ['-NoProfile', '-File', c.script('run.ps1'), '-Project', c.name, '-Max', String(a.max)] }),
  },
  status: {
    label: 'Estado del motor', ayuda: 'Muestra el estado de la tarea en curso (state.json).', campos: [],
    build: c => ({ cmd: 'powershell', args: ['-NoProfile', '-File', c.script('factory.ps1'), '-Project', c.name, '-Stage', 'status'] }),
  },
  context: {
    label: 'Paquete de contexto', ayuda: 'Lo que reciben los agentes como contexto (convenciones, principios, glosario, decisiones).', campos: [],
    build: c => ({ cmd: 'powershell', args: ['-NoProfile', '-File', c.script('factory.ps1'), '-Project', c.name, '-Stage', 'context'] }),
  },
  prompt: {
    label: 'Prompt de un agente', ayuda: 'El prompt resuelto (base del motor + ajustes del proyecto) de un agente.',
    campos: [{ name: 'agent', tipo: 'opciones', etiqueta: 'Agente', opciones: AGENTS, defecto: 'builder' }],
    build: (c, a) => ({ cmd: 'powershell', args: ['-NoProfile', '-File', c.script('factory.ps1'), '-Project', c.name, '-Stage', 'prompt', '-Agent', a.agent] }),
  },
  'vault-prompt': {
    label: 'Ejecutar un prompt de la bóveda', cuesta: true,
    ayuda: 'Lanza un prompt de vault/prompts (actualizar el STATUS, compilar el wiki, revisar una spec…) con un agente. Escribe en la bóveda y gasta cuota; no corre si hay una tarea en curso.',
    campos: [
      { name: 'prompt', tipo: 'opciones', etiqueta: 'Prompt', dinamica: 'prompts', opciones: [], defecto: '' },
      { name: 'nota', tipo: 'texto', etiqueta: 'Indicación (opcional, p. ej. «sobre SPEC-004»)', defecto: '', opcional: true, max: 300 },
    ],
    build: (c, a) => ({ cmd: 'powershell', args: ['-NoProfile', '-File', c.script('factory.ps1'), '-Project', c.name, '-Stage', 'vaultprompt', '-Agent', a.prompt, ...(a.nota ? ['-Note', a.nota] : [])] }),
  },
  ask: {
    label: 'Preguntar a la IA', cuesta: true,
    ayuda: 'Pregunta en lenguaje natural sobre el proyecto (fases, requisitos, specs, tareas, STATUS…). El agente solo lee la bóveda; no escribe nada. Gasta cuota.',
    campos: [{ name: 'pregunta', tipo: 'texto', etiqueta: 'Pregunta', defecto: '', requerido: true, max: 600 }],
    build: (c, a) => ({ cmd: 'powershell', args: ['-NoProfile', '-File', c.script('factory.ps1'), '-Project', c.name, '-Stage', 'ask', '-Note', a.pregunta] }),
  },
  gendoc: {
    label: 'Generar un documento', cuesta: true,
    ayuda: 'El agente lee la bóveda y redacta un borrador; no escribe nada. Si te gusta, lo guardas tú en vault/documentos-ia. Gasta cuota.',
    campos: [
      { name: 'plantilla', tipo: 'opciones', etiqueta: 'Tipo de documento', opciones: Object.keys(DOC_TEMPLATES), etiquetas: Object.fromEntries(Object.entries(DOC_TEMPLATES).map(([k, v]) => [k, v.label])), defecto: 'informe-fase' },
      { name: 'nota', tipo: 'texto', etiqueta: 'Indicación (p. ej. «fase F1»)', defecto: '', opcional: true, max: 300 },
    ],
    build: (c, a) => ({ cmd: 'powershell', args: ['-NoProfile', '-File', c.script('factory.ps1'), '-Project', c.name, '-Stage', 'gendoc', '-Note', `${DOC_TEMPLATES[a.plantilla].pide}${a.nota ? ` Indicación: ${a.nota}` : ''}`] }),
  },
  chat: {
    label: 'Chat con la IA', cuesta: true, oculta: true,
    ayuda: 'Conversación con historial sobre el proyecto y su bóveda. El agente solo lee; los cambios que propone se muestran como diff y solo se aplican si los confirmas. Gasta cuota.',
    campos: [
      { name: 'conv', tipo: 'texto', etiqueta: 'Conversación', defecto: '', requerido: true, max: 32 },
      { name: 'mensaje', tipo: 'texto', etiqueta: 'Mensaje', defecto: '', requerido: true, max: 2000 },
    ],
    build: (c, a) => {
      if (!chat.ID_RX.test(a.conv)) throw new ConsoleError(400, 'Identificador de conversación no válido');
      try { chat.mensajeUsuario(c.home, a.conv, a.mensaje); } catch (e) { if (e instanceof chat.ChatError) throw new ConsoleError(e.status, e.message); throw e; }
      return { cmd: 'powershell', args: ['-NoProfile', '-File', c.script('factory.ps1'), '-Project', c.name, '-Stage', 'chat', '-Agent', a.conv] };
    },
  },
  publicar: {
    label: 'Publicar en GitHub', publica: true,
    ayuda: 'Publica ramas y PR apilados con «Closes #N» si hay issue. Riesgo alto: borrador. Riesgo bajo con AutoMergeBajo activo: PR listo y solicitud de auto-merge. Nunca fuerza el push. Simular no publica.',
    campos: [{ name: 'modo', tipo: 'opciones', etiqueta: 'Modo', opciones: ['simular', 'publicar'], defecto: 'simular' }],
    build: (c, a) => ({ cmd: 'powershell', args: ['-NoProfile', '-File', c.script('publish.ps1'), '-Project', c.name, ...(a.modo === 'publicar' ? ['-Publicar'] : [])] }),
  },
  tests: {
    label: 'Tests del proyecto', ayuda: 'Ejecuta el comando de tests del proyecto (factory.psd1) en su repo de trabajo.', campos: [],
    build: c => {
      const cfg = fs.readFileSync(path.join(c.home, 'factory.psd1'), 'utf8');
      const cmd = (cfg.match(/TestCmd\s*=\s*'([^']*)'/) || [])[1];
      if (!cmd) throw new ConsoleError(409, 'El proyecto no define TestCmd en factory.psd1');
      return { cmd: 'cmd', args: ['/d', '/s', '/c', cmd], cwd: path.join(c.home, 'target') };
    },
  },
  'import-issues': {
    label: 'Importar issues de GitHub', ayuda: 'Convierte las issues abiertas con una etiqueta en tareas de la cola (solo lee de GitHub).',
    campos: [{ name: 'repo', tipo: 'texto', etiqueta: 'Repositorio (dueño/nombre)', defecto: '', requerido: true, max: 141 }, { name: 'label', tipo: 'texto', etiqueta: 'Etiqueta', defecto: 'factory', requerido: true, max: 40 }],
    build: (c, a) => ({ cmd: 'powershell', args: ['-NoProfile', '-File', c.script('import-issues.ps1'), '-Project', c.name, '-Repo', a.repo, '-Label', a.label] }),
  },
};

// Prompts ejecutables de una bóveda: los .md de vault/prompts (no los ajustes de agentes). La lista sale del disco, nunca de la petición.
export function vaultPrompts(home) {
  try { return fs.readdirSync(path.join(home, 'vault', 'prompts')).filter(f => /^[A-Za-z0-9_-]+\.md$/.test(f) && !f.endsWith('.override.md')).sort(); }
  catch { return []; }
}

function cleanArgs(def, raw = {}, home = '') {
  const out = {};
  for (const f of def.campos) {
    let v = raw[f.name] ?? f.defecto;
    if (f.tipo === 'numero') { v = Number(v); if (!Number.isInteger(v) || v < f.min || v > f.max) throw new ConsoleError(400, `${f.etiqueta}: debe ser un entero entre ${f.min} y ${f.max}`); }
    else if (f.tipo === 'opciones') { const ops = f.dinamica === 'prompts' ? vaultPrompts(home) : f.opciones; if (!ops.includes(v)) throw new ConsoleError(400, `${f.etiqueta}: valor no permitido`); }
    else { v = String(v ?? '').replace(/\s+/g, ' ').replace(/["`]/g, "'").trim().slice(0, f.max || 200); if (f.requerido && !v) throw new ConsoleError(400, `${f.etiqueta}: no puede estar vacía`); }
    out[f.name] = v;
  }
  if (def === ACTIONS['import-issues']) {
    if (!REPO_RX.test(out.repo)) throw new ConsoleError(400, 'Repositorio no válido (usa dueño/nombre)');
    if (!LABEL_RX.test(out.label)) throw new ConsoleError(400, 'Etiqueta no válida');
  }
  if (def === ACTIONS.chat && !chat.ID_RX.test(out.conv)) throw new ConsoleError(400, 'Identificador de conversación no válido');
  return out;
}

export const listActions = home => Object.entries(ACTIONS).filter(([, a]) => !a.oculta).map(([id, a]) => ({ id, label: a.label, ayuda: a.ayuda, cuesta: !!a.cuesta, publica: !!a.publica, campos: a.campos.map(c => (c.dinamica === 'prompts' ? { ...c, opciones: home ? vaultPrompts(home) : [] } : c)) }));

// opts: { engineDir, homeOf(name) -> carpeta del proyecto, build?: sustituye la construcción del comando (solo tests) }
export function createConsole(opts) {
  const jobs = new Map();
  let running = null, seq = 0;

  const log = (home, texto) => { try { fs.mkdirSync(path.join(home, '.factory'), { recursive: true }); fs.appendFileSync(path.join(home, '.factory', 'console.log'), `${new Date().toISOString()} · ${texto}\n`, 'utf8'); } catch { /* el registro no debe romper la consola */ } };

  function start({ project, action, args, confirmar, reviewedVersion }) {
    const def = ACTIONS[action];
    if (!def) throw new ConsoleError(400, 'Acción desconocida');
    if (!NAME_RX.test(String(project || ''))) throw new ConsoleError(400, 'Proyecto no válido');
    const home = opts.homeOf(project);                                       // lanza 404 si no está registrado
    if (reviewedVersion !== undefined && reviewedVersion !== configVersion(home, opts.engineDir, opts.providersFile)) throw new ConsoleError(409, 'La configuración cambió desde la revisión. Revisa de nuevo antes de ejecutar.');
    if (def.cuesta && confirmar !== true) throw new ConsoleError(400, 'Esta acción gasta cuota: hay que confirmarla');
    if (running) throw new ConsoleError(409, `Ya hay un trabajo en marcha (${running.label}); espera o páralo`);
    const a = cleanArgs(def, args, home);
    if (def.publica && a.modo === 'publicar' && confirmar !== true) throw new ConsoleError(400, 'Publicar escribe en GitHub: hay que confirmarlo');
    const ctx = { name: project, home, script: f => path.join(opts.engineDir, 'scripts', f) };
    const plan = (opts.build || ((d, c, x) => d.build(c, x)))(def, ctx, a);
    const job = { id: String(++seq), project, action, label: def.label, args: a, startedAt: new Date().toISOString(), status: 'running', exit: null, base: 0, lines: [], pid: null, stopped: false };
    jobs.set(job.id, job); running = job;
    for (const old of [...jobs.keys()].slice(0, Math.max(0, jobs.size - 20))) jobs.delete(old);   // solo se recuerdan los últimos 20
    log(home, `INICIO ${action} ${JSON.stringify(a)}`);
    const push = chunk => {
      for (const l of chunk.toString('utf8').split(/\r?\n/)) {
        if (!l) continue;
        job.lines.push(l.length > MAX_LINE ? l.slice(0, MAX_LINE) + '…' : l);
        if (job.lines.length > MAX_LINES) { job.lines.shift(); job.base++; }
      }
    };
    const fin = (status, code) => { if (job.status !== 'running') return; job.status = status; job.exit = code; job.endedAt = new Date().toISOString(); if (running === job) running = null; log(home, `FIN ${action} · ${status}${code != null ? ` (código ${code})` : ''}`); };
    let child;
    try { child = spawn(plan.cmd, plan.args, { cwd: plan.cwd || undefined, windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'], env: { ...process.env, ...(opts.providersFile ? { FACTORY_PROVIDERS: opts.providersFile } : {}) } }); }
    catch (e) { push(Buffer.from(`No se pudo lanzar: ${e.message}`)); fin('error', null); return job.id; }
    job.pid = child.pid;
    child.stdout.on('data', push); child.stderr.on('data', push);
    child.on('error', e => { push(Buffer.from(`Error: ${e.message}`)); fin('error', null); });
    child.on('close', code => fin(job.stopped ? 'parado' : code === 0 ? 'ok' : 'error', code));
    return job.id;
  }

  function poll(id, desde) {
    const job = jobs.get(String(id));
    if (!job) throw new ConsoleError(404, 'Trabajo desconocido (el servidor se reinició o es muy antiguo)');
    const from = Math.max(Number(desde) || 0, job.base);
    return { id: job.id, project: job.project, action: job.action, label: job.label, status: job.status, exit: job.exit, startedAt: job.startedAt, endedAt: job.endedAt || null,
      desde: from, total: job.base + job.lines.length, lineas: job.lines.slice(from - job.base) };
  }

  function stop() {
    if (!running) return { parado: false };
    const job = running;
    job.stopped = true;
    if (job.pid) execFile('taskkill', ['/pid', String(job.pid), '/T', '/F'], () => { /* si ya terminó, no pasa nada */ });
    return { parado: true, id: job.id };
  }

  const current = () => (running ? { id: running.id, label: running.label, project: running.project } : null);
  async function preview({ project, action, args }) {
    const def = ACTIONS[action];
    if (!def || !NAME_RX.test(String(project || ''))) throw new ConsoleError(400, 'Acción o proyecto no válido');
    const home = opts.homeOf(project), cleaned = cleanArgs(def, args, home);
    return { project, action, args: cleaned, label: def.label, ...(await executionPreview(opts.engineDir, home, action, cleaned, undefined, opts.providersFile)) };
  }
  return { start, preview, poll, stop, current, actions: project => listActions(project ? opts.homeOf(project) : '') };
}
