// Dashboard de la Software Factory: selector de proyecto, pestañas Diseño / Desarrollo / Estado, línea de montaje y paneles de guía y documentos.
import { $, E, chip, getJson, store, skeleton, hace, applyTheme, cycleTheme, watchTheme, toast, postJson, postConPlan, recuperarMutacion } from './ui.js';
import { DEV_STAGES, DESIGN_STAGES } from './stages.js';
import { destino, goAttrs, idDeTarea, tipoDeFicha, FILTROS } from './nav.js';
import { getAssembly, hideTip } from './assembly.js';
import { designHTML, designCabeceraHTML, designStates, designDetails, designNextIndex, bindDesign, stageLabel, enfocarEtapa, salirFoco, focoActivo, STAGE_OPEN, openDialog, setDesignView, getDesignView } from './design.js';
import { openGuide, openDocs, openWiki, closePanel } from './guide.js';
import { openNuevo } from './nuevo.js';
import { openQuitar } from './quitar.js';
import { startLive, liveHTML, liveState } from './live.js';
import { poll } from './poll.js';
import { bindConsola, prepararPrompt, syncConsola, toggleConsola, consolaAbierta } from './consola.js';
import { objetosHTML, bindObjetos, OBJ, inPhase } from './objetos.js';
import { openFicha, bindFicha, closeFicha, fichaAbierta } from './ficha.js';
import { aplicarPlegables, bindPlegables } from './plegables.js';
import { phaseModel, stripHTML, estadoHTML } from './estado.js';
import { consumoCardHTML, loadCuota, loadConfig, provCfg } from './proveedores.js';
import { configHTML, bindConfig } from './provconfig.js';
import { mountMotor, motorMontado } from './motor-ui.js';
import { bindEditor } from './editor.js';
import { documentosHTML, documentosMontado, bindDocumentos, abrirDocumento } from './documentos.js';
import { bindTutorial } from './tutorial.js';

let names = [], data = {}, designData = {}, estadoData = {}, objetosData = {}, timer = null;
let watchBusy = false, watchProject = '', watchSignature = '';
const designPhase = {};
const designPages = {};
const [h0, h1, h2] = location.hash.slice(1).split('/');
let fichaPendiente = /^(T|SPEC)-\d+$/.test(h2 || '') ? h2 : '';
let fichaId = '';
let sel = decodeURIComponent(h0 || '') || store.get('proj') || '';
const TABS = ['specs', 'tareas', 'diseno', 'desarrollo', 'estado', 'documentos', 'provconfig', 'motor'];
const IC = d => `<svg class="ico" viewBox="0 0 24 24" aria-hidden="true">${d}</svg>`;
const ICONS = {
  config: IC('<path d="M4 7h10M18 7h2M4 17h2M10 17h10"/><circle cx="16" cy="7" r="2"/><circle cx="8" cy="17" r="2"/>'),
  specs: IC('<rect x="3" y="3" width="7" height="7" rx="2"/><rect x="14" y="3" width="7" height="7" rx="2"/><rect x="3" y="14" width="7" height="7" rx="2"/><rect x="14" y="14" width="7" height="7" rx="2"/>'),
  tareas: IC('<path d="M9 6h11M9 12h11M9 18h11"/><path d="M4 6l1 1 2-2M4 12l1 1 2-2M4 18l1 1 2-2"/>'),
  diseno: IC('<path d="M4 20l4-1 11-11a2.1 2.1 0 0 0-3-3L5 16z"/>'),
  desarrollo: IC('<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M4.9 19.1L7 17M17 7l2.1-2.1"/>'),
  estado: IC('<path d="M3 12h4l3-8 4 16 3-8h4"/>'),
  documentos: IC('<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4M9 12h6M9 16h6"/>'),
  proveedores: IC('<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3.5"/><path d="M12 4v4.5"/>'),
};
const NAV = [['Objetos', [['specs', ICONS.specs, 'Specs'], ['tareas', ICONS.tareas, 'Tareas']]], ['Vistas actuales', [['diseno', ICONS.diseno, 'Diseño'], ['desarrollo', ICONS.desarrollo, 'Desarrollo'], ['estado', ICONS.estado, 'Estado'], ['documentos', ICONS.documentos, 'Documentos']]], ['Configuración', [['provconfig', ICONS.config, 'Proveedores de IA'], ['motor', ICONS.config, 'Motor de la factory']]]];
let tab = TABS.includes(h1) ? h1 : TABS.includes(store.get('tab')) ? store.get('tab') : 'desarrollo';

const IDX = { spec: 0, build: 1, review: 2, gate: 3, finish: 4 };

function summary(d) {
  const run = !!d.state, hechas = d.hechas.length, pend = d.pendientes.length;
  const paused = run && ['pausada', 'interrumpida'].includes(d.state.status);
  const motivo = paused ? d.state.status + (d.state.pauseReason ? ' · ' + d.state.pauseReason : '') + (d.state.pauseDetail ? ': ' + d.state.pauseDetail : '') : '';
  return { run, paused, motivo, hechas, pend, bloq: d.bloqueos.length + d.bloqueadas.length };
}

// Estado de cada estación de Desarrollo a partir del estado del motor
function devStates(d) {
  const n = DEV_STAGES.length, st = Array(n).fill('empty'), det = Array(n).fill('');
  const s = d.state;
  if (!s) {
    if (d.hechas.length && !d.pendientes.length && !d.bloqueadas.length) { st.fill('ok'); det[n - 1] = `${d.hechas.length} tarea(s) cerradas`; }
    else if (d.pendientes.length) det[0] = `${d.pendientes.length} tarea(s) esperando en la cola`;
    return { st, det, pkg: -1 };
  }
  const paused = ['pausada', 'interrumpida'].includes(s.status);
  const last = [...d.steps].reverse()[0];
  let cur = IDX[s.nextStage];
  if (s.nextStage === 'block' || cur === undefined) {
    cur = last ? ({ spec_writer: 0, builder: 1, reviewer: 2 }[last.agent] ?? 1) : 0;
    for (let i = 0; i < cur; i++) st[i] = 'ok';
    st[cur] = 'bad'; det[cur] = s.blockReason || 'La tarea se ha bloqueado';
    return { st, det, pkg: cur };
  }
  for (let i = 0; i < cur; i++) st[i] = 'ok';
  st[cur] = paused ? 'paused' : 'active';
  det[cur] = paused ? `${s.status}${s.pauseReason ? ' · ' + s.pauseReason : ''}${s.pauseDetail ? ': ' + s.pauseDetail : ''}: resuelve el motivo y relanza run.ps1` : `Tarea ${s.id}${s.round ? ' · vuelta ' + s.round : ''}`;
  if (s.nextStage === 'build' && s.round >= 1 && last?.agent !== 'builder') {
    const fallos = last?.agent === 'reviewer' && last.resultado.some(r => /FALLOS/.test(r));
    const k = fallos ? 2 : 3;
    st[k] = 'bad'; det[k] = fallos ? `El reviewer pidió cambios (vuelta ${s.round})` : `Los tests fallaron (vuelta ${s.round})`;
  }
  if (s.specSource === 'diseño') { st[0] = 'ok'; det[0] = 'Spec aprobada en Diseño: no hace falta spec_writer'; }
  return { st, det, pkg: cur };
}

// ---- actividad de los agentes, agrupada por ejecución de una tarea ----
const fechaDe = f => { const m = f.match(/^(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})(\d{2})/); return m ? new Date(+m[1], +m[2] - 1, +m[3], +m[4], +m[5], +m[6]) : new Date(); };
function groupSteps(steps) {
  const groups = []; let g = null, prev = null;
  for (const x of steps) {
    const cerrada = prev && prev.agent === 'reviewer' && prev.resultado.some(r => /VEREDICTO:\s*OK/.test(r));
    if (!g || x.agent === 'spec_writer' || (cerrada && x.agent !== 'reviewer')) { g = { steps: [] }; groups.push(g); }
    g.steps.push(x); prev = x;
  }
  return groups.reverse();                                   // la más reciente primero
}
function stepChip(x) {
  const r = x.resultado.join(' ');
  if (x.agent === 'reviewer') { const ok = /VEREDICTO:\s*OK/.test(r), rg = (r.match(/RIESGO:\s*(\w+)/) || [])[1] || '?'; return chip(ok ? `OK · riesgo ${rg}` : `Fallos · riesgo ${rg}`, ok ? 'ok' : 'bad'); }
  if (x.agent === 'builder') { const ok = /LISTO/.test(r); return chip(ok ? 'Listo' : /BLOQUEADO/.test(r) ? 'Bloqueado' : 'Sin cerrar', ok ? 'ok' : 'bad'); }
  if (x.agent === 'spec_writer') { const m = r.match(/SPEC:\s*(\S+)/); return m ? chip(m[1].split('/').pop(), 'ok') : chip('Sin spec', 'bad'); }
  return '';
}
function groupHTML(g, i) {
  const f = fechaDe(g.steps[0].file);
  const rev = [...g.steps].reverse().find(x => x.agent === 'reviewer');
  const fin = rev ? stepChip(rev) : chip('En curso', 'wip');
  const t = `${String(f.getDate()).padStart(2, '0')}/${String(f.getMonth() + 1).padStart(2, '0')} ${String(f.getHours()).padStart(2, '0')}:${String(f.getMinutes()).padStart(2, '0')}`;
  return `<details class="run"${i === 0 ? ' open' : ''}><summary><b>${t}</b><span class="muted small">${hace(f)}</span>${fin}</summary>
    <ul class="list">${g.steps.map(x => `<li><span class="dot ${x.resultado.some(r => /FALLOS|BLOQUEAD/.test(r)) ? 'bad' : 'ok'}"></span><div class="main"><details><summary><b>${E(x.agent)}</b> <span class="muted small">${x.hora}</span> ${stepChip(x)}</summary><pre>${E(x.salida)}</pre></details></div></li>`).join('')}</ul></details>`;
}

// La factory no arranca sola: «Enviar a Desarrollo» solo deja las tareas en la cola. Si hay tareas esperando y el motor no está en marcha, se dice y se ofrece lanzarlo.
function colaParadaHTML(d) {
  const esp = new Set((objetosData[sel]?.tareas || []).filter(t => t.esperaFase || t.esperaDepende || t.espera).map(t => t.id));
  const n = d ? d.pendientes.filter(f => !esp.has((f.match(/^(T-\d+)/) || [])[1])).length - (d.enEspera || []).length : 0;
  if (!d || d.error || d.state || n <= 0) return '';
  return `<div class="card next-card"><div class="label">${n} tarea${n === 1 ? '' : 's'} en la cola y la factory no está en marcha</div><div class="small">Enviar tareas a Desarrollo solo las deja en la cola: el motor no arranca solo (gasta cuota). Pulsa para preparar la consola con «Ejecutar la factory»; por defecto procesa <b>una</b> tarea, súbelo en «Tareas como máximo» (hasta 5).</div><div class="actions"><button class="btn sm" type="button" data-co-accion="run">Preparar la consola para ejecutar</button></div></div>`;
}
function devHTML(d, s) {
  const rows = (a, cls, mono = false) => a.length
    ? `<ul class="list tasks">${a.map(x => { const n = x.replace(/\.md$/, ''), id = idDeTarea(n); return `<li${id ? ` class="golink" tabindex="0" role="link" ${goAttrs({ go: 'tareas', id })} title="Abrir la ficha de ${E(id)}"` : ''}><span class="dot ${cls}"></span><div class="main"><div class="tname${mono ? ' mono' : ''}" title="${E(n)}">${E(n)}</div></div></li>`; }).join('')}</ul>`
    : '<div class="muted small">Ninguna</div>';
  const grupo = (txt, filtro) => `<div class="group golink" tabindex="0" role="link" ${goAttrs({ go: 'tareas', filtro })} title="Ver estas tareas en la vista Tareas">${txt}</div>`;
  const grupos = groupSteps(d.steps);
  const sin = estadoData[sel]?.auditoria?.ramasSinFusionar;
  const ramas = (sin || d.ramas).map(r => r.replace(/^[*+\s]+/, '').trim());
  const sig = (cls, txt, val, filtro) => `<span class="sig ${cls}${filtro ? ' golink' : ''}"${filtro ? ` tabindex="0" role="link" ${goAttrs({ go: 'tareas', filtro })} title="Ver en la vista Tareas"` : ''}><i></i>${txt} <b>${val}</b></span>`;
  const prov = (estadoData[sel]?.consumo?.porProveedor || [])[0];
  const signals = `<div class="signals" role="status" aria-label="Señales del proyecto">
    ${sig(s.paused ? 'warn' : s.run ? 'ok' : 'idle', 'Motor', s.paused ? 'pausado' : s.run ? 'en marcha' : 'parado')}
    ${sig(d.pendientes.length ? 'warn' : 'ok', 'Cola', d.pendientes.length, 'En cola')}
    ${sig('ok', 'Hechas', d.hechas.length, 'Hecha')}
    ${sig(s.bloq ? 'bad' : 'ok', 'Bloqueos', s.bloq, 'Bloqueada')}
    ${sig(ramas.length ? 'warn' : 'ok', 'Ramas por revisar', ramas.length, 'En curso')}
    ${prov ? sig('ok', 'Proveedor', E(prov.proveedor)) : ''}</div>`;
  const st = d.state;
  const reanudada = st?.resumed && !s.paused
    ? `<div class="resumed" role="status"><span class="dot ok"></span><div class="main"><b>${E(st.id)} reanudada</b> · fase ${E(st.nextStage || '—')} · vuelta ${st.round ?? 0}${st.spec ? ` · ${E(st.spec)}` : ''}</div><button class="lnk" type="button" ${goAttrs({ go: 'tareas', id: st.id })}>Abrir su ficha</button></div>` : '';
  return `<section class="card ahora" aria-label="Ahora"><div class="label">Ahora</div>${signals}${reanudada}<div id="asm-slot"></div>
    <div id="live-bar" class="live" aria-label="Actividad en vivo">${liveState() ? liveHTML(liveState()) : '<div class="muted small">Leyendo la actividad…</div>'}</div>
    ${colaParadaHTML(d)}
    ${s.paused ? `<div class="card alert"><div class="label">Tarea pausada${st?.id ? ` · ${E(st.id)}` : ''}</div><div class="small">${E(s.motivo)}: resuelve el motivo (cuota, <code>claude login</code>…) y vuelve a lanzar <code>run.ps1</code>; reanuda donde se quedó.</div></div>` : ''}
    ${d.bloqueos.length ? `<div class="card alert"><div class="label">Bloqueos</div><ul class="list">${d.bloqueos.map(b => { const id = idDeTarea(b); return `<li${id ? ` class="golink" tabindex="0" role="link" ${goAttrs({ go: 'tareas', id })} title="Abrir la ficha de ${E(id)}"` : ''}><span class="dot warn"></span><div class="main">${E(b)}<div class="sub">Ver <code>vault/revisar/</code></div></div></li>`; }).join('')}</ul></div>` : ''}</section>
    <div class="grid cols3 fill">
      <div class="card fit tall"><div class="label">Actividad de los agentes · ${grupos.length} ejecución${grupos.length === 1 ? '' : 'es'}</div>${grupos.map(groupHTML).join('') || '<div class="muted small">Aún no hay actividad.</div>'}</div>
      <div class="card fit tall"><div class="label">Tareas en cola</div>
        ${grupo(`Pendientes · ${d.pendientes.length}`, 'En cola')}${rows(d.pendientes, 'wip')}
        ${grupo(`Hechas · ${d.hechas.length}`, 'Hecha')}${rows(d.hechas, 'ok')}
        ${d.bloqueadas.length ? `${grupo(`Bloqueadas · ${d.bloqueadas.length} (revisar a mano)`, 'Bloqueada')}${rows(d.bloqueadas, 'warn')}` : ''}</div>
      <div class="card fit tall"><div class="label">Ramas por revisar · ${ramas.length}</div>
        ${ramas.length ? rows(ramas, 'wip', true) : '<div class="muted small">Todo fusionado: no hay ramas a la espera.</div>'}
        <div class="group">Últimos commits</div><pre>${E(d.commits.join('\n') || 'Sin commits')}</pre></div></div>`;
}

function render() {
  if (tab === 'provconfig' && $('detail').contains(document.activeElement) && document.activeElement.matches('input,select')) return;   // no pisar lo que se está escribiendo
  if (tab === 'documentos' && documentosMontado(sel)) { renderNav(); return; }   // el editor mantiene su propio estado
  if (tab === 'motor' && motorMontado()) { renderNav(); return; }
  renderInner();
  syncConsola();
  aplicarPlegables($('detail'), `${sel}:${tab}`);
  startLive(tab === 'desarrollo' && data[sel] && !data[sel].error ? sel : '');
}
function renderInner() {
  const select = $('proj');
  if (names.length && !names.includes(sel)) sel = names[0];
  select.innerHTML = names.map(n => {
    const x = data[n], s = x && !x.error ? summary(x) : null;
    return `<option value="${E(n)}"${n === sel ? ' selected' : ''}>${E(n)}${s?.paused ? ' · pausada' : s?.run ? ' · en curso' : ''}</option>`;
  }).join('') || '<option>Sin proyectos</option>';
  select.disabled = !names.length;
  renderNav();
  $('hint').style.display = names.length ? 'none' : '';
  const d = data[sel], det = $('detail');
  det.classList.toggle('on', names.length > 0);
  if (!names.length) { det.innerHTML = ''; return; }
  if (!d || d.error) { det.innerHTML = skeleton(3); return; }
  const s = summary(d);
  if (tab !== 'diseno') salirFoco();
  const titulo = { specs: 'Specs', tareas: 'Tareas', diseno: 'Diseño', desarrollo: 'Desarrollo', estado: 'Estado', documentos: 'Documentos', provconfig: 'Configuración · Proveedores de IA', motor: 'Configuración · Motor de la factory' }[tab];
  if (tab === 'motor') {
    det.innerHTML = `<div class="toolbar"><div class="h1s">${titulo}</div></div><div id="motor-root"></div>`;
    mountMotor($('motor-root'));
    return;
  }
  if (tab === 'documentos') {
    det.innerHTML = `<div class="toolbar"><div class="h1s">${titulo}<span class="muted small"> · ${E(sel)}</span></div></div>${documentosHTML(sel)}`;
    return;
  }
  const tabs = `<div class="h1s">${titulo}<span class="muted small"> · ${E(sel)}</span></div>`;
  const body = tab === 'specs' || tab === 'tareas'
    ? `${tab === 'tareas' ? colaParadaHTML(d) + '<div id="asm-slot"></div>' : ''}<div class="oview">${objetosData[sel] ? objetosHTML(tab, objetosData[sel]) : skeleton(3)}</div>`
    : tab === 'diseno'
    ? `<section class="card ahora" aria-label="Flujo de diseño"><div class="label">Flujo de diseño</div>${designData[sel] ? designCabeceraHTML(designData[sel]) : ''}<div id="asm-slot"></div></section><div id="design-body">${designData[sel] ? designHTML(designData[sel]) : skeleton(3)}</div>`
    : tab === 'provconfig'
      ? (provCfg[sel] ? configHTML(provCfg[sel]) : skeleton(3))
      : tab === 'estado'
      ? (estadoData[sel] ? estadoHTML(estadoData[sel]) : skeleton(3))
      : devHTML(d, s);
  const strip = tab === 'specs' || tab === 'tareas' || tab === 'provconfig' ? '' : estadoData[sel] && tab !== 'estado' ? stripHTML(estadoData[sel], tab === 'desarrollo' || tab === 'diseno' ? consumoCardHTML(estadoData[sel].consumo, sel) : '') : (tab !== 'estado' ? '<div class="card strip skel" aria-hidden="true"><div class="sk l2"></div></div>' : '');
  const docBtn = (k, label) => `<button class="btn sec sm" type="button" data-doc="${k}">${label}</button>`;
  const obs = ''; window.setObsidianVault?.(d.vault);
  const wikiBtn = `<button class="btn sec sm" type="button" data-wiki="indice" title="Leer el wiki de la bóveda de conocimiento">Wiki</button>`;
  const plegar = tab === 'specs' || tab === 'tareas' ? '' : `<button class="btn sec sm" type="button" data-cl-all="close" title="Contraer todas las tarjetas: solo queda el título">Contraer todo</button><button class="btn sec sm" type="button" data-cl-all="open">Expandir todo</button>`;
  const tools = plegar + (tab === 'estado' ? docBtn('status', 'STATUS') + docBtn('bitacora', 'Bitácora') : docBtn('bitacora', 'Bitácora')) + wikiBtn + obs;
  det.innerHTML = `<div class="toolbar">${tabs}<div class="tools">${tools}</div></div>${strip}${body}`;
  const slot = $('asm-slot');
  if (!slot) return;
  if (tab === 'tareas' || tab === 'specs') {
    if (tab === 'specs') { slot?.remove(); return; }
    const a = getAssembly(`${sel}:desarrollo`, DEV_STAGES);
    const { st, det: dt, pkg } = devStates(d);
    a.update(st, dt, { pkg });
    slot.replaceWith(a.el);
  } else if (tab === 'diseno') {
    const dd = designData[sel];
    const a = getAssembly(`${sel}:diseno`, DESIGN_STAGES);
    if (dd) a.update(designStates(dd), designDetails(dd), { next: designNextIndex(dd), pkg: designNextIndex(dd), labels: DESIGN_STAGES.map(st => stageLabel(dd, st.key)) });
    else a.update([], []);
    slot.replaceWith(a.el);
    // Tras un refresco se conserva el modo foco (sin repetir la animación)
    const k = focoActivo(); if (k) enfocarEtapa(det, k, a, null, { reaplicar: true });
  } else if (tab === 'estado') {
    const e = estadoData[sel];
    const m = e && phaseModel(e);
    if (!m || !m.defs.length) { slot.remove(); return; }
    const a = getAssembly(`${sel}:estado:${m.defs.map(x => x.nombre).join('|')}`, m.defs);
    a.update(m.states, m.det, { next: m.next, pkg: m.next });
    slot.replaceWith(a.el);
  } else {
    const a = getAssembly(`${sel}:desarrollo`, DEV_STAGES);
    const { st, det: dt, pkg } = devStates(d);
    a.update(st, dt, { pkg });
    slot.replaceWith(a.el);
  }
}

async function loadEstado(project = sel) {
  if (!project) return;
  try { estadoData[project] = await getJson(`/api/estado?project=${encodeURIComponent(project)}`); } catch { delete estadoData[project]; }
}
async function loadObjetos({ all = false } = {}) {
  if (!sel) return;
  const project = sel, kind = ['specs', 'tareas'].includes(tab) ? tab : '';
  const params = new URLSearchParams({ project });
  if (kind) {
    params.set('kind', kind);
    if (all) { params.set('all', '1'); if (OBJ.fase) params.set('fase', OBJ.fase); }
    else {
      params.set('pagina', String(OBJ.pagina[kind]));
      params.set('limite', '50');
      params.set('filtro', OBJ.filtro[kind]);
      if (OBJ.q.trim()) params.set('q', OBJ.q.trim());
      if (OBJ.fase) params.set('fase', OBJ.fase);
      if (OBJ.agrupar) params.set('agrupar', '1');
    }
  }
  try {
    const result = await getJson(`/api/objetos?${params}`);
    if (sel === project && !all && kind === tab) objetosData[project] = result;
    return result;
  } catch (err) {
    if (sel === project) delete objetosData[project];
    if (sel === project && !all) toast(err.message, 'bad');
    throw err;
  }
}
async function loadDesign({ all = false } = {}) {
  if (!sel) return;
  const project = sel, phase = designPhase[project] || 'auto';
  try {
    const params = new URLSearchParams({ project, fase: phase, limite: '50' });
    if (all) params.set('all', '1');
    else for (const [key, page] of Object.entries(designPages[project] || {})) params.set(`p_${key}`, String(page));
    const result = await getJson(`/api/design?${params}`);
    if (phase === (designPhase[project] || 'auto')) {
      if (!all) {
        designData[project] = result;
        for (const [key, page] of Object.entries(result.paginacion || {})) {
          designPages[project] ||= {};
          designPages[project][key] = page.page;
        }
      }
    }
    return result;
  } catch (err) {
    if (phase === (designPhase[project] || 'auto')) {
      delete designData[project];
      if (sel === project && !all) toast(err.message, 'bad');
    }
    if (all) throw err;
  }
}

async function load() {
  const btn = $('refresh'); btn.disabled = true; btn.classList.add('spin');
  try {
    names = await getJson('/api/projects');
    if (!names.includes(sel)) sel = names.includes(store.get('proj')) ? store.get('proj') : names[0] || '';
    render();                                               // esqueletos enseguida; lo lento (git) llega después
    const project = sel;
    const includeGit = tab === 'desarrollo' ? '' : '&git=0';
    const statusLoad = project ? getJson(`/api/status?project=${encodeURIComponent(project)}${includeGit}`).then(result => {
      if (sel !== project) return;
      const firma = JSON.stringify(result), igual = firma === statusFirma[project] && data[project];
      statusFirma[project] = firma;
      data[project] = result;
      $('stamp').textContent = 'Actualizado a las ' + new Date().toLocaleTimeString('es-ES');
      $('live').classList.remove('off');
      if (!igual) render();                                 // sin cambios en el estado no se repinta
    }) : Promise.resolve();
    const objectsLoad = project && (tab === 'specs' || tab === 'tareas') ? loadObjetos() : Promise.resolve();
    await Promise.all([statusLoad, objectsLoad]);
    if (sel === project && (tab === 'specs' || tab === 'tareas')) { render(); abrirPendiente(); }
    if (sel &&     ['desarrollo', 'diseno', 'estado'].includes(tab)) {
      const project = sel;
          void Promise.all([loadEstado(project), tab === 'estado' ? 0 : loadCuota(project)]).then(() => { if (sel === project) render(); });
    }
    if (sel && tab === 'diseno') { await loadDesign(); render(); }
    // los avisos del menú de Diseño y Estado necesitan sus datos aunque no se haya visitado la pestaña
    if (sel && tab !== 'diseno' && !designData[sel]) { const p = sel; void loadDesign().then(() => { if (sel === p) renderNav(); }); }
    if (sel && !estadoData[sel] && !['desarrollo', 'estado', 'diseno'].includes(tab)) { const p = sel; void loadEstado(p).then(() => { if (sel === p) renderNav(); }); }
  } catch (err) {
    console.error(err);
    $('stamp').textContent = /Failed to fetch|NetworkError|Load failed/i.test(String(err)) ? 'Sin conexión con el panel' : 'Error al pintar el panel (ver consola)';
    $('live').classList.add('off');
  }
  btn.disabled = false; btn.classList.remove('spin');
  poll.tocar('load');
}
const statusFirma = {};
// Con la pestaña oculta se detiene el refresco de 5 s; al volver se recarga una vez
document.addEventListener('visibilitychange', () => { if (!document.hidden && hayEnMarcha()) load(); });

function setHash() { history.replaceState(null, '', sel ? `#${encodeURIComponent(sel)}/${tab}${fichaId ? '/' + fichaId : ''}` : location.pathname); }

$('proj').addEventListener('change', e => {
  sel = e.target.value; store.set('proj', sel); setHash(); hideTip(); render();
  load();
  if (tab === 'diseno') loadDesign().then(render);
});
$('detail').addEventListener('keydown', e => {
  if ((e.key === 'Enter' || e.key === ' ') && e.target.matches('[data-go][tabindex]') && !e.target.matches('button,a')) { e.preventDefault(); e.target.click(); }
});
$('detail').addEventListener('click', e => {
  const sg = e.target.closest('[data-stage-go]');
  if (sg) { focoEtapa(sg.dataset.stageGo); return; }
  const dd = e.target.closest('[data-doc]');
  const go = e.target.closest('[data-go]');
  if (go) {
    e.preventDefault();
    const d = go.dataset;
    if (d.go === 'scroll') { const el = document.getElementById(d.to); if (el) { el.scrollIntoView({ behavior: 'smooth', block: 'center' }); el.classList.add('flash'); setTimeout(() => el.classList.remove('flash'), 1600); } return; }
    const dest = destino(d);
    if (!dest) return;
    OBJ.fase = dest.fase; OBJ.q = ''; if (dest.go in FILTROS) { OBJ.filtro[dest.go] = dest.filtro; OBJ.pagina[dest.go] = 1; }
    if (dest.id) fichaPendiente = dest.id;
    if (dest.go === tab) {
      if (tab === 'specs' || tab === 'tareas') loadObjetos().then(() => { render(); abrirPendiente(); });
      else { render(); abrirPendiente(); }
    } else irA(dest.go);
    return;
  }
  if (dd) { openDocs(sel, dd.dataset.doc); return; }
  const wk = e.target.closest('[data-wiki]');
  if (wk) { openWiki(sel, wk.dataset.wiki); return; }
  const t = e.target.closest('[data-tab]');
  if (!t || t.dataset.tab === tab) return;
  tab = t.dataset.tab; store.set('tab', tab); setHash(); hideTip(); render();
  if (tab === 'diseno') loadDesign().then(render);
  if (tab === 'estado') loadEstado().then(render);
});
// Avisos del menú lateral: { vista: { n, nivel, texto } }; se borran solos cuando desaparece su causa
let avCache = { k: [], v: {} };
function avisosNav() {
  const k = [data[sel], designData[sel], estadoData[sel]];
  if (k.every((x, i) => x === avCache.k[i])) return avCache.v;
  avCache = { k, v: calcAvisos() };
  return avCache.v;
}
// Flechas izquierda/derecha entre pestañas de las barras de vista (Etapas/Backlog, Motor)
document.addEventListener('keydown', e => {
  if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return;
  const t = e.target.closest?.('.dview [role="tab"]');
  if (!t) return;
  const tabs = [...t.parentElement.querySelectorAll('[role="tab"]')], i = tabs.indexOf(t);
  const n = tabs[(i + (e.key === 'ArrowRight' ? 1 : tabs.length - 1)) % tabs.length];
  e.preventDefault(); n.click(); requestAnimationFrame(() => (document.querySelector(`.dview [role="tab"][aria-selected="true"]`) || n).focus());
});
function calcAvisos() {
  const out = {}, d = data[sel], dd = designData[sel], put = (k, partes) => { const p = partes.filter(x => x[0] > 0); if (p.length) out[k] = { n: p.reduce((a, x) => a + x[0], 0), nivel: p.some(x => x[2]) ? 'bad' : 'warn', texto: p.map(x => x[1]).join(' · ') }; };
  if (d && !d.error) {
    const s = summary(d), nb = (d.bloqueos || []).length, cola = !s.run && !s.paused ? (d.pendientes || []).length : 0;
    put('desarrollo', [[s.paused ? 1 : 0, `${d.state?.id || 'Una tarea'} pausada`, true], [nb, `${nb} bloqueo(s)`, true], [cola, `${cola} tarea(s) en cola con el motor parado`, false]]);
  }
  if (dd) {
    const borr = (dd.docs?.specs || []).filter(x => !x.factory && !x.aprobada).length;
    put('diseno', [[dd.docs?.dudas || 0, `${dd.docs?.dudas || 0} duda(s) por resolver`, false], [borr, `${borr} spec(s) en Borrador`, false], [dd.handoffTotal ?? dd.handoff?.length ?? 0, `${dd.handoffTotal ?? dd.handoff?.length ?? 0} tarea(s) sin enviar`, false]]);
  }
  const fs = estadoData[sel]?.comparativa?.fases || [];
  put('estado', [[fs.filter(f => f.nivel === 'bad' || f.vencida).length, 'fase(s) con desvío grande o vencida(s)', true]]);
  return out;
}
// Barra lateral: secciones, contadores y ocultar/mostrar
function renderNav() {
  const av = avisosNav();
  const o = objetosData[sel], n = {
    specs: o?.paginacion?.baseTotal ?? o?.specs.length,
    tareas: o?.paginacion?.baseTotal != null ? o.paginacion.baseTotal - (o.paginacion.filtros?.Descartada || 0) : o?.tareas.filter(t => !t.descartada).length,
  };
  const aviso = k => av[k] ? `<span class="nav-aviso ${av[k].nivel}" role="img" aria-label="${E(av[k].texto)}" title="${E(av[k].texto)}">⚠ ${av[k].n}</span>` : '';
  const herr = `<div class="ng">Herramientas</div><a href="#" data-consola title="${consolaAbierta() ? 'Cierra' : 'Abre'} la consola flotante (vuelve a pulsar para recogerla)" aria-pressed="${consolaAbierta()}"${consolaAbierta() ? ' aria-current="true"' : ''}><span class="ic" aria-hidden="true">›_</span><span class="lb">Consola</span><span class="nn" aria-hidden="true">${consolaAbierta() ? '▾' : '▴'}</span></a>`;
  $('nav').innerHTML = NAV.map(([grupo, items]) => `<div class="ng">${grupo}</div>${items.map(([k, ic, l]) => `<a href="#${E(sel)}/${k}" data-tab="${k}" title="${l}${av[k] ? ' · ' + E(av[k].texto) : ''}"${tab === k ? ' aria-current="page"' : ''}><span class="ic" aria-hidden="true">${ic}</span><span class="lb">${l}</span>${aviso(k)}${n[k] != null ? `<span class="nn">${n[k]}</span>` : ''}</a>`).join('')}`).join('') + herr;
}
function abrirPendiente() {
  if (!fichaPendiente) return;
  const id = fichaPendiente; fichaPendiente = '';
  openFicha(tipoDeFicha(id), id);
}
function irA(k) {
  if (!TABS.includes(k) || k === tab) return;
  tab = k; store.set('tab', tab); setHash(); hideTip(); render();
  if (tab === 'diseno') loadDesign().then(render);
  if (tab === 'estado') loadEstado().then(render);
  if (tab === 'provconfig') loadConfig(sel).then(render);
  if (tab === 'desarrollo' || tab === 'diseno') Promise.all([loadEstado(), loadCuota(sel)]).then(render);
  if (tab === 'specs' || tab === 'tareas') loadObjetos().then(() => { render(); abrirPendiente(); });
}
$('nav').addEventListener('click', e => { const a = e.target.closest('[data-tab]'); if (a) { e.preventDefault(); irA(a.dataset.tab); } });
function toggleSide(force) { const c = force ?? !$('app').classList.contains('collapsed'); $('app').classList.toggle('collapsed', c); store.set('side', c ? '1' : '0'); $('collapse').setAttribute('aria-label', c ? 'Mostrar barra lateral' : 'Ocultar barra lateral'); }
$('collapse').addEventListener('click', () => toggleSide());
document.addEventListener('keydown', e => { if (e.key === '[' && !['INPUT', 'SELECT', 'TEXTAREA'].includes(document.activeElement.tagName)) toggleSide(); });
if (store.get('side') === '1') toggleSide(true);
// «Restaurar todas»: devuelve todas las tareas descartadas del proyecto (las de la cola vuelven a la cola; las del TEC, a «Enviar a Desarrollo»)
async function restaurarTodas() {
  const project = sel, phase = OBJ.fase;
  try {
    const o = await loadObjetos({ all: true });
    if (sel !== project || OBJ.fase !== phase) return;
    const ids = (o?.tareas || []).filter(inPhase).filter(t => t.descartada).map(t => t.id);
    if (!ids.length) return;
    if (ids.length === 1 && !confirm('¿Restaurar la tarea descartada? Si estaba en la cola vuelve a la cola; si era del TEC vuelve a ofrecerse en «Enviar a Desarrollo».')) return;
    const r = await postConPlan('/api/tareas/restaurar', 'restaurar', { project, ids });
    if (!r) return;
    toast(`${r.restauradas.length} restaurada(s)${r.omitidas.length ? ` · ${r.omitidas.length} omitida(s)` : ''}`);
    OBJ.filtro.tareas = 'todas';
    await Promise.all([loadObjetos(), loadEstado()]); render();
  } catch (e) { toast(e.message, 'bad'); }
}
// «Devolver todas al backlog»: saca de la cola las tareas del TEC que aún no se han ejecutado (vuelven a «Sin enviar»)
async function devolverTodas() {
  const project = sel, phase = OBJ.fase;
  try {
    const o = await loadObjetos({ all: true });
    if (sel !== project || OBJ.fase !== phase) return;
    const ids = (o?.tareas || []).filter(inPhase).filter(t => t.etapa === 'En cola' && t.origen === 'TEC' && !t.vuelta).map(t => t.id);
    if (!ids.length) return;
    if (ids.length === 1 && !confirm('¿Devolver la tarea al backlog? Sale de la cola y vuelve a «Sin enviar»; podrás enviarla más adelante desde Diseño → Enviar a Desarrollo.')) return;
    const r = await postConPlan('/api/tareas/devolver', 'devolver', { project, ids });
    if (!r) return;
    toast(`${r.devueltas.length} devuelta(s) al backlog${r.omitidas.length ? ` · ${r.omitidas.length} omitida(s)` : ''}`);
    OBJ.filtro.tareas = 'todas';
    await Promise.all([loadObjetos(), loadEstado()]); render();
  } catch (e) { toast(e.message, 'bad'); }
}
// «Poner en espera todas» / «Reanudar todas»: la tarea sigue en la cola pero la factory no la coge mientras esté en espera
async function masiva(accion) {
  const project = sel, phase = OBJ.fase;
  const etapa = accion === 'pausar' ? (OBJ.filtro.tareas === 'Sin enviar' ? 'Sin enviar' : 'En cola') : 'En espera';
  try {
    const o = await loadObjetos({ all: true });
    if (sel !== project || OBJ.fase !== phase) return;
    const ids = (o?.tareas || []).filter(inPhase).filter(t => t.etapa === etapa && !t.vuelta).map(t => t.id);
    if (!ids.length) return;
    const motivo = accion === 'pausar' ? (prompt(`Poner ${ids.length} tarea(s) en espera. Motivo (opcional):`, '') ?? null) : '';
    if (motivo === null) return;
    const r = await postConPlan(`/api/tareas/${accion}`, accion, { project, ids, motivo });
    if (!r) return;
    toast(`${(r.enEspera || r.reanudadas).length} ${accion === 'pausar' ? 'en espera' : 'reanudada(s)'}${r.omitidas.length ? ` · ${r.omitidas.length} omitida(s)` : ''}`);
    OBJ.filtro.tareas = 'todas';
    await Promise.all([loadObjetos(), loadEstado(), load()]); render();
  } catch (e) { toast(e.message, 'bad'); }
}
bindObjetos($('detail'), () => tab, async () => { try { await loadObjetos(); render(); } catch { /* el helper ya notifica */ } }, (k, id) => openFicha(k, id), restaurarTodas, devolverTodas, masiva);
// Todo documento (data-md, «Editar» del wiki, notas nuevas) se abre en la vista Documentos, en su pestaña y en su línea
async function abrirEnDocumentos(project, ruta, linea) {
  if (fichaAbierta()) closeFicha();
  if ($('drawer')?.classList.contains('on')) closePanel();
  salirFoco();
  if (project && project !== sel && names.includes(project)) { sel = project; store.set('proj', sel); }
  if (tab !== 'documentos') irA('documentos'); else render();
  await abrirDocumento(ruta, linea, sel);
}
bindEditor(() => sel, abrirEnDocumentos);
bindDocumentos($('detail'));
bindFicha(() => sel,  id => { fichaId = id; setHash(); }, (file, nota) => prepararPrompt(file, nota), async () => { await Promise.all([loadObjetos(), loadEstado()]); render(); });
bindPlegables($('detail'), () => `${sel}:${tab}`);
bindConfig($('detail'), () => sel, () => { document.activeElement?.blur?.(); render(); });
// Mientras algo corre se refresca cada 5 s; y si alguien lanza la factory (desde la consola, run.ps1 a mano o un hueco entre refrescos)
// se detecta aquí con una consulta ligera, para que las ruedas y la barra de actividad empiecen a moverse sin recargar la página.
const hayEnMarcha = () => Object.values(data).some(x => x && x.state && !['pausada', 'interrumpida'].includes(x.state.status));
async function vigilar() {
  if (watchBusy || document.hidden || !sel || hayEnMarcha()) return;
  watchBusy = true;
  try {
    const project = sel;
    const s = await getJson(`/api/watch?project=${encodeURIComponent(project)}`);
    if (project !== sel) return;
    if (watchProject !== project) { watchProject = project; watchSignature = s.signature; return; }
    if (watchSignature && s.signature !== watchSignature) {
      watchSignature = s.signature;
      await load();
    } else watchSignature = s.signature;
  } catch { /* sin conexión: el indicador de arriba ya lo dice en el siguiente refresco */ }
  finally { watchBusy = false; }
}
poll.registrar('load', 5000, () => hayEnMarcha(), () => load());
poll.registrar('vigilar', 8000, () => !!sel && !hayEnMarcha(), vigilar);
bindConsola($('codock'), () => sel, () => load(), () => renderNav(), () => load());
$('nav').addEventListener('click', e => { if (e.target.closest('[data-consola]')) { e.preventDefault(); toggleConsola(); } });
bindDesign($('detail'), () => ({
  project: sel, d: designData[sel], estado: estadoData[sel],
  refresh: async () => { await load(); },
  setPage: async (key, page) => {
    designPages[sel] ||= {};
    designPages[sel][key] = page;
    await loadDesign(); render();
  },
  loadFull: async () => {
    const project = sel, phase = designPhase[project] || 'auto';
    const result = await loadDesign({ all: true });
    if (sel !== project || phase !== (designPhase[project] || 'auto')) throw new Error('Cambió el proyecto o la fase mientras cargaba Diseño');
    return { project, d: result, estado: estadoData[project], refresh: async () => { await load(); } };
  },
}));
// Etapa del tren de Diseño ↔ su tarjeta (modo foco); el segundo clic abre su contenido
async function abrirEtapa(key) {
  const act = STAGE_OPEN[key];
  if (act === 'wiki') return openWiki(sel);
  if (act === 'handoff' && !designData[sel]?.handoffTotal) return irA('tareas');
  if (!act) return;
  const project = sel, phase = designPhase[project] || 'auto';
  let d = designData[project];
  if (act === 'handoff' || act === 'new:tarea') {
    try { d = await loadDesign({ all: true }); }
    catch (err) { toast(err.message, 'bad'); return; }
    if (sel !== project || phase !== (designPhase[project] || 'auto')) return;
  }
  openDialog(act, { project, d, estado: estadoData[project], refresh: async () => { await load(); } });
}
function focoEtapa(key) {
  if (tab !== 'diseno' || !designData[sel]) return;
  if (key === 'backlog') { salirFoco(); setDesignView('backlog'); render(); return; }
  if (getDesignView() === 'backlog') { setDesignView('etapas'); render(); }
  enfocarEtapa($('detail'), key, getAssembly(`${sel}:diseno`, DESIGN_STAGES), abrirEtapa);
}
$('detail').addEventListener('design-view', () => { salirFoco(); render(); });
function irEtapa(key) {
  if (key === 'backlog') setDesignView('backlog');
  if (tab !== 'diseno') irA('diseno'); else render();
}
$('detail').addEventListener('stage-select', e => { if (e.detail.key) focoEtapa(e.detail.key); });
document.addEventListener('keydown', e => { if (e.key === 'Escape' && focoActivo()) salirFoco(); });
document.addEventListener('click', e => { if (focoActivo() && !e.target.closest?.('.dcard.focus-on,.st,[data-stage-go],dialog,#drawer,#tip')) salirFoco(); });
$('detail').addEventListener('change', async e => {
  if (e.target.id !== 'design-phase') return;
  designPhase[sel] = e.target.value;
  delete designPages[sel];
  await loadDesign(); render();
  $('design-phase')?.focus();
});
$('refresh').addEventListener('click', load);
$('guide').addEventListener('click', () => openGuide('uso'));
$('quitproj').addEventListener('click', () => {
  if (!sel) return toast('No hay ningún proyecto seleccionado', 'warn');
  openQuitar(sel, async () => { delete data[sel]; delete designData[sel]; delete estadoData[sel]; delete objetosData[sel]; sel = ''; store.set('proj', ''); setHash(); await load(); });
});
$('newproj').addEventListener('click', () => openNuevo(async nombre => { sel = nombre; store.set('proj', sel); tab = 'desarrollo'; setHash(); await load(); }));
$('theme').addEventListener('click', cycleTheme);
// Menú «Más»: Tema, Nuevo proyecto y Guía
{
  const more = $('more'), pop = $('pop'), abre = o => { pop.classList.toggle('open', o); more.setAttribute('aria-expanded', String(o)); };
  more.addEventListener('click', e => { e.stopPropagation(); abre(!pop.classList.contains('open')); });
  document.addEventListener('click', e => { if (!e.target.closest('#theme')) abre(false); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && pop.classList.contains('open')) { abre(false); more.focus(); } });
}
applyTheme(); watchTheme();
{
  const button = $('recover-mutation');
  getJson('/api/health').then(health => { button.hidden = health.engine !== 'py-experimental'; })
    .catch(error => toast(`No se pudo identificar el motor para recuperar acciones: ${error.message}`, 'err'));
  button.addEventListener('click', async () => {
    button.disabled = true;
    try {
      if (await recuperarMutacion(sel)) { toast('Acción recuperada'); await load(); }
    } catch (error) { toast(error.message, 'err'); }
    finally { button.disabled = false; }
  });
}
{
  const a = $('obsvault');
  window.addEventListener('hashchange', () => {}, { passive: true });
  window.setObsidianVault = v => { a.hidden = !v; if (v) a.href = `obsidian://open?path=${encodeURIComponent(v)}`; };
}
bindTutorial({
  vista: () => tab,
  irA: k => irA(k),
  irEtapa: k => irEtapa(k),
  proyecto: () => sel,
  recargar: () => load(),
  async seleccionar(nombre, { sinDemo = false } = {}) {
    names = await getJson('/api/projects');
    const ok = n => n && names.includes(n) && !(sinDemo && n === 'demo');
    sel = ok(nombre) ? nombre : names.find(n => ok(n)) || '';
    store.set('proj', sel); fichaId = ''; setHash(); hideTip();
    await load();
  },
});
load();
