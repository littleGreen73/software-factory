# Ejecuta el pipeline completo sin n8n: procesa tareas hasta vaciar la cola (o -Max tareas).
param([int]$Max = 1)
$ErrorActionPreference = 'Stop'
$f = Join-Path $PSScriptRoot 'factory.ps1'
$cfg = Import-PowerShellDataFile (Join-Path (Split-Path $PSScriptRoot) 'config.psd1')
function St($s) { (& powershell -NoProfile -File $f -Stage $s) | ConvertFrom-Json }

for ($i = 0; $i -lt $Max; $i++) {
    $t = St 'next'
    if ($t.empty) { Write-Host 'Cola vacía.'; break }
    Write-Host "== $($t.id) (riesgo declarado: $($t.risk))"
    if ((St 'spec').blocked) { St 'block' | Out-Null; Write-Host 'Spec bloqueada → revisar/'; continue }
    while ($true) {
        $b = St 'build';  Write-Host "build vuelta $($b.round)"
        $r = St 'review'; Write-Host "review ok=$($r.ok) riesgo=$($r.risk)"
        if (-not $r.ok) { if ($r.exhausted) { St 'block' | Out-Null; Write-Host 'Vueltas agotadas → revisar/'; break }; continue }
        $g = St 'gate';   Write-Host "tests verdes=$($g.passed)"
        if ($g.passed) { $e = St 'finish'; Write-Host "cerrada: riesgo=$($e.risk) → $($e.result)"; break }
        if ($g.exhausted) { St 'block' | Out-Null; Write-Host 'Tests en rojo, vueltas agotadas → revisar/'; break }
    }
}
