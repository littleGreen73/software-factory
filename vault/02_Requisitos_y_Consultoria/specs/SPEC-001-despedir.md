# SPEC-001 · Función despedir

**Creada**: 29/10/2026 · **Revisada**: 29/10/2026
**Estado**: Borrador
**Fase**: F1 · Piloto de la factory
**Depende de**: nada
**Requisito**: sin RF
**Origen**: tarea [[T-001-despedir]]

## Por qué

El módulo de saludos solo sabe saludar. Hace falta su contraparte para despedirse de una persona por su nombre. Sirve además como tarea piloto de bajo riesgo para validar el flujo spec → builder → reviewer.

## Historias de usuario y pruebas *(obligatorio)*

### Historia 1 · Despedirse de alguien por su nombre (Prioridad: P1)

Quien usa el módulo de saludos puede obtener un mensaje de despedida personalizado con el nombre de la persona.

**Por qué esta prioridad**: es la única funcionalidad de la spec.

**Prueba independiente**: llamar a `despedir('Ana')` y comprobar que devuelve `Adiós, Ana`.

**Escenarios de aceptación**:

1. **Dado** el nombre `Ana`, **cuando** se llama a `despedir('Ana')`, **entonces** devuelve exactamente `Adiós, Ana`.
2. **Dado** el nombre `Luis`, **cuando** se llama a `despedir('Luis')`, **entonces** devuelve exactamente `Adiós, Luis`.

### Casos límite

- **Nombre vacío o ausente:** fuera de alcance; no se define comportamiento especial (la función solo concatena). Ver Supuestos.

## Requisitos *(obligatorio)*

### Requisitos funcionales

- **FR-001**: El módulo `src/saludo.js` DEBE exponer una función `despedir(nombre)`.
- **FR-002**: `despedir(nombre)` DEBE devolver el texto `Adiós, ` seguido de `nombre`, sin espacios ni signos adicionales.
- **FR-003**: Añadir `despedir` NO DEBE alterar el comportamiento de las funciones ya existentes en `src/saludo.js`.

## Criterios de éxito *(obligatorio)*

### Resultados medibles

- **SC-001**: Existe un test que comprueba `despedir('Ana') === 'Adiós, Ana'` y pasa.
- **SC-002**: Toda la batería de tests del repo está en verde.

## Comprobación contra los principios ([[PRINCIPIOS]])

- [x] I · Spec antes que código: esta spec precede a la implementación.
- [x] II · Test primero: SC-001 obliga a un test que falle antes de implementar.
- [x] III · Nada se borra: no se elimina ni sustituye nada.
- [x] IV · Todo deja rastro: línea en `log.md` y commit `spec: SPEC-001 Función despedir`.
- [x] V · La persona decide lo arriesgado: riesgo bajo, sin tocar core, base de datos ni infraestructura.
- [x] VI · Acotado en vueltas: tarea trivial, sin previsión de agotar las 3 vueltas.
- [x] VII · Secretos fuera del código: no maneja secretos.
- [x] VIII · Todo en español: spec y mensaje de salida en español.

## Supuestos

- `nombre` es una cadena; no se valida ni se normaliza.
- `src/saludo.js` ya existe en el repo del proyecto.
- El framework de tests es el que ya use el repo.

## Fuera de alcance

Validación de entrada, internacionalización y otras fórmulas de despedida.
