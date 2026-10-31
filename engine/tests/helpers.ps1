# Utilidades compartidas por los tests del motor (se cargan con punto: . .\helpers.ps1)
$ErrorActionPreference = 'Stop'
$factory = Join-Path (Split-Path $PSScriptRoot) 'scripts\factory.ps1'
$template = Join-Path (Split-Path (Split-Path $PSScriptRoot)) 'template\factory.psd1'
$script:fail = 0

function New-Case($name, $file, $content) {
    $d = Join-Path $TempRoot ("factory-test-{0}-{1}" -f $name, (Get-Random))
    foreach ($p in 'vault\02_Requisitos_y_Consultoria\specs', 'vault\03_Arquitectura_y_Codigo\tasks\pending', 'vault\03_Arquitectura_y_Codigo\tasks\done', 'vault\revisar', 'target', '.factory') {
        New-Item -ItemType Directory -Force (Join-Path $d $p) | Out-Null
    }
    Copy-Item $template $d
    Set-Content (Join-Path $d 'vault\02_Requisitos_y_Consultoria\specs\S.md') '# spec'
    Set-Content (Join-Path $d 'vault\02_Requisitos_y_Consultoria\PRINCIPIOS.md') '# principios'
    Set-Content (Join-Path $d 'vault\03_Arquitectura_y_Codigo\BITACORA.md') '# bitacora'
    Set-Content (Join-Path $d 'vault\log.md') '# log'
    $task = Join-Path $d 'vault\03_Arquitectura_y_Codigo\tasks\pending\T-9-x.md'
    Set-Content $task 'tarea'
    $t = Join-Path $d 'target'
    $g = { git -C $t -c user.name=t -c user.email=t@t @args | Out-Null }
    & $g init -q -b main
    & $g config user.name 'Fixture'
    & $g config user.email 'fixture@example.invalid'
    Set-Content (Join-Path $t 'a.txt') 'base'
    & $g add -A; & $g commit -q -m base
    & $g checkout -q -b factory/T-9
    $full = Join-Path $t $file
    New-Item -ItemType Directory -Force (Split-Path $full) | Out-Null
    Set-Content $full $content
    & $g add -A; & $g commit -q -m cambio
    & $g checkout -q main
    $wt = Join-Path $d 'work\T-9'
    New-Item -ItemType Directory -Force (Split-Path $wt) | Out-Null
    & $g worktree add -q $wt factory/T-9
    [pscustomobject]@{ task = $task; id = 'T-9'; declaredRisk = 'bajo'; round = 1; spec = '02_Requisitos_y_Consultoria/specs/S.md'; worktree = $wt } |
        ConvertTo-Json | Set-Content (Join-Path $d '.factory\state.json')
    return $d
}
function Run-Stage($dir, $stage, $stub = "VEREDICTO: OK`nRIESGO: bajo", $stub2 = $null, [switch]$Raw, [string]$Agent = '') {
    $env:FACTORY_AGENT_STUB = $stub
    if ($stub2) { $env:FACTORY_AGENT_STUB2 = $stub2 }
    try {
        $o = if ($Agent) { & $factory -Project $dir -Stage $stage -Agent $Agent } else { & $factory -Project $dir -Stage $stage }   # en proceso: mucho más rápido que lanzar un powershell por etapa
        if ($Raw) { ($o -join "`n") } else { $o | ConvertFrom-Json }
    } finally { Remove-Item Env:\FACTORY_AGENT_STUB -ErrorAction SilentlyContinue; Remove-Item Env:\FACTORY_AGENT_STUB2 -ErrorAction SilentlyContinue }
}
function Check($label, $cond) {
    if ($cond) { Write-Host "  OK   $label" } else { Write-Host "  FALLA $label"; $script:fail++ }
}
