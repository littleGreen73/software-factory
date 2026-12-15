# Guía de configuración de la Software Factory

> Cómo conectar **la IA** y **tus proyectos** a la factory. Escrita el 2026-10-29 y revisada el 2026-12-09 contra el motor 0.2.0-beta.1 de `main`; lo que aún no está implementado se marca como **[pendiente]**.

## 1. Las tres piezas

| Pieza | Dónde vive | Qué es |
|---|---|---|
| **Motor** (compartido) | `factory-piloto\engine\` | Scripts, dashboard y tests. Uno para todos los proyectos |
| **Plantilla** | `factory-piloto\template\` | Bóveda vacía + `factory.psd1`. De aquí nace cada proyecto |
| **Proyecto** (uno por cada) | `factory-projects\<nombre>\` | Su bóveda (`vault\`), su repo de código (`target\`), `work\`, `.factory\` y `factory.psd1` |

Registro de proyectos: `engine\projects.json` (nombre → carpeta). No se versiona.

## 2. Requisitos
- Windows con PowerShell 5.1, Git y **Node.js 24 o posterior** (SQLite integrado). La base local verificada es Node 24.21.0, Windows PowerShell 5.1 y Git para Windows 2.56.0; la matriz y los límites de compatibilidad están en `GUIA_DISTRIBUCION.md`. Otras plataformas y una instalación Windows limpia aún no están certificadas.
- `gh` (GitHub CLI) con sesión iniciada, solo si importas issues.
- Un proveedor de IA configurado solo cuando vayas a ejecutar tareas: por defecto Claude Code CLI (`claude`) con sesión iniciada; también Copilot, Codex o una API directa (ver 3). El tutorial no lo necesita.

**Abrir sin IA:** `Abrir dashboard.bat` comprueba Node y el puerto 5680 y solo abre el navegador cuando el panel responde. La demo del tutorial funciona sin proveedores. Si falta un requisito o el puerto lo ocupa otra aplicación, muestra un error. Cierra la ventana del servidor o pulsa Ctrl+C para detenerlo. Desde PowerShell puedes usar `engine\scripts\open-dashboard.ps1 -Port 5680 -NoBrowser`.

`Instalar acceso directo.ps1` crea opcionalmente un acceso directo en tu menú Inicio, sin descargar dependencias ni sobrescribir uno existente. Borrar ese acceso directo no borra proyectos. Esto **no es un instalador firmado**, no incorpora actualizaciones automáticas y no acredita la prueba en una máquina limpia.

### Paquete offline verificable (preparación de distribución)

Con Node 24, desde el checkout revisado, genera una carpeta portable fuera del origen:

```powershell
node engine\scripts\offline-package.mjs build "C:\codigo\factory-piloto" "C:\entregas\factory-beta"
```

Devuelve versión, número de archivos y `manifestSha256`. Incluye solo motor/panel/prompts, plantilla y guías permitidos; excluye registro de proyectos, proveedores, `.git`, `.factory`, dependencias y proyectos reales. No descarga binarios ni instala requisitos. Revisa el código y los archivos permitidos antes de distribuir: la selección de rutas no es un detector de secretos incrustados en código.

El destinatario necesita obtener la huella por **un canal de confianza separado**, no aceptar sin comprobar una huella incluida en el mismo envío:

Ejecuta estos comandos con la herramienta de un **checkout o instalación ya confiable**, no con el script extraído del paquete aún sin verificar: un verificador manipulado podría fingir el resultado. No ejecutes ningún lanzador del paquete antes de verificarlo. La provisión inicial de ese verificador confiable sigue siendo parte del canal de distribución pendiente.

```powershell
node engine\scripts\offline-package.mjs verify "C:\entregas\factory-beta" "<manifestSha256-confiable>"
node engine\scripts\offline-package.mjs install "C:\entregas\factory-beta" "C:\apps\factory-beta" "<manifestSha256-confiable>"
```

Verifica manifiesto y hashes, rechaza archivos extra, rutas no permitidas, duplicados y enlaces. Instala mediante una carpeta temporal junto al destino, que debe ser nuevo y estar fuera del paquete. No ejecuta scripts ni modifica instalaciones, accesos directos, registro de proyectos o credenciales existentes. Un fallo conserva el destino anterior y elimina su propia carpeta temporal.

Abre `Abrir dashboard.bat` de la carpeta instalada para el primer uso. La copia empieza sin registro ni credenciales; **no es una migración ni una actualización** de tu instalación actual. Conserva íntegra la versión anterior y las copias de proyectos; no muevas ni borres registros o perfiles DPAPI para probar otra versión. Eliminar únicamente el paquete de distribución no elimina una instalación ni proyectos; no elimines una carpeta instalada que ya contenga configuración sin conservar antes esos datos.

Para retirar una copia portable creada por esta herramienta, **detén antes el panel y todos sus escritores** y conserva el paquete original. Ejecuta desde ese paquete o desde el checkout:

```powershell
node engine\scripts\offline-package.mjs uninstall "C:\apps\factory-beta" "<manifestSha256-confiable>" --offline
```

`--offline` es tu declaración de que los procesos están detenidos; la herramienta no detecta automáticamente todos los escritores. Solo borra archivos del manifiesto cuyo contenido sigue intacto, sin borrado recursivo. Conserva archivos modificados por el usuario, registro, credenciales, proyectos, archivos no declarados, carpetas y manifiesto. Informa los archivos modificados que retiene; no anuncia que los haya eliminado. Rechaza enlaces antes de empezar. Los accesos directos creados por separado se retiran manualmente. No sirve para desinstalar un checkout ni un paquete de otro distribuidor sin este manifiesto.

SHA-256 detecta alteraciones frente a una huella confiable; **no autentica por sí solo al distribuidor**. Siguen pendientes firma/canal de publicación, actualizador con rollback y prueba en Windows limpio. La copia portable y su retirada conservadora se han probado localmente; no certifican esos criterios.

La herramienta también admite **firma separada Ed25519** del manifiesto. El distribuidor aporta su propia clave privada, nunca incluida en el paquete; el destinatario necesita una clave pública obtenida por un canal de confianza:

```powershell
node engine\scripts\offline-package.mjs sign "C:\entregas\factory-beta" "<manifestSha256>" "C:\claves\distribuidor-privada.pem" "C:\entregas\factory-beta.sig"
node engine\scripts\offline-package.mjs verify-signed "C:\entregas\factory-beta" "C:\entregas\factory-beta.sig" "C:\confianza\distribuidor-publica.pem"
```

La firma debe quedar fuera del paquete. La verificación comprueba firma y todos los hashes; devuelve la huella verificada para usarla al instalar. No confíes en una clave pública que venga únicamente del mismo envío no autenticado. No se ha generado ni publicado una clave real del producto: solo se han usado claves efímeras en tests. Esto no es una firma Authenticode ni una infraestructura de rotación/revocación de claves, y no resuelve por sí solo el canal de distribución pendiente.

### Preparar una actualización offline, sin sustituir la instalación anterior

Desde un verificador confiable, después de detener ambos paneles y sus escritores, verifica el paquete nuevo y conserva las huellas del manifiesto instalado y del nuevo. El origen debe ser una instalación portable con sus archivos de aplicación intactos, no el checkout de desarrollo:

```powershell
node engine\scripts\offline-package.mjs prepare-update "C:\apps\factory-beta-anterior" "C:\entregas\factory-beta-nueva" "C:\apps\factory-beta-nueva" "<sha256-actual>" "<sha256-nuevo>" --offline
```

Prepara otra carpeta: copia la nueva aplicación y verifica y conserva todos los archivos locales no declarados por el paquete anterior, incluidos registro y proveedores. No ejecuta scripts, cambia accesos directos, activa versiones, migra proyectos ni altera la carpeta anterior. Rechaza enlaces, aplicación local modificada y colisiones entre datos propios y archivos nuevos. Comprueba que el origen no cambió durante la copia; ante un fallo borra solo su carpeta temporal y no publica el destino.

Rechaza versiones anteriores, compara numéricamente los componentes y las versiones preliminares, y exige que la versión declarada en el manifiesto coincida con `engine/package.json`. Reinstalar la misma versión está permitido. Esta protección no demuestra compatibilidad de los datos entre versiones superiores.

Los registros mantienen sus rutas tal como estaban: no se reescriben rutas absolutas, punteros Git, bóvedas adoptadas ni proyectos para cambiar de versión. La copia de DPAPI solo se puede usar con el mismo perfil Windows. Los proyectos externos **no se copian con el motor**: obtén una copia offline de cada proyecto antes de abrir la nueva versión. Esta herramienta no vuelve portables proyectos almacenados dentro de la instalación ni ajusta referencias internas; usa proyectos externos como está documentado.

Prueba la nueva carpeta con una fixture y abre solo una versión a la vez. Para volver al motor anterior, detén el nuevo y abre el lanzador anterior, que se conserva intacto. Eso **no deshace cambios en proyectos externos, publicaciones ni migraciones de datos ya ejecutadas**. Ante incompatibilidad de esquema restaura una copia compatible o reconstruye exclusivamente los índices derivados; conserva las fuentes. Una activación automática, recuperación tras cambios reales y rollback completo de datos siguen pendientes de certificación.

El ensayo local de recuperación usa dos paquetes con versiones distintas (solo cambia el metadato de versión en la fixture). Tras simular datos incompatibles, restaura la copia previa en un destino nuevo y arranca el motor anterior apuntando explícitamente a ese proyecto restaurado. Verifica documentos, historial y presupuesto; conserva el proyecto alterado. No certifica migraciones reales entre futuras versiones ni revierte publicaciones. Las copias comprueban nuevamente el inventario y los hashes de todas las fuentes antes de publicarse, rechazando también modificaciones tardías, archivos añadidos o eliminados. Aun así, requieren detener los escritores: no son un bloqueo transaccional del sistema de archivos.

## 3. Conectar la IA

Para CI, enlace de PR con issues, generación del ZIP candidato y límites de instalación/actualización, consulta [GUIA_DISTRIBUCION.md](GUIA_DISTRIBUCION.md). Los workflows deben publicarse para ejecutarse; una comprobación local no equivale a CI remoto. La distribución actual requiere Node/PowerShell/Git y no es un `.exe` autónomo firmado.

La skill `sube-conocimiento` se distribuye en `.github\skills\sube-conocimiento`. Puede copiarse a las carpetas personales de Claude y Copilot; sigue su README para otros clientes. Configura o indica explícitamente la bóveda del proyecto y la general: no hay rutas personales incrustadas en la skill.

### Hoy: Claude con tu suscripción (OAuth)
1. Inicia sesión una vez: `claude login`.
2. Comprueba: `claude -p "di hola"` debe responder sin pedir nada.
3. El modelo de cada agente se fija en `factory.psd1`:
   ```powershell
   Models = @{ spec_writer = 'claude-sonnet-5-5'; builder = 'claude-sonnet-5-5'; reviewer = 'claude-sonnet-5-5' }
   ```
4. Los agentes arrancan aislados: no heredan tu CLAUDE.md global, memoria, hooks ni MCP.
5. Si se agota la cuota o caduca la sesión, la tarea queda **pausada** (no pierde nada): resuelve el motivo y vuelve a lanzar `run.ps1` (ver 7).

### Otros proveedores de IA: CLI y API directa
Cada proveedor es un **adaptador** de `engine\scripts\agent-runner.ps1` que deja las mismas salidas que Claude (texto, consumo y actividad en vivo). Cada CLI usa su propio login (`copilot login` o `/login`; `codex login`), sin claves en el repo.

| Proveedor | CLI | Consumo que se mide |
|---|---|---|
| `claude` (por defecto) | `claude -p` | tokens y coste de lista |
| `copilot` | `copilot -p ... --output-format json` | peticiones premium (sin tokens ni dólares) |
| `codex` | `codex exec --json` | tokens; USD desconocidos, no gratuitos |

También se pueden usar **API directas** (cuenta y facturación API, distintas de la suscripción del CLI):

| Adaptador | Protocolo | Variable de clave |
|---|---|---|
| `openai-api` | Chat Completions | `OPENAI_API_KEY` |
| `anthropic-api` | Messages | `ANTHROPIC_API_KEY` |
| `gemini-api` | `generateContent` | `GEMINI_API_KEY` |
| `deepseek-api` | Chat Completions | `DEEPSEEK_API_KEY` |

En **Configuración → Proveedores propios**, elige una plantilla «API directa», pon un alias (por ejemplo, `openai-equipo`), el modelo que admite tu cuenta y la clave; después asigna ese alias a los roles del proyecto. La URL base es opcional: si la necesitas, añádela como variable (`OPENAI_BASE_URL`, `ANTHROPIC_BASE_URL`, `GEMINI_BASE_URL` o `DEEPSEEK_BASE_URL`); debe usar HTTPS, excepto `localhost` para pruebas. Las claves y URLs se protegen con DPAPI y no se devuelven al panel.

La API recibe herramientas locales tipadas según el rol, no un shell general: lectura/escritura limitada al workspace, el comando de tests exacto configurado y Git solo donde lo permita ese rol. Se excluyen rutas habituales de claves/credenciales y metadatos `.git`, y se rechazan enlaces fuera del workspace. No hay herramientas web. Las llamadas directas contabilizan tokens, pero USD se marca **desconocido**; activa un límite monetario para que no se autoricen nuevas invocaciones tras ese coste desconocido. Una ronda de herramientas pertenece a la misma invocación/reserva; reintentos y respaldo reservan de nuevo. Fallback por cuota se conserva.

En `factory.psd1`:
```powershell
Provider         = 'claude'                          # el de todos los roles
Providers        = @{ reviewer = 'copilot' }         # o uno por rol
ProviderFallback = @('copilot', 'codex')             # si un agente se queda sin cuota, se repite con el siguiente
ProviderModels   = @{ copilot = 'claude-sonnet-5.5'; codex = 'gpt-5-codex' }   # modelo de cada proveedor cuando entra como respaldo
```
- `Models` fija el modelo del proveedor principal de cada rol; `ProviderModels`, el del proveedor de respaldo. Los nombres de modelo cambian según el CLI (p. ej. `claude-sonnet-5.5` en Copilot).
- Chat, preguntas y borradores respetan `Provider` y el rol opcional `Providers.assistant`; los prompts de bóveda usan `Providers.vault_prompt`. Sus modelos se eligen con `Models.assistant`/`Models.vault_prompt`, después `Model` o el valor del motor; un alias personalizado puede fijar su propio modelo. La cadena `ProviderFallback` corresponde al pipeline, no se aplica automáticamente a estos asistentes.
- Los permisos se traducen por adaptador: CLI Copilot/Codex usan sus flags/sandbox; API directa expone solo funciones tipadas permitidas para ese rol y no un shell genérico. Ninguna allowlist sustituye un sandbox del sistema operativo.
- Solo se cambia de proveedor por **cuota**; un timeout o una sesión caducada pausan la tarea. El proveedor queda en `usage.jsonl`, en los logs y en la actividad en vivo.
- Pendiente: probar una tarea corta real por proveedor (requiere consentimiento y cuota) y revisar los términos vigentes de cada cuenta/proveedor antes de distribución comercial.

Los límites `MaxCallsPerTask`, `MaxCallsPerProject`, `MaxCostUSDPerTask` y `MaxCostUSDPerProject` se configuran en **Configuración → Límites de gasto** (junto con `MaxRounds`) o a mano en `factory.psd1`; el formulario valida (enteros ≥ 0, importes con hasta 2 decimales, vueltas 1–20), conserva los comentarios del fichero y no escribe nada si algún valor no es válido. Ausentes o 0: desactivados. Consulta la guía de uso para el alcance de los contadores, reintentos y costes desconocidos.

### Variables y claves de proveedores personalizados

Las altas y ediciones del panel protegen las variables con **Windows DPAPI, usuario actual**, en `engine\providers.json` (o la ruta `FACTORY_PROVIDERS` configurada). También se cifran las URL base. La interfaz solo recibe nombre, presencia, estado de protección y las cuatro últimas cifras de una clave; no recibe sus valores ni las URL guardadas. Dejar vacío un valor al editar conserva el anterior. Los adaptadores API validan que se configure la clave propia del proveedor.

Los archivos antiguos no se modifican por consultarlos: Configuración identifica «legado sin cifrar» y ofrece **Proteger credenciales existentes con Windows**, con confirmación. Guardar o quitar un proveedor también protege las variables restantes antes de escribir. Si falla el cifrado, no se guarda una alternativa en texto plano. Un archivo corrupto muestra un error y no se sustituye por una configuración vacía; el motor tampoco continúa con proveedores por defecto.

DPAPI vincula los datos al perfil actual de Windows: **no es una exportación portable de credenciales**. Al cambiar de equipo, usuario o perder el perfil, vuelve a introducirlas. Las copias de proyecto no incluyen este archivo global. El motor descifra las variables solo al preparar el agente y restaura el entorno anterior al terminar; un fallo de descifrado impide la llamada y su reserva de presupuesto. Los valores existen en memoria y en el entorno heredado del proceso hijo: DPAPI no protege frente a software ejecutado bajo tu propia cuenta ni frente a un proveedor que registre su entorno.

### Privacidad y distribución de la beta

| Información | Dónde queda / cuándo sale del equipo |
|---|---|
| Markdown, tareas y specs | Bóveda local o adoptada; los agentes reciben contexto según la acción ejecutada |
| Chat, consumo, actividad y estado | `.factory` local; el historial y contexto de chat se envían al proveedor al confirmar un mensaje real |
| Índices | `.factory\documents.sqlite`, reconstruible; contiene texto de documentos e historial, también es información privada |
| Credenciales | Login propio de cada CLI; variables personalizadas cifradas con DPAPI para el usuario actual en `providers.json`. El legado sin migrar conserva texto plano; no compartir ninguno de estos archivos |
| Copias offline | Contienen código, conocimiento e historial; no son paquetes saneados de soporte |
| Diagnóstico descargable | Versiones, hashes y herramientas disponibles; sin código, documentos, prompts, rutas de proyectos ni credenciales; no se envía automáticamente |

No se ha añadido telemetría de contenido ni sincronización multiusuario. «Local» describe la ejecución y los datos en disco, **no** que una llamada a IA remota sea offline o que el proveedor no reciba contexto.

Inventario de distribución inicial: el motor no declara dependencias npm de ejecución; usa módulos integrados de Node (incluido SQLite), navegador y PowerShell. Git, los CLI de IA y `gh` son requisitos externos, no se descargan ni redistribuyen aquí. La CI usa `actions/checkout@v4` y `actions/setup-node@v4` como herramientas de desarrollo, no componentes del panel. Si un futuro paquete incluye Node/Git u otros binarios, habrá que adjuntar sus licencias y avisos.

Procedencia observada en el historial Git (2026-11-02, `git shortlog -sne --all`): commits del titular con sus cuentas personal y corporativa, commits generados por agentes de IA (Copilot) bajo supervisión del titular y commits automáticos `factory@local` del propio motor. No constan contribuciones de terceros externos ni código copiado de proyectos con otra licencia. Pendiente humano: confirmar que el trabajo hecho con la cuenta corporativa no pertenece al empleador y revisar las condiciones de titularidad de salidas de cada herramienta de IA usada.

**Licencia del código propio:** por decisión del titular, se incorpora [MIT](LICENSE), también declarada en `engine\package.json` e incluida obligatoriamente en el paquete portable. Permite distribución y uso comercial conservando los avisos y sin garantías. No cambia los derechos sobre proyectos/documentos de clientes ni las licencias de componentes externos.

**Antes de vender:** siguen pendientes comprobar derechos y procedencia de contribuciones/componentes, verificar las condiciones vigentes de cada CLI/proveedor y el uso comercial de cada suscripción, definir avisos de privacidad/condiciones y revisar profesionalmente los textos. El cifrado DPAPI no sustituye esa revisión ni protege los Markdown, índices e historiales. Esta documentación es un mapa técnico, no una autorización jurídica ni una garantía de privacidad total.

### Condiciones de proveedores: comprobación documental inicial (revisada 2026-11-02)

Fuentes oficiales consultadas para delimitar la revisión pendiente; no constituyen una opinión legal y deben aplicarse al contrato concreto del titular antes de distribuir:

| Integración | Lo comprobado | Lo que no se debe prometer |
|---|---|---|
| Claude Code / Anthropic API | La [documentación legal de Claude Code](https://code.claude.com/docs/en/legal-and-compliance) distingue suscripciones, cuentas comerciales y API. Los [términos comerciales](https://www.anthropic.com/legal/commercial-terms), consultados el 2026-11-02, describen uso de la API para productos propios, asignación de Inputs/Outputs, DPA y restricciones de reventa; no se deben extrapolar a Claude.ai o al CLI. | Que una suscripción personal permita cualquier automatización/reventa. El contrato y las condiciones específicas del CLI/API dependen de la cuenta y modalidad; no basta con que una llamada funcione. |
| GitHub Copilot | Los [términos adicionales](https://docs.github.com/en/site-policy/github-terms/github-terms-for-additional-products-and-features#github-copilot), con fecha efectiva indicada de 2026-08-27, remiten a acuerdos distintos según compra individual, empresarial directa o mediante Microsoft. Los [términos de IA empresarial](https://github.com/customer-terms/github-generative-ai-services-terms) se limitan a su ámbito contractual. | Que garantías empresariales se apliquen a todas las suscripciones o que exista permiso automático de reventa. No se ha certificado comercialmente el adaptador ni se redistribuye el CLI. |
| Codex | La [documentación de autenticación](https://developers.openai.com/codex/auth/) distingue acceso con ChatGPT y clave API, facturación/configuración de datos distintas y recomienda API para flujos programáticos. Explica almacenamiento propio de credenciales del CLI, que queda fuera de DPAPI del motor. | La licencia del CLI no sustituye el contrato del servicio. No se pudieron consultar [Services Agreement](https://openai.com/policies/services-agreement/) ni [Terms of Use](https://openai.com/policies/terms-of-use/) desde esta revisión (HTTP 403); su validación contractual sigue abierta. |
| Gemini API | Los [términos adicionales](https://ai.google.dev/gemini-api/terms), efectivos desde 2026-03-23, diferencian servicios sin cargo y de pago. Para el nivel sin cargo, Google indica que puede usar prompts/respuestas para mejorar/desarrollar productos y que revisores humanos pueden procesarlos; indica no enviar datos sensibles, confidenciales o personales. En los servicios de pago declara no usar prompts/respuestas para mejorar productos, con retención limitada para seguridad y condiciones distintas. | No asumir que una API key implica cuota pagada: depende de la facturación activa del proyecto y la región. La factory no consulta ese estado. No envíes contenido privado con nivel sin cargo y verifica los términos vigentes antes de cada uso. |
| OpenAI API | La guía oficial [Data controls](https://developers.openai.com/api/docs/guides/your-data), consultada el 2026-11-02, indica que los datos enviados a la API no se usan para entrenar salvo opt-in y que los registros de monitorización de abuso pueden conservar prompts/respuestas hasta 30 días (salvo obligación legal); ZDR/Modified Abuse Monitoring requieren aprobación previa. El adaptador `openai-api` envía `store: false` explícito en `chat/completions` para no solicitar almacenamiento de la conversación. | `store: false` no elimina la retención de monitorización de abuso ni equivale a ZDR. Services Agreement y Terms of Use siguen sin consultarse (HTTP 403): la validación contractual y de uso comercial continúa abierta. |
| DeepSeek API | Los [términos de la plataforma abierta](https://cdn.deepseek.com/policies/en-US/deepseek-open-platform-terms-of-service.html) (publicados 2026-04-22, efectivos 2026-04-29) se aplican junto a sus [Terms of Use](https://cdn.deepseek.com/policies/en-US/deepseek-terms-of-use.html) y [Privacy Policy](https://cdn.deepseek.com/policies/en-US/deepseek-privacy-policy.html). Permiten integrar la API en productos para usuarios internos o externos; el usuario conserva derechos sobre los Inputs y se le asignan los de los Outputs; quien integra responde de Inputs/Outputs, debe informar y obtener base legal para datos personales de sus usuarios finales, custodiar la API key y no usar marcas de DeepSeek ni sugerir asociación. La URL antigua `deepseek.com/terms` respondía 404. | Que la factory sea un integrador «oficial» o «certificado» (prohibido por 5.3). Ni el titular ni la factory deben enviar datos personales sin base legal; la disponibilidad varía por jurisdicción. La revisión de privacidad/retención y la transferencia internacional de datos sigue pendiente de revisión profesional. |

El producto mantiene un enfoque de proveedor contratado por cada usuario: no incluye cuota, no comparte cuentas, no ofrece un login del proveedor propio ni empaqueta los binarios externos. Esto reduce alcance, pero **no demuestra autorización de todos los modelos comerciales**. Antes de enviar contexto a cualquier proveedor, revisa qué modalidad de cuenta usas y qué documentos del proyecto entrarán en el prompt. La elección MIT para el código propio no acepta contratos de proveedores ni aprueba textos legales. Derechos sobre código/documentos de clientes, privacidad y obligaciones de distribución requieren comprobación del titular y revisión profesional.

### Soporte y retención: comportamiento actual

| Categoría | Comportamiento conocido | Control disponible |
|---|---|---|
| Markdown, tareas, specs y repositorio | Permanecen en las rutas locales o adoptadas por el usuario; la factory no define un plazo de conservación | El propietario gestiona copias y borrados; no borres antes de conservar una copia verificable |
| Chat, consumo, actividad, estado y presupuesto | Archivos locales bajo `.factory`; no hay purga automática ni plazo de retención configurado | Revisar su crecimiento y hacer limpieza manual solo después de comprobar dependencias y conservar copia |
| Índice SQLite | Proyección derivada local, reconstruible; tampoco tiene limpieza automática | Si hay corrupción, apartar solo la base según la guía, manteniendo las fuentes |
| Credenciales de proveedores | `engine/providers.json`, protegidas con DPAPI para el usuario actual; excluidas del backup de proyecto y del paquete portable | Editar/quitar desde Configuración; no copiar a otro perfil suponiendo que será descifrable |
| Copias offline | Pueden contener código, conocimiento e historiales; se mantienen en el destino que el usuario elige | Cifrar/proteger el destino y no adjuntar a soporte |
| Diagnóstico local | Se genera y descarga solo bajo petición; no ejecuta proveedores, no comprueba login/cuota ni se envía automáticamente | Revisar la vista previa completa antes de decidir si compartirlo |
| Datos enviados a un proveedor | Solo salen al confirmar una llamada real; prompts y herramientas transmiten el contexto que necesita esa operación | Depende de proveedor, cuenta, modalidad y configuración; la factory no controla su retención ni puede revocar una transmisión |

No se han definido periodos de conservación por categoría ni un mecanismo de eliminación por edad. **No se implementa purga automática** de historiales, presupuestos, logs o copias hasta que el titular apruebe los periodos y el comportamiento de archivado/recuperación.

Para pedir soporte: reproduce primero con una fixture sintética; anota versión de la factory, Windows, Node, Git, la vista/acción y el error sin incluir rutas personales; revisa el Diagnóstico local; y comparte solo los campos que apruebes. No adjuntes proyectos, bóvedas, prompts, diffs, logs completos, archivos `providers.json`, backups, credenciales ni datos de clientes. El diagnóstico no prueba login ni cuota y no es una exportación saneada del proyecto.

## 4. Conectar un proyecto nuevo (sin código todavía)
```bash
powershell -File engine\scripts\new-project.ps1 -Name mi-proyecto
```
Crea `factory-projects\mi-proyecto\` con la bóveda desde la plantilla (con su propio git), un repo vacío en `target\`, `factory.psd1` y lo registra.

Después, **rellena** (esto es lo que hace que la factory trabaje siempre igual):
1. `vault\03_Arquitectura_y_Codigo\CONVENCIONES.md`: stack, estructura, estilo, cómo se testea, qué está prohibido. Lo leen todos los agentes en cada tarea.
2. `vault\02_Requisitos_y_Consultoria\PRINCIPIOS.md`: añade los principios propios al final.
3. `factory.psd1` del proyecto:

| Clave | Para qué | Por defecto |
|---|---|---|
| `TestCmd` | Comando de tests en `target\` | `npm test` |
| `BaseBranch` | Rama base del repo | `main` |
| `MaxRounds` | Vueltas máximas builder ↔ reviewer | 3 |
| `VerifyFindings` | `$true`: un agente verificador intenta refutar cada `blocker` del reviewer antes de devolver la tarea (1 llamada más por revisión con blockers) | `$false` |
| `ProtectedPaths` | Ficheros que, si se tocan, fuerzan riesgo alto (PR humano) | `.github/*`, `.env*`, `package-lock.json`, `factory.psd1` |
| `Models` | Modelo por agente | `claude-sonnet-5-5` |
| `MaxContextChars` | Tope del paquete de contexto | 12000 |
| `AgentTimeoutSec` / `GateTimeoutSec` | Tiempo máximo por agente / por los tests | 900 / 300 |

## 5. Conectar un proyecto que ya tiene código
```bash
powershell -File engine\scripts\new-project.ps1 -Name cliente-piloto -TargetRepo "C:\ruta\a\mi\repo" -TestCmd "pytest"
```
- `-TargetRepo` acepta una ruta local o una URL de git. Se **clona** en `target\`: la factory trabaja en ese clon, con ramas `factory/<id>`. **Tu repo original no se toca.**
- El merge de riesgo bajo se hace **en el clon**. Para llevar los cambios a tu repo real: `git pull` desde el clon, o un PR **[pendiente, fase C]**.
- Si tu rama principal es `master`, ponlo en `BaseBranch`.
- El comando de tests debe funcionar tal cual dentro de `target\` (si hace falta, instala dependencias antes a mano).
### Adoptar un proyecto con bóveda y repo ya hechos (p. ej. Hodie)
Desde el panel: **Nuevo proyecto** → rellena nombre, repo («Ya existe») y bóveda («Adoptar una existente») → **Comprobar** → **Crear**. Por línea de comandos:
```bash
powershell -File engine\scripts\new-project.ps1 -Name hodie -TargetRepo "C:\ruta\al\repo-hodie" -Vault "C:\ruta\a\boveda-hodie" -TestCmd "npm run test:ci" -BaseBranch main
```
- **Bóveda adoptada:** `<proyecto>\vault` es una *unión de directorio* a tu bóveda (sigue en su sitio, con su git y su Obsidian). La factory **solo crea lo que falte** (carpetas de tareas y specs, `wiki/*`, `BITACORA`, `PRINCIPIOS`, `CONVENCIONES`, `AGENTS.md` y los diez prompts del flujo; la lista está en `engine\vault-required.json`) y **nunca sobrescribe** nada, incluidos prompts personalizados. Si no tenía `CONVENCIONES.md`, se crea la plantilla: rellénala, es el contexto base de los agentes.
- **Repo, dos modos:** *clonar* (por defecto, recomendado: copia dedicada, tu carpeta no se toca) o *enlazar* (`-LinkRepo`: `target` apunta a tu carpeta y la factory crea en ella ramas `factory/*` y worktrees; déjala limpia).
- **Comprobación en seco** (botón *Comprobar*, no crea nada): git y claude instalados, nombre libre, repo accesible y rama base existente, bóveda existente y no usada por otro proyecto, qué le falta, comando de tests válido y, si marcas «Probar los tests», si pasan hoy (línea base: si ya están en rojo, la factory no distingue un fallo suyo de uno previo).
- **Dos proyectos, una bóveda (p. ej. `cribaengine` y `criba`):** da de alta cada uno con su repo y su comando de tests, y al segundo márcalo como **bóveda compartida** (casilla en el formulario, o `-SharedVault` en `new-project.ps1`). Sin esa marca el panel y el script lo rechazan, para que no sea un descuido.
  - Cada tarea lleva `proyecto: <nombre>` en su cabecera. Cada factory solo ejecuta las suyas; las de otro proyecto no se tocan y las que no dicen de quién son **no se ejecutan en ninguno** (el panel y `run.ps1` lo avisan).
  - Al compartir, el proyecto que ya existía pasa a «compartida» automáticamente y sus tareas pendientes sin `proyecto:` se le anotan, para que sigan ejecutándose.
  - `import-issues.ps1` y el envío Diseño → Desarrollo escriben el `proyecto:` del proyecto desde el que se lanzan. Una tarea que toque los dos repos hay que partirla en una por repo.
  - Se comparten specs, wiki, principios y convenciones (esa es la ventaja); no se comparten el estado de la tarea en curso, el consumo, el repo ni los tests. No lances las dos factories a la vez: escriben en la misma bitácora.
- **Quitar un proyecto adoptado:** borra su línea de `projects.json` y la carpeta con `rmdir /s /q`, **no** con `Remove-Item -Recurse` (seguiría las uniones y borraría la bóveda o el repo reales).
- **Wiki:** el botón **Wiki** del panel lee `vault\wiki` (índice, glosario, temas, contexto, lecciones, reuniones) y **Obsidian** abre la bóveda en la app.
- **Proyectos de cliente / NDA:** una bóveda propia por proyecto; no copies contenido entre bóvedas. Lo reutilizable sale anonimizado por `_para_conocimiento\`.

## 6. Dar tareas a la factory
- **A mano:** copia `vault\03_Arquitectura_y_Codigo\tasks\_plantilla.md` a `tasks\pending\T-NNN-nombre.md` y rellénala (`riesgo: alto` si toca core, base de datos o infraestructura).
- **Desde issues de GitHub:**
  ```bash
  powershell -File engine\scripts\import-issues.ps1 -Project mi-proyecto -Repo owner/repo -Label factory [-WhatIf]
  ```
  Solo issues abiertas con esa etiqueta; `riesgo:alto` marca riesgo alto. Solo lee de GitHub. El texto de la issue se trata como dato no confiable.

## 7. Ejecutar y vigilar
```bash
powershell -File engine\scripts\run.ps1 -Project mi-proyecto -Max 1    # procesa 1 tarea
"Abrir dashboard.bat"                                                  # http://127.0.0.1:5680
```
- **Reanuda solo:** si hay una tarea a medias, `run.ps1` la retoma donde se quedó.
- **Código de salida 2:** tarea pausada (cuota, sesión caducada) o interrumpida (tiempo máximo). Resuelve el motivo y vuelve a lanzarlo.
- **Bloqueadas:** una tarea que agota vueltas, tiene un secreto en el diff o no se puede especificar sale de la cola a `tasks\blocked\` y deja una nota en `vault\revisar\`. La persona decide.
- **Riesgo alto:** no se fusiona; queda la rama `factory/<id>` para revisión humana.

## 8. Qué impide el motor (seguridad)
- Builder y reviewer no ven la bóveda; la spec y el contexto van dentro del prompt.
- Bash limitado al comando de tests; denegados push, merge, curl, etc.
- Un secreto en el diff bloquea la tarea; tocar `ProtectedPaths` fuerza riesgo alto.
- Todo texto de tareas, specs e issues se trata como dato, no como instrucciones.

## 9. GitHub y la factory
- Crear repos, remotos y releases de tus proyectos lo haces tú en GitHub; el motor solo empuja ramas y abre PR cuando lo activas (abajo).
- **PR automático (fase C):** en `factory.psd1` del proyecto pon `AutoPR = $true` (y, si hace falta, `PrRemote`, `PrDraft`). Requisitos: el repo `target\` tiene el remoto configurado y `gh` tiene sesión iniciada.
- Qué hace: solo en **riesgo alto**, empuja `factory/<id>` y abre un PR **en borrador**. Nunca fusiona, nunca hace force-push, nunca cierra issues. Si falla algo, la tarea no se pierde: queda `pr-pendiente` con el motivo en la bitácora.
- Por defecto está desactivado (`AutoPR = $false`). Sin probar aún contra GitHub real.
- **Auto-merge en riesgo bajo (`AutoMergeBajo = $false` por defecto):** `engine\scripts\publish.ps1` lee el riesgo con el que la factory cerró la tarea (bitácora). Si es bajo y el interruptor está activo, abre el PR listo (no borrador) y ejecuta `gh pr merge --auto --squash`: GitHub lo fusiona solo cuando pasen los checks obligatorios. Riesgo alto, o riesgo desconocido, sigue en borrador. Actívalo solo tras marcar `tests` como check obligatorio de la rama base (Settings → Branches).

## 10. Modo automático de Claude Code (no es parte de la factory)
- Afecta a **mis acciones en una sesión de Claude Code**, no a los agentes de la factory (esos ya van acotados por el motor).
- La propuesta de `/auto-mode-setup` solo contiene valores por defecto y no aplica nada hasta que la aceptas.
- Si lo activas, acótalo a `factory-piloto` y `factory-projects`, no a otras carpetas de tu equipo. Úsalo como **prueba**: empieza sin reglas de permitir y añade solo lo que veas necesario.

## 11. Comprobación rápida de una instalación
1. `claude -p "di hola"` responde.
2. `new-project.ps1 -Name prueba` crea la carpeta y `projects.json` la lista.
3. Una tarea trivial en `tasks\pending\` + `run.ps1 -Project prueba` termina en `merge`.
4. El dashboard muestra el proyecto y la tarea hecha.

## 12. Problemas frecuentes
| Síntoma | Causa probable | Qué hacer |
|---|---|---|
| `run.ps1` termina con código 2 | Cuota agotada, sesión caducada o agente colgado | Ver el motivo en el dashboard o en `.factory\logs\`; resolverlo y relanzar |
| Tarea en `blocked\` | Vueltas agotadas, secreto en el diff o spec imposible | Leer la nota de `vault\revisar\`; corregir la tarea y moverla a `pending\` |
| Las tildes salen rotas (`??`) | Codificación | Ya corregido en el motor; si reaparece, avisa |
| Todo va lento | Arrancar `powershell` cuesta segundos en esta máquina | Las etapas ya van en el mismo proceso; evita lanzarlas una a una a mano |
| El proyecto «no está registrado» | Falta en `engine\projects.json` | Usa `new-project.ps1` o pasa la ruta de la carpeta |

## 12b. Cambiar un prompt o el modelo (con red de seguridad)
1. Los prompts base están en `engine\prompts\` (uno por agente) con su versión en la primera línea. Edítalos ahí, **sube la versión** y anótalo en `engine\prompts\CHANGELOG.md`.
2. Para matizar un agente solo en un proyecto: `vault\prompts\<agente>.override.md` (solo añade reglas; no puede quitar las del motor).
3. Ver el prompt resuelto: `factory.ps1 -Project <p> -Stage prompt -Agent reviewer`.
4. Valida con la regresión (gasta cuota, ~12 min): `powershell -File engine\regression\regress.ps1`. Deja un informe en `engine\regression\reports\` con versiones y modelos usados.
5. Cada tarea real anota en la bitácora qué versión de prompt y qué modelo usó cada agente.

## 13. Estado conocido (2026-12-09)
- Motor 0.2.0-beta.1 (PowerShell + Node) en `main`. Todas las suites de `engine\tests\` pasan con CLI y proveedores falsos; la CI (`local-regression.yml`) las ejecuta en Windows en cada PR. Lánzalas de una en una (ver README, «Probar el motor»).
- Hechas las fases A–H del MVP y F1–F2 de v1.0. Siguen pendientes de prueba real la publicación contra GitHub y la pausa por cuota con proveedores reales (F5.3/F5.4), además de las decisiones del titular de F3/F4.
- El motor en Python se desarrolla en la rama `integracion/python-engine`; no sustituye a este hasta completar la paridad.
- Para el día a día, ver `GUIA_DE_USO.md`; el resto de pendientes, en `PENDIENTES.md`.
