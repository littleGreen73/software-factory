# Prompt: Traducción Técnica y Arquitectura (tec_arquitectura.md)

Actúa como Arquitecto de Software Senior y Tech Lead. A partir del documento de requisitos aprobado (REQ-01) en `02_Requisitos_y_Consultoria/`:
1. Diseña la arquitectura técnica de la solución (stack, componentes, flujo de datos).
2. Genera el plan técnico estructurado en tareas atómicas compatibles con GitHub Projects.
3. Reglas de tamaño de cada tarea (si una no las cumple, pártela):
   - se hace en 30–120 minutos y toca **como mucho 3 ficheros**;
   - tiene **un único** criterio de «hecho» verificable con un test;
   - si la descripción une dos comportamientos con «y», son dos tareas;
   - no obliga a la factory a tomar decisiones de arquitectura: esas van aquí o en una `DEC-NN`;
   - cita la spec (`spec: SPEC-NNN`) y los escenarios que cubre (`EA-NNN`, o al menos los `FR-NNN`): el motor comprueba que cada uno tenga su test.
4. Guarda el documento como `TEC-01-[NombreCliente]-Planificacion.md` en `03_Arquitectura_y_Codigo/`.