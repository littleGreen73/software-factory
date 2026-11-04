// Tutorial interactivo: pasos sobre el proyecto «demo» que genera el propio tutorial (y borra al terminar).
// Lógica pura y comprobable: qué pide cada paso y cuándo se considera hecho a partir de una foto del panel.
export const TUTORIAL_KEY = 'factory.tutorial.v2';
export const DEMO = 'demo';
export const ETAPAS_MOTOR = 7;

const tieneId = (lista, id) => (lista || []).some(f => String(f).startsWith(id));
const abierto = (snap, re) => (snap.eventos || []).some(e => e.tipo === 'abrir' && re.test(e.ruta || ''));

// Cada paso: qué es (texto), qué tienes que hacer (haz), dónde mirar (foco: selector que se resalta), botón propio del
// tutorial (accion) y qué datos pide al servidor para comprobarse (necesita: demo | design | status | chat).
export const PASOS = [
  { key: 'generar', titulo: 'Crea el proyecto de práctica', fase: 'Inicio', accion: 'generar', necesita: ['demo'],
    texto: 'El tutorial genera un proyecto «demo» desechable: una bóveda (documentos) y un repositorio de código (una lista de compras en Node). Si ya existía otro «demo», se aparta como copia de respaldo; nunca se borra.',
    haz: 'Pulsa «Generar el demo». Se seleccionará solo en el selector de proyecto.',
    hecho: s => s.demo?.existe === true && s.proyecto === DEMO },
  { key: 'diseno', titulo: 'Abre la vista Diseño', fase: 'Diseño', foco: '#nav [data-tab="diseno"]',
    texto: 'Diseño recorre las etapas desde la idea hasta las tareas: propuesta, wiki, requisitos, specs, arquitectura y backlog. La tarjeta resaltada en verde es la siguiente acción recomendada.',
    haz: 'Pulsa «Diseño» en la barra lateral.', hecho: s => s.vista === 'diseno' },
  { key: 'propuesta', titulo: 'Lee la propuesta', fase: 'Diseño', foco: '.dcard[data-stage="propuesta"]',
    texto: 'La propuesta (PROP-01) fija el alcance, las fases (F1 añadir productos, F2 quitarlos) y lo que queda fuera.',
    haz: 'En la tarjeta «Propuesta», abre PROP-01: se abre en el editor de Documentos.', hecho: s => abierto(s, /PROP-01/) },
  { key: 'duda', titulo: 'Resuelve la duda pendiente', fase: 'Diseño', foco: '.dcard[data-stage="wiki"]', necesita: ['design'],
    texto: 'Al compilar el wiki, lo que se contradice no se decide solo: queda como duda en revisar/ para que la decidas tú (aquí: ¿se admiten cantidades negativas?).',
    haz: 'Vuelve a Diseño; en la tarjeta «Wiki» abre las dudas y pulsa «Marcar como resuelta».', hecho: s => s.design?.docs?.dudas === 0 },
  { key: 'requisitos', titulo: 'Revisa los requisitos', fase: 'Diseño', foco: '.dcard[data-stage="requisitos"]',
    texto: 'El REQ traduce la propuesta en requisitos funcionales (RF-01, RF-02) con criterios comprobables.',
    haz: 'En Diseño, tarjeta «Requisitos», abre REQ-F1-01.', hecho: s => abierto(s, /REQ-F1-01/) },
  { key: 'spec', titulo: 'Aprueba la SPEC-002', fase: 'Diseño', foco: '.dcard[data-stage="specs"]', necesita: ['design'],
    texto: 'Una tarea que cita una spec en Borrador espera en la cola. Aprobarla es una decisión tuya y se hace en el propio documento.',
    haz: 'Abre SPEC-002 en Diseño → Specs y pulsa «Aprobar spec» en su ficha (también puedes editar la línea Estado en el .md).',
    hecho: s => (s.design?.docs?.specs || []).some(x => x.id === 'SPEC-002' && x.aprobada) },
  { key: 'arquitectura', titulo: 'Mira tareas y dependencias', fase: 'Diseño', foco: '.dcard[data-stage="arquitectura"]',
    texto: 'El TEC-01 contiene la tabla Backlog: de ahí salen T-001 y T-002 (fase F1) y T-003 (fase F2). T-002 depende de T-001, y T-003 (fase F2) depende de T-002: el motor respeta ese orden y no pasa a otra fase si la anterior no ha terminado (salvo urgente/hotfix).',
    haz: 'En Diseño, tarjeta «Arquitectura», abre TEC-01 y localiza la tabla Backlog.', hecho: s => abierto(s, /TEC-01/) },
  { key: 'enviar', titulo: 'Envía las tareas de F1 a Desarrollo', fase: 'Diseño', foco: '[data-act="handoff"], .dcard[data-stage="backlog"]', necesita: ['status'],
    texto: 'Las tareas del Backlog del TEC-01 (las que acabas de ver) se envían a la cola desde la subpestaña «Backlog» de Diseño. «Enviar a Desarrollo» solo las deja en la cola: no arranca el motor ni gasta cuota. Antes ves el plan y lo confirmas.',
    haz: 'En Diseño → Backlog, pulsa «Enviar a Desarrollo», deja marcadas T-001 y T-002 y confirma.',
    hecho: s => ['T-001', 'T-002'].every(id => tieneId(s.status?.pendientes, id) || tieneId(s.status?.hechas, id) || s.status?.state?.id === id) },
  { key: 'ficha', titulo: 'Abre la ficha de T-002', fase: 'Desarrollo', foco: '#nav [data-tab="tareas"]',
    texto: 'La ficha de una tarea reúne su spec, su etapa, sus dependencias, sus commits y sus acciones (poner en espera, devolver, descartar).',
    haz: 'Ve a «Tareas» y pulsa T-002 para abrir su ficha. Fíjate en «Depende de» (T-001) y en los botones para cambiar su prioridad sin editar el .md.', hecho: s => /\/T-002$/.test(s.hash || '') },
  { key: 'motor', titulo: 'Simula el motor', fase: 'Desarrollo', foco: '#nav [data-tab="desarrollo"]', accion: 'simular', necesita: ['demo'],
    texto: 'El motor real toma la tarea; el builder la construye en una rama; el reviewer la revisa viendo solo el diff, la spec y los tests; se pasan los tests y se cierra. Aquí se simula sin IA ni cuota, y la revisión fallará una vez para que veas el ciclo de corrección. Los tests sí se ejecutan de verdad.',
    haz: s => (s.demo?.motor || 0) > 0 || s.vista === 'desarrollo' ? 'Pulsa «Simular siguiente etapa» (o «Simular hasta el cierre») y mira cómo cambia la tarjeta «Ahora».' : 'La primera vez, ve a «Desarrollo»; pulsar «Simular» también te lleva allí. Después puedes simular desde cualquier vista.', hecho: s => (s.demo?.motor || 0) >= ETAPAS_MOTOR },
  { key: 'documentos', titulo: 'Edita un documento', fase: 'Documentos', foco: '#nav [data-tab="documentos"]',
    texto: 'Documentos es el editor de la bóveda: árbol, pestañas, vista previa, wikilinks y backlinks. Si el fichero cambió por fuera, te avisa antes de sobrescribir.',
    haz: 'Abre «Documentos», edita cualquier nota del demo (por ejemplo, la BITACORA) y pulsa Guardar.',
    hecho: s => (s.eventos || []).some(e => e.tipo === 'guardar') },
  { key: 'chat', titulo: 'Aplica un cambio propuesto en el chat', fase: 'Consola', foco: '#codock, #nav [data-consola]', necesita: ['chat'],
    texto: 'La opción «Consola» del menú lateral abre una tarjeta flotante y solo se recoge si pulsas «Consola» otra vez (o Esc). El chat con IA responde sobre el proyecto y su bóveda. Si propone cambiar un documento, lo ves como diff y solo se aplica si pulsas Aplicar. La conversación de ejemplo ya está escrita: no se llama a la IA.',
    haz: 'Abre «Consola» → «Chat con la IA», elige la conversación «¿Qué dice la bóveda sobre las cantidades?…» y pulsa «Aplicar».', hecho: s => s.chat?.aplicado === true },
  { key: 'pausa', titulo: 'Pausa por cuota y reanudación', fase: 'Desarrollo', foco: '#nav [data-tab="desarrollo"]', accion: 'pausa', necesita: ['status'],
    texto: 'Si el proveedor se queda sin cuota, la tarea queda en pausa, no terminada. Se reanuda cuando resuelves el motivo. El coste sin medir es desconocido, no cero.',
    haz: 'Pulsa «Simular pausa por cuota»: aparece un aviso ⚠ con número en «Desarrollo» del menú lateral. Ábrelo, mira T-002 pausada y pulsa «Reanudar»: el aviso desaparece y T-002 sale como reanudada.',
    hecho: s => (s.eventos || []).some(e => e.tipo === 'reanudar') && s.status?.state?.status !== 'pausada' },
  { key: 'fin', titulo: '¡Hecho!', fase: 'Fin', accion: 'borrar', necesita: ['demo'],
    texto: 'Has recorrido el ciclo completo sin gastar cuota. En tu proyecto real, el motor y el chat sí usan IA: revisa el proveedor, los permisos y los límites antes de ejecutar.',
    haz: 'Pulsa «Borrar el demo y salir». El demo desaparece y vuelves a tu proyecto.', hecho: s => s.demo?.existe === false },
];

export function initialProgress() {
  return { version: 2, offered: false, enabled: false, activo: false, paso: 0, hechos: [], eventos: [], anterior: '' };
}
const evento = e => ({ tipo: String(e.tipo || '').slice(0, 20), ruta: String(e.ruta || '').slice(0, 300) });
export function normalizeProgress(v) {
  if (!v || v.version !== 2) return { ...initialProgress(), offered: v?.offered === true };
  const keys = new Set(PASOS.map(p => p.key));
  return {
    version: 2, offered: v.offered === true, enabled: v.enabled === true, activo: v.activo === true,
    paso: Number.isInteger(v.paso) ? Math.min(Math.max(v.paso, 0), PASOS.length - 1) : 0,
    hechos: [...new Set((Array.isArray(v.hechos) ? v.hechos : []).filter(k => keys.has(k)))],
    eventos: (Array.isArray(v.eventos) ? v.eventos : []).filter(e => e && typeof e.tipo === 'string').slice(-40).map(evento),
    anterior: typeof v.anterior === 'string' && v.anterior !== DEMO ? v.anterior.slice(0, 100) : '',
  };
}
// Marca el paso actual como hecho si la foto lo cumple (nunca desmarca: volver atrás no deshace lo aprendido)
export function evaluar(progress, snap) {
  const p = normalizeProgress(progress), paso = PASOS[p.paso];
  if (p.hechos.includes(paso.key) || !paso.hecho({ ...snap, eventos: p.eventos })) return p;
  return { ...p, hechos: [...p.hechos, paso.key] };
}
export function transition(progress, action, extra = {}) {
  const p = normalizeProgress(progress), paso = PASOS[p.paso];
  if (action === 'enable') return { ...p, offered: true, enabled: true };
  if (action === 'disable' || action === 'skip') return { ...p, offered: true, enabled: false, activo: false };
  if (action === 'start') return { ...p, offered: true, enabled: true, activo: true, anterior: extra.anterior && extra.anterior !== DEMO ? String(extra.anterior).slice(0, 100) : p.anterior };
  if (action === 'pause') return { ...p, activo: false };
  if (action === 'reset') return { ...initialProgress(), offered: true, enabled: p.enabled, anterior: p.anterior };
  if (action === 'event') return { ...p, eventos: [...p.eventos, evento(extra)].slice(-40) };
  if (action === 'saltar') return { ...p, hechos: [...new Set([...p.hechos, paso.key])], paso: Math.min(p.paso + 1, PASOS.length - 1) };
  if (action === 'next' && p.hechos.includes(paso.key)) return { ...p, paso: Math.min(p.paso + 1, PASOS.length - 1) };
  if (action === 'back') return { ...p, paso: Math.max(0, p.paso - 1) };
  if (action === 'finish') return { ...initialProgress(), offered: true, enabled: p.enabled };
  return p;
}
export function loadProgress(storage) {
  const raw = storage.getItem(TUTORIAL_KEY);
  if (raw === null) return { ...initialProgress(), offered: storage.getItem('factory.tutorial.v1') !== null };
  return normalizeProgress(JSON.parse(raw));
}
export function saveProgress(storage, progress) {
  storage.setItem(TUTORIAL_KEY, JSON.stringify(normalizeProgress(progress)));
}
