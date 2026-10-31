function Enter-FactoryEngineQueue {
    param([Parameter(Mandatory)][string]$EngineDir)
    $queueDir = Join-Path $EngineDir '.factory'
    New-Item -ItemType Directory -Force $queueDir | Out-Null
    $lockFile = Join-Path $queueDir 'global-run.lock'
    $waited = $false
    while ($true) {
        try {
            $handle = [IO.File]::Open($lockFile, [IO.FileMode]::OpenOrCreate, [IO.FileAccess]::ReadWrite, [IO.FileShare]::None)
            return [pscustomobject]@{ Handle = $handle; Waited = $waited; Token = [guid]::NewGuid().ToString('N') }
        } catch [IO.IOException] {
            if (-not $waited) { Write-Host 'En cola global: hay otra tarea del motor en ejecución; esta ejecución continuará cuando termine.' }
            $waited = $true
            Start-Sleep -Milliseconds 250
        }
    }

}

function Test-FactoryEngineQueueHeld {
    param([Parameter(Mandatory)][string]$EngineDir)
    $owner = Get-Variable -Name FactoryEngineQueue -Scope Global -ValueOnly -ErrorAction SilentlyContinue
    if (-not $owner -or $owner.Handle -isnot [IO.FileStream] -or $owner.Handle.SafeFileHandle.IsClosed) { return $false }
    return [string]::Equals([IO.Path]::GetFullPath([string]$owner.EngineDir), [IO.Path]::GetFullPath($EngineDir), [StringComparison]::OrdinalIgnoreCase)
}
