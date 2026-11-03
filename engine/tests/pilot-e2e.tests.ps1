# F5.2 · Simulación de punta a punta sin cuota: run.ps1 real sobre un proyecto temporal (new-project.ps1), agentes simulados
# con FACTORY_AGENT_STUB_<AGENTE> y hooks que editan y confirman código de verdad; la puerta de tests ejecuta `npm test` real.
# Cubre: fusión y bitácora, puerta de fase, «Depende», tarea urgente, spec pendiente de aprobación, riesgo alto (sin fusionar),
# tests en rojo -> vuelta al builder, bloqueo por vueltas agotadas, pausa por cuota (exit 2), copia, restauración y reanudación.
# Uso: powershell -NoProfile -File engine\tests\pilot-e2e.tests.ps1 [-TempRoot <carpeta>] [-Keep]
param([string]$TempRoot = $env:TEMP, [switch]$Keep)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'helpers.ps1')
$ErrorActionPreference = 'Continue'   # git escribe avisos por stderr; los fallos se miden con Check
$engine = Split-Path $PSScriptRoot
$scripts = Join-Path $engine 'scripts'
$utf8 = [Text.UTF8Encoding]::new($false)
$root = Join-Path $TempRoot ("factory-pilot-e2e-{0}" -f (Get-Random))
$home_ = Join-Path $root 'sim'
$sim = Join-Path $root 'stubs'
New-Item -ItemType Directory -Force $sim | Out-Null

& (Join-Path $scripts 'new-project.ps1') -Name sim -Dir $home_ -NoRegister | Out-Null
$target = Join-Path $home_ 'target'
Copy-Item (Join-Path $engine 'regression\seed\*') $target -Recurse -Force
git -C $target config user.name 'Fixture'
git -C $target config user.email 'fixture@example.invalid'
git -C $target -c core.safecrlf=false add -A 2>$null
git -C $target commit -qm 'seed de simulación'
$vault = Join-Path $home_ 'vault'
$tasks = Join-Path $vault '03_Arquitectura_y_Codigo\tasks'
$pending = Join-Path $tasks 'pending'

function Add-Task($id, $front, $body = '') {
    $md = "---`nid: $id`ntitulo: `"Simulación $id`"`nestado: pendiente`n$front---`n## Qué se pide`nAñadir la función de $id.`n$body"
    [IO.File]::WriteAllText((Join-Path $pending "$id-sim.md"), $md, $utf8)
}
function Invoke-Run($dir, $max) {
    $ErrorActionPreference = 'Continue'
    $o = & powershell -NoProfile -File (Join-Path $scripts 'run.ps1') -Project $dir -Max $max 2>&1 | Out-String
    [pscustomobject]@{ Code = $LASTEXITCODE; Out = $o }
}
function Pos($text, $needle) { $text.IndexOf($needle) }

# Agentes simulados. El builder sigue un plan por tarea: 'good' escribe código y test correctos; 'bad', un test que falla.
$plan = @{ 'T-107' = @('bad', 'good'); 'T-108' = @('bad', 'bad', 'bad') }
$plan | ConvertTo-Json | Set-Content (Join-Path $sim 'plan.json') -Encoding UTF8
$specHook = Join-Path $sim 'spec.ps1'
Set-Content $specHook @'
param($w)
$d = Join-Path $w '02_Requisitos_y_Consultoria\specs'
New-Item -ItemType Directory -Force $d | Out-Null
Set-Content (Join-Path $d 'SPEC-900-sim.md') "# SPEC-900`n**Estado**: Aprobada`nSpec simulada." -Encoding UTF8
'@ -Encoding UTF8
$buildHook = Join-Path $sim 'build.ps1'
Set-Content $buildHook @'
param($w)
$id = Split-Path $w -Leaf
$fn = 'f_' + ($id -replace '-', '_')
$plan = Get-Content (Join-Path $env:SIM_DIR 'plan.json') -Raw | ConvertFrom-Json
$cf = Join-Path $env:SIM_DIR "count-$id"
$n = if (Test-Path $cf) { [int](Get-Content $cf) } else { 0 }
Set-Content $cf ($n + 1)
$modes = @(if ($plan.PSObject.Properties[$id]) { $plan.$id } else { 'good' })
$mode = $modes[[Math]::Min($n, $modes.Count - 1)]
$src = Join-Path $w 'src\saludo.js'
if (-not ((Get-Content $src -Raw) -match "function $fn\b")) { Add-Content $src "`nexport function $fn() { return '$id'; }" -Encoding UTF8 }
$expected = if ($mode -eq 'good') { $id } else { 'valor-incorrecto' }
Set-Content (Join-Path $w 'test\sim.test.js') "import test from 'node:test';`nimport assert from 'node:assert/strict';`nimport { $fn } from '../src/saludo.js';`ntest('$fn', () => { assert.equal($fn(), '$expected'); });" -Encoding UTF8
git -C $w add -A | Out-Null
git -C $w -c user.name=builder -c user.email=builder@example.invalid commit -qm "builder $id ronda $($n + 1)" | Out-Null
'@ -Encoding UTF8
$env:SIM_DIR = $sim
$env:FACTORY_AGENT_STUB_SPEC_WRITER = 'SPEC: 02_Requisitos_y_Consultoria/specs/SPEC-900-sim.md'
$env:FACTORY_AGENT_STUB_HOOK_SPEC_WRITER = $specHook
$env:FACTORY_AGENT_STUB_BUILDER = "Hecho.`nFICHEROS: src/saludo.js, test/sim.test.js`nRESULTADO: LISTO"
$env:FACTORY_AGENT_STUB_HOOK_BUILDER = $buildHook
$env:FACTORY_AGENT_STUB_REVIEWER = "Sin defectos.`nVEREDICTO: OK`nRIESGO: bajo"

try {
    # Escenario 1: la tarea urgente se adelanta a la fase F1 abierta
    Add-Task 'T-101' "origen: F1`n"
    Add-Task 'T-109' "origen: F3`nprioridad: urgente`n"
    Write-Host 'Tarea urgente (hotfix) se salta la puerta de fase'
    $r = Invoke-Run $home_ 1
    Check 'run.ps1 termina con código 0' ($r.Code -eq 0)
    Check 'la primera tarea tomada es T-109 (urgente)' ($r.Out -match '== T-109')
    Check 'T-109 en done' (Test-Path (Join-Path $tasks 'done\T-109-sim.md'))
    Check 'T-101 sigue en la cola' (Test-Path (Join-Path $pending 'T-101-sim.md'))

    # Escenario 2: lote completo con fase, «Depende», spec por aprobar, riesgo alto, tests en rojo y bloqueo
    Add-Task 'T-100' "origen: F2`n"
    Add-Task 'T-103' '' "Depende de: T-104`n"
    Add-Task 'T-104' ''
    Add-Task 'T-105' "spec: SPEC-905`n"
    Add-Task 'T-106' "riesgo: alto`n"
    Add-Task 'T-107' ''
    Add-Task 'T-108' ''
    $specDir = Join-Path $vault '02_Requisitos_y_Consultoria\specs'
    New-Item -ItemType Directory -Force $specDir | Out-Null
    [IO.File]::WriteAllText((Join-Path $specDir 'SPEC-905-sim.md'), "# SPEC-905`n**Estado**: Borrador`nPendiente de aprobar.", $utf8)
    Write-Host 'Lote: fase, Depende, spec sin aprobar, riesgo alto, tests en rojo y bloqueo'
    $r = Invoke-Run $home_ 10
    $o = $r.Out
    Check 'run.ps1 termina con código 0' ($r.Code -eq 0)
    Check 'puerta de fase: T-101 (F1) antes que T-100 (F2)' ((Pos $o '== T-101') -ge 0 -and (Pos $o '== T-101') -lt (Pos $o '== T-100'))
    Check 'Depende: T-104 antes que T-103' ((Pos $o '== T-104') -ge 0 -and (Pos $o '== T-104') -lt (Pos $o '== T-103'))
    Check 'spec sin aprobar: T-105 no se toma' ($o -notmatch '== T-105' -and (Test-Path (Join-Path $pending 'T-105-sim.md')))
    Check 'se avisa de la espera por la spec' ($o -match 'Esperando que se apruebe su spec en Dise.{1,2}o: T-105')
    foreach ($id in 'T-100', 'T-101', 'T-103', 'T-104', 'T-107') {
        Check "$id fusionada en main" ([bool](git -C $target log main --oneline --grep "factory: $id"))
    }
    Check 'riesgo alto: T-106 cerrada como pr-pendiente' ($o -match 'cerrada: riesgo=alto \S+ pr-pendiente')
    Check 'riesgo alto: T-106 NO se fusiona' (-not (git -C $target log main --oneline --grep 'factory: T-106'))
    Check 'riesgo alto: la rama factory/T-106 queda para revisión' ([bool](git -C $target branch --list 'factory/T-106'))
    Check 'tests en rojo: T-107 vuelve al builder y se cierra en la vuelta 2' ((Get-Content (Join-Path $sim 'count-T-107')) -eq '2')
    Check 'tests en rojo: queda el log de tests' (Test-Path (Join-Path $home_ '.factory\logs\T-107-tests.log'))
    Check 'vueltas agotadas: T-108 bloqueada' (Test-Path (Join-Path $tasks 'blocked\T-108-sim.md'))
    Check 'vueltas agotadas: nota en revisar/ con el motivo' ((Get-ChildItem (Join-Path $vault 'revisar') -Filter '*T-108-bloqueada.md' | Get-Content -Raw) -match 'Tests en rojo')
    Check 'T-108 no se fusiona' (-not (git -C $target log main --oneline --grep 'factory: T-108'))
    $bit = Get-Content (Join-Path $vault '03_Arquitectura_y_Codigo\BITACORA.md') -Raw -Encoding UTF8
    Check 'bitácora con T-101, T-106 y T-107 (vuelta 2)' ($bit -match '- T-101' -and $bit -match '- T-106' -and $bit -match 'T-107[\s\S]*?OK en 2 vuelta')
    Push-Location $target; try { & cmd /c 'npm test >nul 2>&1'; $mainOk = ($LASTEXITCODE -eq 0) } finally { Pop-Location }
    Check 'tests de main en verde tras las fusiones' $mainOk
    Check 'estado limpio al terminar' ((Run-Stage $home_ 'status' $null).none -eq $true)

    # Escenario 3: decisión humana: se aprueba la spec y la tarea se construye contra ella sin spec_writer
    Write-Host 'Decisión humana: aprobar la spec en Diseño'
    [IO.File]::WriteAllText((Join-Path $specDir 'SPEC-905-sim.md'), "# SPEC-905`n**Estado**: Aprobada`nAprobada por la persona.", $utf8)
    $r = Invoke-Run $home_ 1
    Check 'T-105 se toma con la spec aprobada (sin spec_writer)' ($r.Out -match '== T-105.*spec aprobada de Dise')
    Check 'T-105 fusionada' ([bool](git -C $target log main --oneline --grep 'factory: T-105'))

    # Escenario 4: pausa por cuota, copia, restauración en otra carpeta y reanudación
    Write-Host 'Pausa por cuota, copia offline, restauración y reanudación'
    Add-Task 'T-110' ''
    $env:FACTORY_AGENT_STUB_REVIEWER = 'Claude usage limit reached. Your limit will reset at 3pm.'
    $r = Invoke-Run $home_ 1
    Check 'pausa: run.ps1 sale con código 2' ($r.Code -eq 2)
    $st = Run-Stage $home_ 'status' $null
    Check 'pausa: estado pausada en review' ($st.status -eq 'pausada' -and $st.nextStage -eq 'review')
    $backup = Join-Path $root 'copia'; $restored = Join-Path $root 'restaurado'
    $js = "import { backupProject, restoreProject } from '" + ([Uri](Join-Path $engine 'dashboard\project-backup.js')).AbsoluteUri + "'; backupProject(process.argv[1], process.argv[2], { offline: true }); restoreProject(process.argv[2], process.argv[3], { offline: true });"
    $ErrorActionPreference = 'Continue'
    $nodeOut = & node --input-type=module -e $js $home_ $backup $restored 2>&1 | Out-String
    Check "copia y restauración sin errores $(if ($LASTEXITCODE) { $nodeOut.Trim() })" ($LASTEXITCODE -eq 0)
    $st2 = Run-Stage $restored 'status' $null
    Check 'restaurado: la tarea sigue pausada y apunta a la nueva carpeta' ($st2.status -eq 'pausada' -and $st2.worktree -like '*\restaurado\work\T-110' -and $st2.worktree -notlike '*\sim\*')
    $env:FACTORY_AGENT_STUB_REVIEWER = "Sin defectos.`nVEREDICTO: OK`nRIESGO: bajo"
    $r = Invoke-Run $restored 1
    Check 'reanudación: run.ps1 termina con código 0' ($r.Code -eq 0)
    Check 'reanudación: retoma en review' ($r.Out -match "Reanudando T-110 en la etapa 'review'")
    $rt = Join-Path $restored 'target'
    Check 'reanudación: T-110 fusionada en la copia restaurada' ([bool](git -C $rt log main --oneline --grep 'factory: T-110'))
    Check 'el original no se toca: T-110 sigue pausada allí' ((Run-Stage $home_ 'status' $null).status -eq 'pausada')
    Check 'la copia restaurada conserva la historia (T-101 fusionada)' ([bool](git -C $rt log main --oneline --grep 'factory: T-101'))
}
finally {
    foreach ($v in 'SIM_DIR', 'FACTORY_AGENT_STUB_SPEC_WRITER', 'FACTORY_AGENT_STUB_HOOK_SPEC_WRITER', 'FACTORY_AGENT_STUB_BUILDER', 'FACTORY_AGENT_STUB_HOOK_BUILDER', 'FACTORY_AGENT_STUB_REVIEWER') {
        Remove-Item "Env:\$v" -ErrorAction SilentlyContinue
    }
    if ($Keep) { Write-Host "Proyecto conservado en $root" } else { & cmd /c "rmdir /s /q `"$root`"" 2>&1 | Out-Null }
}
if ($fail) { Write-Host "`n$fail comprobación(es) fallida(s)"; exit 1 } else { Write-Host "`nTodo OK" }
