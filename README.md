# factory-piloto · Software Factory local

Convierte tareas escritas en un fichero en código revisado y probado: **tarea → spec → build (TDD) → review → tests → merge/PR**, con tres agentes de IA (Claude vía `claude -p`, login OAuth), trazabilidad completa y revisión humana para lo arriesgado.

## Empezar en 5 minutos

Requisitos de la beta local: **Windows, PowerShell 5.1, Git y Node.js 24+**. Abre `Abrir dashboard.bat` para probar primero el tutorial aislado sin IA ni repositorio propio. En **Más → Configuración general** puedes desactivarlo, retomarlo y obtener un diagnóstico local revisable.

El panel conserva Markdown/JSONL y crea índices SQLite reconstruibles por proyecto. Límites persistentes de llamadas/gasto y copias offline: consulta [GUIA_DE_USO.md](GUIA_DE_USO.md), secciones 10–12. Esta beta no es todavía un instalador comercial firmado ni una solución multiusuario.

```bash
claude login                                                   # una vez
powershell -File engine\scripts\new-project.ps1 -Name mi-proyecto
# rellena factory-projects\mi-proyecto\vault\03_Arquitectura_y_Codigo\CONVENCIONES.md
# deja una tarea en ...\vault\03_Arquitectura_y_Codigo\tasks\pending\  (ver tasks\LEEME.md)
powershell -File engine\scripts\run.ps1 -Project mi-proyecto -Max 1
```

Y abre `Abrir dashboard.bat` para seguirla (http://127.0.0.1:5680): pestañas **Diseño** (propuesta → specs → TEC-01, con carga de documentos), **Desarrollo** (la línea de montaje de la factory) y **Estado** (STATUS declarado frente a Git y tareas, con partes de avance), franja de estado fija, tooltips en cada etapa y botón **Guía**. El proyecto `demo` ya tiene cuatro tareas completadas de ejemplo.

## Qué leer

| Documento | Para qué |
|---|---|
| [GUIA_DE_USO.md](GUIA_DE_USO.md) | El día a día: escribir tareas, seguir la factory, qué hacer según cómo termine |
| [GUIA_CONFIGURACION.md](GUIA_CONFIGURACION.md) | Instalar, conectar la IA y conectar proyectos (nuevos o con repo) |
| [GUIA_DISTRIBUCION.md](GUIA_DISTRIBUCION.md) | Issues y PR, CI de GitHub Actions, ZIP portable, instalacion y limites de recuperacion |
| [PENDIENTES.md](PENDIENTES.md) | Hoja de ruta por fases y lo que falta |
| `engine\prompts\CHANGELOG.md` | Versiones de los prompts de los agentes |

## Cómo está organizado

- `engine/` · motor **compartido** por todos los proyectos: `scripts/` (`run.ps1`, `factory.ps1` por etapas, `new-project.ps1`, `import-issues.ps1`), `prompts/` (versionados), `dashboard/`, `tests/`, `regression/`. `projects.json` (registro nombre → carpeta) no se versiona.
- `template/` · plantilla de proyecto: bóveda vacía (`vault/`) y `factory.psd1`.
- **Cada proyecto vive fuera de este repo**, en `..\factory-projects\<nombre>\`, con su bóveda (su conocimiento, bajo su NDA), su repo de código (`target\`), sus logs y su configuración. Los proyectos no comparten datos entre sí.

## Reglas de la casa

- Máx. 3 vueltas builder ↔ reviewer; si no se arregla, la tarea se **bloquea** y decides tú.
- Riesgo bajo → merge en el repo de trabajo. Riesgo alto o rutas sensibles → **no se fusiona**: rama (o PR en borrador) para revisión humana.
- Un secreto en el código bloquea la tarea; los agentes van acotados (sin push ni merge, sin herramientas web, el builder y el reviewer sin acceso a la bóveda).
- Si se corta (cuota, sesión, agente colgado), la tarea queda **pausada** y se reanuda sola al relanzar `run.ps1`.

## Probar el motor

Las suites están en `engine\tests\` (`guard`, `contract`, `resilience`, `pr`, `core`, `bridge`) y `node --test engine\tests\server.test.js engine\tests\estado.test.js engine\tests\contrast.test.js engine\tests\traza.test.js engine\tests\usage.test.js engine\tests\newproject.test.js engine\tests\live.test.js engine\tests\console.test.js engine\tests\objetos.test.js` para el panel (y `usage.tests.ps1`, `taskcontext.tests.ps1` y `shared.tests.ps1` entre las de PowerShell) (incluye el contraste WCAG de la paleta). Lánzalas **de una en una** (1–2 min cada una; no gastan cuota). La regresión con agentes reales (`engine\regression\regress.ps1`, ~12 min) sí gasta cuota: úsala al cambiar prompts, modelo o motor.

## Estado

Fases A–E hechas (consistencia, recuperación de fallos, PR automático, prompts versionados y regresión, guías). Pendiente verificar con casos reales la pausa por cuota y el PR contra GitHub. Detalle en [PENDIENTES.md](PENDIENTES.md). n8n queda pospuesto (`npm install n8n` falla con npm 12); el workflow de ejemplo está en `engine\workflows\factory.json`.

## Licencia

El código propio y su documentación se distribuyen bajo [MIT](LICENSE). Permite uso, modificación y distribución, incluido uso comercial, conservando los avisos de licencia y copyright; se proporciona sin garantías.

Esto no licencia los repositorios o documentos de tus clientes ni cambia las condiciones de Node, Git, los CLI o los servicios de IA. Cada usuario contrata su proveedor y debe cumplir sus términos. El paquete portable incluye `LICENSE`; no incluye los binarios externos ni cuota de IA.
