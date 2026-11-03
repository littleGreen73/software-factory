# P0: contratos y viabilidad Windows

Este directorio **no es un motor Python** y no cambia la configuracion de
ningun proyecto. Produccion sigue usando `engine\scripts\factory.ps1` y el
dashboard Node. La arquitectura destino aprobada es FastAPI + PydanticAI +
boveda Markdown + CLI, con Ollama y notificaciones opt-in; sin n8n.
No se ha copiado codigo del ZIP de Gemini.

## Ramas de la migracion

Las fases P0-P6 se integran solo en `integracion/python-engine`, creada
desde main despues de integrar F5 y rendimiento. Sus PR nunca apuntan a
main. No fusionar la integracion en main hasta completar el motor Python
y recibir una orden explicita del usuario. La fase P0 limpia vive en
`feat/py-p0-contratos`; `feat/py-core` se conserva como historial, sin
reescritura forzada. P0 cerrado por orden del usuario con Windows limpio,
wheelhouse y paridad nativa en limpio diferidos a P6 antes del corte.
P1 en curso en `feat/py-p1-nucleo`; no habilita el motor Python productivo.

`factory_core` contiene modelos Pydantic y seleccion offline compatible con
las 8 salidas completas `next` del oracle. 42 pruebas de modelos/seleccion
aprobadas. Lectura de estado conserva metadatos PS; claves Markdown son
case-insensitive como `-match` de PowerShell. IDs que puedan escapar de
directorios fallan explicitamente. Proveedores, pipeline y API vendran despues.

## Contrato verificable

- `contracts\pipeline.json`: etapas, variantes JSON, codigos de salida,
  transiciones, puertas e inventario de persistencia.
- `contracts\legacy-suites.json`: inventario de **todas** las suites actuales,
  hashes normalizados LF/CRLF, nombres de pruebas y comando reproducible.
  Descubiertas: **21 PowerShell + 27 Node**, no las 19 + 23 del recuento antiguo.
  Cada suite tiene `python_parity: pending`: inventariar o ejecutar legacy
  **no acredita** haberla portado a Python.
- `contracts\capture-legacy.ps1` y `observations.json`: oracle de entradas
  sinteticas (documentos, configuracion, estado previo y respuesta del stub),
  JSON/estado observado y expectativas comprobables. Usa los
  helpers existentes y stubs; nunca un proyecto gestionado ni un proveedor real.
- `tests\test_legacy.py`: adapta las 48 suites a pytest sin reemplazar sus
  aserciones. Su ejecucion requiere `--legacy`, se hace en serie y conserva
  fallos/timeout. La migracion de cada asercion a tests nativos pertenece a P1-P6.

Desde la raiz del repositorio, con Python 3.12+ y pytest instalado:

```powershell
python -m pytest engine\python
python -m pytest engine\python --legacy --legacy-timeout=1800
```

El segundo comando puede tardar decenas de minutos y solo ejecuta los fakes
locales de la regresion existente. No valida modelos/proveedores reales.
No lanzar simultaneamente otra factory durante esa prueba: la cola global
legacy se conserva.

Para actualizar el inventario tras revisar un cambio de contrato:

```powershell
$env:PYTHONPATH = Join-Path $PWD 'engine\python\src'
python -m factory_p0.inventory --write
```

No regenerar hashes automaticamente para ocultar un fallo de paridad.
La fixture observada se genera con `capture-legacy.ps1` pasando `-TempRoot`
(directorio temporal exclusivo) y `-OutputFile`. La prueba pytest de replay
gestiona los temporales y valida las expectativas del motor real.

La lectura legacy con Windows PowerShell 5.1 puede conservar texto con
mojibake en etiquetas como `specSource` por scripts UTF-8 sin BOM. El oracle
preserva esa salida, pero verifica el salto a `build`, no consagra una etiqueta
corrupta como requisito del futuro motor. La normalizacion de texto pertenece
a la compatibilidad de P1; no se modifica el motor productivo en P0.

`.github\workflows\python-p0.yml` ejecuta las pruebas nativas en Windows con
Python 3.12 y un replay sintetico. No ejecuta proveedores ni descarga el runtime
embebido. La regresion completa legacy sigue disponible de forma explicita.
Una configuracion CI escrita no acredita que el runner remoto haya pasado.

Los ensayos del pipeline deben ejecutarse en serie: comparten el cerrojo
global. El oracle conserva solo texto de los documentos, no las propiedades
PSPath/PSDrive que `Get-Content` puede incorporar a la serializacion JSON,
y libera un propietario de cola creado por sus etapas sinteticas, sin
cerrar un propietario previo.

## Evidencia local

| Comando | Resultado |
|---|---|
| `python -m pytest engine\python -q` | 47 passed; 49 skipped explicitos (48 suites legacy y replay) |
| `python -m pytest engine\python\tests\test_observations.py --legacy -q` | 26 passed; replay real de las 22 observaciones en otro temporal |
| `node --test --test-timeout=120000 engine\tests\github-workflows.test.js` | 3 passed |
| `python -m pytest engine\python\tests\test_legacy.py --legacy -k console -q --legacy-timeout=180` | 1 passed, 47 deselected; corregido override de proveedores Node |
| `python -m pytest engine\python\tests\test_legacy.py --legacy -k publish -q -s --legacy-timeout=240` | 1 passed, 47 deselected, 204 s; solo remoto local y gh falso |

Estas pruebas no equivalen a implementar el motor Python ni a certificar
Windows limpio. El inventario de las 48 suites conserva paridad pendiente.
El lote completo fue detenido por orden del usuario tras una demora excesiva;
no se acredita como aprobado. El wrapper identifica la suite al iniciarla,
conserva stdout/stderr en el temporal pytest y, al agotar el limite en Windows,
detiene su arbol por PID. No repetir un lote largo sin resultados por fichero.

El primer CI Windows aprobo contratos/DPAPI/venv pero fallo en el replay:
el entorno heredado no incluia los modulos de Windows PowerShell y no
resolvia `Import-PowerShellDataFile`. El harness incorpora el directorio
estandar de modulos Windows antes de los heredados, sin modificar el motor.

Evidencia remota para el commit `26c7e20`: el workflow
[Python P0 contracts](https://github.com/littleGreen73/software-factory/actions/runs/41563037624)
aprobo contratos, DPAPI, venv y replay en Windows/Python 3.12.
La [regresion legacy](https://github.com/littleGreen73/software-factory/actions/runs/41563037413)
aprobo sus pasos Node (27 ficheros) y PowerShell (21 suites).
Esto acredita regresion legacy y viabilidad local del prototipo, no paridad
de una implementacion Python ni instalacion del paquete en Windows limpio.

## Empaquetado: dos alternativas, no un venv portable ficticio

1. **Desarrollo con venv normal**: `probe_venv` usa un CPython completo,
   `with_pip=False`, una carpeta nueva y ejecucion aislada `-I`. Requiere la
   instalacion base; no es portable ni demuestra Windows limpio.
2. **Distribucion embebida**: `build_embedded` recibe un ZIP local del runtime
   Windows y un SHA-256 verificado independientemente. Rechaza rutas peligrosas,
   enlaces, colisiones, destinos existentes y checksum incorrecto antes de
   ejecutar. Copia solo el prototipo stdlib y configura `._pth` aislado.
   Comprueba SQLite, TLS, DPAPI y relocalizacion. No ejecuta pip ni descarga nada.

```powershell
$env:PYTHONPATH = Join-Path $PWD 'engine\python\src'
python -m factory_p0.packaging venv C:\ruta-nueva\venv-prueba
python -m factory_p0.packaging embedded C:\ruta-nueva\portable-prueba `
  --archive C:\descargas\python-embeddable.zip --sha256 <SHA256-verificado>
```

Estos comandos **crean la carpeta destino** y no reemplazan instalaciones.
Para limpiar un ensayo, eliminar solo su carpeta concreta tras verificarla.
Los tests usan destinos temporales que se retiran al terminar.

El Python embebido no equivale a un CPython completo con pip/venv. No se
habilita `import site`, no se mezcla con paquetes globales ni se ejecuta
`get-pip.py`. Para FastAPI/PydanticAI hace falta un wheelhouse compatible,
versiones bloqueadas con hashes, licencias y dependencias transitivas; eso
todavia **no** esta empaquetado ni probado. Un venv ordinario no se puede
copiar y llamar portable: retiene una instalacion base y scripts con rutas.

Prueba local del runtime oficial Python 3.14.7 x64 embebido:
12.673.909 bytes; SHA-256
`76c3c0384ab3f822486f32450f3a4d20f5d65ad0ec32ee34290971aa0eb817e6`.
Descargado por HTTPS desde el indice oficial de Python, checksum comprobado,
smoke aislado y relocalizacion correctos; temporales retirados. No certifica
firma Authenticode, una distribucion de la factory ni un Windows limpio.

## DPAPI

`factory_p0.dpapi` usa `ctypes` y `CryptProtectData/CryptUnprotectData`,
CurrentUser y UI desactivada. Mantiene el formato
`dpapi-current-user-v1`; libera los buffers nativos y no registra plaintext.
Los tests cubren Unicode, Python ida/vuelta, PS -> Python, Python -> PS y
blob invalido. No leen ni migran `engine\providers.json`.

Limitacion: strings/bytes inmutables de Python no garantizan borrado completo
de plaintext en memoria; DPAPI protege almacenamiento, no procesos comprometidos.
La prueba entre usuarios distintos o equipos necesita cuentas/VM separadas.

## Go/no-go

**GO para preparar P1, NO-GO para cambiar produccion.** El contrato y las
pruebas locales de runtime/DPAPI son una base, no paridad del motor.
Bloqueos de corte: portar todas las reglas, verificador/revisor independiente,
presupuesto y reanudacion; compatibilidad de FastAPI/PydanticAI y sus wheels;
latencias y recuperacion; Windows limpio; firmas/licencias; ejecucion completa
de paridad. El selector `Engine=py|ps` no existe aun y no se escribe en proyectos.

**Coste real de proveedores en P0: 0 llamadas, USD 0.** No se autoriza una
cuenta/modelo adicional. El runtime descargado mide ~12,7 MB; falta medir el
paquete con FastAPI/PydanticAI/Ollama, consumo RAM, tiempos y coste de
mantenimiento. No se presenta una estimacion como gasto real.

P1-P6 y puertas de salida estan en `PENDIENTES.md`. Python 3.14.7 es el runtime
del ensayo, **no** una decision definitiva de compatibilidad del producto.

Referencia oficial:
https://docs.python.org/3/using/windows.html#the-embeddable-package
