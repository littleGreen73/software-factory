# Regresión de la factory: ejecuta tareas de referencia (cases.json) con AGENTES REALES en un proyecto temporal y comprueba el resultado.
# Úsalo cada vez que cambies un prompt (engine\prompts\), el modelo o el motor. GASTA CUOTA de tu suscripción (~4 min por tarea).
# Uso: powershell -File engine\regression\regress.ps1 [-Cases R-001,R-002] [-Keep]
param(
    [string[]]$Cases = @(),
    [switch]$Keep,                   # conserva el proyecto temporal para inspeccionarlo
    [string]$TempRoot = $env:TEMP
)
$ErrorActionPreference = 'Stop'
$here = $PSScriptRoot
$engine = Split-Path $here
$scripts = Join-Path $engine 'scripts'
$utf8 = [Text.UTF8Encoding]::new($false)
$sw = [Diagnostics.Stopwatch]::StartNew()

$all = Get-Content (Join-Path $here 'cases.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$sel = if ($Cases.Count) { @($all | Where-Object { $Cases -contains $_.id }) } else { @($all) }
if (-not $sel.Count) { throw 'Ningún caso seleccionado' }

# 1. Proyecto temporal desde la plantilla (sin registrarlo en projects.json)
$dir = Join-Path $TempRoot ("factory-regress-{0:yyyyMMdd-HHmmss}" -f (Get-Date))
& (Join-Path $scripts 'new-project.ps1') -Name regress -Dir $dir -NoRegister | Out-Null
$target = Join-Path $dir 'target'
Copy-Item (Join-Path $here 'seed\*') $target -Recurse -Force
git -C $target add -A
git -C $target -c user.name=factory -c user.email=factory@local commit -qm 'seed de regresión'

# 2. Tareas de referencia
$pending = Join-Path $dir 'vault\03_Arquitectura_y_Codigo\tasks\pending'
foreach ($c in $sel) {
    $md = "---`nid: $($c.id)`ntitulo: `"$($c.titulo)`"`nriesgo: $($c.riesgo)`nestado: pendiente`n---`n## Qué se pide`n$($c.tarea)`n"
    [IO.File]::WriteAllText((Join-Path $pending "$($c.id)-regresion.md"), $md, $utf8)
}

# 3. Ejecutar la factory de verdad
Write-Host "Regresión: $($sel.Count) tarea(s) en $dir"
$run = & (Join-Path $scripts 'run.ps1') -Project $dir -Max $sel.Count | Out-String
$runCode = $LASTEXITCODE
Write-Host $run

# 4. Comprobar cada caso
$done = Join-Path $dir 'vault\03_Arquitectura_y_Codigo\tasks\done'
$results = foreach ($c in $sel) {
    $why = @()
    if (-not (Test-Path (Join-Path $done "$($c.id)-regresion.md"))) { $why += 'la tarea no llegó a «done»' }
    foreach ($e in $c.espera) {
        $f = Join-Path $target $e.fichero
        if (-not (Test-Path $f) -or ((Get-Content $f -Raw -Encoding UTF8) -notmatch [regex]::Escape($e.patron))) { $why += "falta '$($e.patron)' en $($e.fichero)" }
    }
    [pscustomobject]@{ Id = $c.id; Titulo = $c.titulo; Ok = ($why.Count -eq 0); Motivo = ($why -join '; ') }
}
$tests = & cmd /c "cd /d `"$target`" && npm test 2>&1"
$testsOk = ($LASTEXITCODE -eq 0)
$bitacora = Get-Content (Join-Path $dir 'vault\03_Arquitectura_y_Codigo\BITACORA.md') -Raw -Encoding UTF8
$vueltas = @([regex]::Matches($bitacora, 'OK en (\d+) vuelta')).Count

# 5. Informe
$ver = Get-ChildItem (Join-Path $engine 'prompts') -Filter '*.md' | Where-Object { $_.Name -ne 'CHANGELOG.md' } | ForEach-Object {
    $v = if ((Get-Content $_.FullName -Raw -Encoding UTF8) -match 'prompt-version:\s*([\d\.]+)') { $Matches[1] } else { '?' }
    "$($_.BaseName) v$v"
}
$cfg = Import-PowerShellDataFile (Join-Path $dir 'factory.psd1')
$models = ($cfg.Models.GetEnumerator() | ForEach-Object { "$($_.Key)=$($_.Value)" }) -join ', '
$okAll = ($results | Where-Object { -not $_.Ok }).Count -eq 0 -and $testsOk -and $runCode -eq 0
$lines = @("# Informe de regresión · $(Get-Date -Format 'yyyy-MM-dd HH:mm')", '',
    "**Resultado: $(if ($okAll) { 'OK' } else { 'FALLO' })** · duración $([int]$sw.Elapsed.TotalSeconds) s", '',
    "- Prompts: $($ver -join ', ')", "- Modelos: $models", "- Código de salida de run.ps1: $runCode · tareas cerradas con revisión OK: $vueltas",
    "- Tests del proyecto resultante: $(if ($testsOk) { 'en verde' } else { 'EN ROJO' })", '',
    '| Caso | Resultado | Detalle |', '| --- | --- | --- |')
foreach ($r in $results) { $lines += "| $($r.Id) $($r.Titulo) | $(if ($r.Ok) { 'OK' } else { 'FALLO' }) | $($r.Motivo) |" }
# Consumo medido (fase G): sirve para comparar combinaciones de modelos entre informes
$uf = Join-Path $dir '.factory\usage.jsonl'
if (Test-Path $uf) {
    $rows = @(Get-Content $uf -Encoding UTF8 | Where-Object { $_.Trim() } | ForEach-Object { $_ | ConvertFrom-Json })
    if ($rows.Count) {
        $tk = { param($n) if ($n -ge 1e6) { '{0:N1} M' -f ($n / 1e6) } elseif ($n -ge 1e3) { '{0:N1} k' -f ($n / 1e3) } else { "$n" } }
        $lines += '', '## Consumo medido', '', '| Agente | Modelo | Llamadas | Entrada | Salida | Coste de lista | Tiempo |', '| --- | --- | ---: | ---: | ---: | ---: | ---: |'
        foreach ($g in ($rows | Group-Object { "$($_.agent)|$($_.model)" })) {
            $x = $g.Group
            $in = ($x | Measure-Object input -Sum).Sum + ($x | Measure-Object cacheRead -Sum).Sum + ($x | Measure-Object cacheWrite -Sum).Sum
            $lines += "| $($x[0].agent) | $($x[0].model) | $($x.Count)$(if (@($x | Where-Object retry).Count) { " ($(@($x | Where-Object retry).Count) reint.)" }) | $(& $tk $in) | $(& $tk ($x | Measure-Object output -Sum).Sum) | `$$('{0:N2}' -f ($x | Measure-Object costUSD -Sum).Sum) | $([int](($x | Measure-Object wallMs -Sum).Sum / 1000)) s |"
        }
        $lines += '', "Total: $($rows.Count) llamadas · coste de lista `$$('{0:N2}' -f ($rows | Measure-Object costUSD -Sum).Sum) (precio de la API; con suscripción es solo una medida relativa)."
    }
}
$rep = Join-Path $here ("reports\regression-{0:yyyyMMdd-HHmmss}.md" -f (Get-Date))
[IO.File]::WriteAllText($rep, ($lines -join "`n") + "`n", $utf8)
Write-Host ($lines -join "`n")
Write-Host "`nInforme: $rep"

if (-not $Keep) { & cmd /c "rmdir /s /q `"$dir`"" 2>&1 | Out-Null } else { Write-Host "Proyecto conservado en $dir" }
if ($okAll) { exit 0 } else { exit 1 }
