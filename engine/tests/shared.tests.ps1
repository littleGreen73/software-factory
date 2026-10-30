# Pruebas de la bóveda compartida por varios proyectos: cada factory solo ejecuta las tareas con «proyecto: <su nombre>». No llama a claude.
# Uso: powershell -NoProfile -File engine\tests\shared.tests.ps1 [-TempRoot <carpeta>]
param([string]$TempRoot = $env:TEMP)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'helpers.ps1')

function Set-Cfg($d, $name, $shared) {
    $f = Join-Path $d 'factory.psd1'
    $t = Get-Content $f -Raw -Encoding UTF8
    $t = $t -replace "ProjectName\s*=\s*''", "ProjectName     = '$name'"
    if ($shared) { $t = $t -replace 'SharedVault\s*=\s*\$false', 'SharedVault     = $true' }
    [IO.File]::WriteAllText($f, $t, [Text.UTF8Encoding]::new($true))
}
function New-TaskFile($d, $file, $id, $proyecto) {
    $dir = Join-Path $d 'vault\03_Arquitectura_y_Codigo\tasks\pending'
    $fm = "---`nid: $id`n" + $(if ($proyecto) { "proyecto: $proyecto`n" } else { '' }) + "---`ntarea"
    Set-Content (Join-Path $dir $file) $fm -Encoding UTF8
}
function Clear-Queue($d) {
    $dir = Join-Path $d 'vault\03_Arquitectura_y_Codigo\tasks\pending'
    Get-ChildItem $dir -Filter *.md | Remove-Item
    Remove-Item (Join-Path $d '.factory\state.json') -ErrorAction SilentlyContinue
}

Write-Host 'Bóveda compartida: solo se toma la tarea propia'
$d = New-Case 'shared1' 'src\ok.js' 'export const a = 1;'
Clear-Queue $d; Set-Cfg $d 'criba' $true
New-TaskFile $d 'T-1-ajena.md' 'T-1' 'cribaengine'
New-TaskFile $d 'T-2-sin.md' 'T-2' ''
New-TaskFile $d 'T-3-mia.md' 'T-3' 'criba'
$r = Run-Stage $d 'next' $null
Check 'toma T-3 (la suya) y salta la ajena y la que no dice de quién es' ($r.id -eq 'T-3')

Write-Host 'Sin tareas propias: se explica por qué no hace nada'
$d = New-Case 'shared2' 'src\ok.js' 'export const a = 1;'
Clear-Queue $d; Set-Cfg $d 'criba' $true
New-TaskFile $d 'T-1-ajena.md' 'T-1' 'cribaengine'
New-TaskFile $d 'T-2-sin.md' 'T-2' ''
$r = Run-Stage $d 'next' $null
Check 'cola vacía' ($r.empty -eq $true)
Check 'cuenta la tarea de otro proyecto' ($r.ajenas -eq 1)
Check 'avisa de la tarea sin proyecto' (@($r.sinProyecto) -contains 'T-2')
Check 'no queda estado de tarea en curso' (-not (Test-Path (Join-Path $d '.factory\state.json')))

Write-Host 'Proyecto con bóveda propia: una tarea sin «proyecto:» se ejecuta como siempre; la de otro nombre, no'
$d = New-Case 'solo' 'src\ok.js' 'export const a = 1;'
Clear-Queue $d; Set-Cfg $d 'criba' $false
New-TaskFile $d 'T-1-ajena.md' 'T-1' 'otro'
New-TaskFile $d 'T-2-sin.md' 'T-2' ''
$r = Run-Stage $d 'next' $null
Check 'salta la que dice otro proyecto y toma la que no dice ninguno' ($r.id -eq 'T-2')

Write-Host 'Proyectos antiguos (sin ProjectName): no cambia nada'
$d = New-Case 'viejo' 'src\ok.js' 'export const a = 1;'
Clear-Queue $d
New-TaskFile $d 'T-1-x.md' 'T-1' 'cualquiera'
$r = Run-Stage $d 'next' $null
Check 'toma la primera como antes' ($r.id -eq 'T-1')

Write-Host 'Tarea en espera: sigue en la cola pero next no la toma'
$d = New-Case 'enespera' 'src\ok.js' 'export const a = 1;'
Clear-Queue $d
$q = Join-Path $d 'vault\03_Arquitectura_y_Codigo\tasks\pending'
Set-Content (Join-Path $q 'T-1-pausada.md') "---`nid: T-1`nen_espera: true`nen_espera_motivo: `"manual`"`n---`ntarea" -Encoding UTF8
Set-Content (Join-Path $q 'T-2-libre.md') "---`nid: T-2`n---`ntarea" -Encoding UTF8
$r = Run-Stage $d 'next' $null
Check 'salta la que está en espera y toma la siguiente' ($r.id -eq 'T-2')
Clear-Queue $d
Set-Content (Join-Path $q 'T-1-pausada.md') "---`nid: T-1`nen_espera: true`n---`ntarea" -Encoding UTF8
$r = Run-Stage $d 'next' $null
Check 'solo con tareas en espera: cola vacía y las nombra' ($r.empty -eq $true -and @($r.enEspera) -contains 'T-1')
Check 'no deja estado de tarea en curso' (-not (Test-Path (Join-Path $d '.factory\state.json')))

Write-Host 'Tarea de otro entorno (Mac, manual): next no la toma'
$d = New-Case 'manual' 'src\ok.js' 'export const a = 1;'
Clear-Queue $d
$q = Join-Path $d 'vault\03_Arquitectura_y_Codigo\tasks\pending'
$mac = [char]::ConvertFromUtf32(0x1F34E); $win = [char]::ConvertFromUtf32(0x1FA9F)
[IO.File]::WriteAllText((Join-Path $q 'T-1-mac.md'), "---`nid: T-1`nentorno: $mac`n---`ntarea", [Text.UTF8Encoding]::new($false))
[IO.File]::WriteAllText((Join-Path $q 'T-2-win.md'), "---`nid: T-2`nentorno: $win`n---`ntarea", [Text.UTF8Encoding]::new($false))
$r = Run-Stage $d 'next' $null
Check 'salta la de Mac y toma la de Windows' ($r.id -eq 'T-2')
Clear-Queue $d
[IO.File]::WriteAllText((Join-Path $q 'T-1-mac.md'), "---`nid: T-1`nentorno: $mac`n---`ntarea", [Text.UTF8Encoding]::new($false))
$r = Run-Stage $d 'next' $null
Check 'solo con tareas de Mac: cola vacía y las nombra como manuales' ($r.empty -eq $true -and @($r.manuales) -contains 'T-1')

if ($fail) { Write-Host "`n$fail comprobación(es) fallida(s)"; exit 1 } else { Write-Host "`nTodo OK" }
