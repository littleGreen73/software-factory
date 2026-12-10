// Panel lateral genérico en el mismo diseño del dashboard: las guías (uso y configuración) y los documentos del proyecto (bitácora, log, STATUS).
import { $, E, getJson, postJson, toast } from './ui.js';
import { mdToHtml } from './md.js';

let built = false, returnFocus = null, tabs = [], current = '', wikiProject = '';

const quitaFm = txt => { const m = String(txt).match(/^---\r?\n([\s\S]*?)\r?\n---\r?\n?/); return m ? { fm: [...m[1].matchAll(/^([\w\u00C0-\u017F-]+):\s*(.*)$/gm)].map(x => [x[1], x[2].trim()]), body: String(txt).slice(m[0].length) } : { fm: [], body: String(txt) }; };
// [[a]], [[b|alias]] o lista YAML "[a, b]" → nombres
const enlaces = v => { const w = [...String(v).matchAll(/\[\[([^\]|#]+)(?:[^\]]*)\]\]/g)].map(m => m[1].trim()); return w.length ? w : String(v).replace(/^\[|\]$/g, '').split(',').map(s => s.trim().replace(/^["']|["']$/g, '')).filter(Boolean); };

// Frontmatter como chips: tipo, fecha, estado, etiquetas… y las fuentes como enlaces navegables dentro del visor
export function fmChips(fm) {
  if (!fm?.length) return '';
  return `<div class="wfm">${fm.map(([k, v]) => {
    if (!String(v).trim()) return '';
    if (/^(fuentes?|sources?|origen)$/i.test(k)) return `<span class="wfm-k">${E(k)}</span>${enlaces(v).map(n => `<button class="chip chipbtn" type="button" data-wl="${E(n)}" title="Abrir ${E(n)}">${E(n)}</button>`).join('')}`;
    if (/^(etiquetas|tags)$/i.test(k)) return enlaces(v).map(t => `<span class="chip">#${E(t.replace(/^#/, ''))}</span>`).join('');
    return `<span class="chip" title="${E(k)}"><span class="wfm-k">${E(k)}</span> ${E(v)}</span>`;
  }).join('')}</div>`;
}

export function paginaHTML(p) {
  return `<article class="wpage"><header class="wpage-h"><h2>${E(p.titulo || p.nombre)}</h2><span class="sp"></span>
    <button class="btn sec sm" type="button" data-md="${E(p.rel)}" title="Editar ${E(p.rel)}">Editar</button></header>
    ${fmChips(p.fm)}${String(p.markdown || '').trim() ? mdToHtml(p.markdown) : '<p class="muted">Página vacía.</p>'}</article>`;
}

export function dudaHTML(d) {
  const origen = d.origen ? enlaces(d.origen).map(n => /\.md$|^[\w./ -]+$/.test(n) ? `<button class="lnk" type="button" data-wl="${E(n)}">${E(n)}</button>` : E(n)).join(', ') : '<span class="muted">sin origen</span>';
  return `<article class="wduda"><header class="wpage-h"><span class="dtag">duda</span><h3>${E(d.titulo || d.nombre)}</h3><span class="sp"></span>
    <button class="btn sec sm" type="button" data-md="${E(d.rel)}">Editar</button>
    <button class="btn sm" type="button" data-wresolver="${E(d.rel)}" data-wtitulo="${E(d.titulo || d.nombre)}">Marcar resuelta</button></header>
    <p>${d.descripcion ? E(d.descripcion) : '<span class="muted">Sin descripción.</span>'}</p>
    <p class="small"><b>Origen:</b> ${origen} · <button class="lnk" type="button" data-md="${E(d.rel)}">${E(d.rel)}</button></p></article>`;
}

// Cuerpo del visor: páginas separadas (con frontmatter en chips y botón Editar) o, si es la pestaña de dudas, su lista
export function wikiBodyHTML(g, grupo) {
  const ps = g.paginas || [];
  if (grupo === 'dudas') return ps.length ? `<p class="muted small">${ps.length} duda(s) pendiente(s) en revisar/. Resolver una la mueve a revisar/resueltas/.</p>${ps.map(dudaHTML).join('')}` : '<p class="muted">No hay dudas pendientes. 🎉</p>';
  if (!ps.length || (ps.length === 1 && !String(ps[0].markdown || '').trim())) return `<p class="muted">Aún no hay notas${g.carpeta ? ` en ${E(g.carpeta)}/` : ''}.</p>${g.carpeta ? `<button class="btn sm" type="button" data-wnew="${E(g.carpeta)}">+ Crear la primera nota</button>` : ''}`;
  return ps.map(paginaHTML).join('<hr>');
}

function build() {
  if (built) return;
  built = true;
  const wrap = document.createElement('div');
  wrap.innerHTML = `
    <div id="scrim"></div>
    <aside id="drawer" role="dialog" aria-modal="true" aria-labelledby="dr-title" aria-hidden="true">
      <header><div><div class="eyebrow" id="dr-eyebrow">Ayuda</div><div class="h1s" id="dr-title">Guía</div></div>
        <button class="btn sec sm" id="dr-close" type="button">Cerrar</button></header>
      <div class="tabs" id="dr-tabs" role="tablist"></div>
      <div id="dr-body" class="md" tabindex="0"></div>
    </aside>`;
  document.body.append(...wrap.children);
  $('scrim').addEventListener('click', closePanel);
  $('dr-close').addEventListener('click', closePanel);
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && $('drawer').classList.contains('on')) closePanel(); });
  $('dr-tabs').addEventListener('click', e => { const b = e.target.closest('.tab'); if (b) load(b.dataset.id); });
  $('dr-body').addEventListener('click', wikiClick);
}

async function crearNota(ruta, titulo) {
  try { const r = await postJson('/api/md/nuevo', { project: wikiProject, ruta, markdown: `# ${titulo}\n` }); toast(`Creado ${r.ruta}`); const { openEditor } = await import('./editor.js'); openEditor(wikiProject, r.ruta, 1); }
  catch (er) { toast(er.message, 'bad'); }
}

// Navegación dentro del visor: [[wikilinks]] y fuentes abren la página aquí mismo; si no existe se ofrece crearla
async function wikiClick(e) {
  if (!wikiProject) return;
  let x;
  if ((x = e.target.closest('[data-wl]'))) {
    e.preventDefault(); e.stopPropagation();
    const nombre = x.dataset.wl;
    try {
      const f = await getJson(`/api/md/resolver?project=${encodeURIComponent(wikiProject)}&nombre=${encodeURIComponent(nombre)}`);
      if (f.ruta) {
        const r = await getJson(`/api/md?project=${encodeURIComponent(wikiProject)}&ruta=${encodeURIComponent(f.ruta)}`), { fm, body } = quitaFm(r.markdown);
        const tit = (fm.find(([k]) => /^(titulo|title)$/i.test(k)) || [])[1] || (body.match(/^#\s+(.+)$/m) || [])[1] || nombre;
        $('dr-tabs').querySelectorAll('.tab').forEach(b => b.setAttribute('aria-selected', 'false'));
        $('dr-body').innerHTML = `<p><button class="lnk" type="button" data-wback>← Volver a ${E((tabs.find(t => t.id === current) || {}).label || 'la pestaña')}</button></p>${paginaHTML({ rel: r.ruta, nombre, titulo: tit, fm, markdown: body })}`;
        $('dr-body').scrollTop = 0;
        return;
      }
      if (f.candidatos?.length) return toast(`«${nombre}» es ambiguo: hay ${f.candidatos.length} documentos con ese nombre.`, 'bad');
    } catch (er) { return toast(er.message, 'bad'); }
    if (confirm(`La página «${nombre}» no existe. ¿Crearla en wiki/temas/?`)) await crearNota(`wiki/temas/${nombre.replace(/\.md$/i, '').split('/').pop()}.md`, nombre);
    return;
  }
  if (e.target.closest('[data-wback]')) return load(current);
  if ((x = e.target.closest('[data-wnew]'))) {
    const n = prompt(`Nombre de la nueva nota en ${x.dataset.wnew}/:`); if (!n?.trim()) return;
    return crearNota(`${x.dataset.wnew}/${n.trim().replace(/\.md$/i, '').replace(/[\\/:*?"<>|]/g, '-')}.md`, n.trim());
  }
  if ((x = e.target.closest('[data-wresolver]'))) {
    if (!confirm(`¿Marcar como resuelta la duda «${x.dataset.wtitulo}»? Se moverá a revisar/resueltas/.`)) return;
    x.disabled = true;
    try {
      await postJson('/api/wiki/resolver-duda', { project: wikiProject, ruta: x.dataset.wresolver, confirmar: true }); toast('Duda marcada como resuelta');
      const g = await load(current);
      if (current === 'dudas' && g && !(g.paginas || []).length) closePanel();
    }
    catch (er) { x.disabled = false; toast(er.message, 'bad'); }
  }
}

async function load(id) {
  current = id;
  const t = tabs.find(x => x.id === id);
  $('dr-tabs').querySelectorAll('.tab').forEach(b => b.setAttribute('aria-selected', String(b.dataset.id === id)));
  $('dr-body').innerHTML = '<p class="muted">Cargando…</p>';
  try {
    const g = await t.fetch();
    $('dr-title').textContent = g.titulo;
    $('dr-body').innerHTML = t.wiki ? wikiBodyHTML(g, id) : g.markdown.trim() ? mdToHtml(g.markdown) : '<p class="muted">Este documento está vacío.</p>';
    $('dr-body').scrollTop = 0;
    return g;
  } catch (e) {
    $('dr-body').innerHTML = `<p class="muted">No se pudo cargar: ${E(e.message)}</p>`;
    return null;
  }
}

// tabs: [{ id, label, fetch: () => Promise<{ titulo, markdown }> }]
export function openPanel({ eyebrow, tabs: list, first, project = '' }) {
  build();
  tabs = list; wikiProject = project;
  $('dr-eyebrow').textContent = eyebrow;
  $('dr-tabs').innerHTML = list.map(t => `<button class="tab" role="tab" data-id="${E(t.id)}" type="button">${E(t.label)}</button>`).join('');
  returnFocus = document.activeElement;
  $('scrim').classList.add('on');
  $('drawer').classList.add('on');
  $('drawer').setAttribute('aria-hidden', 'false');
  load(first || list[0].id);
  $('dr-close').focus();
}

export function closePanel() {
  $('scrim').classList.remove('on');
  $('drawer').classList.remove('on');
  $('drawer').setAttribute('aria-hidden', 'true');
  returnFocus?.focus?.();
}

export const openGuide = (doc = 'uso') => openPanel({
  eyebrow: 'Ayuda', first: doc,
  tabs: [
    { id: 'uso', label: 'Uso', fetch: () => getJson('/api/guide?doc=uso') },
    { id: 'configuracion', label: 'Configuración', fetch: () => getJson('/api/guide?doc=configuracion') },
  ],
});

export const WIKI_TABS = { indice: 'Índice', glosario: 'Glosario', temas: 'Temas', contexto: 'Contexto', lecciones: 'Lecciones', reuniones: 'Reuniones', dudas: 'Dudas' };
export const openWiki = (project, first = 'indice') => openPanel({
  eyebrow: `Wiki · ${project}`, first: WIKI_TABS[first] ? first : 'indice', project,
  tabs: Object.entries(WIKI_TABS).map(([g, label]) => ({
    id: g, label, wiki: true,
    fetch: () => getJson(`/api/wiki?project=${encodeURIComponent(project)}&grupo=${g}`),
  })),
});

export const openDocs =(project, first = 'bitacora') => openPanel({
  eyebrow: `Proyecto · ${project}`, first,
  tabs: [
    { id: 'bitacora', label: 'Bitácora', fetch: () => getJson(`/api/doc?project=${encodeURIComponent(project)}&doc=bitacora`) },
    { id: 'status', label: 'STATUS', fetch: () => getJson(`/api/doc?project=${encodeURIComponent(project)}&doc=status`) },
    { id: 'log', label: 'Registro del wiki', fetch: () => getJson(`/api/doc?project=${encodeURIComponent(project)}&doc=log`) },
  ],
});
