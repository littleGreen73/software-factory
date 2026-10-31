# Pruebas de los proveedores de IA: adaptador codex, Provider por rol y respaldo cuando se agota la cuota. Usa CLI falsos: no gasta cuota.
# Uso: powershell -NoProfile -File engine\tests\providers.tests.ps1 [-TempRoot <carpeta>]
param([string]$TempRoot = $env:TEMP)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'helpers.ps1')

function Set-Cfg($d, $extra) {
    $f = Join-Path $d 'factory.psd1'
    (Get-Content $f -Raw -Encoding UTF8) -replace '(?m)^(\s*AutoPR\s*=)', "$extra`r`n`$1" | Set-Content $f -Encoding UTF8
}
function Use-FakeCodex($d, $text, [switch]$Fail) {
    $bin = Join-Path $d 'fake-codex.ps1'
    $argsLog = Join-Path $d 'codex-args.txt'
    $body = @"
Add-Content '$argsLog' (`$args -join ' ')
Add-Content '$argsLog' ('ENV=' + `$env:MIIA_KEY)
`$null = [Console]::In.ReadToEnd()
`$i = [array]::IndexOf(`$args, '-o')
"@
    if ($Fail) { $body += "`n'ERROR: usage limit reached, try again later'; exit 1" }
    else {
        $body += @"

Set-Content `$args[`$i + 1] ('$text' -replace '\\n', [Environment]::NewLine) -Encoding UTF8
'{"type":"item.completed","item":{"type":"command_execution","command":"npm test"}}'
'{"type":"item.completed","item":{"type":"agent_message","text":"hecho"}}'
'{"type":"turn.completed","usage":{"input_tokens":700,"cached_input_tokens":50,"output_tokens":120}}'
exit 0
"@
    }
    Set-Content $bin $body -Encoding UTF8
    $env:FACTORY_CODEX_BIN = $bin
    return $argsLog
}
function Use-FakeClaude($d, $body) { $bin = Join-Path $d 'fake.cmd'; Set-Content $bin "@echo off`r`n$body" -Encoding ASCII; $env:FACTORY_CLAUDE_BIN = $bin }
function Clear-Fakes { Remove-Item Env:\FACTORY_CODEX_BIN, Env:\FACTORY_CLAUDE_BIN -ErrorAction SilentlyContinue }
function Get-Usage($d) { @(Get-Content (Join-Path $d '.factory\usage.jsonl') -Encoding UTF8 | Where-Object { $_.Trim() } | ForEach-Object { $_ | ConvertFrom-Json }) }

Write-Host 'Provider por rol: el reviewer va por codex y el contrato se cumple con su mensaje final'
$d = New-Case 'prov-codex' 'src\ok.js' 'export const a = 1;'
Set-Cfg $d "Providers = @{ reviewer = 'codex' }"
(Get-Content (Join-Path $d 'factory.psd1') -Raw) -replace "reviewer\s*=\s*'claude-sonnet-5-5'", "reviewer = 'gpt-test'" | Set-Content (Join-Path $d 'factory.psd1') -Encoding UTF8
$al = Use-FakeCodex $d 'VEREDICTO: OK\nRIESGO: bajo'
try { $r = Run-Stage $d 'review' $null } finally { Clear-Fakes }
Check 'review ok' ($r.ok -eq $true)
$a = Get-Content $al -Raw
Check 'codex exec --json con el modelo del rol y sandbox de solo lectura' ($a -match 'exec --json' -and $a -match '-m gpt-test' -and $a -match '-s read-only')
$u = @(Get-Usage $d)
Check 'consumo anotado con proveedor codex, tokens y coste 0' ($u.Count -eq 1 -and $u[0].provider -eq 'codex' -and $u[0].model -eq 'gpt-test' -and $u[0].input -eq 700 -and $u[0].output -eq 120 -and $u[0].costUSD -eq 0)
$live = Get-Content (Join-Path $d '.factory\live.jsonl') -Raw
Check 'la actividad en vivo indica el proveedor y las herramientas' ($live -match '"provider":"codex"' -and $live -match 'npm test')

Write-Host 'Respaldo: claude agota la cuota y la llamada se repite con codex'
$d = New-Case 'prov-fallback' 'src\ok.js' 'export const a = 1;'
Set-Cfg $d "ProviderFallback = @('codex'); ProviderModels = @{ codex = 'gpt-respaldo' }"
$al = Use-FakeCodex $d 'VEREDICTO: OK\nRIESGO: bajo'
Use-FakeClaude $d 'echo You have reached your usage limit'
try { $r = Run-Stage $d 'review' $null } finally { Clear-Fakes }
Check 'el review termina ok sin pausar' ($r.ok -eq $true -and -not $r.paused)
$u = @(Get-Usage $d)
Check 'primero claude (no medido), después codex con el modelo de respaldo' ($u.Count -eq 2 -and $u[0].provider -eq 'claude' -and $u[1].provider -eq 'codex' -and $u[1].model -eq 'gpt-respaldo')

Write-Host 'Sin respaldo, o con todos sin cuota, la tarea se pausa por cuota'
$d = New-Case 'prov-nofallback' 'src\ok.js' 'export const a = 1;'
Use-FakeClaude $d 'echo You have reached your usage limit'
try { $r = Run-Stage $d 'review' $null } finally { Clear-Fakes }
Check 'pausada por cuota' ($r.paused -eq $true -and $r.reason -eq 'cuota')
$d = New-Case 'prov-allfail' 'src\ok.js' 'export const a = 1;'
Set-Cfg $d "ProviderFallback = @('codex')"
Use-FakeCodex $d '' -Fail | Out-Null
Use-FakeClaude $d 'echo You have reached your usage limit'
try { $r = Run-Stage $d 'review' $null } finally { Clear-Fakes }
Check 'pausada por cuota tras agotar la cadena' ($r.paused -eq $true -and $r.reason -eq 'cuota')

Write-Host 'Copilot CLI como proveedor: prompt por fichero, permisos traducidos y peticiones premium'
function Use-FakeCopilot($d, $text) {
    $bin = Join-Path $d 'fake-copilot.ps1'; $argsLog = Join-Path $d 'copilot-args.txt'
    Set-Content $bin @"
Add-Content '$argsLog' (`$args -join ' ')
'{"type":"session.warning","data":{"message":"x"},"ephemeral":true}'
'{"type":"tool.execution_start","data":{"toolName":"view","arguments":{"path":"src/ok.js"}}}'
'{"type":"assistant.message","data":{"content":"$text","toolRequests":[]}}'
'{"type":"result","exitCode":0,"usage":{"premiumRequests":2}}'
"@ -Encoding UTF8
    $env:FACTORY_COPILOT_BIN = $bin
    return $argsLog
}
$d = New-Case 'prov-copilot' 'src\ok.js' 'export const a = 1;'
Set-Cfg $d "Provider = 'copilot'"
$al = Use-FakeCopilot $d 'VEREDICTO: OK\nRIESGO: bajo'
try { $r = Run-Stage $d 'review' $null } finally { Clear-Fakes; Remove-Item Env:\FACTORY_COPILOT_BIN -ErrorAction SilentlyContinue }
Check 'review ok con el mensaje final de copilot' ($r.ok -eq $true)
$a = Get-Content $al -Raw
Check 'copilot -p <fichero> --output-format json --no-ask-user' ($a -match '-p Lee el fichero' -and $a -match '--output-format json' -and $a -match '--no-ask-user')
Check 'Bash(git:*) -> shell(git) y los permisos de Claude no se pasan tal cual' ($a -match '--allow-tool shell\(' -and $a -notmatch 'Bash\(')
$u = @(Get-Usage $d)
Check 'consumo con proveedor copilot y peticiones premium' ($u.Count -eq 1 -and $u[0].provider -eq 'copilot' -and $u[0].premiumRequests -eq 2)
$live = Get-Content (Join-Path $d '.factory\live.jsonl') -Raw
Check 'actividad en vivo con el proveedor y la herramienta' ($live -match '"provider":"copilot"' -and $live -match '"name":"view"')

Write-Host 'Proveedor propio (providers.json): alias de codex con su modelo y su clave solo en el entorno del agente'
$d = New-Case 'prov-custom' 'src\ok.js' 'export const a = 1;'
$pf = Join-Path $d 'providers.json'
Set-Content $pf '{"miia":{"adaptador":"codex","modelo":"modelo-propio","env":{"MIIA_KEY":"clave-secreta-42"}}}' -Encoding UTF8
Set-Cfg $d "Providers = @{ reviewer = 'miia' }"
$al = Use-FakeCodex $d 'VEREDICTO: OK\nRIESGO: bajo'
$env:FACTORY_PROVIDERS = $pf
try { $r = Run-Stage $d 'review' $null } finally { Clear-Fakes; Remove-Item Env:\FACTORY_PROVIDERS -ErrorAction SilentlyContinue }
Check 'review ok con el proveedor propio' ($r.ok -eq $true)
$a = Get-Content $al -Raw
Check 'se ejecuta con el adaptador codex, el modelo del proveedor y su clave' ($a -match 'exec --json' -and $a -match '-m modelo-propio' -and $a -match 'ENV=clave-secreta-42')
$u = @(Get-Usage $d)
Check 'el consumo se anota con el nombre del proveedor propio' ($u.Count -eq 1 -and $u[0].provider -eq 'miia')
Check 'la clave no queda en el entorno del motor' (-not $env:MIIA_KEY)

Write-Host 'Credencial DPAPI: se descifra solo para el agente y un blob invalido no inicia llamadas'
Add-Type -AssemblyName System.Security
$encrypted = [Convert]::ToBase64String([Security.Cryptography.ProtectedData]::Protect([Text.Encoding]::UTF8.GetBytes('clave-cifrada-42'), $null, [Security.Cryptography.DataProtectionScope]::CurrentUser))
$protectedProvider = @{ miia = @{ adaptador = 'codex'; modelo = 'modelo-propio'; env = @{ MIIA_KEY = @{ protection = 'dpapi-current-user-v1'; data = $encrypted; hint = 'a-42' } } } }
$protectedProvider | ConvertTo-Json -Depth 6 | Set-Content $pf -Encoding UTF8
$env:FACTORY_PROVIDERS = $pf
$env:MIIA_KEY = 'entorno-previo'
$al = Use-FakeCodex $d 'VEREDICTO: OK\nRIESGO: bajo'
try {
    $r = Run-Stage $d 'review' $null
    Check 'credencial cifrada llega al proceso falso' ($r.ok -and (Get-Content $al -Raw) -match 'ENV=clave-cifrada-42')
    Check 'se restaura el valor previo del entorno' ($env:MIIA_KEY -eq 'entorno-previo')
    $beforeCalls = @(Get-Usage $d).Count
    $protectedProvider.miia.env.MIIA_KEY.data = 'invalid-base64'
    $protectedProvider | ConvertTo-Json -Depth 6 | Set-Content $pf -Encoding UTF8
    $err = $null
    try { Run-Stage $d 'review' $null | Out-Null } catch { $err = $_.Exception.Message }
    Check 'error accionable sin invocacion ni consumo adicional' ($err -match 'descifrar' -and @(Get-Usage $d).Count -eq $beforeCalls -and $env:MIIA_KEY -eq 'entorno-previo')
} finally {
    Clear-Fakes
    Remove-Item Env:\FACTORY_PROVIDERS, Env:\MIIA_KEY -ErrorAction SilentlyContinue
}

Write-Host 'Chat, asistentes y prompts de boveda respetan Provider y el modelo del rol'
$d = New-Case 'prov-assistant' 'src\ok.js' 'export const a = 1;'
Set-Cfg $d "Provider = 'codex'; Model = 'modelo-asistente'"
$null = New-Item -ItemType Directory -Force (Join-Path $d '.factory\chat'), (Join-Path $d 'vault\prompts')
Set-Content (Join-Path $d '.factory\chat\provider1.jsonl') '{"rol":"usuario","texto":"Pregunta de prueba"}' -Encoding UTF8
Set-Content (Join-Path $d 'vault\prompts\resumen.md') 'Resume la boveda' -Encoding UTF8
$al = Use-FakeCodex $d 'Respuesta sintetica'
Use-FakeClaude $d 'exit /b 99'
try {
    & $factory -Project $d -Stage chat -Agent provider1 | Out-Null
    Check 'chat usa proveedor configurado' ($LASTEXITCODE -eq 0)
    foreach ($stage in 'ask', 'gendoc') {
        & $factory -Project $d -Stage $stage -Note 'Pregunta sintetica' | Out-Null
        Check "$stage usa proveedor configurado" ($LASTEXITCODE -eq 0)
    }
    & $factory -Project $d -Stage vaultprompt -Agent resumen.md | Out-Null
    Check 'prompt de boveda usa proveedor configurado' ($LASTEXITCODE -eq 0)
} finally { Clear-Fakes }
$u = @(Get-Usage $d)
Check 'cuatro llamadas al proveedor y modelo configurados' ($u.Count -eq 4 -and @($u | Where-Object { $_.provider -ne 'codex' -or $_.model -ne 'modelo-asistente' }).Count -eq 0)
$a = Get-Content $al -Raw
Check 'chat y consultas solo lectura; prompt de boveda permite escribir' ($a -match '-s read-only' -and $a -match '-s workspace-write')

Write-Host 'Un proveedor desconocido se rechaza'
$d = New-Case 'prov-bad' 'src\ok.js' 'export const a = 1;'
Set-Cfg $d "Provider = 'nadie'"
$err = $null; try { Run-Stage $d 'review' $null | Out-Null } catch { $err = $_.Exception.Message }
Check 'error claro con los proveedores válidos' ($err -match 'desconocido' -and $err -match 'codex')

Write-Host 'Una configuracion de proveedores corrupta falla sin invocar la IA ni filtrar su contenido'
$pf = Join-Path $d 'providers-malformed.json'
try {
    $env:FACTORY_PROVIDERS = $pf
    foreach ($invalid in '{private-test-value', '[]', 'null') {
        Set-Content $pf $invalid -Encoding UTF8
        $err = $null
        try { Run-Stage $d 'review' $null | Out-Null } catch { $err = $_.Exception.Message }
        Check 'error saneado y sin consumo' ($err -match 'configuracion local de proveedores' -and $err -notmatch 'private-test-value' -and -not (Test-Path (Join-Path $d '.factory\usage.jsonl')))
    }
} finally { Remove-Item Env:\FACTORY_PROVIDERS -ErrorAction SilentlyContinue }

if ($fail) { Write-Host "`n$fail comprobación(es) fallida(s)"; exit 1 } else { Write-Host "`nTodo OK" }
