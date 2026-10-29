// Panel lateral genérico en el mismo diseño del dashboard: las guías (uso y configuración) y los documentos del proyecto (bitácora, log, STATUS).
import { $, E, getJson } from './ui.js';
import { mdToHtml } from './md.js';

let built = false, returnFocus = null, tabs = [], current = '';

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
}

async function load(id) {
  current = id;
  const t = tabs.find(x => x.id === id);
  $('dr-tabs').querySelectorAll('.tab').forEach(b => b.setAttribute('aria-selected', String(b.dataset.id === id)));
  $('dr-body').innerHTML = '<p class="muted">Cargando…</p>';
  try {
    const g = await t.fetch();
    $('dr-title').textContent = g.titulo;
    $('dr-body').innerHTML = g.markdown.trim() ? mdToHtml(g.markdown) : '<p class="muted">Este documento está vacío.</p>';
    $('dr-body').scrollTop = 0;
  } catch (e) {
    $('dr-body').innerHTML = `<p class="muted">No se pudo cargar: ${E(e.message)}</p>`;
  }
}

// tabs: [{ id, label, fetch: () => Promise<{ titulo, markdown }> }]
export function openPanel({ eyebrow, tabs: list, first }) {
  build();
  tabs = list;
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

export const openWiki = (project, first = 'indice') => openPanel({
  eyebrow: `Wiki · ${project}`, first,
  tabs: ['indice', 'glosario', 'temas', 'contexto', 'lecciones', 'reuniones'].map(g => ({
    id: g, label: { indice: 'Índice', glosario: 'Glosario', temas: 'Temas', contexto: 'Contexto', lecciones: 'Lecciones', reuniones: 'Reuniones' }[g],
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
