# GitHub, CI y distribucion portable

## Estado y limites

La beta es local y monousuario para Windows, PowerShell 5.1, Git y Node 24. No se entrega hoy un `.exe` autonomo: `Abrir dashboard.bat` lanza un servidor Node local y el navegador. Los CLI y las credenciales de IA los instala/configura cada usuario; el tutorial no los necesita ni consume cuota.

La configuracion de Actions solo funciona despues de subir sus archivos a GitHub. La verificacion local no acredita una ejecucion remota. La distribucion actual es un candidato ZIP sin Authenticode; no hay publicacion automatica ni identidad de firma comercial provisionada. MIT permite distribuir el codigo propio conservando avisos, no los datos de clientes ni suscripciones externas.

## Issues y pull requests

1. Abre una issue de fallo o mejora con alcance, exclusiones y criterios de aceptacion. Usa fixtures, no contenido de clientes.
2. Trabaja en una rama de cambio y abre un PR hacia `main`; no incluyas registros de proyectos, proveedores ni bovedas reales.
3. En el cuerpo del PR escribe una linea `Closes #123` si resuelve completamente esa issue. Para trabajo parcial o una capa apilada escribe `Refs #123`: enlaza, pero no cierra.
4. `PR issue linkage / linkage` comprueba que exista una issue abierta del mismo repositorio. No crea, cierra ni reabre issues. Admite `Fixes` y `Resolves` como equivalentes de cierre.
5. Revisa los resultados de `Local engine regression / regression`, los cambios, riesgos y documentacion antes de fusionar. Un fallo debe corregirse, no omitirse para publicar.

GitHub cierra automaticamente una issue enlazada con una palabra de cierre cuando el PR se integra en la **rama por defecto**. Abrir el PR no cierra la issue; cerrar el PR sin fusionarlo tampoco. Las capas apiladas hacia otra rama no deben prometer cierre inmediato: revisa el enlace y la palabra de cierre al integrar la capa final en `main`.

Un revert no reabre automaticamente la issue. Si vuelve el problema, reabre expresamente la issue con contexto o crea otra issue y enlaza el PR nuevo. No automatizamos reaperturas indiscriminadas: un PR descartado no significa que el problema haya vuelto.

Las tareas importadas del motor conservan `issue: https://github.com/owner/repo/issues/123`. El motor genera `Closes owner/repo#123` para identificar exactamente la issue. La publicacion usa `Closes #123` solo si el repositorio de la URL coincide con el destino; en otro caso conserva la referencia cualificada. Un enlace invalido se rechaza antes de publicar esa tarea. Esto no garantiza permisos de cierre en otro repositorio: revisa alcance y autorizacion antes de fusionar. La comprobacion nueva de Actions se aplica a este repositorio de la factory y exige seguimiento local, no instala Actions en repositorios de clientes. No cambia `AutoPR`, `PrRemote`, `origin` ni activa auto-merge.

## CI

`.github/workflows/local-regression.yml` ejecuta los archivos Node por separado con timeout y las suites PowerShell con CLI/proveedores falsos en Windows y Node 24. Se lanza en PR, push a `main` y manualmente. No se configura despliegue de un servicio ni agentes reales.

Los workflows tienen permisos de lectura; el candidato solo escribe en el almacenamiento temporal de artifacts. Configura como checks obligatorios `regression` y `linkage` en las reglas de `main` si tu plan GitHub lo permite. Sin reglas obligatorias, un workflow rojo no impide tecnicamente la fusion: debe respetarse mediante revision humana. No cambies la privacidad del repositorio para habilitar protecciones sin una decision expresa.

Consulta Actions en GitHub para resultados reales. `workflow_dispatch` aparece cuando el workflow esta en la rama por defecto. Un artifact caduca y no es una release permanente.

## Generar la entrega

Ejecuta manualmente **Portable distribution candidate** en Actions, sobre el commit revisado. Primero verifica empaquetado/restauracion; despues construye el paquete, comprime el ZIP, lo extrae y verifica nuevamente su manifiesto.

Descarga el artifact `portable-candidate`. Contiene el ZIP versionado, `package-metadata.json` con version/huella del manifiesto, `SHA256SUMS.txt` con la huella del ZIP y un aviso de candidato sin firma. No incluye el checkout, proyectos, registro ni proveedores. El ZIP incluye motor, panel, prompts, `template/vault`, licencia y guias.

Para generarlo localmente usa el constructor de `GUIA_CONFIGURACION.md`. Antes de entregar revisa secretos incrustados y derechos de todos los componentes: una lista permitida no demuestra ausencia de secretos. No incluyas Node/Git/CLI en el paquete sin revisar su distribucion y avisos.

La huella del ZIP detecta cambios si la obtienes de un canal confiable; una huella enviada junto al ZIP no autentica por si sola al distribuidor. La firma Ed25519 soportada por la herramienta requiere una clave publica ya confiable y una clave privada externa; no se genera ni introduce una clave privada en CI o en el repositorio. Authenticode, custodia/rotacion/revocacion y canal comercial siguen pendientes.

## Instalar y primer inicio

1. Instala los requisitos desde sus fuentes oficiales. No necesitas credenciales para el tutorial.
2. Verifica la entrega con un verificador y huella de confianza. Extrae el ZIP en una carpeta temporal y usa `offline-package.mjs install` para publicar una instalacion nueva, como explica la guia de configuracion.
3. Abre `Abrir dashboard.bat`; comprueba el dashboard local y recorre la demo. El lanzador muestra errores de requisitos/puerto. El acceso directo es opcional.
4. Crea un proyecto de prueba externo a la instalacion. `template/vault` contiene instrucciones y diez prompts; al adoptar una boveda se agrega solo lo que falta, conservando los prompts existentes.
5. Configura tu proveedor solo cuando decidas ejecutar IA. No vendas el tutorial como prueba de autenticacion o cuota real.

El manual diario es [GUIA_DE_USO.md](GUIA_DE_USO.md). Requisitos, proveedores, instalacion y comandos estan en [GUIA_CONFIGURACION.md](GUIA_CONFIGURACION.md). El estado de liberacion esta en [PENDIENTES.md](PENDIENTES.md).

## Actualizar, recuperar y retirar

Deten panel y escritores. Conserva copias offline de todos los proyectos externos y sus historiales/presupuestos antes de actualizar. `prepare-update` verifica versiones/archivos y prepara otra carpeta con configuracion conservada, sin activar ni alterar la anterior; rechaza downgrade.

Prueba primero con fixtures. Volver al lanzador anterior no revierte cambios de proyectos o publicaciones. Ante datos incompatibles restaura una copia previa en un destino nuevo y conecta explicitamente esa ruta al motor compatible; conserva el proyecto alterado. El ensayo local cubre cambios incompatibles simulados, no migraciones futuras.

La retirada offline elimina solo archivos de aplicacion declarados sin modificar; conserva datos, archivos modificados, carpetas y manifiesto. No es una limpieza total de Windows ni borra accesos directos ajenos. Consulta los comandos y limites en la guia de configuracion.

## Conocimiento reutilizable

Las notas para conocimiento general se escriben anonimizadas: decisiones, patrones, errores y limites, sin nombres de clientes, rutas personales, codigo privado, tokens, prompts de clientes o cifras de negocio. La boveda de conocimiento no forma parte del ZIP ni de este repositorio. No exportes una conversacion o diagnostico completo por comodidad.
