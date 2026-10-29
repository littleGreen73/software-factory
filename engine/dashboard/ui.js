// Utilidades compartidas del dashboard (sin dependencias).
export const $ = id => document.getElementById(id);
export const E = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

// El color nunca es la única señal: los estados con significado llevan además un glifo.
const GLIFO = { ok: '✓', warn: '!', bad: '✕' };
export const chip = (t, c) => `<span class="chip ${c || ''}" title="${E(t)}">${GLIFO[c] ? `<i aria-hidden="true">${GLIFO[c]}</i>` : ''}${E(t)}</span>`;

export function ring(pct, size, cls) {
  const r = size * 0.375, c = 2 * Math.PI * r, h = size / 2;
  return `<svg class="ring ${cls}" width="${size}" height="${size}" viewBox="0 0 ${size} ${size}" role="img" aria-label="${Math.round(pct)}%"><circle class="track" cx="${h}" cy="${h}" r="${r}"/><circle class="bar" cx="${h}" cy="${h}" r="${r}" stroke-dasharray="${c.toFixed(1)}" stroke-dashoffset="${(c * (1 - pct / 100)).toFixed(1)}"/><text x="${h}" y="${h}" style="font-size:${(size * 0.26).toFixed(1)}px">${Math.round(pct)}%</text></svg>`;
}

const token = () => document.querySelector('meta[name="factory-token"]')?.content || '';

export async function getJson(url) {
  const r = await fetch(url, { cache: 'no-store' });
  const j = await r.json();
  if (!r.ok) throw new Error(j.error || r.statusText);
  return j;
}
export async function postJson(url, body) {
  const r = await fetch(url, { method: 'POST', headers: { 'content-type': 'application/json', 'x-factory-token': token() }, body: JSON.stringify(body) });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error || r.statusText);
  return j;
}

let toastTimer;
export function toast(msg, kind = 'ok') {
  const t = $('toast');
  t.textContent = msg;
  t.className = `on ${kind}`;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { t.className = ''; }, kind === 'bad' ? 6000 : 3500);
}

export const store = {
  get(k) { try { return localStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch { /* sin almacenamiento: no pasa nada */ } },
};

// ---- tema: auto (sigue al sistema) | claro | oscuro ----
const MODES = ['auto', 'light', 'dark'];
const MODE_LABEL = { auto: 'Auto', light: 'Claro', dark: 'Oscuro' };
const dark = () => matchMedia('(prefers-color-scheme: dark)').matches;
export function applyTheme(mode = store.get('theme') || 'auto') {
  if (!MODES.includes(mode)) mode = 'auto';
  document.documentElement.dataset.theme = mode === 'dark' || (mode === 'auto' && dark()) ? 'dark' : 'light';
  document.documentElement.dataset.mode = mode;
  const b = $('theme');
  if (b) { b.querySelector('span').textContent = MODE_LABEL[mode]; b.title = `Tema: ${MODE_LABEL[mode]} (pulsa para cambiar)`; }
  return mode;
}
export function cycleTheme() {
  const cur = document.documentElement.dataset.mode || 'auto';
  const next = MODES[(MODES.indexOf(cur) + 1) % MODES.length];
  store.set('theme', next);
  applyTheme(next);
}
export function watchTheme() {
  matchMedia('(prefers-color-scheme: dark)').addEventListener?.('change', () => { if ((document.documentElement.dataset.mode || 'auto') === 'auto') applyTheme('auto'); });
}

// ---- esqueletos de carga ----
export const skeleton = (n = 3) => `<div class="grid cols3">${Array.from({ length: n }, () => '<div class="card skel" aria-hidden="true"><div class="sk l1"></div><div class="sk l2"></div><div class="sk l3"></div></div>').join('')}</div>`;

// ---- fechas relativas en español ----
export function hace(d) {
  const s = Math.max(0, (Date.now() - d.getTime()) / 1000);
  if (s < 90) return 'hace un momento';
  if (s < 3600) return `hace ${Math.round(s / 60)} min`;
  if (s < 86400) return `hace ${Math.round(s / 3600)} h`;
  if (s < 172800) return 'ayer';
  return `hace ${Math.round(s / 86400)} días`;
}
