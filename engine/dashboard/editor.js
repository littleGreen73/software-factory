// Punto de entrada único para abrir un .md de la bóveda: todo `data-md` (fichas, tarjetas, wiki, dudas, backlinks, REQ/FR/RF)
// abre el documento en la vista Documentos (pestañas, Editar/Dividido/Leer, barra de formato…) con salto a línea.
// No hay otro editor: el diálogo simple antiguo (Guardar/Cerrar, sin vista previa) se retiró.

let navegar = null;
// abrir(project, ruta, linea): lo inyecta app.js (cierra fichas/paneles, va a Documentos y abre la pestaña)
export function setAbridor(fn) { navegar = fn; }
// ruta: relativa a la bóveda (o absoluta dentro de ella) · linea: 1-based (0 = sin salto)
export function openEditor(project, ruta, linea = 0) {
  if (!navegar) throw new Error('El editor de documentos no está listo');
  return navegar(project, ruta, Number(linea) || 0);
}
// Datos de un elemento con data-md: { ruta, linea }
export const destinoMd = el => ({ ruta: el.dataset.md, linea: Number(el.dataset.linea) || 0 });

// Cualquier elemento con data-md="ruta" (y opcional data-linea) abre ese documento en la vista Documentos
export function bindEditor(getProject, abrir, doc = document) {
  if (abrir) setAbridor(abrir);
  doc.addEventListener('click', e => {
    const b = e.target.closest?.('[data-md]'); if (!b) return;
    e.preventDefault();
    const { ruta, linea } = destinoMd(b);
    openEditor(getProject(), ruta, linea);
  });
}