// Utilidades compartidas del dashboard (sin dependencias).
export const $ = id => document.getElementById(id);
export const E = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
export const chip = (t, c) => `<span class="chip ${c || ''}">${E(t)}</span>`;

export function ring(pct, size, cls) {
  const r = size * 0.375, c = 2 * Math.PI * r, h = size / 2;
  return `<svg class="ring ${cls}" width="${size}" height="${size}" viewBox="0 0 ${size} ${size}"><circle class="track" cx="${h}" cy="${h}" r="${r}"/><circle class="bar" cx="${h}" cy="${h}" r="${r}" stroke-dasharray="${c.toFixed(1)}" stroke-dashoffset="${(c * (1 - pct / 100)).toFixed(1)}"/><text x="${h}" y="${h}">${Math.round(pct)}%</text></svg>`;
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
