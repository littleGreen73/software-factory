param([string]$TempRoot = $env:TEMP)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'helpers.ps1')

$engineDir = Join-Path $TempRoot ("factory-queue-{0}" -f [guid]::NewGuid().ToString('N'))
$scripts = Join-Path (Split-Path $PSScriptRoot) 'scripts'
$lockScript = Join-Path $scripts 'engine-queue.ps1'
$eventFile = Join-Path $engineDir 'events.txt'
$worker = {
    param($helperPath, $enginePath, $eventLogPath, $workerName)
    . $helperPath
    $queue = Enter-FactoryEngineQueue $enginePath
    try {
        [IO.File]::AppendAllText($eventLogPath, "$($workerName):start`n")
        Start-Sleep -Seconds 1
        [IO.File]::AppendAllText($eventLogPath, "$($workerName):end`n")
    } finally { $queue.Handle.Dispose() }
}
$jobs = @()
try {
    New-Item -ItemType Directory -Force $engineDir | Out-Null
    $runSource = Get-Content (Join-Path $scripts 'run.ps1') -Raw
    $factorySource = Get-Content (Join-Path $scripts 'factory.ps1') -Raw
    Check 'run.ps1 mantiene la exclusión durante toda la tarea' ($runSource -match 'Enter-FactoryEngineQueue' -and $runSource -match 'FactoryEngineQueue')
    Check 'las etapas directas del motor también usan la cola' ($factorySource -match 'Enter-FactoryEngineQueue' -and $factorySource -match 'finally')

    $jobs += Start-Job -ScriptBlock $worker -ArgumentList $lockScript, $engineDir, $eventFile, 'primero'
    $deadline = (Get-Date).AddSeconds(15)
    while (-not (Test-Path $eventFile) -and (Get-Date) -lt $deadline) { Start-Sleep -Milliseconds 100 }
    $firstStarted = (Test-Path $eventFile) -and (Get-Content $eventFile -Raw).Contains('primero:start')
    if ($firstStarted) { $jobs += Start-Job -ScriptBlock $worker -ArgumentList $lockScript, $engineDir, $eventFile, 'segundo' }
    $completed = if ($jobs.Count) { Wait-Job -Job $jobs -Timeout 30 } else { @() }
    foreach ($job in $completed) { Receive-Job $job | Out-Null }
    Check 'dos procesos adquieren el lock en serie, sin solaparse' ($firstStarted -and $completed.Count -eq 2 -and ((Get-Content $eventFile) -join ',') -eq 'primero:start,primero:end,segundo:start,segundo:end')

    $probe = [IO.File]::Open((Join-Path $engineDir '.factory\global-run.lock'), [IO.FileMode]::OpenOrCreate, [IO.FileAccess]::ReadWrite, [IO.FileShare]::None)
    $probe.Dispose()
    Check 'el lock se libera al terminar cada ejecución' $true

    $emptyProject = Join-Path $TempRoot ("factory-queue-empty-{0}" -f [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Force $emptyProject | Out-Null
    Copy-Item $template $emptyProject
    foreach ($path in 'vault\03_Arquitectura_y_Codigo\tasks\pending', 'vault\03_Arquitectura_y_Codigo\tasks\done', 'vault\03_Arquitectura_y_Codigo\tasks\blocked', 'vault\03_Arquitectura_y_Codigo\tasks\waiting', 'vault\02_Requisitos_y_Consultoria\specs') {
        New-Item -ItemType Directory -Force (Join-Path $emptyProject $path) | Out-Null
    }
    $runError = $null
    try { & (Join-Path $scripts 'run.ps1') -Project $emptyProject -Max 1 | Out-Null } catch { $runError = $_ }
    Check 'run.ps1 puede llamar etapas internas mientras mantiene la cola' ($null -eq $runError)
    Check 'run.ps1 restaura el propietario anterior de la cola' ($null -eq (Get-Variable -Name FactoryEngineQueue -Scope Global -ValueOnly -ErrorAction SilentlyContinue))
    $probe = [IO.File]::Open((Join-Path (Split-Path $scripts) '.factory\global-run.lock'), [IO.FileMode]::OpenOrCreate, [IO.FileAccess]::ReadWrite, [IO.FileShare]::None)
    $probe.Dispose()
} finally {
    foreach ($job in $jobs) {
        if ($job.State -eq 'Running') { Stop-Job $job }
        Remove-Job $job -Force -ErrorAction SilentlyContinue
    }
    if (Test-Path $engineDir) { Remove-Item $engineDir -Recurse -Force }
    if ($emptyProject -and (Test-Path $emptyProject)) { Remove-Item $emptyProject -Recurse -Force }
}

if ($fail) { Write-Host "`n$fail comprobación(es) fallida(s)"; exit 1 } else { Write-Host "`nTodo OK" }
