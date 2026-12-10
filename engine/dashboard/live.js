// Barra de actividad en vivo (pestaña Desarrollo): qué hace el agente ahora mismo, no solo que giren las ruedas.
// Lee /api/live cada 2 s mientras la pestaña está a la vista; el cronómetro corre en el cliente.
import { $, E, chip, getJson, hace } from './ui.js';
import { poll } from './poll.js';

let clock = null, current = null;
const mmss = ms => { const s = Math.max(0, Math.floor(ms / 1000)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`; };
const FRESCO_MS = 3 * 60 * 1000;   // sin eventos durante 3 min con la tarea «en curso»: se avisa de que puede estar atascado

export function liveHTML(l) {
  if (!l) return '<div class="muted small">Sin conexión con la actividad.</div>';
  const ahora = Date.now();
  const t0 = l.inicio ? new Date(l.inicio).getTime() : null;
  const tU = l.ultimaTs ? new Date(l.ultimaTs).getTime() : null;
  const enCurso = l.estado === 'en curso';
  const pausada = l.estado === 'pausada' || l.estado === 'interrumpida';
  const trabajando = enCurso && !l.terminada;
  const silencio = trabajando && tU && ahora - tU > FRESCO_MS;
  let cls = 'idle', titulo, detalle = '';
  if (pausada) { cls = 'warn'; titulo = `Tarea ${E(l.tarea)} ${l.estado}`; detalle = `${l.motivo || 'sin motivo registrado'}: resuélvelo y vuelve a lanzar el motor.`; }
  else if (trabajando) {
    cls = silencio ? 'warn' : 'wip';
    titulo = `${l.agente ? `<b>${E(l.agente)}</b> · ` : ''}${E(l.ultima || 'Trabajando…')}`;
    detalle = silencio ? `Sin novedades desde ${hace(new Date(l.ultimaTs))}: puede estar pensando o atascado.` : '';
  } else if (enCurso) { cls = 'wip'; titulo = `Tarea ${E(l.tarea)}: preparando la siguiente etapa${l.etapa ? ` (${E(l.etapa)})` : ''}`; }
  else { titulo = l.ultima ? `Inactiva · última actividad: ${E(l.ultima)}` : 'Inactiva · no hay ninguna tarea en curso'; if (l.ultimaTs) detalle = `hace ${hace(new Date(l.ultimaTs)).replace(/^hace /, '')}`; }
  const reloj = trabajando && t0 ? `<span class="chip live-el" data-t0="${t0}" title="Tiempo desde que arrancó esta llamada">${mmss(ahora - t0)}</span>` : '';
  const chips = [
    l.tarea && (enCurso || pausada) ? chip(`${l.tarea}${l.vuelta ? ` · vuelta ${l.vuelta}` : ''}`) : '',
    l.etapa && enCurso ? chip(`etapa ${l.etapa}`) : '',
    l.herramientas && trabajando ? chip(`${l.herramientas} herramienta${l.herramientas === 1 ? '' : 's'}`) : '',
    l.modelo && trabajando ? chip(l.proveedor ? `${l.proveedor} · ${l.modelo}` : l.modelo) : '',
    l.cuota && l.cuota.uso != null ? chip(`cuota ${l.cuota.limite === 'seven_day' ? 'semanal' : l.cuota.limite === 'five_hour' ? '5 h' : E(l.cuota.limite)} ${Math.round(l.cuota.uso * 100)}%`, l.cuota.uso >= 0.9 ? 'bad' : l.cuota.uso >= 0.75 ? 'warn' : '') : '',
  ].join('');
  const lista = l.recientes.length
    ? `<details class="live-more"><summary>Últimas acciones · ${l.recientes.length}</summary><ul class="list">${l.recientes.map(r => `<li><span class="dot ${/error/.test(r.texto) ? 'warn' : 'ok'}"></span><div class="main"><div class="live-a" title="${E(r.texto)}">${E(r.texto)}</div></div><span class="muted small">${E((r.ts || '').slice(11, 19))}</span></li>`).join('')}</ul></details>`
    : '';
  return `<div class="live-main"><span class="dot ${cls}${trabajando && !silencio ? ' pulse' : ''}" aria-hidden="true"></span>
    <div class="live-t"><div class="live-h" role="status">${titulo}</div>${detalle ? `<div class="sub">${detalle}</div>` : ''}</div>
    ${reloj}<div class="chips live-c">${chips}</div></div>${lista}`;
}

function paint(l) {
  const el = $('live-bar');
  if (!el) return;
  const abierto = el.querySelector('details')?.open;
  current = l;
  el.innerHTML = liveHTML(l);
  if (abierto) el.querySelector('details')?.setAttribute('open', '');
}
async function pollLive(project) {
  if (!project || !$('live-bar')) return;
  try { paint(await getJson(`/api/live?project=${encodeURIComponent(project)}`)); } catch { paint(null); }
}

// Se llama tras cada render de Desarrollo; con `project` vacío (otra pestaña) se detienen los temporizadores
export function startLive(project) {
  poll.quitar('live'); clearInterval(clock); clock = null;
  if (!project || !$('live-bar')) return;
  pollLive(project);
  poll.registrar('live', 2000, () => !!$('live-bar'), () => pollLive(project));
  clock = setInterval(() => {
    document.querySelectorAll('.live-el').forEach(e => { e.textContent = mmss(Date.now() - Number(e.dataset.t0)); });
  }, 1000);
}
export const liveState = () => current;
