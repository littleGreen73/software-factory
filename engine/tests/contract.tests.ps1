# Pruebas del contrato de salida de los agentes y del paquete de contexto. No llama a claude (FACTORY_AGENT_STUB).
# Uso: powershell -NoProfile -File engine\tests\contract.tests.ps1 [-TempRoot <carpeta>]
param([string]$TempRoot = $env:TEMP)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'helpers.ps1')

Write-Host 'Contrato 1: reviewer sin formato, el reintento lo corrige'
$d = New-Case 'c1' 'src\ok.js' 'export const a = 1;'
$r = Run-Stage $d 'review' 'Todo parece bien.' "VEREDICTO: OK`nRIESGO: bajo"
Check 'ok = true tras el reintento' ($r.ok -eq $true)
Check 'risk = bajo' ($r.risk -eq 'bajo')

Write-Host 'Contrato 2: reviewer sin formato y el reintento tampoco -> no se da por bueno'
$d = New-Case 'c2' 'src\ok.js' 'export const a = 1;'
$r = Run-Stage $d 'review' 'Todo parece bien.'
Check 'ok = false' ($r.ok -eq $false)
Check 'no agota vueltas con la primera' ($r.exhausted -eq $false)

Write-Host 'Contrato 3: spec_writer con ruta inexistente -> bloqueada; con ruta real -> no'
$d = New-Case 'c3' 'src\ok.js' 'export const a = 1;'
$r = Run-Stage $d 'spec' 'SPEC: 02_Requisitos_y_Consultoria/specs/NO-EXISTE.md'
Check 'ruta inexistente = blocked' ($r.blocked -eq $true)
$r = Run-Stage $d 'spec' 'SPEC: 02_Requisitos_y_Consultoria/specs/S.md'
Check 'ruta real = no blocked' ($r.blocked -eq $false)

Write-Host 'Contrato 4: builder sin RESULTADO -> no listo; con RESULTADO: LISTO -> listo'
$d = New-Case 'c4' 'src\ok.js' 'export const a = 1;'
$r = Run-Stage $d 'build' 'He terminado.'
Check 'sin marcador = ready false' ($r.ready -eq $false)
$d = New-Case 'c4b' 'src\ok.js' 'export const a = 1;'
$r = Run-Stage $d 'build' "Hecho`nFICHEROS: src/ok.js`nRESULTADO: LISTO"
Check 'con marcador = ready true' ($r.ready -eq $true)

Write-Host 'Contexto: el paquete es determinista, ordenado y con tope'
$d = New-Case 'ctx' 'src\ok.js' 'export const a = 1;'
$arq = Join-Path $d 'vault\03_Arquitectura_y_Codigo'
Set-Content (Join-Path $arq 'CONVENCIONES.md') 'Convencion: usar ES modules.' -Encoding UTF8
Set-Content (Join-Path $arq 'DEC-02-prueba.md') 'Decision de prueba.' -Encoding UTF8
Set-Content (Join-Path $arq 'DEC-00_PLANTILLA.md') 'PLANTILLA NO INCLUIR' -Encoding UTF8
Set-Content (Join-Path $arq 'DEC-01-Backlog-en-GitHub.md') 'BACKLOG GENERICO NO INCLUIR' -Encoding UTF8
$pack = Run-Stage $d 'context' -Raw
Check 'incluye CONVENCIONES' ($pack -match '=== CONVENCIONES ===')
Check 'incluye PRINCIPIOS' ($pack -match '=== PRINCIPIOS ===')
Check 'incluye la DEC' ($pack -match 'DECISION DEC-02-prueba')
Check 'CONVENCIONES va antes que PRINCIPIOS' ($pack.IndexOf('=== CONVENCIONES') -lt $pack.IndexOf('=== PRINCIPIOS'))
Check 'excluye la plantilla DEC-00' ($pack -notmatch 'PLANTILLA NO INCLUIR')
Check 'excluye la DEC-01 genérica' ($pack -notmatch 'BACKLOG GENERICO')
$pack2 = Run-Stage $d 'context' -Raw
Check 'misma salida en dos ejecuciones' ($pack -eq $pack2)
(Get-Content (Join-Path $d 'factory.psd1') -Raw) -replace 'MaxContextChars = \d+', 'MaxContextChars = 60' | Set-Content (Join-Path $d 'factory.psd1') -Encoding UTF8
$small = Run-Stage $d 'context' -Raw
Check 'respeta el tope de tamaño' ($small.Length -lt 400 -and $small -match 'recortado')

if ($fail) { Write-Host "`n$fail comprobación(es) fallida(s)"; exit 1 } else { Write-Host "`nTodo OK" }
