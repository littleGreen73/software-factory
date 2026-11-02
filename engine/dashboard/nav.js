// Enlaces entre vistas (sin DOM): una etiqueta o fila lleva `data-go` (vista) y, opcionalmente, `data-filtro`, `data-fase` e `data-id` (ficha a abrir).
// Todo se valida aquí: un filtro o un id desconocido se ignora en lugar de romper la vista.
export const VISTAS = ['specs', 'tareas', 'diseno', 'desarrollo', 'estado', 'documentos'];
export const FILTROS = {
  tareas: ['todas', 'Sin enviar', 'En cola', 'En espera', 'En curso', 'Bloqueada', 'Hecha', 'Descartada'],
  specs: ['todas', 'Borrador', 'Aprobada', 'En cola', 'En desarrollo', 'Implementada'],
};
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

export const idValido = id => /^(T|SPEC)-\d+$/.test(String(id || ''));
export const tipoDeFicha = id => idValido(id) ? (String(id).startsWith('SPEC-') ? 'spec' : 'task') : '';
export const faseValida = f => f === 'SIN-FASE' || /^F\d+[a-z]?$/i.test(String(f || ''));

// Normaliza lo que viene de `dataset`: { go, filtro, id, fase } con solo valores permitidos
export function destino(ds = {}) {
  const go = VISTAS.includes(ds.go) ? ds.go : '';
  if (!go) return null;
  const filtro = (FILTROS[go] || []).includes(ds.filtro) ? ds.filtro : 'todas';
  const fase = faseValida(ds.fase) ? ds.fase === 'SIN-FASE' ? ds.fase : 'F' + ds.fase.slice(1).toLowerCase() : '';
  return { go, filtro, id: idValido(ds.id) ? ds.id : '', fase };
}

// Atributos HTML de un enlace entre vistas (todo escapado)
export function goAttrs({ go, filtro = '', id = '', fase = '' }) {
  return `data-go="${esc(go)}"${filtro ? ` data-filtro="${esc(filtro)}"` : ''}${id ? ` data-id="${esc(id)}"` : ''}${fase ? ` data-fase="${esc(fase)}"` : ''}`;
}
// «T-012» de un nombre de fichero (T-012-titulo.md) o de una rama (factory/T-012)
export const idDeTarea = s => (String(s || '').match(/\bT-\d+/) || [''])[0];
