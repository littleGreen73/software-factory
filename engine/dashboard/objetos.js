// Vistas por OBJETO (Specs y Tareas): tablas con filtros, búsqueda y agrupación por fase. Cada fila lleva su estado en el proceso (vía de chevrones).
import { E, chip, formatCostUSD } from './ui.js';

export const OBJ = { filtro: { specs: 'todas', tareas: 'todas' }, agrupar: false, q: '', fase: '', pagina: { specs: 1, tareas: 1 } };
export const POR_PAGINA = 50;
// Página visible (1..n) de una lista ya filtrada; corrige la página si la lista encoge
export function paginar(items, pagina, por = POR_PAGINA) {
  const paginas = Math.max(1, Math.ceil(items.length / por)), p = Math.min(Math.max(1, pagina | 0 || 1), paginas);
  return { items: items.slice((p - 1) * por, p * por), pagina: p, paginas, desde: items.length ? (p - 1) * por + 1 : 0, hasta: Math.min(p * por, items.length), total: items.length };
}
export const inPhase = it => !OBJ.fase || (it.fase || 'SIN-FASE') === OBJ.fase;
const EN_CURSO = ['Spec', 'Build', 'Review', 'Tests', 'Cierre'];
const CLS = { Hecha: 'ok', Implementada: 'ok', Aprobada: 'ok', Spec: 'wip', Build: 'wip', Review: 'wip', Tests: 'wip', Cierre: 'wip', 'En desarrollo': 'wip', 'En cola': '', 'Sin enviar': '', Borrador: 'warn', Bloqueada: 'bad', Descartada: '', 'En espera': 'warn' };
const chipEtapa = (t) => chip(t.pausada ? `${t.etapa} · pausada` : t.etapa, t.pausada ? 'warn' : CLS[t.etapa] || '');
const coste = (c, unknown = 0) => formatCostUSD(c, unknown);
const prog = (a, b) => `<div class="prog"><i><b style="width:${b ? Math.round(100 * a / b) : 0}%"></b></i><span class="small">${a}/${b}</span></div>`;
const riesgo = r => (r === 'alto' ? chip('riesgo alto', 'warn') : r ? chip('bajo') : '<span class="muted small">—</span>');

// Vía de la tarea: En cola ▸ Spec ▸ Build ▸ Review ▸ Tests ▸ Cierre ▸ Hecha (un chevrón por etapa)
export function idxTarea(t, path) {
  if (t.etapa === 'En espera') return 0;
  if (t.etapa === 'Hecha') return path.length - 1;
  if (t.etapa === 'Bloqueada') return Math.max(2, path.indexOf('Review'));
  const i = path.indexOf(t.etapa);
  return i < 0 ? -1 : i;
}
export function miniVia(t, path) {
  const i = idxTarea(t, path), mal = t.etapa === 'Bloqueada', hecha = t.etapa === 'Hecha', esp = t.etapa === 'En espera';
  return `<span class="mr" title="${E(t.etapa)}">${path.map((_, k) => `<i class="${i < 0 ? '' : esp && k === i ? 'w' : mal && k === i ? 'b' : k < i || hecha ? 'd' : k === i ? 'c' : ''}"></i>`).join('')}</span>`;
}

const grupos = (items, fases) => {
  const orden = fases.map(f => f.codigo);
  const m = new Map();
  for (const it of items) { const k = it.fase || ''; if (!m.has(k)) m.set(k, []); m.get(k).push(it); }
  const nombre = k => (k ? (fases.find(f => f.codigo === k)?.nombre || k) : 'Sin fase asignada');
  return [...m.entries()].sort((a, b) => (a[0] ? orden.indexOf(a[0]) : 99) - (b[0] ? orden.indexOf(b[0]) : 99)).map(([k, v]) => ({ nombre: nombre(k), items: v }));
};

function filtros(kind, items, serverCounts) {
  const opts = kind === 'specs'
    ? [['todas', 'Todas', () => true], ['Borrador', 'Borrador', s => s.etapa === 'Borrador'], ['Aprobada', 'Aprobada', s => s.etapa === 'Aprobada'], ['En cola', 'En cola', s => s.etapa === 'En cola'], ['En desarrollo', 'En desarrollo', s => s.etapa === 'En desarrollo'], ['Implementada', 'Implementada', s => s.etapa === 'Implementada']]
    : [['todas', 'Todas', t => t.etapa !== 'Descartada'], ['Sin enviar', 'Sin enviar', t => t.etapa === 'Sin enviar'], ['En cola', 'En cola', t => t.etapa === 'En cola'], ['En espera', 'En espera', t => t.etapa === 'En espera'], ['En curso', 'En curso', t => EN_CURSO.includes(t.etapa)], ['Bloqueada', 'Bloqueada', t => t.etapa === 'Bloqueada'], ['Hecha', 'Hecha', t => t.etapa === 'Hecha'], ['Descartada', 'Descartadas', t => t.etapa === 'Descartada']];
  return opts.map(([k, l, fn]) => ({ k, l, fn, n: serverCounts?.[k] ?? items.filter(fn).length }));
}

function filaSpec(s) {
  return `<tr data-obj="spec:${E(s.id)}" tabindex="0"><td><span class="id">${E(s.id)}</span></td><td class="t" title="${E(s.titulo)}">${E(s.titulo)}${s.autogenerada ? ` ${chip('de la factory')}` : ''}</td><td>${E(s.fase || '—')}</td><td>${E(s.rf.join(', ') || '—')}</td><td>${chip(s.etapa, CLS[s.etapa] || '')}</td><td>${s.tareas.total ? prog(s.tareas.hechas, s.tareas.total) : '<span class="muted small">sin tareas</span>'}</td><td>${coste(s.costeUSD, s.sinCosteUSD)}</td></tr>`;
}
function filaTarea(t, path) {
  return `<tr data-obj="task:${E(t.id)}" tabindex="0"><td><span class="id">${E(t.id)}</span></td><td class="t" title="${E(t.titulo)}">${E(t.titulo)}</td><td>${t.spec ? `<button class="link" type="button" data-obj="spec:${E(t.spec)}">${E(t.spec)}</button>` : '<span class="muted small">—</span>'}</td><td>${E(t.fase || '—')}</td><td><div class="proc">${t.descartada ? '' : miniVia(t, path)} ${chipEtapa(t)}${t.vuelta ? ` <span class="muted small">vuelta ${t.vuelta}</span>` : ''}</div>${t.espera ? `<div class="sub">${E(t.espera)}</div>` : ''}${t.esperaFase ? `<div class="sub">${E(t.esperaFase)}</div>` : ''}${t.esperaDepende ? `<div class="sub">${E(t.esperaDepende)}</div>` : ''}${t.urgente ? '<div class="sub">tarea rápida (urgente / hotfix): se salta la puerta de fase</div>' : ''}${t.manual ? `<div class="sub">${E(t.entorno)} manual: la hace una persona; la factory no la ejecuta</div>` : ''}${t.enEspera ? `<div class="sub">${E(t.motivoEspera || 'en espera: la factory no la coge hasta que la reanudes')}</div>` : ''}${t.descartada ? `<div class="sub">${E(t.motivo || 'sin motivo')}${t.fechaDescarte ? ` · ${E(t.fechaDescarte)}` : ''}</div>` : ''}</td><td>${riesgo(t.riesgo)}</td><td>${coste(t.costeUSD, t.sinCosteUSD)}</td></tr>`;
}

function tabla(kind, o) {
  const items = kind === 'specs' ? o.specs : o.tareas;
  const f = filtros(kind, items).find(x => x.k === OBJ.filtro[kind]) || filtros(kind, items)[0];
  const q = OBJ.q.trim().toLowerCase();
  const vis = items.filter(f.fn).filter(inPhase).filter(it => !q || [it.id, it.titulo, it.fase, it.spec, it.etapa, (it.rf || []).join(' ')].join(' ').toLowerCase().includes(q));
  const fila = kind === 'specs' ? filaSpec : t => filaTarea(t, o.pathTarea);
  const cols = kind === 'specs' ? 7 : 7;
  const cab = kind === 'specs'
    ? '<th>ID</th><th>Título</th><th>Fase</th><th>RF</th><th>Estado</th><th>Tareas</th><th>Coste*</th>'
    : '<th>ID</th><th>Título</th><th>Spec</th><th>Fase</th><th>Proceso</th><th>Riesgo</th><th>Coste*</th>';
  const pg = o.paginacion || paginar(OBJ.agrupar ? grupos(vis, o.fases).flatMap(g => g.items) : vis, OBJ.pagina[kind]);
  OBJ.pagina[kind] = pg.pagina;
  const cuerpo = OBJ.agrupar
    ? grupos(pg.items, o.fases).map(g => `<tr class="grp"><td colspan="${cols}">${E(g.nombre)} · ${g.items.length}</td></tr>${g.items.map(fila).join('')}`).join('')
    : pg.items.map(fila).join('');
  const pie = pg.paginas > 1 ? `<div class="opag" role="navigation" aria-label="Páginas"><button class="btn sm sec" type="button" data-opagina="${pg.pagina - 1}" ${pg.pagina <= 1 ? 'disabled' : ''}>‹ Anterior</button><span class="small muted">${pg.desde}–${pg.hasta} de ${pg.total} · página ${pg.pagina} de ${pg.paginas}</span><button class="btn sm sec" type="button" data-opagina="${pg.pagina + 1}" ${pg.pagina >= pg.paginas ? 'disabled' : ''}>Siguiente ›</button></div>` : '';
  const sinCoincidencias = o.paginacion ? pg.total === 0 : !vis.length;
  const vacio = (!o.paginacion && !items.length) || (o.paginacion && pg.baseTotal === 0)
    ? (kind === 'specs' ? 'Este proyecto todavía no tiene specs. Se crean en Diseño (Specs aprobadas) o las escribe la factory.' : 'Todavía no hay tareas: llegan del TEC (Diseño → Desarrollo) o de la cola.')
    : sinCoincidencias ? 'Nada con ese filtro.' : 'Nada en esta página.';
  return `<table class="otbl"><thead><tr>${cab}</tr></thead><tbody>${cuerpo || `<tr><td colspan="${cols}" class="muted">${vacio}</td></tr>`}</tbody></table>${pie}`;
}

export function objetosHTML(kind, o) {
  o = { ...o, tareas: o.tareas.filter(inPhase), specs: o.specs.filter(inPhase) };
  const items = kind === 'specs' ? o.specs : o.tareas;
  const fs = filtros(kind, items, o.paginacion?.filtros);
  const nDesc = kind === 'tareas' ? (o.paginacion?.acciones?.descartadas ?? o.tareas.filter(t => t.descartada).length) : 0;
  const nPausar = kind === 'tareas' && ['En cola', 'Sin enviar'].includes(OBJ.filtro.tareas) ? (o.paginacion?.acciones?.pausar ?? o.tareas.filter(t => t.etapa === OBJ.filtro.tareas && !t.vuelta).length) : 0;
  const nReanudar = kind === 'tareas' && OBJ.filtro.tareas === 'En espera' ? (o.paginacion?.acciones?.reanudar ?? o.tareas.filter(t => t.etapa === 'En espera').length) : 0;
  const nCola = kind === 'tareas' && OBJ.filtro.tareas === 'En cola' ? (o.paginacion?.acciones?.devolver ?? o.tareas.filter(t => t.etapa === 'En cola' && t.origen === 'TEC' && !t.vuelta).length) : 0;
  const aviso = kind === 'tareas' && o.compartida ? `<div class="card alert"><div class="label">Bóveda compartida</div><div class="small">Se ven las tareas de este proyecto. Las tareas que no dicen de quién son (<code>proyecto:</code>) no se ejecutan en ninguno.</div></div>` : '';
  return `${aviso}<div class="otools"><div class="filters" role="group" aria-label="Filtro">${OBJ.fase ? `<button class="filter" type="button" data-ofase-quitar title="Quitar el filtro de fase" aria-pressed="true">Fase: ${E(o.fases.find(f => f.codigo === OBJ.fase)?.nombre || OBJ.fase)} ✕</button>` : ''}${fs.map(x => `<button class="filter" type="button" data-ofiltro="${E(x.k)}" aria-pressed="${OBJ.filtro[kind] === x.k}">${E(x.l)} <span class="n">${x.n}</span></button>`).join('')}</div>
    ${nPausar ? `<button class="btn sm sec" type="button" data-omasiva="pausar" title="Las tareas en cola siguen en ella pero la factory no las coge; las sin enviar no se ofrecen marcadas. Se reanudan cuando quieras">Poner en espera todas (${nPausar})</button>` : ''}${nReanudar ? `<button class="btn sm sec" type="button" data-omasiva="reanudar">Reanudar todas (${nReanudar})</button>` : ''}
    ${nCola ? `<button class="btn sm sec" type="button" data-odevolver-todas title="Saca de la cola todas las tareas que vienen del TEC y vuelven a «Sin enviar»">Devolver todas al backlog (${nCola})</button>` : ''}
    ${nDesc ? `<button class="btn sm sec" type="button" data-orestaurar-todas title="Devuelve a la cola o a «Enviar a Desarrollo» todas las tareas descartadas">Restaurar todas (${nDesc})</button>` : ''}
    <label class="osearch"><span aria-hidden="true">⌕</span><input id="osearch" type="search" placeholder="Buscar en ${kind === 'specs' ? 'specs' : 'tareas'}" value="${E(OBJ.q)}" aria-label="Buscar"></label>
    <div class="seg" role="group" aria-label="Vista"><button type="button" data-oagrupar="0" aria-pressed="${!OBJ.agrupar}">Lista</button><button type="button" data-oagrupar="1" aria-pressed="${OBJ.agrupar}">Agrupar por fase</button></div></div>
    <div class="tblwrap">${tabla(kind, o)}</div>
    <p class="small muted">* Precio de lista de la API; con suscripción es una medida relativa.${kind === 'tareas' ? ' La vía de cada fila es el proceso de la tarea: En cola ▸ Spec ▸ Build ▸ Review ▸ Tests ▸ Cierre ▸ Hecha.' : ''}</p>`;
}

// Delegación sobre #detail: filtros, búsqueda, agrupación y clic en una fila (abre su ficha)
export function bindObjetos(root, getKind, repaint, onOpen, onRestaurarTodas = () => {}, onDevolverTodas = () => {}, onMasiva = () => {}) {
  root.addEventListener('click', e => {
    const m = e.target.closest('[data-omasiva]'); if (m) { onMasiva(m.dataset.omasiva); return; }
    if (e.target.closest('[data-odevolver-todas]')) { onDevolverTodas(); return; }
    if (e.target.closest('[data-orestaurar-todas]')) { onRestaurarTodas(); return; }
    const pgb = e.target.closest('[data-opagina]');
    if (pgb) { OBJ.pagina[getKind()] = +pgb.dataset.opagina || 1; repaint(); return; }
    const f = e.target.closest('[data-ofiltro]');
    if (e.target.closest('[data-ofase-quitar]')) { OBJ.fase = ''; OBJ.pagina[getKind()] = 1; repaint(); return; }
    if (f) { OBJ.filtro[getKind()] = f.dataset.ofiltro; OBJ.pagina[getKind()] = 1; repaint(); return; }
    const g = e.target.closest('[data-oagrupar]');
    if (g) { OBJ.agrupar = g.dataset.oagrupar === '1'; repaint(); return; }
    const o = e.target.closest('[data-obj]');
    if (o) { e.stopPropagation(); const [k, id] = o.dataset.obj.split(':'); onOpen(k, id); }
  });
  root.addEventListener('keydown', e => { if (e.key === 'Enter') { const o = e.target.closest?.('tr[data-obj]'); if (o) { const [k, id] = o.dataset.obj.split(':'); onOpen(k, id); } } });
  let searchTimer = null;
  root.addEventListener('input', e => {
    if (e.target.id !== 'osearch') return;
    OBJ.q = e.target.value; OBJ.pagina[getKind()] = 1; const pos = e.target.selectionStart;
    clearTimeout(searchTimer);
    searchTimer = setTimeout(async () => {
      await repaint();
      const i = document.getElementById('osearch'); if (i) { i.focus(); try { i.setSelectionRange(pos, pos); } catch { /* tipo search */ } }
    }, 180);
  });
}
