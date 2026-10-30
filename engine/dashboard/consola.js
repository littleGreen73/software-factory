// Consola del panel (pestaña Desarrollo): lista cerrada de acciones de la factory con la salida en directo.
// El estado vive aquí (no en el DOM) porque el panel se vuelve a pintar cada pocos segundos mientras corre una tarea.
import { $, E, chip, getJson, postJson, toast } from './ui.js';

const st = { proj: '', acciones: null, cargando: false, open: false, action: 'status', vals: {}, id: null, lines: [], desde: 0, status: '', label: '', err: '', timer: null };
let rerender = () => {}, onFinish = () => {}, project = () => '';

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

export function consolaHTML() {
  if (st.acciones && st.proj !== project() && st.status !== 'running') { st.acciones = null; st.proj = ''; if (st.open) cargarAcciones(); }
  const a = def();
  const corriendo = st.status === 'running';
  const estado = st.status ? chip(corriendo ? `en marcha · ${st.label}` : st.status === 'ok' ? 'terminada bien' : st.status === 'parado' ? 'parada' : 'terminó con error', corriendo ? 'wip' : st.status === 'ok' ? 'ok' : st.status === 'parado' ? 'warn' : 'bad') : '';
  const cuerpo = !st.open ? '' : !st.acciones
    ? `<div class="muted small">${st.err ? E(st.err) : 'Cargando acciones…'}</div>`
    : `<div class="co-form">
        <label class="co-f" for="co-action"><span>Acción</span><select id="co-action" ${corriendo ? 'disabled' : ''}>${st.acciones.map(x => `<option value="${E(x.id)}"${x.id === st.action ? ' selected' : ''}>${E(x.label)}${x.cuesta ? ' · gasta cuota' : ''}</option>`).join('')}</select></label>
        ${a ? camposHTML(a) : ''}
        <div class="co-b"><button class="btn sm" type="button" data-co="run" ${corriendo ? 'disabled' : ''}>Ejecutar</button><button class="btn sec sm" type="button" data-co="stop" ${corriendo ? '' : 'disabled'}>Parar</button><button class="btn sec sm" type="button" data-co="clear" ${st.lines.length && !corriendo ? '' : 'disabled'}>Limpiar</button></div>
      </div>
      ${a ? `<div class="sub">${E(a.ayuda)}</div>` : ''}
      <pre id="co-out" class="co-out" tabindex="0" aria-live="off">${E(st.lines.join('\n')) || 'La salida aparecerá aquí.'}</pre>`;
  return `<details id="consola" class="card co"${st.open ? ' open' : ''}><summary><b>Consola</b> <span class="muted small">acciones de la factory, sin escribir comandos</span> ${estado}</summary>${cuerpo}</details>`;
}

async function cargarAcciones() {
  if (st.acciones || st.cargando) return;
  st.cargando = true;
  try { const r = await getJson(`/api/console/actions?project=${encodeURIComponent(project())}`); st.acciones = r.acciones; st.proj = project(); if (!def()) st.action = r.acciones[0].id; }
  catch (e) { st.err = `No se pudieron cargar las acciones: ${e.message}`; }
  st.cargando = false; rerender();
}

function pintarSalida() {
  const o = $('co-out');
  if (!o) return;
  const abajo = o.scrollHeight - o.scrollTop - o.clientHeight < 40;
  o.textContent = st.lines.join('\n') || 'La salida aparecerá aquí.';
  if (abajo) o.scrollTop = o.scrollHeight;
}
async function tick() {
  clearTimeout(st.timer);
  if (!st.id) return;
  try {
    const r = await getJson(`/api/console/job?id=${encodeURIComponent(st.id)}&desde=${st.desde}`);
    st.lines.push(...r.lineas); st.desde = r.total; st.status = r.status; st.label = r.label;
    pintarSalida();
    if (r.status === 'running') { st.timer = setTimeout(tick, 1000); return; }
    toast(r.status === 'ok' ? `${r.label}: terminada` : r.status === 'parado' ? `${r.label}: parada` : `${r.label}: terminó con error`, r.status === 'ok' ? 'ok' : 'bad');
    rerender(); onFinish();
  } catch (e) { st.status = 'error'; st.lines.push(`[${e.message}]`); rerender(); }
}

async function ejecutar() {
  const a = def(), p = project();
  if (!a || !p) return;
  if (a.cuesta && !confirm(`«${a.label}» usa agentes reales y gasta cuota de tu suscripción.\n\n¿Lanzar en el proyecto ${p}?`)) return;
  const args = Object.fromEntries(a.campos.map(c => [c.name, c.tipo === 'numero' ? Number(val(c, c.name)) : val(c, c.name)]));
  try {
    const r = await postJson('/api/console/start', { project: p, action: a.id, args, confirmar: a.cuesta ? true : undefined });
    Object.assign(st, { id: r.id, lines: [], desde: 0, status: 'running', label: a.label }); rerender(); tick();
  } catch (e) { toast(e.message, 'bad'); }
}

// Botón «Ejecutar en la consola» de los textos que decían «ejecuta prompts/x.md»: deja la consola preparada (no lanza nada: gasta cuota)
export const coBtn = (file, nota = '') => `<button class="lnk" type="button" data-co-prompt="${E(file)}"${nota ? ` data-co-nota="${E(nota)}"` : ''} title="Prepara la consola con este prompt; tú pulsas Ejecutar">Ejecutar en la consola</button>`;
export async function prepararPrompt(file, nota) {
  Object.assign(st, { open: true, action: 'vault-prompt' });
  st.vals['vault-prompt.prompt'] = file; st.vals['vault-prompt.nota'] = nota || '';
  await cargarAcciones();
  rerender();
  setTimeout(() => { const c = $('consola'); c?.scrollIntoView({ behavior: 'smooth', block: 'center' }); c?.classList.add('flash'); setTimeout(() => c?.classList.remove('flash'), 1600); }, 60);
}

// Delegación de eventos sobre #detail (el contenido se reemplaza en cada pintado)
export function bindConsola(root, getProject, repaint, finished) {
  rerender = repaint; onFinish = finished || (() => {}); project = getProject;
  root.addEventListener('toggle', e => { if (e.target.id === 'consola') { st.open = e.target.open; if (st.open) cargarAcciones(); } }, true);
  root.addEventListener('change', e => {
    if (e.target.id === 'co-action') { st.action = e.target.value; rerender(); }
    else if (e.target.dataset.coField) st.vals[`${st.action}.${e.target.dataset.coField}`] = e.target.value;
  });
  root.addEventListener('input', e => { if (e.target.dataset.coField) st.vals[`${st.action}.${e.target.dataset.coField}`] = e.target.value; });
  root.addEventListener('click', async e => {
    const pb = e.target.closest('[data-co-prompt]');
    if (pb) { prepararPrompt(pb.dataset.coPrompt, pb.dataset.coNota); return; }
    const b = e.target.closest('[data-co]');
    if (!b) return;
    if (b.dataset.co === 'run') ejecutar();
    else if (b.dataset.co === 'stop') { try { await postJson('/api/console/stop', {}); } catch (err) { toast(err.message, 'bad'); } }
    else if (b.dataset.co === 'clear') { st.lines = []; st.status = ''; st.id = null; rerender(); }
  });
  // Si el servidor ya tenía un trabajo en marcha (otra pestaña, recarga), se engancha a él
  getJson('/api/console/actions').then(r => { if (r.actual && !st.id) { st.id = r.actual.id; st.status = 'running'; st.label = r.actual.label; st.open = true; st.acciones = r.acciones; rerender(); tick(); } }).catch(() => {});
}
