// Tarjetas plegables en todas las vistas: pulsar el título contrae la tarjeta (solo queda el título) y volver a pulsarlo la expande.
// Lo contraído se recuerda por proyecto, vista y título, y sobrevive a los repintados del panel.
import { store } from './ui.js';

let guardado = {};
try { guardado = JSON.parse(store.get('cl') || '{}'); } catch { guardado = {}; }
const OMITIR = '.alert,.next-card,.strip,.skel,.asm,.acc,.kpis .card';
const clave = (ctx, head) => `${ctx}:${(head.querySelector('.h3') || head).textContent.replace(/\s+/g, ' ').trim().split(' · ')[0].slice(0, 70)}`;

export function aplicarPlegables(root, ctx) {
  root.querySelectorAll('.card').forEach(card => {
    if (card.matches(OMITIR)) return;
    const head = card.firstElementChild;
    if (!head || !head.matches('.label,.dhead')) return;
    card.classList.add('cl'); head.classList.add('cl-h');
    head.tabIndex = 0; head.setAttribute('role', 'button');
    const cerrada = !!guardado[clave(ctx, head)];
    card.classList.toggle('closed', cerrada);
    head.setAttribute('aria-expanded', String(!cerrada));
    head.title = cerrada ? 'Expandir' : 'Contraer';
  });
}

function poner(card, ctx, cerrada) {
  const head = card.firstElementChild, k = clave(ctx, head);
  card.classList.toggle('closed', cerrada);
  head.setAttribute('aria-expanded', String(!cerrada)); head.title = cerrada ? 'Expandir' : 'Contraer';
  if (cerrada) guardado[k] = 1; else delete guardado[k];
}
const guardar = () => store.set('cl', JSON.stringify(guardado));

// getCtx(): clave de la vista actual · «Contraer todo / Expandir todo» llegan con data-cl-all="close|open"
export function bindPlegables(root, getCtx) {
  const alternar = head => { const card = head.parentElement; poner(card, getCtx(), !card.classList.contains('closed')); guardar(); };
  root.addEventListener('click', e => {
    const todo = e.target.closest('[data-cl-all]');
    if (todo) { root.querySelectorAll('.card.cl').forEach(c => poner(c, getCtx(), todo.dataset.clAll === 'close')); guardar(); return; }
    const head = e.target.closest('.cl-h');
    if (head && !e.target.closest('a,button,input,select,textarea,label')) alternar(head);
  });
  root.addEventListener('keydown', e => {
    if ((e.key === 'Enter' || e.key === ' ') && e.target.classList?.contains('cl-h')) {
      e.preventDefault();
      if (!e.repeat) alternar(e.target);
    }
  });
}
