// Editor de Markdown del panel: abre un .md de la bóveda (o un borrador nuevo de la IA) con vista previa, sin salir a Obsidian.
// El servidor confina todo a vault/, avisa si el fichero cambió fuera y guarda una copia previa.
import { $, E, getJson, postJson, toast } from './ui.js';
import { mdToHtml } from './md.js';

let dlg = null;
const st = { project: '', ruta: '', nuevo: false, nombre: '', version: '', orig: '' };

const dirty = () => $('me-ta').value !== st.orig;
function estado() {
  $('me-t').textContent = st.nuevo ? 'Documento nuevo → documentos-ia/' : st.ruta;
  $('me-s').textContent = dirty() ? 'cambios sin guardar' : st.nuevo ? '' : 'guardado';
  $('me-save').disabled = !dirty() && !st.nuevo;
}
function previa() { $('me-pv').innerHTML = $('me-ta').value.trim() ? mdToHtml($('me-ta').value) : '<p class="muted">Vista previa vacía.</p>'; }
function cerrar() {
  if (dirty() && !confirm('Hay cambios sin guardar. ¿Cerrar y perderlos?')) return;
  dlg.close();
}
async function guardar() {
  const markdown = $('me-ta').value;
  try {
    const r = st.nuevo
      ? await postJson('/api/md/crear', { project: st.project, nombre: st.nombre, markdown })
      : await postJson('/api/md/guardar', { project: st.project, ruta: st.ruta, markdown, version: st.version });
    Object.assign(st, { ruta: r.ruta, version: r.version, nuevo: false, orig: markdown });
    estado(); toast(r.sinCambios ? 'Sin cambios' : `Guardado en ${r.ruta}`);
  } catch (e) { toast(e.message, 'bad'); }
}
function build() {
  if (dlg) return;
  dlg = document.createElement('dialog');
  dlg.className = 'mded';
  dlg.setAttribute('aria-label', 'Editor de Markdown');
  dlg.innerHTML = `<div class="mded-h"><b id="me-t"></b><span id="me-s" class="muted small"></span><span class="sp"></span><button class="btn sm" id="me-save" type="button">Guardar</button><button class="btn sec sm" id="me-close" type="button">Cerrar</button></div>
    <div class="mded-b"><textarea id="me-ta" spellcheck="false" aria-label="Contenido Markdown"></textarea><div id="me-pv" class="md" aria-label="Vista previa"></div></div>`;
  document.body.append(dlg);
  $('me-ta').addEventListener('input', () => { estado(); previa(); });
  $('me-ta').addEventListener('keydown', e => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') { e.preventDefault(); guardar(); } });
  $('me-save').addEventListener('click', guardar);
  $('me-close').addEventListener('click', cerrar);
  dlg.addEventListener('cancel', e => { e.preventDefault(); cerrar(); });
}

// Selecciona una línea (1-based) del textarea y la deja visible
export function lineaRango(texto, linea) {
  const lineas = String(texto).split('\n'), n = Math.min(Math.max(1, Number(linea) | 0), lineas.length);
  const a = lineas.slice(0, n - 1).join('\n').length + (n > 1 ? 1 : 0);
  return [a, a + lineas[n - 1].length, n];
}
function irALinea(linea) {
  if (!linea) return;
  const ta = $('me-ta'), [a, b, n] = lineaRango(ta.value, linea);
  ta.focus(); ta.setSelectionRange(a, b);
  ta.scrollTop = Math.max(0, (n - 4) * (parseFloat(getComputedStyle(ta).lineHeight) || 20));
}

// ruta: relativa a la bóveda (o absoluta dentro de ella) · nuevo: { nombre, markdown } para un borrador que aún no existe · linea: 1-based
export async function openEditor(project, ruta, nuevo, linea = 0) {
  build();
  // Mismo documento ya abierto: se reutiliza (no se recarga ni se pierden cambios), solo salta a la línea
  if (!nuevo && dlg.open && st.project === project && !st.nuevo && (st.ruta === ruta || String(ruta).replace(/\\/g, '/').endsWith('/' + st.ruta))) { irALinea(linea); return; }
  if (!nuevo && dlg.open && dirty() && !confirm('Hay cambios sin guardar. ¿Abrir otro documento y perderlos?')) return;
  try {
    if (nuevo) Object.assign(st, { project, ruta: '', nuevo: true, nombre: nuevo.nombre || 'documento', version: '', orig: '' }), $('me-ta').value = nuevo.markdown || '';
    else { const r = await getJson(`/api/md?project=${encodeURIComponent(project)}&ruta=${encodeURIComponent(ruta)}`); Object.assign(st, { project, ruta: r.ruta, nuevo: false, version: r.version, orig: r.markdown }); $('me-ta').value = r.markdown; }
  } catch (e) { toast(e.message, 'bad'); return; }
  estado(); previa();
  if (!dlg.open) dlg.showModal();
  $('me-ta').focus();
  irALinea(linea);
}

// Cualquier botón con data-md="ruta" (y opcional data-linea) abre el editor del proyecto actual
export function bindEditor(getProject) {
  document.addEventListener('click', e => { const b = e.target.closest('[data-md]'); if (b) { e.preventDefault(); openEditor(getProject(), b.dataset.md, null, Number(b.dataset.linea) || 0); } });
}
