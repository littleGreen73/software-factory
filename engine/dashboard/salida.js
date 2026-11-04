// Salida de la consola presentada como panel, no como texto en bruto: «Ejecutar la factory» se lee por tarea y por etapa,
// el estado del motor como una ficha y la respuesta de un prompt de la bóveda como documento. Sin DOM: se puede probar en Node.
import { E, chip } from './ui.js';
import { mdToHtml } from './md.js';

const ETAPA = { spec: 'Spec', build: 'Build', review: 'Review', gate: 'Tests', finish: 'Cierre', block: 'Bloqueo' };
const MOTIVO = { cuota: 'se agotó la cuota', auth: 'la sesión de claude caducó', timeout: 'un agente superó el tiempo máximo' };
const RESULTADO = { merge: ['Fusionada en la rama principal', 'ok'], 'pr-creado': ['PR creado para revisión humana', 'wip'], 'pr-pendiente': ['La rama queda para revisión (no se pudo abrir el PR)', 'warn'] };

// Convierte el texto de run.ps1 en tareas con sus etapas: [{ id, riesgo, nota, reanuda, etapas:[{etapa, d}], cierre, pausa, bloqueada }] y avisos sueltos
export function parseRun(lineas) {
  const tareas = [], avisos = [];
  let cur = null;
  for (const l of lineas) {
    let m;
    if ((m = l.match(/^== (T-\d+) \(riesgo declarado: (\w+)\)\s*(?:·\s*(.*))?$/))) { cur = { id: m[1], riesgo: m[2], nota: m[3] || '', etapas: [] }; tareas.push(cur); }
    else if ((m = l.match(/^== Reanudando (T-\d+) en la etapa '(\w+)' \(estado: ([^)]*)\)/))) { cur = { id: m[1], reanuda: m[2], estadoPrevio: m[3], etapas: [] }; tareas.push(cur); }
    else if ((m = l.match(/^(spec|build|review|gate|finish|block|next)\s+(\{.*\})\s*$/))) {
      let d = {}; try { d = JSON.parse(m[2]); } catch { /* línea a medias */ }
      if (cur) cur.etapas.push({ etapa: m[1], d });
    }
    else if ((m = l.match(/^cerrada: riesgo=(\w+) → (\S+)/))) { if (cur) cur.cierre = { riesgo: m[1], resultado: m[2] }; }
    else if ((m = l.match(/^PAUSADA en '(\w+)' por (\w+) \(([^)]*)\)/))) { if (cur) cur.pausa = { etapa: m[1], motivo: m[2], estado: m[3] }; }
    else if (/^BLOQUEADA/.test(l)) { if (cur) cur.bloqueada = true; }
    else if (l.trim()) avisos.push(l.trim());
  }
  return { tareas, avisos };
}

// Una etapa en lenguaje claro: [texto, clase del chip, detalle]
function etapaTexto({ etapa, d }) {
  switch (etapa) {
    case 'spec': return d.blocked ? ['No se pudo redactar la spec', 'bad', 'la tarea es ambigua o no se puede automatizar'] : ['Spec redactada', 'ok', d.spec || ''];
    case 'build': return d.ready ? [`Código y tests listos${d.round ? ` (vuelta ${d.round})` : ''}`, 'ok', ''] : [d.exhausted ? 'El builder no terminó y se agotaron las vueltas' : `El builder no terminó${d.round ? ` (vuelta ${d.round})` : ''}: se reintenta`, d.exhausted ? 'bad' : 'warn', ''];
    case 'review':
      if (d.guard === 'sin-cambios') return ['La rama no tiene ningún cambio: no hay nada que revisar', 'bad', 'la tarea no produjo nada'];
      if (d.guard === 'secretos') return ['La guardia vio un posible secreto: no se envía al reviewer', 'bad', ''];
      return [d.ok ? `Revisión OK · riesgo ${d.risk}` : `Revisión con fallos · riesgo ${d.risk}`, d.ok ? (d.risk === 'alto' ? 'warn' : 'ok') : (d.exhausted ? 'bad' : 'warn'), d.guard === 'rutas-protegidas' ? 'toca rutas protegidas' : ''];
    case 'gate': return d.timeout ? ['Los tests superaron el tiempo máximo', 'bad', ''] : d.passed ? ['Tests en verde', 'ok', ''] : [d.exhausted ? 'Tests en rojo y sin más vueltas' : 'Tests en rojo: vuelve al builder', d.exhausted ? 'bad' : 'warn', ''];
    case 'finish': { const [t, c] = RESULTADO[d.result] || [`Cerrada (${d.result})`, 'ok']; return [t, c, d.prUrl || d.prNote || '']; }
    case 'block': return ['Tarea bloqueada', 'bad', 'mira revisar/ en la bóveda'];
    default: return [etapa, '', ''];
  }
}

export function runHTML(lineas, estado = 'running') {
  const { tareas, avisos } = parseRun(lineas);
  const tarea = t => {
    const filas = t.etapas.map(e => { const [txt, cls, det] = etapaTexto(e); return `<li><span class="dot ${cls === 'ok' ? 'ok' : cls === 'bad' ? 'bad' : cls === 'warn' ? 'warn' : 'wip'}"></span><div class="main"><b>${E(ETAPA[e.etapa] || e.etapa)}</b> · ${E(txt)}${det ? `<div class="sub">${E(det)}</div>` : ''}</div></li>`; }).join('');
    const fin = t.pausa ? chip(`Pausada en ${ETAPA[t.pausa.etapa] || t.pausa.etapa}: ${MOTIVO[t.pausa.motivo] || t.pausa.motivo}`, 'warn')
      : t.bloqueada ? chip('Bloqueada', 'bad')
      : t.cierre ? chip(RESULTADO[t.cierre.resultado]?.[0] || t.cierre.resultado, RESULTADO[t.cierre.resultado]?.[1] || 'ok')
      : ['error', 'parado'].includes(estado) ? chip('Ejecución detenida; revisa el estado de la tarea', 'warn')
      : chip('en marcha…', 'wip');
    return `<div class="co-t"><div class="co-th"><b>${E(t.id)}</b>${t.riesgo ? ` ${chip(`riesgo ${t.riesgo}`, t.riesgo === 'alto' ? 'warn' : '')}` : ''}${t.reanuda ? ` ${chip(`reanudada en ${ETAPA[t.reanuda] || t.reanuda}`)}` : ''}${t.nota ? ` <span class="muted small">${E(t.nota)}</span>` : ''}<span class="co-fin">${fin}</span></div>${filas ? `<ul class="list">${filas}</ul>` : ''}${t.pausa ? `<div class="sub">Resuelve el motivo y vuelve a ejecutar la factory: reanuda donde se quedó.</div>` : ''}</div>`;
  };
  const sueltos = avisos.map(a => `<li><span class="dot"></span><div class="main">${E(a)}</div></li>`).join('');
  if (!tareas.length && !sueltos) return '<div class="muted small">La salida aparecerá aquí.</div>';
  return `${tareas.map(tarea).join('')}${sueltos ? `<ul class="list co-av">${sueltos}</ul>` : ''}`;
}

// Estado del motor (`factory.ps1 -Stage status`)
export function estadoHTML(lineas) {
  const txt = lineas.join('\n').trim();
  let o; try { o = JSON.parse(txt); } catch { return null; }
  if (o.none) return '<div class="co-t"><div class="co-th"><b>Sin tarea en curso</b></div><div class="sub">El motor está libre: la próxima ejecución tomará la primera tarea elegible de la cola.</div></div>';
  const filas = [['Tarea', o.id], ['Siguiente etapa', ETAPA[o.nextStage] || o.nextStage], ['Estado', o.status], ['Vuelta', o.round], ['Spec', o.spec], ['Riesgo declarado', o.declaredRisk], ['Motivo de la pausa', o.pauseReason]].filter(([, v]) => v != null && v !== '');
  return `<div class="co-t"><div class="co-th"><b>${E(o.id || 'Tarea en curso')}</b> ${chip(o.status || 'en curso', o.status === 'en curso' ? 'wip' : 'warn')}</div><dl class="fields">${filas.map(([k, v]) => `<dt>${E(k)}</dt><dd>${E(String(v))}</dd>`).join('')}</dl></div>`;
}

// Publicar en GitHub (publish.ps1): una fila por tarea con su rama, su PR y su base; solo se aceptan enlaces de github.com
export function publicarHTML(lineas) {
  const filas = [], cab = [];
  for (const l of lineas) {
    let m;
    if (/^(SIMULACIÓN|PUBLICANDO)/.test(l)) cab.push(l);
    else if ((m = l.match(/^PR (T-\d+) → (https:\/\/github\.com\/\S+) \(borrador, base ([^,)]+)(?:, Closes #(\d+))?\)/))) filas.push({ id: m[1], cls: 'ok', texto: 'PR en borrador abierto', url: m[2], base: m[3], issue: m[4] });
    else if ((m = l.match(/^Se publicaría (T-\d+): rama (\S+) → PR en borrador sobre (\S+?)(?: \(Closes #(\d+)\))?$/))) filas.push({ id: m[1], cls: 'wip', texto: 'Se abriría un PR en borrador', base: m[3], issue: m[4] });
    else if ((m = l.match(/^Rama (\S+) empujada/))) filas.push({ id: m[1].replace('factory/', ''), cls: 'ok', texto: 'Rama empujada' });
    else if ((m = l.match(/^Omitida (T-\d+): (.*)$/))) filas.push({ id: m[1], cls: '', texto: `Omitida: ${m[2]}` });
    else if ((m = l.match(/^ERROR (T-\d+): (.*)$/))) filas.push({ id: m[1], cls: 'bad', texto: m[2] });
    else if (l.trim()) cab.push(l.trim());
  }
  const fila = f => `<li><span class="dot ${f.cls === 'ok' ? 'ok' : f.cls === 'bad' ? 'bad' : f.cls === 'wip' ? 'wip' : ''}"></span><div class="main"><b>${E(f.id)}</b> · ${E(f.texto)}${f.url ? ` · <a href="${E(f.url)}" target="_blank" rel="noopener noreferrer">abrir PR</a>` : ''}${f.base ? `<div class="sub">sobre ${E(f.base)}${f.issue ? ` · cierra la issue #${E(f.issue)}` : ''}</div>` : ''}</div></li>`;
  return `<div class="co-t">${cab.length ? `<div class="co-th"><b>${E(cab[0])}</b></div>` : ''}${filas.length ? `<ul class="list">${filas.map(fila).join('')}</ul>` : ''}${cab.slice(1).map(c => `<div class="sub">${E(c)}</div>`).join('')}</div>`;
}

// Elige cómo mostrar la salida según la acción; null = texto en bruto
export function salidaHTML(accion, lineas, estado) {
  if (!lineas.length) return null;
  if (accion === 'run') return runHTML(lineas, estado);
  if (accion === 'status') return estadoHTML(lineas);
  if (accion === 'publicar') return publicarHTML(lineas);
  if (accion === 'vault-prompt') return `<div class="md co-md">${mdToHtml(lineas.join('\n'))}</div>`;
  return null;
}
