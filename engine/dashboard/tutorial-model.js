import { DESIGN_STAGES, DEV_STAGES } from './stages.js';

export const TUTORIAL_KEY = 'factory.tutorial.v1';
export const LESSONS = [
  { key: 'inicio', nombre: 'Tu espacio de trabajo', que: 'El proyecto reúne una bóveda de conocimiento y un repositorio de código. Este recorrido usa copias ficticias, nunca tu proyecto abierto.', entra: 'Un proyecto ficticio: Lista de compras', sale: 'Entender dónde viven documentos y código', listo: 'Distinguir la demo de una ejecución real', quien: 'Tú', action: 'Explorar el proyecto ficticio', result: 'Bóveda: requisitos y decisiones. Repositorio: código y tests. No se ha registrado ni creado ningún proyecto real.' },
  ...DESIGN_STAGES.map(s => ({ ...s, key: `design-${s.key}`, action: {
    propuesta: 'Revisar propuesta de ejemplo', wiki: 'Compilar notas simuladas',
    requisitos: 'Revisar requisito de ejemplo', specs: 'Aprobar spec de ejemplo',
    arquitectura: 'Examinar tareas y dependencias', backlog: 'Enviar tarea simulada',
  }[s.key], result: {
    propuesta: 'PROP-01: crear una lista de compras. F1: añadir productos; F2: compartir la lista. Revisa alcance y exclusiones antes de continuar.',
    wiki: 'Nota compilada: los productos repetidos se suman. Una contradicción sobre cantidades queda en revisar/ para que decidas tú.',
    requisitos: 'RF-01: añadir un producto. Criterio: un nombre vacío se rechaza y un producto válido aparece en la lista.',
    specs: 'SPEC-001 aprobada solo en la demo. Criterios: validar nombre y cantidad, conservar los productos y cubrirlo con tests.',
    arquitectura: 'T-001 (F1): añadir productos. T-002 (F2): compartir; depende de T-001. Una dependencia pendiente impide avanzar; urgente/hotfix son excepciones explícitas.',
    backlog: 'T-001 está en una cola simulada. Enviar una tarea no arranca el motor. Ejecutarlo en un proyecto real requiere una acción aparte y puede gastar cuota.',
  }[s.key] })),
  ...DEV_STAGES.map(s => ({ ...s, key: `dev-${s.key}`, action: {
    spec: 'Examinar spec de la tarea', build: 'Ver cambio y tests simulados',
    review: 'Leer revisión simulada', tests: 'Corregir y repetir tests simulados', cierre: 'Revisar cierre simulado',
  }[s.key], result: {
    spec: 'La tarea usa SPEC-001, ya aprobada en Diseño: no hace falta volver a generarla. Revisa también los criterios específicos de la tarea.',
    build: 'Cambio propuesto: añadirProducto(nombre, cantidad). Tests preparados: acepta un producto; rechaza nombre vacío. El builder real trabaja en una rama y puede crear commits; aquí no se ejecuta Git.',
    review: 'FALLOS: falta rechazar cantidades negativas. El reviewer pide una corrección. Revisión de IA y guardias no garantizan ausencia de errores: revisa el diff.',
    tests: 'Primera pasada: 2 correctos, 1 fallo. Corrección simulada: validar cantidad > 0. Segunda pasada: 3 correctos. En modo real, fallos pueden devolver la tarea a Build.',
    cierre: 'Review OK, tests correctos. Riesgo bajo puede fusionarse localmente; riesgo alto queda para revisión. Publicar un PR es otra operación y depende de tu configuración. Aquí no se ha fusionado ni publicado nada.',
  }[s.key] })),
  { key: 'documentos', nombre: 'Documentos', quien: 'Tú', que: 'Abre, edita y guarda Markdown; la previa y los backlinks ayudan a navegar. Un cambio externo debe revisarse antes de sobrescribir.', entra: 'Una nota ficticia', sale: 'Una copia didáctica editada', listo: 'Guardar la copia de ejemplo', action: 'Guardar copia didáctica', result: 'Nota guardada únicamente en el progreso local del tutorial, no en la bóveda.' },
  { key: 'chat', nombre: 'Chat y cambios propuestos', quien: 'Tú + IA', que: 'El chat real envía contexto al proveedor y puede gastar cuota. Una propuesta no debe aplicarse sin revisar el diff y confirmar.', entra: 'Una propuesta simulada', sale: 'Aceptar o rechazar un cambio ficticio', listo: 'Tomar una decisión sobre el diff', action: 'Aplicar solo a la copia didáctica', result: 'Propuesta aceptada solo en la demo. Los documentos reales no han cambiado.' },
  { key: 'incidencias', nombre: 'Pausas, coste y recuperación', quien: 'Tú + motor', que: 'Una pausa por cuota, autenticación o timeout no es una tarea terminada. Antes de reanudar, resuelve el motivo y revisa el consumo. Si falta medición, el coste es desconocido, no cero.', entra: 'Una pausa simulada por cuota', sale: 'Comprender cómo reanudar', listo: 'Distinguir pausa de bloqueo', action: 'Resolver pausa simulada', result: 'Pausa resuelta en la demo. En un proyecto real, comprueba cuota/login y relanza el motor para reanudar. Una tarea bloqueada requiere revisar el motivo; no se arregla automáticamente.' },
  { key: 'fin', nombre: 'Listo para tu proyecto', quien: 'Tú', que: 'Has recorrido el flujo sin llamadas de IA, archivos de proyecto ni operaciones Git. Sal del recorrido para volver a tu proyecto; no se ejecutará nada automáticamente.', entra: 'Lo aprendido', sale: 'Una primera tarea pequeña con criterios verificables', listo: 'Revisar alcance, proveedor, permisos y coste antes de ejecutar', action: 'Completar recorrido', result: 'Recorrido completado. Puedes repetirlo desde Configuración general o consultar la ayuda de cada fase.' },
];

export function initialProgress() {
  return { version: 1, offered: false, enabled: false, step: 0, completed: [], note: 'Las cantidades deben ser positivas.', decision: '' };
}
export function normalizeProgress(value) {
  if (!value || value.version !== 1) return initialProgress();
  return {
    version: 1, offered: value.offered === true, enabled: value.enabled === true,
    step: Number.isInteger(value.step) ? Math.min(Math.max(value.step, 0), LESSONS.length - 1) : 0,
    completed: [...new Set((Array.isArray(value.completed) ? value.completed : []).filter(k => LESSONS.some(s => s.key === k)))],
    note: typeof value.note === 'string' ? value.note.slice(0, 2000) : initialProgress().note,
    decision: ['accepted', 'rejected'].includes(value.decision) ? value.decision : '',
  };
}
export function transition(progress, action) {
  const p = normalizeProgress(progress), lesson = LESSONS[p.step];
  if (action === 'enable') return { ...p, offered: true, enabled: true };
  if (action === 'disable' || action === 'skip') return { ...p, offered: true, enabled: false };
  if (action === 'reset') return { ...initialProgress(), offered: true, enabled: p.enabled };
  if (action === 'complete') return { ...p, completed: [...new Set([...p.completed, lesson.key])] };
  if (action === 'next' && p.completed.includes(lesson.key)) return { ...p, step: Math.min(p.step + 1, LESSONS.length - 1) };
  if (action === 'back') return { ...p, step: Math.max(0, p.step - 1) };
  return p;
}
export function loadProgress(storage) {
  const raw = storage.getItem(TUTORIAL_KEY);
  if (raw === null) return initialProgress();
  return normalizeProgress(JSON.parse(raw));
}
export function saveProgress(storage, progress) {
  storage.setItem(TUTORIAL_KEY, JSON.stringify(normalizeProgress(progress)));
}
