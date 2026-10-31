// Línea de montaje animada: una estación con engranajes por etapa, cinta entre ellas y un paquete que marca dónde está el trabajo.
// El elemento SVG es persistente (se reutiliza entre refrescos) para que los engranajes no se reinicien ni parpadeen.
import { E, chip } from './ui.js';
import { ESTADO } from './stages.js';

const cache = new Map();
const STEP = 160, X0 = 100;

function gearPoints(cx, cy, ro, ri, n) {
  const pts = [], s = (Math.PI * 2) / n, P = (r, a) => `${(cx + r * Math.cos(a)).toFixed(1)},${(cy + r * Math.sin(a)).toFixed(1)}`;
  for (let i = 0; i < n; i++) { const a = i * s; pts.push(P(ri, a), P(ro, a + s * 0.12), P(ro, a + s * 0.38), P(ri, a + s * 0.5)); }
  return pts.join(' ');
}

function build(stages) {
  const W = X0 * 2 + (stages.length - 1) * STEP - 40, H = 190;
  const st = stages.map((s, i) => {
    const cx = X0 + i * STEP;
    return `<g class="st s-empty" data-i="${i}" tabindex="0" role="img" aria-label="${E(s.nombre)}">
      <rect class="ring" x="${cx - 62}" y="32" width="124" height="108" rx="24" fill="none" stroke-width="2.5"/>
      <rect class="body" x="${cx - 56}" y="38" width="112" height="96" rx="20"/>
      <polygon class="gear g1" points="${gearPoints(cx - 6, 92, 30, 24, 10)}" stroke-linejoin="round"/><circle class="hole" cx="${cx - 6}" cy="92" r="9"/>
      <polygon class="gear g2" points="${gearPoints(cx + 30, 64, 15, 11, 7)}" stroke-linejoin="round"/><circle class="hole" cx="${cx + 30}" cy="64" r="4"/>
      <g class="badge"><circle cx="${cx - 44}" cy="52" r="12.5"/>
        <path class="g-ok" d="M${cx - 50} 52.5 l4.5 4.5 l7.5 -9"/>
        <path class="g-pause" d="M${cx - 47.5} 46 v13 M${cx - 40.5} 46 v13"/>
        <path class="g-bad" d="M${cx - 44} 45.5 v8.5 M${cx - 44} 59 v.6"/></g>
      <text class="nm" x="${cx}" y="161">${E(s.nombre)}</text><text class="sb" x="${cx}" y="181">${E(s.corto)}</text>
    </g>`;
  }).join('');
  const belts = stages.slice(1).map((_, i) => {
    // Vía de control ferroviario: dos raíles y tres chevrones que indican el sentido; en verde si la etapa está hecha, y se encienden en cadena cuando fluye
    const x1 = X0 + i * STEP + 56, x2 = X0 + (i + 1) * STEP - 56, n = 3, gap = (x2 - x1) / (n + 1);
    const chev = Array.from({ length: n }, (_, k) => { const x = x1 + gap * (k + 1); return `<path class="chev" style="--k:${k}" d="M${(x - 5).toFixed(1)} 91 l9 9 l-9 9"/>`; }).join('');
    return `<g class="belt" data-b="${i}"><line class="rail" x1="${x1}" y1="95" x2="${x2}" y2="95"/><line class="rail" x1="${x1}" y1="105" x2="${x2}" y2="105"/>${chev}</g>`;
  }).join('');
  const pkg = `<g class="pkg"><rect x="-13" y="-10" width="26" height="20" rx="5"/><path d="M-13 -2 h26 M0 -10 v8" fill="none"/></g>`;
  return `<svg viewBox="0 0 ${W} ${H}" xmlns="http://www.w3.org/2000/svg" role="group" aria-label="Línea de montaje">${belts}${st}${pkg}</svg>`;
}

// ---- tooltip único (ratón, teclado y toque) ----
let tipEl, tipFor = null;
function tip() {
  if (!tipEl) { tipEl = document.createElement('div'); tipEl.id = 'tip'; tipEl.setAttribute('role', 'tooltip'); document.body.appendChild(tipEl); }
  return tipEl;
}
export function hideTip() { if (tipEl) tipEl.classList.remove('on'); tipFor = null; }
function showTip(g, def, estado, detalle, etiqueta) {
  const t = tip(), [lbl, cls] = etiqueta || ESTADO[estado] || ESTADO.empty;
  const row = (k, v) => `<div class="t-r"><b>${k}</b><span>${E(v)}</span></div>`;
  t.innerHTML = `<div class="t-h">${E(def.nombre)} ${chip(lbl, cls)}</div>` +
    row('Quién', def.quien) + row('Qué hace', def.que) + row('Entra', def.entra) + row('Sale', def.sale) + row('Hecho cuando', def.listo) +
    (detalle ? `<div class="t-now">${E(detalle)}</div>` : '');
  g.setAttribute('aria-describedby', 'tip');
  const r = g.getBoundingClientRect();
  t.classList.add('on');
  const w = t.offsetWidth, h = t.offsetHeight;
  let left = Math.min(Math.max(8, r.left + r.width / 2 - w / 2), innerWidth - w - 8);
  let top = r.bottom + 10;
  if (top + h > innerHeight - 8) top = Math.max(8, r.top - h - 10);
  t.style.left = left + 'px'; t.style.top = top + 'px';
  tipFor = g;
}

export function getAssembly(key, stages) {
  let a = cache.get(key);
  if (a) return a;
  const el = document.createElement('div');
  el.className = 'asm';
  el.innerHTML = build(stages) + '<div class="asm-cap">Pasa el ratón, enfoca con el teclado o toca una etapa para ver qué hace</div>';
  const svg = el.firstChild;
  const groups = [...svg.querySelectorAll('.st')];
  const belts = [...svg.querySelectorAll('.belt')];
  const pkg = svg.querySelector('.pkg');
  let current = { states: [], det: [], labels: [] }, viaHasta = -1, belt = [];
  const open = g => showTip(g, stages[+g.dataset.i], current.states[+g.dataset.i] || 'empty', current.det[+g.dataset.i], current.labels[+g.dataset.i]);
  const select = g => el.dispatchEvent(new CustomEvent('stage-select', { bubbles: true, detail: { i: +g.dataset.i, key: stages[+g.dataset.i].key } }));
  const pintaBelts = () => belts.forEach((b, i) => b.setAttribute('class', `${belt[i] || 'belt'}${i < viaHasta ? ' via' : ''}`));
  groups.forEach(g => {
    g.addEventListener('pointerenter', e => { if (e.pointerType === 'mouse') open(g); });
    g.addEventListener('pointerleave', e => { if (e.pointerType === 'mouse') hideTip(); });
    g.addEventListener('focus', () => open(g));
    g.addEventListener('blur', hideTip);
    g.addEventListener('click', () => { if (tipFor === g) hideTip(); else open(g); select(g); });
    g.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); select(g); } });
  });
  document.addEventListener('keydown', e => { if (e.key === 'Escape') hideTip(); });
  document.addEventListener('click', e => { if (!e.target.closest?.('.st')) hideTip(); });

  a = {
    el,
    // states: 'ok' | 'active' | 'paused' | 'bad' | 'wip' | 'empty' · opts.next = índice a resaltar · opts.pkg = índice del paquete (-1 = oculto) · opts.labels = etiqueta por etapa
    update(states, det = [], opts = {}) {
      current = { states, det, labels: opts.labels || [] };
      groups.forEach((g, i) => {
        const s = states[i] || 'empty';
        g.setAttribute('class', `st s-${s}${opts.next === i ? ' next' : ''}${i === viaHasta ? ' focus' : ''}`);
        g.setAttribute('aria-label', `${stages[i].nombre}: ${current.labels[i]?.[0] || (ESTADO[s] || ESTADO.empty)[0]}`);
        if (tipFor === g) open(g);
      });
      belt = belts.map((b, i) => `belt${states[i] === 'ok' ? ' b-ok' : ''}${states[i] === 'ok' && states[i + 1] === 'active' ? ' flow' : ''}`);
      pintaBelts();
      const p = opts.pkg ?? -1;
      pkg.style.opacity = p < 0 ? '0' : '1';
      if (p >= 0) pkg.style.transform = `translate(${X0 + p * STEP}px, 17px)`;
    },
    // Ilumina la vía desde el inicio hasta la etapa i (−1 la apaga)
    via(i) {
      viaHasta = i;
      groups.forEach((g, k) => g.classList.toggle('focus', k === i));
      pintaBelts();
    },
  };
  cache.set(key, a);
  return a;
}
