// Panel lateral con las guías (uso y configuración), en el mismo diseño que el dashboard.
import { $, E, getJson } from './ui.js';
import { mdToHtml } from './md.js';

let built = false, returnFocus = null, current = 'uso';

function build() {
  if (built) return;
  built = true;
  const wrap = document.createElement('div');
  wrap.innerHTML = `
    <div id="scrim"></div>
    <aside id="drawer" role="dialog" aria-modal="true" aria-labelledby="dr-title" aria-hidden="true">
      <header><div><div class="eyebrow">Ayuda</div><div class="h1s" id="dr-title">Guía</div></div>
        <button class="btn sec sm" id="dr-close" type="button">Cerrar</button></header>
      <div class="tabs" role="tablist">
        <button class="tab" role="tab" data-doc="uso" type="button">Uso</button>
        <button class="tab" role="tab" data-doc="configuracion" type="button">Configuración</button>
      </div>
      <div id="dr-body" class="md" tabindex="0"></div>
    </aside>`;
  document.body.append(...wrap.children);
  $('scrim').addEventListener('click', closeGuide);
  $('dr-close').addEventListener('click', closeGuide);
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && $('drawer').classList.contains('on')) closeGuide(); });
  $('drawer').querySelectorAll('.tab').forEach(b => b.addEventListener('click', () => load(b.dataset.doc)));
}

async function load(doc) {
  current = doc;
  $('drawer').querySelectorAll('.tab').forEach(b => b.setAttribute('aria-selected', String(b.dataset.doc === doc)));
  $('dr-body').innerHTML = '<p class="muted">Cargando…</p>';
  try {
    const g = await getJson(`/api/guide?doc=${encodeURIComponent(doc)}`);
    $('dr-title').textContent = g.titulo;
    $('dr-body').innerHTML = mdToHtml(g.markdown);
    $('dr-body').scrollTop = 0;
  } catch (e) {
    $('dr-body').innerHTML = `<p class="muted">No se pudo cargar la guía: ${E(e.message)}</p>`;
  }
}

export function openGuide(doc = current) {
  build();
  returnFocus = document.activeElement;
  $('scrim').classList.add('on');
  $('drawer').classList.add('on');
  $('drawer').setAttribute('aria-hidden', 'false');
  load(doc);
  $('dr-close').focus();
}

export function closeGuide() {
  $('scrim').classList.remove('on');
  $('drawer').classList.remove('on');
  $('drawer').setAttribute('aria-hidden', 'true');
  returnFocus?.focus?.();
}
