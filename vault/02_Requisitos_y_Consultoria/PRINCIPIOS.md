# Principios del proyecto

Principios que toda spec, plan técnico (TEC-01) e implementación deben respetar. Si algo choca con uno de ellos, gana el principio o se cambia el principio con una `DEC-xx`.

Cada spec los comprueba uno a uno en «Comprobación contra los principios» ([[SPEC-01_PLANTILLA_ESPECIFICACIONES]]).

> Plantilla: estos son los principios base de la Software Factory. Añade los propios del proyecto al final.

## I. Spec antes que código
Nada se implementa sin su SPEC aprobada en `02_Requisitos_y_Consultoria/specs/`. La spec dice QUÉ y POR QUÉ; el CÓMO va en el TEC-01 y en el código.

## II. Test primero
Toda tarea del builder empieza por un test que falla. Sin tests en verde no hay merge.

## III. Nada se borra
Lo sustituido va a `archivo/` con `sustituida_por: [[nota]]`. Los inputs brutos no se editan.

## IV. Todo deja rastro
Cada fase del pipeline escribe en `log.md` / `BITACORA.md` y en `engine/logs/`. Lo no registrado no ha pasado.

## V. La persona decide lo arriesgado
Cambios en core, base de datos o infraestructura nunca se fusionan solos: PR con revisión humana.

## VI. Acotado en vueltas
Máximo 3 vueltas builder ↔ reviewer. Al agotarlas, la tarea pasa a `revisar/` y se avisa a la persona.

## VII. Secretos fuera del código
Ninguna clave ni credencial en el código ni en git.

## VIII. Todo en español
Specs, prompts, mensajes de commit, logs y documentación.
