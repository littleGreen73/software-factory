// Utilidades compartidas del dashboard (sin dependencias).
export const $ = id => document.getElementById(id);
export const E = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
export const formatCostUSD = (amount, unknown = 0) => unknown
  ? `${amount > 0 ? `$${amount.toFixed(2)} medidos + ` : ''}coste desconocido (${unknown})`
  : `$${Number(amount || 0).toFixed(2)}`;
export function confirmTaskDiscard(ids, reason, dialogs = globalThis) {
  const input = reason === undefined ? dialogs.prompt('Motivo obligatorio del descarte (máximo 200 caracteres)', '') : reason;
  if (input === null) return null;
  const motivo = String(input).replace(/[\r\n]+/g, ' ').trim();
  if (!motivo || motivo.length > 200) throw new Error('El descarte necesita un motivo (1–200 caracteres)');
  return dialogs.confirm(`¿Confirmas descartar ${ids.join(', ')}?\nMotivo: ${motivo}\nSalen de la cola y de «Enviar a Desarrollo». Esto puede cambiar el avance de una fase abierta, pero no demuestra su resultado de negocio ni aprueba specs. Se pueden restaurar desde Tareas → Descartadas.`) ? motivo : null;
}
export function executionReviewText(p) {
  const c = p.config;
  const selectedProviders = p.providers || {};
  const providers = Object.entries(selectedProviders).map(([role, v]) => `${role}: ${v.provider}${v.adapter ? ` / ${v.adapter}` : ''} (${v.model})${v.billing ? ` · ${v.billing}` : ''}`).join('\n') || 'No usa IA';
  const parameters = Object.entries(p.args || {}).filter(([k]) => k !== 'mensaje').map(([k, v]) => `${k}: ${v}`).join(' · ');
  return `${p.label} · ${p.project}\nRepositorio: ${p.repository}\nBóveda: ${p.vault}\n${parameters}\n\n${providers}${Object.keys(selectedProviders).length ? '\nAgentes reales: consume cuota y envía contexto al proveedor.' : ''}\nRespaldo del pipeline: ${c.fallback.join(', ') || 'ninguno'}\n\n${p.effects}\n${p.isolation}\n\nAutoPR: ${c.autoPR ? 'activo' : 'inactivo'} · AutoMergeBajo: ${c.autoMergeBajo ? 'activo' : 'inactivo'} · remoto: ${c.prRemote}\nLímites (0 = sin límite): ${Object.entries(c.limits).map(([k, v]) => `${k}=${v}`).join(', ')}${['tests', 'run'].includes(p.action) ? `\nTestCmd: ${c.testCommand}` : ''}\n\nEl coste puede ser desconocido y una llamada puede superar el saldo monetario. ¿Ejecutar esta acción?`;
}

// El color nunca es la única señal: los estados con significado llevan además un glifo.
const GLIFO = { ok: '✓', warn: '!', bad: '✕' };
export const chip = (t, c) => `<span class="chip ${c || ''}" title="${E(t)}">${GLIFO[c] ? `<i aria-hidden="true">${GLIFO[c]}</i>` : ''}${E(t)}</span>`;
// Chip que enlaza a otra vista con filtro (attrs: data-go, data-filtro, data-id, data-fase ya escapados por nav.js goAttrs)
export const chipGo = (t, c, attrs, titulo = '') => `<button class="chip chipbtn ${c || ''}" type="button" ${attrs} title="${E(titulo || t)}">${GLIFO[c] ? `<i aria-hidden="true">${GLIFO[c]}</i>` : ''}${E(t)}</button>`;

// Enlace a un documento de la bóveda: el propio nombre/título abre el editor del panel (ruta relativa a la bóveda; opcionalmente en una línea)
export const mdRel = d => (typeof d === 'string' ? d : d?.rel || d?.md || d?.ruta || '');
export const mdLink = (texto, doc, linea = 0, titulo = '') => {
  const ruta = mdRel(doc);
  if (!ruta) return E(texto);
  return `<button class="lnk doclnk" type="button" data-md="${E(ruta)}"${linea ? ` data-linea="${Number(linea) | 0}"` : ''} title="${E(titulo || `Abrir ${ruta}${linea ? ` (línea ${linea})` : ''} en el editor`)}">${E(texto)}</button>`;
};

export function ring(pct, size, cls) {
  const r = size * 0.375, c = 2 * Math.PI * r, h = size / 2;
  return `<svg class="ring ${cls}" width="${size}" height="${size}" viewBox="0 0 ${size} ${size}" role="img" aria-label="${Math.round(pct)}%"><circle class="track" cx="${h}" cy="${h}" r="${r}"/><circle class="bar" cx="${h}" cy="${h}" r="${r}" stroke-dasharray="${c.toFixed(1)}" stroke-dashoffset="${(c * (1 - pct / 100)).toFixed(1)}"/><text x="${h}" y="${h}" style="font-size:${(size * 0.26).toFixed(1)}px">${Math.round(pct)}%</text></svg>`;
}

const token = () => document.querySelector('meta[name="factory-token"]')?.content || '';
const apiUrl = url => {
  if (typeof url !== 'string' || !url.startsWith('/api/')) throw new Error('Solo se permiten rutas locales de la API');
  return url;
};

export async function getJson(url) {
  const r = await fetch(apiUrl(url), { cache: 'no-store', redirect: 'error', headers: { 'x-factory-token': token() } });
  const j = await r.json();
  if (!r.ok) throw new Error(j.error || r.statusText);
  return j;
}
export async function postJson(url, body) {
  const r = await fetch(apiUrl(url), { method: 'POST', redirect: 'error', headers: { 'content-type': 'application/json', 'x-factory-token': token() }, body: JSON.stringify(body) });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Error(r.status === 403 && /Token/i.test(j.error || '') ? 'La sesión del panel caducó (se reinició el servidor): recarga la página con F5.' : (j.error || r.statusText)), { status: r.status, data: j });
  return j;
}
// Hallazgos de la última revisión (verificador de hallazgos; idea adaptada de ericrisco/rsc-harness, MIT)
const H_ESTADO = { confirmado: ['confirmado', 'bad'], refutado: ['refutado', 'ok'], 'sin-evidencia': ['sin evidencia: no bloquea', 'warn'], 'no-bloquea': ['no bloquea', ''] };
export function hallazgosResumen(h) {
  return h ? `${h.reportados} reportados → ${h.unicos} únicos → ${h.confirmados} confirmados (${h.refutados} refutados)` : '';
}
export function hallazgosHTML(h) {
  if (!h) return '';
  const orden = { confirmado: 0, refutado: 1, 'sin-evidencia': 2, 'no-bloquea': 3 };
  const lista = [...(h.lista || [])].sort((a, b) => (orden[a.estado] ?? 9) - (orden[b.estado] ?? 9));
  return `<p class="small">${E(hallazgosResumen(h))} · ${h.verificado ? 'verificados por un segundo agente' : 'sin verificador'} · veredicto ${E(h.veredicto)}${h.veredictoReviewer && h.veredictoReviewer !== h.veredicto ? ` <span class="muted">(el reviewer dijo ${E(h.veredictoReviewer)})</span>` : ''}${h.ronda ? ` · vuelta ${h.ronda}` : ''}</p>
<ul class="tl">${lista.map(x => { const [t, c] = H_ESTADO[x.estado] || [x.estado, '']; return `<li><span class="tm">${E(x.severidad)} · ${x.confianza}%</span><span>${chip(t, c)} <b>${E(x.ubicacion)}</b> ${E(x.defecto)}${x.evidencia ? `<br><span class="muted small">Evidencia: ${E(x.evidencia)}</span>` : ''}${x.arreglo ? `<br><span class="muted small">Arreglo: ${E(x.arreglo)}</span>` : ''}${x.motivo ? `<br><span class="muted small">Verificador: ${E(x.motivo)}</span>` : ''}</span></li>`; }).join('')}</ul>`;
}

// Resumen legible de un plan de acción masiva (/api/plan): qué se hará con cada tarea y cuáles se omiten
const PLAN_VERBO = { descartar: 'Descartar', restaurar: 'Restaurar', devolver: 'Devolver al backlog', pausar: 'Poner en espera', reanudar: 'Reanudar', cerrar: 'Marcar como hechas', handoff: 'Enviar a Desarrollo' };
function efectosTexto(p) {
  const omit = p.efectos?.omitidas || [];
  const hechas = Object.entries(p.efectos || {}).filter(([k]) => k !== 'omitidas').flatMap(([, v]) => Array.isArray(v) ? v : []);
  const id = h => typeof h === 'string' ? h.split('/').pop().replace(/\.md$/, '') : h.id;
  return `Se aplicará a ${hechas.length}: ${hechas.map(id).join(', ') || '—'}`
    + (omit.length ? `\nSe omitirán ${omit.length}:\n${omit.map(o => `  · ${o.id}: ${o.motivo}`).join('\n')}` : '');
}
export function planTexto(p) {
  return `Plan · ${PLAN_VERBO[p.op] || p.op}${p.motivo ? ` (motivo: ${p.motivo})` : ''}\n\n${efectosTexto(p)}`
    + `\n\nHuella del plan: ${String(p.planHash).slice(0, 12)}…\nSi el estado cambia antes de aplicar, no se escribirá nada y verás el plan nuevo. ¿Aplicar este plan?`;
}
// Acción masiva (2+ tareas): pide el plan, lo muestra y aplica solo ese plan (planHash). Si cambió entretanto, enseña el nuevo plan.
export async function postConPlan(url, op, body, dialogs = globalThis) {
  if ((body.ids || []).length < 2) return postJson(url, body);
  let plan = await postJson('/api/plan', { ...body, op });
  for (let i = 0; i < 3; i++) {
    if (!dialogs.confirm(planTexto(plan))) return null;
    try { return await postJson(url, { ...body, planHash: plan.planHash }); }
    catch (e) { if (e.data?.codigo !== 'PLAN_CAMBIADO' || !e.data.plan) throw e; plan = e.data.plan; dialogs.alert?.('El estado ha cambiado desde que viste el plan; no se ha aplicado nada. Revisa el plan nuevo.'); }
  }
  throw new Error('El estado sigue cambiando: inténtalo de nuevo más tarde');
}

export async function recuperarMutacion(project, dialogs = globalThis) {
  if (!project) throw new Error('Selecciona el proyecto cuya acción quieres recuperar');
  const pending = await getJson(`/api/tareas/recuperacion?project=${encodeURIComponent(project)}`);
  if (!pending.pendiente) {
    if (pending.motorBloqueado) throw new Error('Hay una acción pendiente de otro proyecto. Selecciona ese proyecto para recuperarla.');
    dialogs.alert?.('Este proyecto no tiene una acción pendiente de recuperación.');
    return null;
  }
  if (typeof pending.transaction !== 'string' || !/^[a-f0-9]{32}$/.test(pending.transaction)) {
    throw new Error('La transacción de recuperación no es válida; no se ha aplicado nada');
  }
  const text = `Recuperar en «${project}» · ${PLAN_VERBO[pending.op] || pending.op}\n\n${efectosTexto(pending)}`
    + `\n\nTransacción: ${pending.transaction}\nSe completará solo esta acción interrumpida. `
    + 'Los cambios externos en conflicto se conservarán y bloquearán la recuperación. ¿Continuar?';
  if (!dialogs.confirm(text)) return null;
  return postJson('/api/tareas/recuperar', { project, transaction: pending.transaction, confirmar: true });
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
export function applyTheme(mode = store.get('theme') || 'dark') {
  if (!MODES.includes(mode)) mode = 'dark';
  document.documentElement.dataset.theme = mode === 'dark' || (mode === 'auto' && dark()) ? 'dark' : 'light';
  document.documentElement.dataset.mode = mode;
  const b = $('theme');
  if (b) { b.querySelector('span').textContent = MODE_LABEL[mode]; b.title = `Tema: ${MODE_LABEL[mode]} (pulsa para cambiar)`; }
  return mode;
}
export function cycleTheme() {
  const cur = document.documentElement.dataset.mode || 'dark';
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
