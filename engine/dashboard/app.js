// Dashboard de la Software Factory: proyectos, pestañas Diseño / Desarrollo, línea de montaje y guía.
import { $, E, chip, ring, getJson, store } from './ui.js';
import { DEV_STAGES, DESIGN_STAGES } from './stages.js';
import { getAssembly, hideTip } from './assembly.js';
import { designHTML, designStates, designDetails, designNextIndex, bindDesign } from './design.js';
import { openGuide } from './guide.js';
import { phaseModel, stripHTML, estadoHTML } from './estado.js';

let names = [], data = {}, designData = {}, estadoData = {}, timer = null;
const [h0, h1] = location.hash.slice(1).split('/');
let sel = decodeURIComponent(h0 || '');
const TABS = ['diseno', 'desarrollo', 'estado'];
let tab = TABS.includes(h1) ? h1 : TABS.includes(store.get('tab')) ? store.get('tab') : 'desarrollo';

const IDX = { spec: 0, build: 1, review: 2, gate: 3, finish: 4 };

function summary(d) {
  const run = !!d.state, hechas = d.hechas.length, pend = d.pendientes.length;
  const total = hechas + pend + (run ? 1 : 0);
  const pct = total ? hechas / total * 100 : 0;
  const bloq = d.bloqueos.length + d.bloqueadas.length;
  const paused = run && ['pausada', 'interrumpida'].includes(d.state.status);
  const motivo = paused ? d.state.status + (d.state.pauseReason ? ' · ' + d.state.pauseReason : '') : '';
  const estado = paused ? [motivo, 'warn'] : bloq ? ['bloqueada', 'warn'] : run ? ['en curso', 'wip'] : pend ? ['en cola', ''] : ['al día', 'ok'];
  return { run, paused, motivo, hechas, pend, pct, bloq, estado, cls: paused || bloq ? 'ring-warn' : run ? 'ring-wip' : pct === 100 ? 'ring-ok' : 'ring-wip' };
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
  det[cur] = paused ? `${s.status}${s.pauseReason ? ' · ' + s.pauseReason : ''}: resuelve el motivo y relanza run.ps1` : `Tarea ${s.id}${s.round ? ' · vuelta ' + s.round : ''}`;
  if (s.nextStage === 'build' && s.round >= 1 && last?.agent !== 'builder') {
    const fallos = last?.agent === 'reviewer' && last.resultado.some(r => /FALLOS/.test(r));
    const k = fallos ? 2 : 3;
    st[k] = 'bad'; det[k] = fallos ? `El reviewer pidió cambios (vuelta ${s.round})` : `Los tests fallaron (vuelta ${s.round})`;
  }
  if (s.specSource === 'diseño') { st[0] = 'ok'; det[0] = 'Spec aprobada en Diseño: no hace falta spec_writer'; }
  return { st, det, pkg: cur };
}

function projectCards() {
  return names.map(n => {
    const d = data[n]; if (!d || d.error) return '';
    const s = summary(d);
    return `<a class="card project ${n === sel ? 'sel' : ''}" data-n="${E(n)}" tabindex="0" role="button"><div class="project-top">${ring(s.pct, 48, s.cls)}
      <div class="main"><div class="h3">${E(n)}</div><div class="muted small">${s.run ? `Tarea ${E(d.state.id)}${s.paused ? ' · ' + E(s.motivo) : ' en curso'}` : 'Sin tarea en curso'}</div></div></div>
      <div class="chips">${chip(s.estado[0], s.estado[1])}${chip(s.hechas + ' hechas')}${chip(s.pend + ' pendientes')}</div></a>`;
  }).join('');
}

function devHTML(d, s) {
  const tags = a => a.map(x => chip(x.replace(/\.md$/, ''))).join('') || '<span class="muted small">—</span>';
  return `<div id="asm-slot"></div>
    <div class="grid kpi-row">
      <div class="card"><div class="label">Tareas hechas</div><div class="kpi">${s.hechas}</div></div>
      <div class="card"><div class="label">En cola</div><div class="kpi">${s.pend}</div></div>
      <div class="card"><div class="label">Vuelta de build</div><div class="kpi">${s.run ? d.state.round : '—'}</div></div>
      <div class="card"><div class="label">Ramas factory/*</div><div class="kpi">${d.ramas.length}</div></div></div>
    ${s.paused ? `<div class="card alert"><div class="label">Tarea pausada</div><div>${E(s.motivo)}: resuelve el motivo (cuota, <code>claude login</code>…) y vuelve a lanzar <code>run.ps1</code>; reanuda donde se quedó.</div></div>` : ''}
    ${d.bloqueos.length ? `<div class="card alert"><div class="label">Bloqueos</div><ul class="list">${d.bloqueos.map(b => `<li><span class="dot warn"></span><div class="main">${E(b)}<div class="sub">Ver <code>vault/revisar/</code></div></div></li>`).join('')}</ul></div>` : ''}
    <div class="label-out">Seguimiento</div><div class="grid wide">
      <div class="card"><div class="label">Pasos ejecutados · ${d.steps.length}</div><ul class="list">${d.steps.slice().reverse().map(x =>
        `<li><span class="dot ${x.resultado.some(r => /FALLOS|BLOQUEAD/.test(r)) ? 'bad' : 'ok'}"></span><div class="main"><details><summary><b>${E(x.agent)}</b> <span class="muted small">${x.hora}</span>` +
        `<div class="chips" style="margin-top:4px">${x.resultado.map(r => chip(r.length > 60 ? r.slice(0, 60) + '…' : r, /FALLOS|BLOQUEAD/.test(r) ? 'bad' : '')).join('')}</div></summary><pre>${E(x.salida)}</pre></details></div></li>`).join('') || '<li><div class="muted small">Aún no hay pasos.</div></li>'}</ul></div>
      <div class="card"><div class="label">Cola</div><div class="small muted">Pendientes</div>${tags(d.pendientes)}<div class="small muted" style="margin-top:10px">Hechas</div>${tags(d.hechas)}${d.bloqueadas.length ? `<div class="small muted" style="margin-top:10px">Bloqueadas (revisar a mano)</div>${tags(d.bloqueadas)}` : ''}</div>
      <div class="card"><div class="label">Ramas y commits (target)</div>${d.ramas.map(r => chip(r.trim(), 'wip')).join('')}<pre>${E(d.commits.join('\n') || 'Sin commits')}</pre></div>
      <div class="card"><div class="label">Bitácora</div><pre>${E(d.bitacora + '\n' + d.log)}</pre></div></div>`;
}

function render() {
  $('projects').innerHTML = projectCards();
  $('eyebrow').textContent = `${names.length} proyecto${names.length === 1 ? '' : 's'} · Software Factory`;
  const d = data[sel], det = $('detail');
  $('hint').style.display = d ? 'none' : '';
  det.classList.toggle('on', !!d);
  if (!d || d.error) { det.innerHTML = ''; return; }
  const s = summary(d);
  const sub = s.run ? `Tarea ${E(d.state.id)} · riesgo declarado ${E(d.state.declaredRisk)}${s.paused ? ' · ' + E(s.motivo) + ': resuelve el motivo y relanza run.ps1' : ''}` : 'Sin tarea en curso';
  const tabs = `<div class="tabs" role="tablist" aria-label="Fase del proyecto">
    <button class="tab" role="tab" data-tab="diseno" aria-selected="${tab === 'diseno'}" type="button">Diseño</button>
    <button class="tab" role="tab" data-tab="desarrollo" aria-selected="${tab === 'desarrollo'}" type="button">Desarrollo</button>
    <button class="tab" role="tab" data-tab="estado" aria-selected="${tab === 'estado'}" type="button">Estado</button></div>`;
  const body = tab === 'diseno'
    ? `<div id="asm-slot"></div><div id="design-body">${designData[sel] ? designHTML(designData[sel]) : '<div class="muted">Cargando el diseño…</div>'}</div>`
    : tab === 'estado'
      ? (estadoData[sel] ? estadoHTML(estadoData[sel]) : '<div class="muted">Calculando el estado…</div>')
      : devHTML(d, s);
  const strip = estadoData[sel] && tab !== 'estado' ? stripHTML(estadoData[sel]) : '';
  det.innerHTML = `<div class="section-head"><div class="eyebrow">Proyecto</div><div class="h1">${E(sel)}</div><div class="muted">${sub}</div></div>${strip}${tabs}${body}`;
  const slot = $('asm-slot');
  if (!slot) return;
  if (tab === 'diseno') {
    const dd = designData[sel];
    const a = getAssembly(`${sel}:diseno`, DESIGN_STAGES);
    if (dd) {
      const st = designStates(dd);
      a.update(st, designDetails(dd), { next: designNextIndex(dd), pkg: designNextIndex(dd) });
    } else a.update([], []);
    slot.replaceWith(a.el);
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

async function loadEstado() {
  if (!sel) return;
  try { estadoData[sel] = await getJson(`/api/estado?project=${encodeURIComponent(sel)}`); } catch { delete estadoData[sel]; }
}

async function loadDesign() {
  if (!sel) return;
  try { designData[sel] = await getJson(`/api/design?project=${encodeURIComponent(sel)}`); } catch { delete designData[sel]; }
}

async function load() {
  const btn = $('refresh'); btn.disabled = true; btn.classList.add('spin');
  try {
    names = await getJson('/api/projects');
    await Promise.all(names.map(async n => { data[n] = await getJson(`/api/status?project=${encodeURIComponent(n)}`); }));
    if (sel) await loadEstado();
    if (sel && tab === 'diseno') await loadDesign();
    $('stamp').textContent = 'Actualizado a las ' + new Date().toLocaleTimeString('es-ES');
    render();
  } catch { $('stamp').textContent = 'Sin conexión con el servidor del dashboard'; }
  btn.disabled = false; btn.classList.remove('spin');
  clearTimeout(timer);
  if (Object.values(data).some(x => x && x.state && !['pausada', 'interrumpida'].includes(x.state.status))) timer = setTimeout(load, 5000);
}

function setHash() { history.replaceState(null, '', sel ? `#${encodeURIComponent(sel)}/${tab}` : location.pathname); }

function pick(n) { sel = sel === n ? '' : n; setHash(); hideTip(); if (sel) { loadEstado().then(render); if (tab === 'diseno') loadDesign().then(render); } render(); }

$('projects').addEventListener('click', e => { const c = e.target.closest('a.project'); if (c) pick(c.dataset.n); });
$('projects').addEventListener('keydown', e => { const c = e.target.closest('a.project'); if (c && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); pick(c.dataset.n); } });
$('detail').addEventListener('click', e => {
  const t = e.target.closest('[data-tab]');
  if (!t || t.dataset.tab === tab) return;
  tab = t.dataset.tab; store.set('tab', tab); setHash(); hideTip(); render();
  if (tab === 'diseno') loadDesign().then(render);
  if (tab === 'estado') loadEstado().then(render);
});
bindDesign($('detail'), () => ({ project: sel, d: designData[sel], estado: estadoData[sel], refresh: async () => { await load(); } }));
$('refresh').addEventListener('click', load);
$('guide').addEventListener('click', () => openGuide('uso'));
load();
