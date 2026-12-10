// Ficha lateral de una spec o una tarea: dónde está en el proceso (path), sus datos y sus relacionados en tarjetas plegables.
// Cada registro enlaza con su padre y sus hijos (spec → tareas → ejecuciones y commits) y las migas permiten volver atrás.
import { $, E, chip, getJson, postJson, store, toast, formatCostUSD, confirmTaskDiscard, mdLink, hallazgosHTML } from './ui.js';
import { miniVia } from './objetos.js';
import { tipoDeFicha } from './nav.js';

const PATH_SPEC = ['Borrador', 'Aprobada', 'En cola', 'En desarrollo', 'Implementada'];
const PATH_TAREA = ['En cola', 'Spec', 'Build', 'Review', 'Tests', 'Cierre', 'Hecha'];
const CLS = { Descartada: '', 'En espera': 'warn', Hecha: 'ok', Implementada: 'ok', Aprobada: 'ok', Spec: 'wip', Build: 'wip', Review: 'wip', Tests: 'wip', Cierre: 'wip', 'En desarrollo': 'wip', 'En cola': '', 'Sin enviar': '', Borrador: 'warn', Bloqueada: 'bad' };
const coste = (c, unknown = 0) => c === null ? 'coste desconocido' : formatCostUSD(c, unknown);
const abierto = JSON.parse(store.get('accf') || '{}');

let trail = [], proyecto = () => '', returnFocus = null, cambio = () => {};

// Path ferroviario: lo hecho en verde, la etapa actual en índigo (con engranaje que gira) y rojo si está bloqueada
function pathHTML(etapas, i, malo) {
  return `<div class="path" role="list" aria-label="Estado en el proceso">${etapas.map((e, k) => {
    const fin = k === i && i === etapas.length - 1, hecho = k < i || fin;
    return `<div class="pst ${malo && k === i ? 'bad' : hecho ? 'done' : k === i ? 'cur' : ''}" role="listitem">${hecho ? '✓ ' : k === i && !malo ? '<span class="g">⚙</span>' : ''}${E(e)}</div>`;
  }).join('')}</div>`;
}

const acc = (key, titulo, resumen, cuerpo, vacio = false) => vacio
  ? `<div class="acc empty"><span class="acc-t">${titulo}</span><span class="acc-s">sin datos</span></div>`
  : `<details class="acc" data-facc="${key}"${abierto[key] ? ' open' : ''}><summary><span class="acc-t">${titulo}</span><span class="acc-s">${resumen}</span><span class="acc-c" aria-hidden="true">▸</span></summary><div class="acc-b">${cuerpo}</div></details>`;

const enlace = (kind, id, texto) => `<button class="link" type="button" data-obj="${kind}:${E(id)}">${E(texto || id)}</button>`;
// El nombre del fichero abre el editor del panel; «Copiar ruta» copia la ruta completa
const fichero = (ruta, rel) => (ruta ? `${mdLink(String(rel || ruta).split(/[\\/]/).pop(), rel || ruta)} <button class="link" type="button" data-copiar="${E(ruta)}">Copiar ruta</button>` : '<span class="muted small">sin fichero</span>');
// «FR-001 · título» / «RF-01 · título»: abre su documento en la línea que lo define; si no se encuentra, lo avisa
export const reqLink = r => {
  const texto = `${r.spec ? `${r.spec}/` : ''}${r.id}${r.titulo ? ` · ${r.titulo}` : ''}`;
  if (r.falta || !r.md) return `<span class="mono">${E(texto)}</span> ${chip(r.id.startsWith('RF') ? 'RF no encontrado' : 'FR no encontrado', 'warn')}`;
  return `${mdLink(texto, r.md, r.linea, `Abrir ${r.id} en su documento`)}${r.titulo ? '' : ` ${chip('sin título', 'warn')}`}`;
};

// Selector segmentado (bajo|alto, normal|urgente…): cambia un campo del .md de una tarea pendiente sin abrirlo
function segHTML(f, campo, opciones, actual, tip) {
  return `<div class="seg" role="group" title="${tip}">${opciones.map(([valor, txt]) => `<button type="button" class="${valor === actual ? 'on' : ''}" aria-pressed="${valor === actual}" data-tcampo="${campo}" data-tvalor="${valor}" data-truta="${E(f.rel)}" data-tid="${E(f.id)}">${txt}</button>`).join('')}</div>`;
}
const puedeAjustar = f => !!f.rel && /tasks\/pending\//.test(f.rel) && !f.vuelta;
const TIP_URGENTE = 'Urgente / hotfix salta la puerta de fase y de «Depende». Regulariza después la spec, la DEC y el REQ.';

// Tarjeta «Ajustes»: riesgo, prioridad y tipo (solo tareas pendientes)
function ajustesHTML(f) {
  if (!puedeAjustar(f)) return '';
  return `<div class="card"><div class="label">Ajustes de la tarea</div><dl class="fields">
      <dt>Riesgo</dt><dd>${segHTML(f, 'riesgo', [['bajo', 'Bajo'], ['alto', 'Alto']], f.riesgo === 'alto' ? 'alto' : 'bajo', 'Alto = revisión humana: no se fusiona sola')}</dd>
      <dt>Prioridad</dt><dd>${segHTML(f, 'prioridad', [['', 'Normal'], ['urgente', 'Urgente']], f.prioridadUrgente ? 'urgente' : '', TIP_URGENTE)}</dd>
      <dt>Tipo</dt><dd>${segHTML(f, 'tipo', [['', 'Normal'], ['hotfix', 'Hotfix']], f.hotfix ? 'hotfix' : '', TIP_URGENTE)}</dd></dl>
    <p class="muted small fnote">Urgente / hotfix salta la puerta de fase y de «Depende»; regulariza después spec, DEC y REQ. Edita el .md con copia de seguridad.</p></div>`;
}

function fichaTarea(f) {
  const malo = f.etapa === 'Bloqueada';
  const i = f.etapa === 'Hecha' ? PATH_TAREA.length - 1 : malo ? PATH_TAREA.indexOf('Review') : Math.max(0, PATH_TAREA.indexOf(f.etapa));
  const sinEtapa = f.etapa === 'Sin enviar', descartada = f.etapa === 'Descartada';
  const puedeDescartar = ['Sin enviar', 'En cola', 'En espera', 'Bloqueada'].includes(f.etapa) && !f.vuelta;
  const puedeEsperar = ['En cola', 'Sin enviar'].includes(f.etapa) && !f.vuelta, enEspera = f.etapa === 'En espera';
  const puedeCerrar = ['Sin enviar', 'En cola', 'En espera', 'Bloqueada'].includes(f.etapa) && !f.vuelta;
  const yaConCommits = puedeCerrar && f.commits.length > 0;
  const puedeDevolver = f.etapa === 'En cola' && f.origen === 'TEC' && !f.vuelta;
  const eventos = [...f.runs.map(r => ({ ts: r.ts, texto: `${r.agente}${r.reintento ? ' (reintento)' : ''} · ${r.proveedor && r.proveedor !== 'claude' ? r.proveedor + ' · ' : ''}${r.modelo} · ${r.seg} s · ${coste(r.costeUSD)}${r.error ? ' · con error' : ''}` })), ...f.commits.map(c => ({ ts: c.fecha, texto: `commit ${c.hash} · ${c.asunto}` }))].sort((a, b) => String(a.ts).localeCompare(String(b.ts)));
  const bt = (attr, txt, tip, cls = '') => `<button class="btn sm sec ${cls}" type="button" ${attr}="${E(f.id)}" title="${tip}">${txt}</button>`;
  const barraEstado = puedeDescartar ? `<div class="actions estado">${puedeCerrar && !yaConCommits ? bt('data-cerrar', 'Marcar como hecha', 'Se hizo a mano o con otra herramienta: cuenta como hecha y no se ejecuta') : ''}${puedeEsperar ? bt('data-pausar', 'Poner en espera', f.etapa === 'En cola' ? 'Sigue en la cola, pero la factory no la coge hasta que la reanudes' : 'No saldrá marcada en «Enviar a Desarrollo» hasta que la reanudes') : ''}${puedeDevolver ? bt('data-devolver', 'Devolver al backlog', 'La saca de la cola y vuelve a «Sin enviar», lista para enviarla más adelante') : ''}${bt('data-descartar', 'Descartar', 'La quita de la cola y de «Enviar a Desarrollo»; se puede restaurar', 'danger')}</div>` : '';
  const nota = t => (t ? `<div class="fnote">${t}</div>` : '');
  const notaSpec = f.espera ? nota(`${E(f.espera)}. ${f.spec ? `<button class="btn sm sec" type="button" data-fco="spec_revision.md" data-fnota="sobre ${E(f.spec)}">Revisar la spec con IA</button>` : ''}`) : '';
  const notaDepende = f.esperaDepende ? nota(`${E(f.esperaDepende)}. La factory no la coge hasta entonces.`) : '';
  const notaFase = f.esperaFase ? nota(`${E(f.esperaFase)}. La factory no la coge hasta entonces.`) : '';
  const lecturaAjustes = puedeAjustar(f) ? '' : `<dt>Riesgo</dt><dd>${f.riesgo === 'alto' ? chip('riesgo alto', 'warn') : f.riesgo ? chip('bajo') : '<span class="muted">—</span>'}</dd>${f.prioridadUrgente ? `<dt>Prioridad</dt><dd>${chip('urgente', 'warn')}</dd>` : ''}${f.hotfix ? `<dt>Tipo</dt><dd>${chip('hotfix', 'warn')}</dd>` : ''}`;
  return `${yaConCommits ? `<div class="warnbox"><b>Hay ${f.commits.length} commit(s) que citan ${E(f.id)}.</b> Puede que ya esté hecha fuera de la factory (revisa la tarjeta Commits). <button class="btn sm" type="button" data-cerrar="${E(f.id)}">Marcar como hecha</button></div>` : ''}${f.manual ? `<div class="warnbox"><b>Tarea manual (${E(f.entorno)}).</b> El TEC dice que se hace fuera de Windows o a mano: <b>la factory no la ejecuta</b>. Hazla tú y, cuando esté, ciérrala a mano (o descártala si ya no aplica).</div>` : ''}${enEspera ? `<div class="warnbox"><b>En espera.</b> ${f.sinEnviar ? 'Todavía no se ha enviado: no sale marcada en «Enviar a Desarrollo» hasta que la reanudes' : 'Sigue en la cola, pero la factory no la coge hasta que la reanudes'}${f.motivoEspera ? `. Motivo: ${E(f.motivoEspera)}` : ''}. <button class="btn sm" type="button" data-reanudar="${E(f.id)}">Reanudar</button></div>` : ''}${descartada ? `<div class="warnbox"><b>Descartada</b>${f.fechaDescarte ? ` el ${E(f.fechaDescarte)}` : ''}${f.motivo ? `: ${E(f.motivo)}` : ''}. No se envía a la factory ni cuenta en las specs. <button class="btn sm sec" type="button" data-restaurar="${E(f.id)}">Restaurar</button></div>` : sinEtapa ? `<div class="warnbox">Esta tarea está en el TEC pero todavía <b>no se ha enviado</b> a la cola de Desarrollo.</div>` : pathHTML(PATH_TAREA, i, malo)}
    ${f.pausada ?  `<div class="warnbox"><b>Pausada</b> en ${E(f.etapa)}: resuelve el motivo (cuota, sesión) y vuelve a lanzar la factory; reanuda donde se quedó.</div>` : ''}
    ${malo && f.bloqueo ? `<div class="warnbox"><b>Bloqueada.</b> <pre class="mini">${E(f.bloqueo)}</pre></div>` : ''}
    <div class="card"><dl class="fields">
      <dt>Spec</dt><dd>${f.spec ? `${enlace('spec', f.spec)} <span class="muted">${E(f.specTitulo)}</span>${f.specEtapa ? ` ${chip(f.specEtapa, CLS[f.specEtapa] || '')}` : ''}` : '<span class="muted">sin spec</span>'}${notaSpec}</dd>
      <dt>Fase</dt><dd>${E(f.faseNombre || f.fase || '—')}${notaFase}</dd>
      <dt>Proceso</dt><dd>${miniVia(f, PATH_TAREA)} ${chip(f.etapa, CLS[f.etapa] || '')}${f.vuelta ? ` <span class="muted small">vuelta ${f.vuelta}</span>` : ''}</dd>
      ${f.dependencias?.length ? `<dt>Depende de</dt><dd><ul class="reqs">${f.dependencias.map(d => `<li><button class="link" type="button" data-obj="task:${E(d.id)}">${E(d.id)}</button> ${chip(d.etapa, CLS[d.etapa] || '')}</li>`).join('')}</ul>${notaDepende}</dd>` : ''}
      ${lecturaAjustes}
      ${f.proyecto ? `<dt>Proyecto</dt><dd>${E(f.proyecto)}</dd>` : ''}
      <dt>Origen</dt><dd>${f.origen === 'TEC' ? 'TEC (planificación)' : 'cola de Desarrollo'}</dd>
      <dt>Coste*</dt><dd>${coste(f.costeUSD, f.sinCosteUSD)}${f.llamadas ? ` <span class="muted small">· ${f.llamadas} llamada(s)${f.reintentos ? `, ${f.reintentos} reintento(s)` : ''}</span>` : ''}</dd>
      ${f.frs?.length ? `<dt>Requisitos (FR)</dt><dd><ul class="reqs">${f.frs.map(r => `<li>${reqLink(r)}</li>`).join('')}</ul></dd>` : ''}
      ${f.rfs?.length ? `<dt>Requisito (RF)</dt><dd><ul class="reqs">${f.rfs.map(r => `<li>${reqLink(r)}</li>`).join('')}</ul></dd>` : ''}
      <dt>Fichero</dt><dd>${fichero(f.ruta, f.rel)}</dd></dl></div>
    ${ajustesHTML(f)}${barraEstado}
    <div style="height:10px"></div>
    ${f.hallazgos ? acc('t-hall', 'Revisión: hallazgos', chip(`${f.hallazgos.confirmados} confirmados`, f.hallazgos.confirmados ? 'bad' : 'ok'), hallazgosHTML(f.hallazgos)) : ''}
    ${acc('t-runs', 'Ejecuciones de agentes', `${chip(`${f.runs.length} de ${f.runsTotal ?? f.runs.length}`)} ${chip(coste(f.costeUSD, f.sinCosteUSD))}`, `${f.runsTotal > f.runs.length ? '<p class="muted small">Se muestran las últimas 100 ejecuciones. El historial completo se conserva en usage.jsonl.</p>' : ''}<table class="rel"><tbody>${f.runs.map(r => `<tr><td><b>${E(r.agente)}</b>${r.reintento ? ' <span class="muted small">reintento</span>' : ''}</td><td class="muted">${E(r.proveedor && r.proveedor !== 'claude' ? r.proveedor + ' · ' : '')}${E(r.modelo)}</td><td>${r.seg} s</td><td>${r.medido ? coste(r.costeUSD) : '<span class="muted small">coste desconocido</span>'}</td><td class="muted small">${E((r.ts || '').slice(5, 16).replace('T', ' '))}</td></tr>`).join('')}</tbody></table>`, !f.runs.length)}
    ${acc('t-commits', 'Commits', chip(String(f.commits.length)), `<ul class="tl">${f.commits.map(c => `<li><span class="tm">${E(c.hash)}</span><span>${E(c.asunto)} <span class="muted small">${E(c.fecha)}</span></span></li>`).join('')}</ul>`, !f.commits.length)}
    ${acc('t-bit', 'Bitácora', chip(String(f.bitacora.length)), `<ul class="tl">${f.bitacora.map(l => `<li><span>${E(l.replace(/^[-*]\s*/, ''))}</span></li>`).join('')}</ul>`, !f.bitacora.length)}
    ${acc('t-tl', 'Línea de tiempo', chip(`${eventos.length} eventos`), `<ul class="tl">${eventos.map(e => `<li><span class="tm">${E((e.ts || '').slice(5, 16).replace('T', ' '))}</span><span>${E(e.texto)}</span></li>`).join('')}</ul>`, !eventos.length)}`;
}

function estadoSpecHTML(f) {
  if (f.autogenerada || !f.rel) return '';
  const nota = '<span class="muted small">El estado se cambia aquí con un botón; también puedes editar la línea «**Estado**:» directamente en el fichero. El .md solo hace falta tocarlo para cambiar la definición.</span>';
  if (f.etapa === 'Borrador') return `<div class="warnbox">Esta spec está en <b>Borrador</b>: sus tareas esperan en la cola hasta que se apruebe. <div class="actions"><button class="btn sm" type="button" data-sestado="Aprobada" data-sruta="${E(f.rel)}" data-sid="${E(f.id)}">Aprobar spec</button><button class="btn sm sec" type="button" data-fco="spec_revision.md" data-fnota="sobre ${E(f.id)}">Revisar con IA en la consola</button></div>${nota}</div>`;
  if (['Aprobada', 'En cola'].includes(f.etapa)) return `<div class="actions"><button class="btn sm sec" type="button" data-sestado="Borrador" data-sruta="${E(f.rel)}" data-sid="${E(f.id)}" title="Las tareas vuelven a esperar hasta que se apruebe de nuevo">Volver a Borrador</button> ${nota}</div>`;
  return '';
}

function fichaSpec(f) {
  const i = Math.max(0, PATH_SPEC.indexOf(f.etapa));
  const t = f.tareas, hechas = t.filter(x => x.hecha).length;
  const cub = f.requisitos.filter(r => r.cubierto).length;
  return `${pathHTML(PATH_SPEC, i, false)}
    ${estadoSpecHTML(f)}
    <div class="card"><dl class="fields">
      <dt>Fase</dt><dd>${E(f.faseNombre || f.fase || '—')}</dd>
      <dt>Requisito</dt><dd>${f.rfs?.length ? `<ul class="reqs">${f.rfs.map(r => `<li>${reqLink(r)}</li>`).join('')}</ul>` : '—'}</dd>
      <dt>Estado en Diseño</dt><dd>${E(f.estado)}${f.autogenerada ? ` ${chip('de la factory')}` : ''}</dd>
      <dt>Tareas</dt><dd>${t.length ? `${hechas}/${t.length} hechas` : '<span class="muted">sin tareas todavía</span>'}</dd>
      <dt>Requisitos (FR)</dt><dd>${f.requisitos.length ? `${cub}/${f.requisitos.length} con tarea` : '<span class="muted">sin FR</span>'}</dd>
      <dt>Coste*</dt><dd>${coste(f.costeUSD, f.sinCosteUSD)}</dd>
      <dt>Fichero</dt><dd>${fichero(f.ruta, f.rel)}</dd></dl>${f.resumen ? `<p class="small muted" style="margin:10px 0 0">${E(f.resumen)}</p>` : ''}</div>
    <div style="height:10px"></div>
    ${acc('s-tareas', 'Tareas', `${chip(String(t.length))} <span class="prog"><i><b style="width:${t.length ? Math.round(100 * hechas / t.length) : 0}%"></b></i></span>`, `<table class="rel"><tbody>${t.map(x => `<tr data-obj="task:${E(x.id)}" tabindex="0"><td><span class="id">${E(x.id)}</span></td><td>${E(x.titulo)}</td><td>${miniVia(x, PATH_TAREA)}</td><td class="muted">${coste(x.costeUSD, x.sinCosteUSD)}</td></tr>`).join('')}</tbody></table>`, !t.length)}
    ${acc('s-fr', 'Requisitos de la spec (FR)', chip(`${cub}/${f.requisitos.length} con tarea`, cub === f.requisitos.length ? 'ok' : 'warn'), `<ul class="tl">${f.requisitos.map(r => `<li><span class="frl">${reqLink(r)}</span><span>${r.cubierto ? chip('con tarea', 'ok') : chip('sin tarea', 'warn')}</span></li>`).join('')}</ul>`, !f.requisitos.length)}
    ${acc('s-docs', 'Documentos relacionados', chip(String(f.docs.length)), `<ul class="tl">${f.docs.map(d => typeof d === 'string' ? `<li><span>${E(d)}</span></li>` : `<li><span class="tm">${E(d.tipo)}</span><span>${mdLink(d.titulo || d.nombre, d, 0, `Abrir ${d.nombre} en el editor`)}${d.titulo && d.titulo !== d.nombre ? ` <span class="muted small">${E(d.nombre)}</span>` : ''}</span></li>`).join('')}</ul>`, !f.docs.length)}`;
}

async function pintar(kind, id) {
  const k = kind === 'spec' ? 'spec' : 'task';
  $('fb').innerHTML = '<p class="muted">Cargando…</p>';
  try {
    const f = await getJson(`/api/ficha?project=${encodeURIComponent(proyecto())}&kind=${k}&id=${encodeURIComponent(id)}`);
    $('fh').innerHTML = `<div class="trail"><span>${E(proyecto())}</span><span>/</span>${trail.map((x, n) => `<button class="link" type="button" data-ftrail="${n}">${E(x.id)}</button>`).join('<span>›</span>')}</div>
      <div class="fh-row"><div class="fh-t"><div class="id">${E(f.id)}</div><h2>${E(f.titulo)}</h2></div>${chip(f.etapa, CLS[f.etapa] || '')}<button class="btn sm sec" id="fclose" type="button" aria-label="Cerrar la ficha">✕</button></div>`;
    $('fb').innerHTML = (k === 'spec' ? fichaSpec(f) : fichaTarea(f)) + '<p class="small muted">* Precio de lista de la API; con suscripción es una medida relativa.</p>';
    $('fb').scrollTop = 0; $('fclose').focus();
  } catch (e) { $('fb').innerHTML = `<p class="muted">No se pudo cargar: ${E(e.message)}</p>`; }
}

export async function openFicha(kind, id, push = true) {
  kind = tipoDeFicha(id) || kind;
  if (push) trail = trail.filter(x => !(x.kind === kind && x.id === id)).concat({ kind, id });
  if (!$('fdrawer').classList.contains('on')) returnFocus = document.activeElement;
  $('fdrawer').classList.add('on'); $('fscrim').classList.add('on'); $('fdrawer').setAttribute('aria-hidden', 'false');
  cambio(id);
  await pintar(kind, id);
}
export function closeFicha() {
  $('fdrawer').classList.remove('on'); $('fscrim').classList.remove('on'); $('fdrawer').setAttribute('aria-hidden', 'true');
  trail = []; cambio(''); returnFocus?.focus?.();
}
export const fichaAbierta = () => $('fdrawer').classList.contains('on');

// getProject: proyecto actual · onChange(id): para reflejar la ficha abierta en la URL · onConsola(file, nota): deja la consola preparada
export function bindFicha(getProject, onChange, onConsola, refrescar = () => {}) {
  proyecto = getProject; cambio = onChange;
  $('fscrim').addEventListener('click', closeFicha);
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && fichaAbierta()) closeFicha(); });
  $('fdrawer').addEventListener('toggle', e => { const k = e.target.dataset?.facc; if (k) { abierto[k] = e.target.open; store.set('accf', JSON.stringify(abierto)); } }, true);
  $('fdrawer').addEventListener('click', async e => {
    if (e.target.closest('#fclose')) return closeFicha();
    const o = e.target.closest('[data-obj]');
    if (o) { const [k, id] = o.dataset.obj.split(':'); return openFicha(k, id); }
    const tr = e.target.closest('[data-ftrail]');
    if (tr) { const n = Number(tr.dataset.ftrail), x = trail[n]; trail = trail.slice(0, n + 1); return openFicha(x.kind, x.id, false); }
    const c = e.target.closest('[data-fco]');
    if (c) { closeFicha(); return onConsola(c.dataset.fco, c.dataset.fnota); }
    const ce = e.target.closest('[data-cerrar]');
    if (ce) {
      const id = ce.dataset.cerrar;
      if (!confirm(`¿Marcar ${id} como hecha? Se hizo fuera de la factory: cuenta como hecha en su spec y en el avance, sale de la cola y no se ejecutará. El fichero pasa a tasks/done/ con «cierre: manual».`)) return;
      const motivo = prompt('Nota (opcional): cómo o dónde se hizo', '') ?? '';
      try {
        const r = await postJson('/api/tareas/cerrar', { project: proyecto(), ids: [id], motivo });
        const o = (r.omitidas || [])[0];
        if (o) toast(`${o.id}: ${o.motivo}`, 'bad'); else toast(`${id} marcada como hecha`);
        await refrescar(); if (!o) openFicha(trail.at(-1).kind, trail.at(-1).id, false);
      } catch (err) { toast(err.message, 'bad'); }
      return;
    }
    const ps = e.target.closest('[data-pausar]'), rn = e.target.closest('[data-reanudar]');
    if (ps || rn) {
      const id = (ps || rn).dataset.pausar || (rn || ps).dataset.reanudar;
      const motivo = ps ? (prompt('Motivo de la espera (opcional)', '') ?? '') : '';
      try {
        const r = await postJson(ps ? '/api/tareas/pausar' : '/api/tareas/reanudar', { project: proyecto(), ids: [id], motivo });
        const o = (r.omitidas || [])[0];
        if (o) toast(`${o.id}: ${o.motivo}`, 'bad'); else toast(ps ? `${id} en espera` : `${id} reanudada`);
        await refrescar(); if (!o) openFicha(trail.at(-1).kind, trail.at(-1).id, false);
      } catch (err) { toast(err.message, 'bad'); }
      return;
    }
    const dv = e.target.closest('[data-devolver]');
    if (dv) {
      const id = dv.dataset.devolver;
      if (!confirm(`¿Devolver ${id} al backlog? Sale de la cola y vuelve a «Sin enviar»; podrás enviarla más adelante desde Diseño → Enviar a Desarrollo.`)) return;
      try {
        const r = await postJson('/api/tareas/devolver', { project: proyecto(), ids: [id] });
        const o = (r.omitidas || [])[0];
        if (o) toast(`${o.id}: ${o.motivo}`, 'bad'); else toast(`${id} devuelta al backlog`);
        await refrescar(); if (!o) openFicha(trail.at(-1).kind, trail.at(-1).id, false);
      } catch (err) { toast(err.message, 'bad'); }
      return;
    }
    const se = e.target.closest('[data-sestado]');
    if (se) {
      const { sestado: estado, sruta: ruta, sid: id } = se.dataset;
      if (!confirm(estado === 'Aprobada' ? `¿Aprobar ${id}? Sus tareas podrán entrar en la cola.` : `¿Volver ${id} a Borrador? Sus tareas esperarán hasta que se apruebe de nuevo.`)) return;
      try {
        await postJson('/api/specs/estado', { project: proyecto(), ruta, estado, confirmar: true });
        toast(`${id}: ${estado}`);
        await refrescar(); openFicha(trail.at(-1).kind, trail.at(-1).id, false);
      } catch (err) { toast(err.message, 'bad'); }
      return;
    }
    const tc = e.target.closest('[data-tcampo]');
    if (tc) {
      if (tc.classList.contains('on')) return;
      const { tcampo: campo, tvalor: valor, truta: ruta, tid: id } = tc.dataset;
      if (!confirm(campo === 'riesgo' ? `¿Cambiar el riesgo de ${id} a ${valor}? Se edita el .md de la tarea (con copia de seguridad).` : `¿${valor ? `Marcar ${id} como ${valor}` : `Quitar «${campo}» de ${id}`}? Se edita el .md de la tarea       (con copia de seguridad).`)) return;      try {
        await postJson('/api/tareas/campo', { project: proyecto(), ruta, campo, valor, confirmar: true });
        toast(`${id} actualizada`);
        await refrescar(); openFicha(trail.at(-1).kind, trail.at(-1).id, false);
      } catch (err) { toast(err.message, 'bad'); }
      return;
    }
    const ds = e.target.closest('[data-descartar]'), rs = e.target.closest('[data-restaurar]');
    if (ds || rs) {
      const id = (ds || rs).dataset.descartar || (ds || rs).dataset.restaurar;
      try {
        const motivo = ds ? confirmTaskDiscard([id]) : '';
        if (motivo === null) return;
        const r = await postJson(ds ? '/api/tareas/descartar' : '/api/tareas/restaurar', { project: proyecto(), ids: [id], motivo, ...(ds ? { confirmar: true } : {}) });
        const o = (r.omitidas || [])[0];
        if (o) toast(`${o.id}: ${o.motivo}`, 'bad'); else toast(ds ? `${id} descartada` : `${id} restaurada`);
        await refrescar(); if (!o) openFicha(trail.at(-1).kind, trail.at(-1).id, false);
      } catch (err) { toast(err.message, 'bad'); }
      return;
    }
    const cp = e.target.closest('[data-copiar]');
    if (cp) { try { await navigator.clipboard.writeText(cp.dataset.copiar); toast('Ruta copiada'); } catch { toast('No se pudo copiar la ruta', 'bad'); } }
  });
  $('fdrawer').addEventListener('keydown', e => { if (e.key === 'Enter') { const o = e.target.closest?.('tr[data-obj]'); if (o) { const [k, id] = o.dataset.obj.split(':'); openFicha(k, id); } } });
}
