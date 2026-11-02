# Asesores opcionales del motor

Desactivados de serie. Sus prompts versionados viven en `engine\prompts`, no se
copian para evitar divergencias. La boveda aporta el contexto de este proyecto.
Los ajustes locales se anaden en `prompts\<agente>.override.md`; no sustituyen
reglas ni contratos.

| Agente | Propuesta (siempre sujeta a revision humana) |
|---|---|
| triaje | Tier 0: texto; 1: cambio local; 2: funcional/contratos; 3: critico o incertidumbre de riesgo |
| documentation | Documentacion interna/externa con fuentes y limites |
| release_manager | SemVer, candidata RC, notas y bloqueos; nunca tags ni publicacion |
| knowledge_curator | Fase F: lecciones locales y patrones anonimizados; la persona promueve |

Para habilitar uno, el operador anade su nombre a `OptionalAgents` en
`factory.psd1` y ejecuta `factory.ps1 -Project <proyecto> -Stage assist
-Agent <nombre> -Note '<solicitud y evidencias>'`.
Es una llamada IA explicita que puede consumir cuota; no se ejecuta en cada tarea.
Reutiliza modelos/proveedores, limites y reintento del motor.

Devuelve JSON con `applied: false` y `proposal`; no escribe documentos ni modifica
el estado del pipeline. Revisa las fuentes, el anonimato y las dudas antes de
guardar una propuesta. `knowledge_curator` complementa `lecciones_conocimiento.md`:
solo la persona promueve a la boveda general. No pegues secretos en `-Note`.
