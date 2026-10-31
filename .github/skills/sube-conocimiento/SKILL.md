---
name: sube-conocimiento
description: Guarda la documentacion solicitada en la boveda del proyecto y transfiere despues conocimiento reutilizable anonimizado a la boveda general. Usar cuando el usuario pida sube-conocimiento o llevar guias, propuestas, requisitos, specs, decisiones o manuales a sus bovedas.
---

# Sube conocimiento

## Orden del usuario

Cada vez que se pida, lleva toda la documentacion solicitada (guias, propuestas, requisitos, specs, decisiones, manuales u otros documentos identificados) primero a la boveda de conocimiento del proyecto y despues a la boveda general de conocimiento actual, con los datos de cliente anonimizados.

Esta orden autoriza copias locales de los documentos identificados y una sintesis anonimizada para conocimiento general. No autoriza publicar documentos, enviar contenido a servicios externos, copiar otros proyectos, hacer commits o pushes ni cambiar permisos.

## Identificar el alcance antes de escribir

1. Identifica los documentos concretos solicitados y sus versiones actuales. "Toda la documentacion" se refiere al alcance del proyecto indicado, no a todo el disco, repositorios ajenos o conversaciones completas.
2. Resuelve la boveda del proyecto y la boveda general desde configuracion, adjuntos o rutas expresamente dadas. No inventes rutas ni uses la ultima boveda de otra tarea. Si una ruta, proyecto o alcance no se puede determinar con certeza, pide solo la aclaracion necesaria.
3. Lee las instrucciones locales de ambas bovedas (`AGENTS.md`, `CLAUDE.md`, README, indice y convenciones). Respeta sus reglas, frontmatter, estructura y restricciones mas estrictas.
4. Comprueba que ambos destinos son distintos y que las rutas resueltas permanecen dentro de la boveda autorizada. Una union adoptada en la raiz puede ser valida si esta configurada; no sigas enlaces internos que conduzcan a otros proyectos o fuera del destino.
5. Busca documentos y notas existentes antes de crear nuevos. No incluyas credenciales, archivos de entorno, registros privados, bases derivadas, datos binarios no solicitados ni copias completas del repositorio.

## Primera etapa: boveda del proyecto

- Guarda la documentacion completa solicitada en sus carpetas correspondientes: propuestas, requisitos, specs, arquitectura, entregables o manuales, segun las convenciones reales.
- Si el documento ya esta en esa boveda, enlazalo y comprueba su version; no hagas otra copia.
- Conserva fuentes, estado de aprobacion, referencias y trazabilidad. Copiar una spec no la aprueba ni cierra una tarea.
- No sobrescribas una version diferente, un borrador o cambios del usuario. Integra solo cuando puedas preservar ambas intenciones; si hay conflicto, conserva las versiones y solicita una decision.
- Actualiza indice, backlinks o registro local cuando lo exijan las reglas de la boveda. No reescribas material bruto protegido ni borres originales.
- Completa y verifica esta etapa antes de preparar la transferencia general. Si falla, informa del fallo y no anuncies que la documentacion esta guardada.

## Segunda etapa: conocimiento general anonimizado

No copies automaticamente los documentos completos del cliente. Toda la documentacion solicitada debe evaluarse, pero solo se transfiere lo reutilizable y permitido: patrones, decisiones tecnicas, criterios, plantillas genericas, lecciones y limites. Los detalles exclusivos del proyecto permanecen en su boveda.

1. Prepara una version anonimizada en `_para_conocimiento/` si esa es la convencion del proyecto, o en su zona de preparacion equivalente.
2. Elimina nombres de clientes/personas, marcas internas, usuarios, dominios, correos, telefonos, direcciones, identificadores, rutas personales, URLs de repositorios privados, tickets identificables, contratos, importes y cifras de negocio. Elimina tambien secretos, tokens, datos personales y codigo/prompts confidenciales.
3. Revisa identificacion indirecta: combinaciones de fechas, sector, ubicacion, arquitectura exclusiva, incidentes o cifras pueden revelar al cliente aunque se cambie su nombre. Generaliza o excluye esos detalles, incluidos nombres de archivo, frontmatter, ejemplos y enlaces.
4. Sustituir un nombre por "Cliente A" no demuestra anonimato. No publiques una tabla de correspondencias ni conserves identificadores privados como fuente en la boveda general.
5. Si no puedes anonimizar con confianza, si faltan derechos o si un NDA/regla exige revision adicional, deja ese contenido solo en la preparacion del proyecto y explica el bloqueo. Nunca lo transfieras como una nota aparentemente segura.
6. La invocacion explicita autoriza transferir la sintesis anonimizada, salvo que las reglas locales exijan aprobacion adicional. No interpretes esta autorizacion como permiso para subir contenido a la nube.
7. En la boveda general, anade la sintesis como fuente nueva en `raw/inbox/` o su entrada equivalente; no modifiques fuentes originales. Crea o actualiza la nota compilada correspondiente, con frontmatter y una fuente local anonimizada.
8. Una nota por concepto: busca duplicados, integra conocimiento nuevo sin perder contenido existente y conserva dudas/contradicciones sin inventar conclusiones. Actualiza indice y registro segun las reglas.

## Verificacion y respuesta

- Lee los archivos guardados y comprueba que los documentos completos estan presentes o enlazados en el proyecto.
- Revisa el texto, nombres, frontmatter y enlaces de todos los archivos transferidos a conocimiento general. Busca identificadores conocidos y examina tambien la identificacion indirecta; una busqueda automatica no certifica anonimato.
- Comprueba fuentes locales, enlaces, estado de borrador/revision y ausencia de duplicados.
- No hagas commit, push, sincronizacion remota ni envio de archivos salvo peticion expresa independiente. Si una regla local pide commit, mantenlo pendiente y explicalo cuando la sesion lo prohiba.
- Responde con los documentos guardados, rutas del proyecto y de las notas anonimizadas, exclusiones/bloqueos y estado real de verificacion. Diferencia "guardado localmente" de "publicado".
- Si no tienes herramientas de archivos, entrega el contenido preparado y los destinos propuestos, indicando que NO se ha guardado. No simules acceso a una boveda.

## Ejemplo de invocacion

> sube-conocimiento: lleva la guia de usuario, instalacion, propuesta y specs de este proyecto a su boveda, y despues sus patrones reutilizables a la boveda general, anonimizados. Boveda del proyecto: <ruta>. Boveda general: <ruta>.
