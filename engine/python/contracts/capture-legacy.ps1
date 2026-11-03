# P0 oracle: only synthetic projects under the supplied temporary directory.
param(
    [Parameter(Mandatory)][string]$TempRoot,
    [Parameter(Mandatory)][string]$OutputFile
)
$ErrorActionPreference = 'Stop'
$previousQueueOwner = Get-Variable -Name FactoryEngineQueue -Scope Global -ValueOnly -ErrorAction SilentlyContinue
# TEMP may contain an 8.3 alias while captured documents use long paths.
if (-not ('FactoryP0.NativePaths' -as [type])) {
    Add-Type @'
using System.Text;
using System.Runtime.InteropServices;
namespace FactoryP0 {
    public static class NativePaths {
        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        public static extern uint GetLongPathName(string path, StringBuilder result, uint length);
    }
}
'@
}
$longPath = [Text.StringBuilder]::new(32768)
$length = [FactoryP0.NativePaths]::GetLongPathName([IO.Path]::GetFullPath($TempRoot), $longPath, 32768)
if ($length -eq 0 -or $length -ge 32768) { throw 'Cannot canonicalize the temporary oracle root' }
$TempRoot = $longPath.ToString()
$oracleRoot = $TempRoot.Replace('/', '\')
. (Join-Path (Split-Path (Split-Path $PSScriptRoot)) 'tests\helpers.ps1')
$observations = [Collections.Generic.List[object]]::new()
$env:FACTORY_AGENT_STUB = 'RESULTADO: BLOQUEADO'

function Case($name) {
    Write-Host "P0 case: $name"
    $dir = New-Case "p0-$name" 'src\ok.js' 'export const a = 1;'
    $file = Join-Path $dir 'factory.psd1'
    (Get-Content $file -Raw -Encoding UTF8).Replace("TestCmd    = 'npm test'", "TestCmd    = 'exit /b 0'") |
        Set-Content $file -Encoding UTF8
    foreach ($state in 'blocked', 'waiting', 'discarded') {
        New-Item -ItemType Directory -Force (Join-Path $dir "vault\03_Arquitectura_y_Codigo\tasks\$state") | Out-Null
    }
    return $dir
}
function State($dir, $next = 'build') {
    $file = Join-Path $dir '.factory\state.json'
    $state = Get-Content $file -Raw -Encoding UTF8 | ConvertFrom-Json
    $state | Add-Member nextStage $next -Force
    $state | Add-Member status 'en curso' -Force
    $state | Add-Member engineVersion ((Get-Content (Join-Path (Split-Path (Split-Path $PSScriptRoot)) 'VERSION') -Raw).Trim()) -Force
    $state | ConvertTo-Json -Depth 10 | Set-Content $file -Encoding UTF8
}
function Observe($dir, $name, $stage, $stub, $expected, $expectedState = @{}, $absent = $false) {
    Write-Host "P0 observation: $name"
    $file = Join-Path $dir '.factory\state.json'
    $before = if (Test-Path $file) { Get-Content $file -Raw -Encoding UTF8 | ConvertFrom-Json } else { $null }
    $documents = [ordered]@{}
    $vault = Join-Path $dir 'vault'
    foreach ($document in Get-ChildItem $vault -Filter '*.md' -File -Recurse) {
        $relative = $document.FullName.Substring($vault.Length + 1).Replace('\', '/')
        $documents[$relative] = [IO.File]::ReadAllText($document.FullName, [Text.Encoding]::UTF8)
    }
    $inputData = @{
        stub = $stub; state = $before; documents = $documents
        configuration = Import-PowerShellDataFile (Join-Path $dir 'factory.psd1')
    }
    $result = Run-Stage $dir $stage $stub
    $state = if (Test-Path $file) { Get-Content $file -Raw -Encoding UTF8 | ConvertFrom-Json } else { $null }
    $observations.Add([ordered]@{
        name = $name; stage = $stage; input = $inputData
        exit_code = 0; output = $result; state = $state
        expected_output = $expected; expected_state = $expectedState; state_absent = $absent
    })
}
try {
    # Run the separate process before in-process stages can own the global queue.
    $d = Case 'quota-runner'
    State $d
    $env:FACTORY_AGENT_STUB_BUILDER = 'You have reached your usage limit'
    $run = Join-Path (Split-Path (Split-Path $PSScriptRoot)) 'scripts\run.ps1'
    $runnerBefore = Get-Content (Join-Path $d '.factory\state.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    $out = & powershell -NoProfile -NonInteractive -File $run -Project $d -Max 1
    $observations.Add([ordered]@{
        name = 'runner-propagates-quota-as-exit-two'; stage = 'run'
        input = @{ state = $runnerBefore; stub = $env:FACTORY_AGENT_STUB_BUILDER; max = 1 }
        exit_code = $LASTEXITCODE; stdout = ($out -join "`n")
        state = (Get-Content (Join-Path $d '.factory\state.json') -Raw -Encoding UTF8 | ConvertFrom-Json)
        expected_state = @{ nextStage = 'build'; status = 'pausada' }
    })
    Remove-Item Env:\FACTORY_AGENT_STUB_BUILDER

    $d = Case 'selection'
    Remove-Item (Join-Path $d '.factory\state.json')
    Observe $d 'no-active-task' 'status' 'unused' @{ none = $true } @{} $true
    Observe $d 'select-without-design-spec' 'next' 'unused' @{ empty = $false; risk = 'bajo' } @{ nextStage = 'spec'; status = 'en curso'; round = 0 }
    Observe $d 'active-status' 'status' 'unused' @{ nextStage = 'spec'; status = 'en curso' }

    $d = Case 'empty'
    Remove-Item (Join-Path $d '.factory\state.json')
    Remove-Item (Join-Path $d 'vault\03_Arquitectura_y_Codigo\tasks\pending\T-9-x.md')
    Observe $d 'empty-queue' 'next' 'unused' @{ empty = $true } @{} $true

    $d = Case 'phase'
    Remove-Item (Join-Path $d '.factory\state.json')
    $pending = Join-Path $d 'vault\03_Arquitectura_y_Codigo\tasks\pending\T-9-x.md'
    Set-Content $pending "id: T-9`norigen: TEC F2`nDepende de: T-8" -Encoding UTF8
    Set-Content (Join-Path $d 'vault\03_Arquitectura_y_Codigo\tasks\blocked\T-8-prev.md') "id: T-8`norigen: TEC F1" -Encoding UTF8
    Observe $d 'earlier-blocked-phase-waits' 'next' 'unused' @{ empty = $true } @{} $true
    Add-Content $pending 'prioridad: urgente'
    Observe $d 'urgent-bypasses-phase-and-dependency' 'next' 'unused' @{ empty = $false; id = 'T-9' } @{ nextStage = 'spec' }

    $d = Case 'dependency'
    Remove-Item (Join-Path $d '.factory\state.json')
    Set-Content (Join-Path $d 'vault\03_Arquitectura_y_Codigo\tasks\pending\T-9-x.md') "id: T-9`nDepende de: T-8" -Encoding UTF8
    Observe $d 'unresolved-dependency-waits' 'next' 'unused' @{ empty = $true } @{} $true
    Set-Content (Join-Path $d 'vault\03_Arquitectura_y_Codigo\tasks\discarded\T-8-prev.md') 'id: T-8' -Encoding UTF8
    Observe $d 'discarded-dependency-is-resolved' 'next' 'unused' @{ empty = $false; id = 'T-9' } @{ nextStage = 'spec' }

    $d = Case 'approval'
    Remove-Item (Join-Path $d '.factory\state.json')
    Set-Content (Join-Path $d 'vault\03_Arquitectura_y_Codigo\tasks\pending\T-9-x.md') "id: T-9`nprioridad: urgente`nspec: SPEC-001" -Encoding UTF8
    $spec = Join-Path $d 'vault\02_Requisitos_y_Consultoria\specs\SPEC-001-prueba.md'
    Set-Content $spec "# Spec`n**Estado**: Borrador" -Encoding UTF8
    Observe $d 'urgent-still-needs-approved-spec' 'next' 'unused' @{ empty = $true } @{} $true
    Set-Content $spec "# Spec`n**Estado**: Aprobada" -Encoding UTF8
    Observe $d 'approved-design-skips-spec-writer' 'next' 'unused' @{ empty = $false; id = 'T-9' } @{ nextStage = 'build' }

    $d = Case 'spec'
    State $d 'spec'
    Observe $d 'existing-spec-path' 'spec' 'SPEC: 02_Requisitos_y_Consultoria/specs/S.md' @{ blocked = $false } @{ nextStage = 'build' }
    $d = Case 'spec-missing'
    State $d 'spec'
    Observe $d 'nonexistent-spec-blocks' 'spec' 'SPEC: 02_Requisitos_y_Consultoria/specs/NO.md' @{ blocked = $true } @{ nextStage = 'block' }

    $d = Case 'build'
    State $d
    Observe $d 'builder-ready-with-exact-files' 'build' "FICHEROS: src/ok.js`nRESULTADO: LISTO" @{ ready = $true; round = 2 } @{ nextStage = 'review' }
    Observe $d 'independent-review-ok' 'review' "VEREDICTO: OK`nRIESGO: bajo" @{ ok = $true; risk = 'bajo' } @{ nextStage = 'gate' }
    Observe $d 'engine-tests-green' 'gate' 'unused' @{ passed = $true; timeout = $false } @{ nextStage = 'finish' }
    Observe $d 'low-risk-local-closure' 'finish' 'unused' @{ done = $true; risk = 'bajo'; result = 'merge' } @{} $true

    $d = Case 'retry'
    State $d
    Observe $d 'missing-builder-marker-retries' 'build' 'No marker' @{ ready = $false; exhausted = $false; round = 2 } @{ nextStage = 'build' }
    Observe $d 'retry-exhaustion-blocks' 'build' 'No marker' @{ ready = $false; exhausted = $true; round = 3 } @{ nextStage = 'block' }
    Observe $d 'block-removes-active-state' 'block' 'unused' @{ blocked = $true } @{} $true

    $d = Case 'high-risk'
    State $d 'finish'
    $stateFile = Join-Path $d '.factory\state.json'
    $state = Get-Content $stateFile -Raw | ConvertFrom-Json
    $state.declaredRisk = 'alto'
    $state | ConvertTo-Json | Set-Content $stateFile -Encoding UTF8
    Observe $d 'high-risk-keeps-branch-with-autopr-off' 'finish' 'unused' @{ done = $true; risk = 'alto'; result = 'pr-pendiente' } @{} $true

    $d = Case 'quota'
    State $d
    Observe $d 'direct-stage-quota-is-structured-exit-zero' 'build' 'You have reached your usage limit' @{ paused = $true; reason = 'cuota'; stage = 'build'; status = 'pausada' } @{ nextStage = 'build'; status = 'pausada'; round = 1 }
    # Replace only fixture-root paths; never capture a managed project/credential.
    $escapedRoot = [regex]::Escape($oracleRoot.Replace('\', '\\'))
    $json = [regex]::Replace(($observations | ConvertTo-Json -Depth 20), $escapedRoot, '<fixture>', [Text.RegularExpressions.RegexOptions]::IgnoreCase)
    if ($json -match '(?i)[A-Z]:\\\\Users\\\\') {
        throw 'Oracle still contains an unredacted user path'
    }
    [IO.File]::WriteAllText($OutputFile, $json + "`n", [Text.UTF8Encoding]::new($false))
} finally {
    $currentQueueOwner = Get-Variable -Name FactoryEngineQueue -Scope Global -ValueOnly -ErrorAction SilentlyContinue
    if ($currentQueueOwner -and -not [object]::ReferenceEquals($currentQueueOwner, $previousQueueOwner)) {
        if ($currentQueueOwner.Handle -is [IO.FileStream]) { $currentQueueOwner.Handle.Dispose() }
        if ($previousQueueOwner) { $global:FactoryEngineQueue = $previousQueueOwner }
        else { Remove-Variable -Name FactoryEngineQueue -Scope Global -ErrorAction SilentlyContinue }
    }
    Remove-Item Env:\FACTORY_AGENT_STUB, Env:\FACTORY_AGENT_STUB_BUILDER -ErrorAction SilentlyContinue
}
