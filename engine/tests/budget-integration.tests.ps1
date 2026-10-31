param([string]$TempRoot = $env:TEMP)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'helpers.ps1')
function Set-Limit($dir, $text) {
    $file = Join-Path $dir 'factory.psd1'
    (Get-Content $file -Raw -Encoding UTF8) -replace 'MaxCallsPerProject\s*=\s*0', $text | Set-Content $file -Encoding UTF8
}
function Fake-Claude($dir, $response) {
    $file = Join-Path $dir 'fake-budget.cmd'
    Set-Content $file "@echo off`r`necho called>>`"$dir\calls.txt`"`r`necho $response" -Encoding ASCII
    $env:FACTORY_CLAUDE_BIN = $file
}
try {
    $d = New-Case 'budget-retry' 'src\ok.js' 'export const a = 1;'
    Set-Limit $d 'MaxCallsPerProject = 1'
    Fake-Claude $d 'respuesta sin contrato'
    $r = Run-Stage $d 'review' $null
    Check 'el reintento se detiene antes de invocar el proveedor' ($r.paused -and $r.reason -eq 'presupuesto' -and $r.detail -match 'limite de llamadas' -and @(Get-Content "$d\calls.txt").Count -eq 1)
    $r = Run-Stage $d 'review' $null
    Check 'reanudar no reinicia el contador' ($r.paused -and $r.reason -eq 'presupuesto' -and @(Get-Content "$d\calls.txt").Count -eq 1)

    $d = New-Case 'budget-fallback' 'src\ok.js' 'export const a = 1;'
    Set-Limit $d "MaxCallsPerProject = 1; ProviderFallback = @('codex')"
    Fake-Claude $d 'You have reached your usage limit'
    $fakeCodex = Join-Path $d 'codex-must-not-run.cmd'
    Set-Content $fakeCodex "@echo off`r`necho called>>`"$d\codex-called.txt`"" -Encoding ASCII
    $env:FACTORY_CODEX_BIN = $fakeCodex
    $r = Run-Stage $d 'review' $null
    Check 'el fallback comparte el presupuesto' ($r.paused -and $r.reason -eq 'presupuesto' -and -not (Test-Path "$d\codex-called.txt"))

    $d = New-Case 'budget-chat' 'src\ok.js' 'export const a = 1;'
    Set-Limit $d 'MaxCallsPerProject = 1'
    Fake-Claude $d 'respuesta del chat'
    New-Item -ItemType Directory "$d\.factory\chat" | Out-Null
    $chatFile = "$d\.factory\chat\budget1.jsonl"
    '{"rol":"usuario","texto":"Pregunta de prueba"}' | Set-Content $chatFile -Encoding UTF8
    & $factory -Project $d -Stage chat -Agent budget1 | Out-Null
    '{"rol":"usuario","texto":"Otra pregunta"}' | Add-Content $chatFile -Encoding UTF8
    & $factory -Project $d -Stage chat -Agent budget1 | Out-Null
    $chatCode = $LASTEXITCODE
    $last = Get-Content $chatFile | Select-Object -Last 1 | ConvertFrom-Json
    Check 'el chat muestra presupuesto agotado y no invoca otra llamada' ($chatCode -eq 2 -and $last.rol -eq 'error' -and $last.texto -match 'presupuesto' -and @(Get-Content "$d\calls.txt").Count -eq 1)
} finally {
    Remove-Item Env:\FACTORY_CLAUDE_BIN, Env:\FACTORY_CODEX_BIN -ErrorAction SilentlyContinue
}
if ($fail) { exit 1 } else { Write-Host 'Todo OK' }
