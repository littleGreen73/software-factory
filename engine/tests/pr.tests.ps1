# Pruebas del PR automático (fase C). Usa un remoto git LOCAL (bare) y un gh falso: no toca GitHub ni gasta cuota.
# Uso: powershell -NoProfile -File engine\tests\pr.tests.ps1 [-TempRoot <carpeta>]
param([string]$TempRoot = $env:TEMP)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'helpers.ps1')

function Set-StateProp($d, $name, $value) {
    $f = Join-Path $d '.factory\state.json'
    $st = Get-Content $f -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($st.PSObject.Properties[$name]) { $st.$name = $value } else { $st | Add-Member $name $value }
    $st | ConvertTo-Json | Set-Content $f -Encoding UTF8
}
function Enable-AutoPR($d) {
    (Get-Content (Join-Path $d 'factory.psd1') -Raw) -replace 'AutoPR\s*= \$false', 'AutoPR = $true' | Set-Content (Join-Path $d 'factory.psd1') -Encoding UTF8
}
function Add-Remote($d) {
    $bare = Join-Path $d 'remote.git'
    git init -q --bare $bare
    git -C (Join-Path $d 'target') remote add origin $bare
    return $bare
}
function New-FakeGh($d, [int]$exit = 0) {
    # gh falso en PowerShell: un .cmd rompería el cuerpo multilínea del PR
    $fake = Join-Path $d 'fake-gh.ps1'
    $log = Join-Path $d 'gh-args.txt'
    $lines = @("`$args -join ' ' | Set-Content '$log' -Encoding UTF8")
    if ($exit -eq 0) { $lines += "'https://github.com/test/repo/pull/7'"; $lines += 'exit 0' }
    else { $lines += "[Console]::Error.WriteLine('error: no autorizado')"; $lines += 'exit 1' }
    Set-Content $fake $lines -Encoding UTF8
    return $fake
}
function Finish-Case($d, $gh) {
    if ($gh) { $env:FACTORY_GH_BIN = $gh }
    try { Run-Stage $d 'finish' $null } finally { Remove-Item Env:\FACTORY_GH_BIN -ErrorAction SilentlyContinue }
}

Write-Host 'Riesgo alto + AutoPR + remoto: empuja la rama y abre PR en borrador'
$d = New-Case 'pr1' '.env' 'A=1'
Set-StateProp $d 'declaredRisk' 'alto'; Set-StateProp $d 'guardFiles' '.env'
Enable-AutoPR $d
$bare = Add-Remote $d
$gh = New-FakeGh $d
$r = Finish-Case $d $gh
Check 'result = pr-creado' ($r.result -eq 'pr-creado')
Check 'prUrl devuelta' ($r.prUrl -eq 'https://github.com/test/repo/pull/7')
Check 'la rama llegó al remoto' ([bool](git --git-dir=$bare branch --list 'factory/T-9'))
$ghArgs = Get-Content (Join-Path $d 'gh-args.txt') -Raw
Check 'gh recibió --draft' ($ghArgs -match '--draft')
Check 'gh recibió --base main y --head factory/T-9' ($ghArgs -match '--base main' -and $ghArgs -match '--head factory/T-9')
Check 'el cuerpo avisa de revisión humana' ($ghArgs -match 'revisi')
Check 'la rama local se conserva' ([bool](git -C (Join-Path $d 'target') branch --list 'factory/T-9'))
Check 'worktree retirado' (-not (Test-Path (Join-Path $d 'work\T-9')))
Check 'bitácora anota el PR' ((Get-Content (Join-Path $d 'vault\03_Arquitectura_y_Codigo\BITACORA.md') -Raw) -match 'pull/7')
Check 'main NO se tocó (sin merge)' (-not [bool](git -C (Join-Path $d 'target') log main --oneline --grep 'factory: T-9'))

Write-Host 'AutoPR desactivado (por defecto): no empuja ni abre PR'
$d = New-Case 'pr2' '.env' 'A=1'
Set-StateProp $d 'declaredRisk' 'alto'
$bare = Add-Remote $d
$gh = New-FakeGh $d
$r = Finish-Case $d $gh
Check 'result = pr-pendiente' ($r.result -eq 'pr-pendiente')
Check 'nota: AutoPR desactivado' ($r.prNote -match 'desactivado')
Check 'nada llegó al remoto' (-not [bool](git --git-dir=$bare branch --list 'factory/T-9'))
Check 'gh no se llamó' (-not (Test-Path (Join-Path $d 'gh-args.txt')))

Write-Host 'AutoPR sin remoto: no falla, queda pendiente con el motivo'
$d = New-Case 'pr3' '.env' 'A=1'
Set-StateProp $d 'declaredRisk' 'alto'
Enable-AutoPR $d
$r = Finish-Case $d (New-FakeGh $d)
Check 'result = pr-pendiente' ($r.result -eq 'pr-pendiente')
Check 'nota: sin remoto' ($r.prNote -match 'no tiene el remoto')
Check 'la tarea se cierra igualmente' (Test-Path (Join-Path $d 'vault\03_Arquitectura_y_Codigo\tasks\done\T-9-x.md'))

Write-Host 'gh falla: la rama se empujó, pero no se pierde nada'
$d = New-Case 'pr4' '.env' 'A=1'
Set-StateProp $d 'declaredRisk' 'alto'
Enable-AutoPR $d
$bare = Add-Remote $d
$r = Finish-Case $d (New-FakeGh $d 1)
Check 'result = pr-pendiente' ($r.result -eq 'pr-pendiente')
Check 'nota con el error de gh' ($r.prNote -match 'gh pr create falló')
Check 'la rama sí está en el remoto' ([bool](git --git-dir=$bare branch --list 'factory/T-9'))
Check 'worktree conservado' (Test-Path (Join-Path $d 'work\T-9'))

Write-Host 'Riesgo bajo con AutoPR: merge normal, sin PR'
$d = New-Case 'pr5' 'src\ok.js' 'export const a = 1;'
Enable-AutoPR $d
$bare = Add-Remote $d
$gh = New-FakeGh $d
$r = Finish-Case $d $gh
Check 'result = merge' ($r.result -eq 'merge')
Check 'gh no se llamó' (-not (Test-Path (Join-Path $d 'gh-args.txt')))
Check 'nada se empujó' (-not [bool](git --git-dir=$bare branch --list 'factory/T-9'))

Write-Host 'Tarea con issue de GitHub: el merge y el PR llevan Closes #N'
$d = New-Case 'issue1' 'src\ok.js' 'export const a = 1;'
Set-Content (Join-Path $d 'vault\03_Arquitectura_y_Codigo\tasks\pending\T-9-x.md') "---`nid: T-9`nissue: https://github.com/u/hodie/issues/42`n---`ntarea" -Encoding UTF8
$r = Finish-Case $d $null
Check 'merge de riesgo bajo' ($r.result -eq 'merge')
$msg = git -C (Join-Path $d 'target') log main -1 --format=%B
Check 'el commit apunta a la issue exacta' (($msg -join "`n") -match 'Closes u/hodie#42' -and ($msg -join "`n") -notmatch 'Closes #42')
$d = New-Case 'issue2' '.env' 'A=1'
Set-StateProp $d 'declaredRisk' 'alto'; Set-StateProp $d 'guardFiles' '.env'
Set-Content (Join-Path $d 'vault\03_Arquitectura_y_Codigo\tasks\pending\T-9-x.md') "---`nid: T-9`nissue: https://github.com/u/hodie/issues/42`n---`ntarea" -Encoding UTF8
Enable-AutoPR $d; Add-Remote $d | Out-Null
$gh = New-FakeGh $d
Finish-Case $d $gh | Out-Null
Check 'el cuerpo del PR apunta a la issue exacta' ((Get-Content (Join-Path $d 'gh-args.txt') -Raw) -match 'Closes u/hodie#42')
Write-Host 'Tarea sin issue: ningún Closes'
$d = New-Case 'issue3' 'src\ok.js' 'export const a = 1;'
Finish-Case $d $null | Out-Null
Check 'sin Closes' (-not ((git -C (Join-Path $d 'target') log main -1 --format=%B) -join "`n" -match 'Closes'))

if ($fail) { Write-Host "`n$fail comprobación(es) fallida(s)"; exit 1 } else { Write-Host "`nTodo OK" }
