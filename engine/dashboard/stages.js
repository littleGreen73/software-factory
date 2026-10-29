// Definición de las etapas de la fábrica y los textos de sus tooltips (fuente única para ambas pestañas).
// Cada etapa: quién la hace, qué hace, qué entra, qué sale y cuándo se da por «hecha».

export const DEV_STAGES = [
  { key: 'spec', nombre: 'Spec', corto: 'Especificación',
    quien: 'Agente spec_writer (IA)',
    que: 'Lee la tarea y el contexto del proyecto y redacta la especificación (SPEC-NNN) con requisitos y criterios. Si la tarea cita una spec ya aprobada en Diseño, esta etapa se salta.',
    entra: 'Tarea de la cola + convenciones, principios y decisiones', sale: 'SPEC-NNN en la bóveda',
    listo: 'La spec existe en disco (o viene aprobada de Diseño)' },
  { key: 'build', nombre: 'Build', corto: 'Código + tests',
    quien: 'Agente builder (IA)',
    que: 'Programa primero los tests y después el código, en una rama aparte (factory/T-xxx) dentro de un worktree aislado. Hace commit.',
    entra: 'Spec + contexto (y los fallos del reviewer, si los hay)', sale: 'Rama con código y tests',
    listo: 'El agente declara LISTO con los tests en verde' },
  { key: 'review', nombre: 'Review', corto: 'Revisión y riesgo',
    quien: 'Agente reviewer (IA) + guardia automática',
    que: 'Revisa el cambio contra la spec y los principios y clasifica el riesgo. La guardia busca secretos y rutas sensibles antes de que el reviewer vea nada. Hasta 3 vueltas con el builder.',
    entra: 'Diff de la rama + spec + contexto', sale: 'Veredicto OK / FALLOS y riesgo bajo / alto',
    listo: 'Veredicto OK' },
  { key: 'tests', nombre: 'Tests', corto: 'Puerta de calidad',
    quien: 'Motor (automático)',
    que: 'Ejecuta el comando de tests del proyecto con tiempo máximo. Si fallan, vuelve a Build con el resultado.',
    entra: 'Rama con el cambio', sale: 'Tests en verde o en rojo',
    listo: 'Tests en verde' },
  { key: 'cierre', nombre: 'Cierre', corto: 'Merge o PR',
    quien: 'Motor + persona si el riesgo es alto',
    que: 'Riesgo bajo: merge en el repo de trabajo. Riesgo alto: no se fusiona; queda la rama (o un PR en borrador) para que lo revises tú. Mueve la tarea a «done» y anota la bitácora con versión de prompt y modelo.',
    entra: 'Rama con review OK y tests en verde', sale: 'Merge o PR + entrada en la bitácora',
    listo: 'Tarea en «done»' },
];

export const DESIGN_STAGES = [
  { key: 'propuesta', nombre: 'Propuesta', corto: 'Kickoff',
    quien: 'Tú + IA (prompt prop_inicial)',
    que: 'Tras la reunión inicial, sube el material bruto y redacta la propuesta con el diagnóstico (ODD), las fases y el panel de estado.',
    entra: 'Reunión, notas, Excel del cliente', sale: 'PROP-NN y 00_STATUS_CLIENTE rellenado',
    listo: 'Hay propuesta y el STATUS ya no es la plantilla' },
  { key: 'wiki', nombre: 'Wiki', corto: 'Memoria del proyecto',
    quien: 'IA (prompt wiki_compilar) + tú resuelves dudas',
    que: 'Compila el material nuevo en notas (reuniones, contexto, temas, glosario). Lo que contradice algo ya sabido va a revisar/, sin decidir por su cuenta.',
    entra: 'inputs_cliente/', sale: 'wiki/, index.md y log.md',
    listo: 'Hay notas compiladas a partir del material' },
  { key: 'requisitos', nombre: 'Requisitos', corto: 'REQ · ODD',
    quien: 'IA (prompt req_analisis) + tú',
    que: 'Documenta el dolor principal, los objetivos de negocio y los requisitos funcionales (RF-01, RF-02…) con criterios de aceptación.',
    entra: 'Material del cliente y wiki', sale: 'REQ-NN con RF numerados',
    listo: 'Existe un REQ con al menos un RF' },
  { key: 'specs', nombre: 'Specs', corto: 'SPEC-NNN',
    quien: 'Tú + IA (prompt spec_revision)',
    que: 'Una spec por función, con historias, requisitos FR y criterios SC. Se revisa y se aprueba: nada se planifica ni se implementa sin spec aprobada.',
    entra: 'RF del REQ', sale: 'SPEC-NNN aprobadas',
    listo: 'Sin [NECESITA ACLARACIÓN] y con los principios cumplidos (Estado: Aprobada)' },
  { key: 'arquitectura', nombre: 'Arquitectura', corto: 'TEC-01',
    quien: 'IA (prompt tec_arquitectura) + tú',
    que: 'Diseña la arquitectura y parte el trabajo en tareas atómicas T-xxx, cada una ligada a su spec (RF = SPEC-NNN/FR-xxx). Las decisiones quedan en DEC-xx.',
    entra: 'REQ y specs aprobadas', sale: 'TEC-01 con tablas de tareas',
    listo: 'El TEC tiene tareas con el formato del backlog (8 columnas)' },
  { key: 'backlog', nombre: 'Backlog', corto: 'A Desarrollo',
    quien: 'Tú (botón «Enviar a Desarrollo»)',
    que: 'Pasa las tareas del TEC a la cola de la factory. Las que citan una spec aprobada se construyen contra ella, sin volver a especificar.',
    entra: 'Tareas del TEC-01', sale: 'tasks/pending/T-xxx.md',
    listo: 'Todas las tareas del TEC están en la cola' },
];

// Cómo se lanza en Claude Code el prompt de cada etapa de Diseño (la panel no ejecuta IA; solo carga y muestra)
export const DESIGN_PROMPTS = {
  propuesta: 'ejecuta prompts/prop_inicial.md',
  wiki: 'ejecuta prompts/wiki_compilar.md',
  requisitos: 'ejecuta prompts/req_analisis.md',
  specs: 'ejecuta prompts/spec_revision.md sobre la spec que quieras aprobar',
  arquitectura: 'ejecuta prompts/tec_arquitectura.md',
};

export const ESTADO = {
  ok: ['Hecho', 'ok'], active: ['En curso', 'wip'], paused: ['Pausada', 'warn'], bad: ['Con fallos', 'bad'],
  wip: ['En borrador', 'wip'], empty: ['Pendiente', ''],
};
