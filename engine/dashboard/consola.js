// Consola del panel: lista cerrada de acciones de la factory con la salida en directo, en un panel ACOPLADO abajo (no flota ni se mueve con la vista).
// Se abre desde la barra lateral o con los botones «Ejecutar en la consola». El estado vive aquí, así que sobrevive a los repintados del panel.
import { $, E, chip, getJson, postJson, toast, executionReviewText } from './ui.js';
import { salidaHTML } from './salida.js';
import { chatHTML, chatCargar, bindChat } from './chat-ui.js';

const st = { vista: 'acciones', proj: '', acciones: null, cargando: false, open: false, action: 'status', vals: {}, id: null, lines: [], desde: 0, status: '', label: '', err: '', timer: null, jobAction: '', raw: false };
let dock = null, onFinish = () => {}, onStart = () => {}, project = () => '', onToggle = () => {};

const def = () => (st.acciones || []).find(a => a.id === st.action);
const val = (c, nombre) => st.vals[`${st.action}.${nombre}`] ?? (c.tipo === 'opciones' && c.opciones?.length && !c.opciones.includes(c.defecto) ? c.opciones[0] : c.defecto);

function camposHTML(a) {
  return a.campos.map(c => {
    const v = val(c, c.name), id = `co-${c.name}`;
    const ops = c.opciones || [];
    if (c.tipo === 'opciones' && !ops.length) return `<div class="muted small co-f">${E(c.etiqueta)}: no hay ninguno disponible en este proyecto.</div>`;
    const ctl = c.tipo === 'opciones'
      ? `<select id="${id}" data-co-field="${c.name}">${ops.map(o => `<option${o === v ? ' selected' : ''}>${E(o)}</option>`).join('')}</select>`
      : `<input id="${id}" data-co-field="${c.name}" ${c.tipo === 'numero' ? `type="number" min="${c.min}" max="${c.max}"` : 'type="text" autocomplete="off"'} value="${E(v)}">`;
    return `<label class="co-f" for="${id}"><span>${E(c.etiqueta)}</span>${ctl}</label>`;
  }).join('');
}

// La salida se presenta como panel (por tarea y etapa, estado del motor o documento) y, si no hay formato propio o se pide, como texto en bruto
function salidaBloque() {
  const panel = st.raw ? null : salidaHTML(st.jobAction, st.lines, st.status);
  if (panel) return panel;
  return st.lines.length ? `<pre class="co-raw">${E(st.lines.join('\n'))}</pre>` : '<div class="muted small">La salida aparecerá aquí.</div>';
}
function html() {
  const a = def(), corriendo = st.status === 'running';
  const estado = st.status ? chip(corriendo ? `en marcha · ${st.label}` : st.status === 'ok' ? 'terminada bien' : st.status === 'parado' ? 'parada' : 'terminó con error', corriendo ? 'wip' : st.status === 'ok' ? 'ok' : st.status === 'parado' ? 'warn' : 'bad') : '';
  const cuerpo = !st.acciones
    ? `<div class="muted small co-load">${st.err ? `${E(st.err)} <button class="btn sec sm" type="button" data-co="retry">Reintentar</button>` : 'Cargando acciones…'}</div>`
    : `<div class="co-form">
        <label class="co-f" for="co-action"><span>Acción</span><select id="co-action" ${corriendo ? 'disabled' : ''}>${st.acciones.map(x => `<option value="${E(x.id)}"${x.id === st.action ? ' selected' : ''}>${E(x.label)}${x.cuesta ? ' · gasta cuota' : x.publica ? ' · escribe en GitHub' : ''}</option>`).join('')}</select></label>
        ${a ? camposHTML(a) : ''}
        <div class="co-b"><button class="btn sm" type="button" data-co="run" ${corriendo ? 'disabled' : ''}>Ejecutar</button><button class="btn sec sm" type="button" data-co="stop" ${corriendo ? '' : 'disabled'}>Parar</button><button class="btn sec sm" type="button" data-co="clear" ${st.lines.length && !corriendo ? '' : 'disabled'}>Limpiar</button></div>
      </div>
      ${a ? `<div class="sub co-help">${E(a.ayuda)}${st.lines.length && salidaHTML(st.jobAction, st.lines, st.status) ? ` <button class="lnk" type="button" data-co="raw">${st.raw ? 'Ver como panel' : 'Ver salida en bruto'}</button>` : ''}</div>` : ''}
      <div id="co-out" class="co-out" tabindex="0" aria-live="off">${salidaBloque()}</div>`;
  const tabsCo = `<div class="co-tabs" role="tablist"><button class="btn sec sm${st.vista === 'chat' ? '' : ' on'}" type="button" role="tab" aria-selected="${st.vista !== 'chat'}" data-co="vista:acciones">Acciones</button><button class="btn sec sm${st.vista === 'chat' ? ' on' : ''}" type="button" role="tab" aria-selected="${st.vista === 'chat'}" data-co="vista:chat">Chat con la IA</button></div>`;
  return `<div class="co-head"><b>Consola</b><span class="muted small">${st.vista === 'chat' ? 'conversación sobre el proyecto y su bóveda' : 'acciones de la factory, sin escribir comandos'}</span>${estado}<button class="iconbtn" type="button" data-co="close" aria-label="Cerrar la consola" title="Cerrar la consola">✕</button></div>${tabsCo}<div class="co-body">${st.vista === 'chat' ? chatHTML() : cuerpo}</div>`;
}

function paint() {
  if (!dock) return;
  dock.classList.toggle('on', st.open);
  dock.setAttribute('aria-hidden', String(!st.open));
  if (st.open) dock.innerHTML = html();
  onToggle(st.open);
}

async function cargarAcciones() {
  if (st.acciones || st.cargando) return;
  st.cargando = true;
  try { const r = await getJson(`/api/console/actions?project=${encodeURIComponent(project())}`); st.acciones = r.acciones; st.proj = project(); st.err = ''; if (!def()) st.action = r.acciones[0].id; }
  catch (e) {
    st.err = sinConexion(e) ? 'El panel perdió la conexión con el servidor. Ábrelo de nuevo con «Abrir dashboard.bat»; se reintenta solo.' : `No se pudieron cargar las acciones: ${e.message}`;
    if (sinConexion(e) && st.open) { clearTimeout(st.retry); st.retry = setTimeout(() => cargarAcciones(), 5000); }
  }
  st.cargando = false; paint();
}
export const sinConexion = e => e instanceof TypeError || /failed to fetch|networkerror|load failed/i.test(e?.message || '');

// Si el proyecto cambió, las acciones (los prompts de su bóveda) se vuelven a pedir
export function syncConsola() {
  if (st.open && st.acciones && st.proj !== project() && st.status !== 'running') { st.acciones = null; st.proj = ''; paint(); cargarAcciones(); }
}
export const consolaAbierta = () => st.open;
export function toggleConsola(force) {
  st.open = force ?? !st.open;
  paint();
  if (st.open) { cargarAcciones(); setTimeout(() => dock?.querySelector('#ch-in,select,button[data-co="run"]')?.focus(), 30); }
}

function pintarSalida() {
  const o = $('co-out');
  if (!o) return;
  const abajo = o.scrollHeight - o.scrollTop - o.clientHeight < 40;
  o.innerHTML = salidaBloque();
  if (abajo) o.scrollTop = o.scrollHeight;
}
async function tick() {
  clearTimeout(st.timer);
  if (!st.id) return;
  try {
    const r = await getJson(`/api/console/job?id=${encodeURIComponent(st.id)}&desde=${st.desde}`);
    st.lines.push(...r.lineas); st.desde = r.total; st.status = r.status; st.label = r.label; st.jobAction = r.action;
    pintarSalida();
    if (r.status === 'running') { st.timer = setTimeout(tick, 1000); return; }
    toast(r.status === 'ok' ? `${r.label}: terminada` : r.status === 'parado' ? `${r.label}: parada` : `${r.label}: terminó con error`, r.status === 'ok' ? 'ok' : 'bad');
    paint(); onFinish();
  } catch (e) {
    if (sinConexion(e) && st.status === 'running') { st.lines.push('[sin conexión con el servidor; reintentando…]'); pintarSalida(); st.timer = setTimeout(tick, 3000); return; }
    st.status = 'error'; st.lines.push(`[${e.message}]`); paint();
  }
}

async function ejecutar() {
  const a = def(), p = project();
  if (!a || !p) return;
  const args = Object.fromEntries(a.campos.map(c => [c.name, c.tipo === 'numero' ? Number(val(c, c.name)) : val(c, c.name)]));
  const publica = a.publica && args.modo === 'publicar';
  try {
    let reviewedVersion;
    if (a.cuesta || publica || ['tests', 'import-issues'].includes(a.id)) {
      const preview = await postJson('/api/console/preview', { project: p, action: a.id, args });
      if (project() !== p || def()?.id !== a.id || !confirm(executionReviewText(preview))) return;
      reviewedVersion = preview.version;
    }
    const r = await postJson('/api/console/start', { project: p, action: a.id, args, reviewedVersion, confirmar: reviewedVersion ? true : undefined });
    Object.assign(st, { id: r.id, lines: [], desde: 0, status: 'running', label: a.label, jobAction: a.id }); paint(); tick();
    setTimeout(onStart, 1500);                                   // el motor tarda un instante en crear su estado: el panel se refresca para que las ruedas se muevan
  } catch (e) { toast(e.message, 'bad'); }
}

// Botón «Ejecutar en la consola» de los textos que decían «ejecuta prompts/x.md»: abre la consola con ese prompt preparado (no lanza nada: gasta cuota)
export const coBtn = (file, nota = '') => `<button class="lnk" type="button" data-co-prompt="${E(file)}"${nota ? ` data-co-nota="${E(nota)}"` : ''} title="Abre la consola de IA con este prompt; tú pulsas Ejecutar">Preguntar a la IA</button>`;
// Abre la consola con una acción concreta preparada (p. ej. «run»); no la lanza
export async function prepararAccion(id) {
  Object.assign(st, { open: true, action: id });
  paint();
  await cargarAcciones();
  paint();
}
export async function prepararPrompt(file, nota) {
  Object.assign(st, { open: true, action: 'vault-prompt' });
  st.vals['vault-prompt.prompt'] = file; st.vals['vault-prompt.nota'] = nota || '';
  paint();
  await cargarAcciones();
  paint();
}

// dockEl: el panel acoplado · getProject: proyecto actual · finished: al terminar un trabajo · toggled(abierta): para marcar el botón de la barra lateral
export function bindConsola(dockEl, getProject, finished, toggled, started) {
  dock = dockEl; onFinish = finished || (() => {}); onStart = started || (() => {}); project = getProject; onToggle = toggled || (() => {});
  bindChat(dock, getProject, paint);
  dock.addEventListener('change', e => {
    if (e.target.id === 'co-action') { st.action = e.target.value; paint(); }
    else if (e.target.dataset.coField) st.vals[`${st.action}.${e.target.dataset.coField}`] = e.target.value;
  });
  dock.addEventListener('input', e => { if (e.target.dataset.coField) st.vals[`${st.action}.${e.target.dataset.coField}`] = e.target.value; });
  dock.addEventListener('click', async e => {
    const b = e.target.closest('[data-co]');
    if (!b) return;
    if (b.dataset.co.startsWith('vista:')) { st.vista = b.dataset.co.slice(6) === 'chat' ? 'chat' : 'acciones'; paint(); if (st.vista === 'chat') chatCargar(project()); return; }
    if (b.dataset.co === 'run') ejecutar();
    else if (b.dataset.co === 'retry') { st.err = ''; paint(); cargarAcciones(); }
    else if (b.dataset.co === 'close') toggleConsola(false);
    else if (b.dataset.co === 'stop') { try { await postJson('/api/console/stop', {}); } catch (err) { toast(err.message, 'bad'); } }
    else if (b.dataset.co === 'raw') { st.raw = !st.raw; paint(); }
    else if (b.dataset.co === 'clear') { st.lines = []; st.status = ''; st.id = null; paint(); }
  });
  // Botones «Ejecutar en la consola» repartidos por el panel y las fichas
  document.addEventListener('click', e => {
    const pb = e.target.closest('[data-co-prompt]'); if (pb) prepararPrompt(pb.dataset.coPrompt, pb.dataset.coNota);
    const ac = e.target.closest('[data-co-accion]'); if (ac) prepararAccion(ac.dataset.coAccion);
  });
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && st.open && dock.contains(document.activeElement)) toggleConsola(false); });
  // Si el servidor ya tenía un trabajo en marcha (otra pestaña, recarga), se engancha a él
  getJson('/api/console/actions').then(r => { if (r.actual && !st.id) { st.id = r.actual.id; st.status = 'running'; st.label = r.actual.label; st.open = true; st.acciones = r.acciones; paint(); tick(); } }).catch(() => {});
}
