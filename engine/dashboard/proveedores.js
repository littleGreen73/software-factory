// Vista «Proveedores»: reparto de llamadas por proveedor de IA en un gráfico de rosca, con coste, tiempo y peticiones premium, y la cuota que informa el CLI.
import { E, chip, getJson, formatCostUSD } from './ui.js';

const COLOR = { claude: 'var(--accent)', copilot: 'var(--ok)', codex: 'var(--warn)', 'openai-api': 'var(--accent)', 'anthropic-api': 'var(--accent)', 'gemini-api': 'var(--ok)', 'deepseek-api': 'var(--warn)' };
const color = p => COLOR[p] || 'var(--idle)';
const mins = ms => { const s = Math.round((ms || 0) / 1000); return s >= 3600 ? `${Math.floor(s / 3600)} h ${Math.round((s % 3600) / 60)} min` : s >= 60 ? `${Math.round(s / 60)} min` : `${s} s`; };

let cuota = {};
export async function loadCuota(project) {
  try { const l = await getJson(`/api/live?project=${encodeURIComponent(project)}`); cuota[project] = l?.cuota || null; } catch { cuota[project] = null; }
}

function rosca(items, total) {
  const R = 52, C = 2 * Math.PI * R;
  let acc = 0;
  const arcs = items.map(p => {
    const frac = total ? p.llamadas / total : 0, len = frac * C;
    const el = `<circle class="rs-arc" cx="70" cy="70" r="${R}" fill="none" stroke="${color(p.proveedor)}" stroke-width="16" stroke-dasharray="${Math.max(len - 2, 0).toFixed(2)} ${(C - Math.max(len - 2, 0)).toFixed(2)}" stroke-dashoffset="${(-acc).toFixed(2)}" transform="rotate(-90 70 70)"><title>${E(p.proveedor)}: ${p.llamadas} llamadas</title></circle>`;
    acc += len;
    return el;
  }).join('');
  return `<svg class="rosca" viewBox="0 0 140 140" role="img" aria-label="Reparto de llamadas por proveedor"><circle cx="70" cy="70" r="${R}" fill="none" stroke="var(--track)" stroke-width="16"/>${arcs}<text x="70" y="68" class="rs-n">${total}</text><text x="70" y="86" class="rs-l">llamadas</text></svg>`;
}

export function proveedoresHTML(consumo, project) {
  const ps = consumo?.porProveedor || [];
  if (!consumo?.hayDatos || !ps.length) return `<div class="card"><div class="label">Proveedores de IA</div><div class="muted small">Aún no hay llamadas registradas. Cuando la factory ejecute un agente aparecerá aquí el reparto por proveedor.</div></div>`;
  const total = ps.reduce((a, p) => a + p.llamadas, 0), q = cuota[project];
  const leyenda = ps.map(p => `<li class="pv"><i class="pv-dot" style="background:${color(p.proveedor)}"></i><div class="pv-main"><b>${E(p.proveedor)}</b> <span class="muted small">${Math.round((p.llamadas / total) * 100)} % · ${p.llamadas} llamada${p.llamadas === 1 ? '' : 's'}</span></div><div class="pv-k"><span title="Precio de lista de la API; las llamadas sin USD no son gratuitas">${formatCostUSD(p.costUSD, p.sinCosteUSD)}</span><span class="muted small">${mins(p.wallMs)}</span>${p.premium ? chip(`${p.premium} premium`) : ''}${p.timeouts ? chip(`${p.timeouts} timeout`, 'warn') : ''}</div></li>`).join('');
  const cuotaTxt = q && q.uso != null ? `<div class="pv-q">${chip(`cuota ${q.limite === 'seven_day' ? 'semanal' : q.limite === 'five_hour' ? '5 h' : E(q.limite)} ${Math.round(q.uso * 100)} %`, q.uso >= 0.9 ? 'bad' : q.uso >= 0.75 ? 'warn' : '')}<span class="muted small">la informa el CLI de Claude; Copilot cuenta peticiones premium y Codex no informa de cuota.</span></div>` : '';
  return `<div class="card pvcard"><div class="label">Proveedores de IA · reparto de llamadas</div>
    <div class="pv-body">${rosca(ps, total)}<ul class="pv-list">${leyenda}</ul></div>${cuotaTxt}
      <div class="sub">El proveedor de cada rol y el respaldo por cuota se configuran en la sección Configuración. * Coste a precio de lista de la API: con suscripción o peticiones premium no es lo que pagas.</div></div>`;
}

let consumoAbierto = false;
if (typeof document !== 'undefined') document.addEventListener('toggle', e => { if (e.target.id === 'consumo-ia') consumoAbierto = e.target.open; }, true);
// Tarjeta plegable de consumo para Desarrollo y Diseño: una línea de resumen y, desplegada, el reparto completo
export function consumoCardHTML(consumo, project) {
  const ps = consumo?.porProveedor || [];
  if (!consumo?.hayDatos || !ps.length) return `<div class="consumo consumo-vacio muted small"><b>IA</b> · Aún sin llamadas registradas.</div>`;
  const total = ps.reduce((a, p) => a + p.llamadas, 0), q = cuota[project];
  const coste = ps.reduce((a, p) => a + (p.costUSD || 0), 0), sinCoste = ps.some(p => p.sinCosteUSD);
  const barra = `<span class="cs-bar" aria-hidden="true">${ps.map(p => `<i style="flex:${p.llamadas};background:${color(p.proveedor)}" title="${E(p.proveedor)}: ${p.llamadas}"></i>`).join('')}</span>`;
  const cuotaChip = q && q.uso != null ? chip(`cuota ${q.limite === 'seven_day' ? 'semanal' : q.limite === 'five_hour' ? '5 h' : E(q.limite)} ${Math.round(q.uso * 100)} %`, q.uso >= 0.9 ? 'bad' : q.uso >= 0.75 ? 'warn' : '') : '';
  return `<details class="consumo" id="consumo-ia"${consumoAbierto ? ' open' : ''}><summary><b>IA</b> · ${total} llamada${total === 1 ? '' : 's'} · ${formatCostUSD(coste, sinCoste)} ${barra} ${cuotaChip}</summary>${proveedoresHTML(consumo, project).replace('class="card pvcard"', 'class="pvcard"')}</details>`;
}

    export const provCfg = {};
    export async function loadConfig(project) {
      try { provCfg[project] = await getJson(`/api/proveedores/config?project=${encodeURIComponent(project)}`); } catch (e) { provCfg[project] = { error: e.message, proveedor: 'claude', porRol: {}, respaldo: [], modelosRespaldo: {}, modelos: {}, propios: [], adaptadores: ['claude', 'copilot', 'codex', 'openai-api', 'anthropic-api', 'gemini-api', 'deepseek-api'], integrados: ['claude', 'copilot', 'codex'] }; }
    }
