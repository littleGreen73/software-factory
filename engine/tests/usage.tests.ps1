# Pruebas de la medición de consumo (fase G): cada llamada a claude deja una línea en .factory/usage.jsonl. No llama a claude real.
# Uso: powershell -NoProfile -File engine\tests\usage.tests.ps1 [-TempRoot <carpeta>]
param([string]$TempRoot = $env:TEMP)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'helpers.ps1')

function Use-FakeClaude($d, $body) {
    $bin = Join-Path $d 'fake.cmd'
    Set-Content $bin "@echo off`r`n$body" -Encoding ASCII
    $env:FACTORY_CLAUDE_BIN = $bin
}
function Get-Usage($d) {
    $f = Join-Path $d '.factory\usage.jsonl'
    if (Test-Path $f) { @(Get-Content $f -Encoding UTF8 | Where-Object { $_.Trim() } | ForEach-Object { $_ | ConvertFrom-Json }) } else { @() }
}

Write-Host 'Con agentes simulados (stub) no se registra consumo'
$d = New-Case 'usage-stub' 'src\ok.js' 'export const a = 1;'
Run-Stage $d 'review' "VEREDICTO: OK`nRIESGO: bajo" | Out-Null
Check 'no hay usage.jsonl' ((Get-Usage $d).Count -eq 0)

Write-Host 'claude devuelve JSON: se guarda el consumo y el texto sigue funcionando'
$d = New-Case 'usage-json' 'src\ok.js' 'export const a = 1;'
Set-Content (Join-Path $d 'vault\02_Requisitos_y_Consultoria\specs\S.md') '# spec' -Encoding UTF8
$json = '{"type":"result","subtype":"success","is_error":false,"duration_ms":4200,"duration_api_ms":3100,"num_turns":3,"result":"Revisado.\nVEREDICTO: OK\nRIESGO: bajo","total_cost_usd":0.0421,"usage":{"input_tokens":5},"modelUsage":{"claude-opus-5-5":{"inputTokens":1200,"outputTokens":340,"cacheReadInputTokens":9000,"cacheCreationInputTokens":2500,"costUSD":0.0421}}}'
Use-FakeClaude $d "echo $json"
try { $r = Run-Stage $d 'review' $null } finally { Remove-Item Env:\FACTORY_CLAUDE_BIN -ErrorAction SilentlyContinue }
Check 'el contrato se cumple con el texto del campo result' ($r.ok -eq $true)
$u = @(Get-Usage $d)
Check 'una línea de consumo' ($u.Count -eq 1)
if ($u.Count -ge 1) {
    Check 'agente reviewer, tarea T-9, no es reintento' ($u[0].agent -eq 'reviewer' -and $u[0].task -eq 'T-9' -and $u[0].retry -eq $false)
    Check 'medido = true' ($u[0].measured -eq $true)
    Check 'tokens de entrada, salida y caché' ($u[0].input -eq 1200 -and $u[0].output -eq 340 -and $u[0].cacheRead -eq 9000 -and $u[0].cacheWrite -eq 2500)
    Check 'coste y vueltas internas' ([math]::Abs($u[0].costUSD - 0.0421) -lt 0.00001 -and $u[0].turns -eq 3)
    Check 'modelo configurado' (-not [string]::IsNullOrEmpty($u[0].model))
}

Write-Host 'claude devuelve texto plano (sin JSON): no se rompe y queda como no medido'
$d = New-Case 'usage-plain' 'src\ok.js' 'export const a = 1;'
Use-FakeClaude $d 'echo VEREDICTO: OK&echo RIESGO: bajo'
try { $r = Run-Stage $d 'review' $null } finally { Remove-Item Env:\FACTORY_CLAUDE_BIN -ErrorAction SilentlyContinue }
Check 'el review sigue funcionando' ($r.ok -eq $true)
$u = @(Get-Usage $d)
Check 'una línea, medido = false' ($u.Count -eq 1 -and $u[0].measured -eq $false)

Write-Host 'Reintento por contrato: dos líneas, la segunda marcada como reintento'
$d = New-Case 'usage-retry' 'src\ok.js' 'export const a = 1;'
Use-FakeClaude $d 'echo {"is_error":false,"duration_ms":10,"duration_api_ms":5,"num_turns":1,"result":"sin formato","total_cost_usd":0.001,"modelUsage":{"m":{"inputTokens":1,"outputTokens":1,"cacheReadInputTokens":0,"cacheCreationInputTokens":0,"costUSD":0.001}}}'
try { Run-Stage $d 'review' $null | Out-Null } finally { Remove-Item Env:\FACTORY_CLAUDE_BIN -ErrorAction SilentlyContinue }
$u = @(Get-Usage $d)
Check 'dos llamadas registradas' ($u.Count -eq 2)
if ($u.Count -eq 2) { Check 'la segunda es reintento' ($u[0].retry -eq $false -and $u[1].retry -eq $true -and $u[1].agent -eq 'reviewer') }

Write-Host 'claude en streaming (stream-json): actividad en vivo y consumo'
$d = New-Case 'usage-stream' 'src\ok.js' 'export const a = 1;'
$sf = Join-Path $d 'stream.jsonl'
$lines = @(
    '{"type":"system","subtype":"init","cwd":"x"}',
    '{"type":"assistant","message":{"content":[{"type":"tool_use","name":"Read","input":{"file_path":"src/ok.js"}}]}}',
    '{"type":"user","message":{"content":[{"type":"tool_result","content":"export const a = 1;"}]}}',
    '{"type":"system","subtype":"task_summary","detail":"Reading ok.js"}',
    '{"type":"rate_limit_event","rate_limit_info":{"status":"allowed","rateLimitType":"seven_day","utilization":0.42,"resetsAt":1793559600}}',
    '{"type":"assistant","message":{"content":[{"type":"text","text":"Todo bien."}]}}',
    '{"duration_ms":900,"duration_api_ms":500,"num_turns":2,"result":"Revisado.\nVEREDICTO: OK\nRIESGO: bajo","total_cost_usd":0.02,"is_error":false,"type":"result","modelUsage":{"m":{"inputTokens":7,"outputTokens":3,"cacheReadInputTokens":100,"cacheCreationInputTokens":10,"costUSD":0.02}}}'
)
Set-Content $sf $lines -Encoding UTF8
Use-FakeClaude $d "type `"$sf`""
try { $r = Run-Stage $d 'review' $null } finally { Remove-Item Env:\FACTORY_CLAUDE_BIN -ErrorAction SilentlyContinue }
Check 'el contrato se cumple con el texto de result' ($r.ok -eq $true)
$u = @(Get-Usage $d)
Check 'consumo registrado (medido, 7 de entrada)' ($u.Count -eq 1 -and $u[0].measured -eq $true -and $u[0].input -eq 7)
$lf = Join-Path $d '.factory\live.jsonl'
Check 'se crea live.jsonl' (Test-Path $lf)
$ev = @(Get-Content $lf -Encoding UTF8 | Where-Object { $_.Trim() } | ForEach-Object { $_ | ConvertFrom-Json })
Check 'evento de inicio y de fin' (@($ev | Where-Object kind -eq 'start').Count -eq 1 -and @($ev | Where-Object kind -eq 'end').Count -eq 1)
Check 'herramienta Read con su fichero' (@($ev | Where-Object { $_.kind -eq 'tool' -and $_.name -eq 'Read' -and $_.target -eq 'src/ok.js' }).Count -eq 1)
Check 'detalle legible, texto y cuota' ((@($ev | Where-Object kind -eq 'detail').Count -eq 1) -and (@($ev | Where-Object kind -eq 'text').Count -eq 1) -and (@($ev | Where-Object { $_.kind -eq 'quota' -and $_.utilization -eq 0.42 }).Count -eq 1))
Check 'los resultados de herramientas no se copian' (-not ((Get-Content $lf -Raw) -match 'tool_result'))
Check 'todos llevan agente reviewer y tarea T-9' (@($ev | Where-Object { $_.agent -ne 'reviewer' -or $_.task -ne 'T-9' }).Count -eq 0)

if ($fail) { Write-Host "`n$fail comprobación(es) fallida(s)"; exit 1 } else { Write-Host "`nTodo OK" }
