# Ejecuta UNA llamada a claude -p en un proceso aparte para que el motor pueda matarlo si se cuelga.
# Lo lanza factory.ps1 (Invoke-Claude) con un fichero de trabajo en JSON; no se usa a mano.
param([Parameter(Mandatory)][string]$Job)
$ErrorActionPreference = 'Stop'
$j = Get-Content $Job -Raw -Encoding UTF8 | ConvertFrom-Json
$utf8 = [Text.UTF8Encoding]::new($false)
$OutputEncoding = $utf8
[Console]::OutputEncoding = $utf8
Set-Location $j.Workdir
$prompt = [IO.File]::ReadAllText($j.PromptFile, $utf8)
$bin = if ($env:FACTORY_CLAUDE_BIN) { $env:FACTORY_CLAUDE_BIN } else { 'claude' }   # FACTORY_CLAUDE_BIN: solo para tests del motor
$a = @('-p', '--output-format', 'stream-json', '--verbose', '--model', $j.Model, '--setting-sources', 'project', '--no-session-persistence', '--strict-mcp-config',
       '--allowedTools', $j.Tools, '--disallowedTools', $j.Deny)
$ErrorActionPreference = 'Continue'   # el stderr de un ejecutable nativo no debe abortar el runner

# Actividad en vivo: una línea compacta por cada cosa que hace el agente, para que el panel muestre qué pasa mientras trabaja
function Cut($s, $n = 140) { $t = ([string]$s -replace '\s+', ' ').Trim(); if ($t.Length -gt $n) { $t.Substring(0, $n) + '…' } else { $t } }
function Add-Live($o) {
    if (-not $j.LiveFile) { return }
    $o['ts'] = (Get-Date -Format 's'); $o['agent'] = [string]$j.Agent; $o['task'] = [string]$j.Task
    try { [IO.File]::AppendAllText($j.LiveFile, (($o | ConvertTo-Json -Compress) + "`n"), $utf8) } catch { }   # el panel nunca debe romper una tarea
}
function Get-Target($in) {
    if (-not $in) { return '' }
    foreach ($k in 'file_path', 'path', 'notebook_path', 'pattern', 'command', 'url', 'query', 'description') {
        if ($in.PSObject.Properties[$k] -and $in.$k) { return (Cut $in.$k 120) }
    }
    return ''
}
Add-Live @{ kind = 'start'; model = [string]$j.Model }

$final = $null
$raw = [Text.StringBuilder]::new()
$prompt | & $bin @a 2>&1 | ForEach-Object {
    $line = "$_"
    [void]$raw.AppendLine($line)
    $t = $line.Trim()
    if (-not $t.StartsWith('{')) { return }
    if ($t.Contains('"total_cost_usd"')) { try { $final = $t | ConvertFrom-Json } catch { }; return }   # línea final (result): texto y consumo
    if ($t -notmatch '^\{"type":"(assistant|system|rate_limit_event)"') { return }                       # resultados de herramientas, etc.: no hace falta leerlos
    try { $e = $t | ConvertFrom-Json } catch { return }
    switch ($e.type) {
        'assistant' {
            foreach ($b in @($e.message.content)) {
                if ($b.type -eq 'tool_use') { Add-Live @{ kind = 'tool'; name = [string]$b.name; target = (Get-Target $b.input) } }
                elseif ($b.type -eq 'text' -and ([string]$b.text).Trim()) { Add-Live @{ kind = 'text'; text = (Cut $b.text 160) } }
            }
        }
        'system' { if ($e.subtype -eq 'task_summary' -and $e.detail) { Add-Live @{ kind = 'detail'; text = (Cut $e.detail 140) } } }
        'rate_limit_event' {
            $r = $e.rate_limit_info
            if ($r) { Add-Live @{ kind = 'quota'; limit = [string]$r.rateLimitType; status = [string]$r.status; utilization = $r.utilization; resetsAt = $r.resetsAt } }
        }
    }
}
$code = $LASTEXITCODE

# El texto de `result` va a OutFile como antes (los agentes y los contratos no cambian); el consumo, a UsageFile.
# Si no hubo línea final (no era JSON: un error, un stub de tests), se deja la salida íntegra.
$out = $raw.ToString()
try {
    if ($final -and $final.PSObject.Properties['result']) {
        $out = [string]$final.result
        if ($j.UsageFile) {
            $mu = @{}
            if ($final.PSObject.Properties['modelUsage'] -and $final.modelUsage) {
                foreach ($p in $final.modelUsage.PSObject.Properties) {
                    $mu[$p.Name] = @{ input = [int]$p.Value.inputTokens; output = [int]$p.Value.outputTokens; cacheRead = [int]$p.Value.cacheReadInputTokens; cacheWrite = [int]$p.Value.cacheCreationInputTokens; costUSD = [double]$p.Value.costUSD }
                }
            }
            [pscustomobject]@{
                costUSD = [double]$final.total_cost_usd; durationMs = [int]$final.duration_ms; apiMs = [int]$final.duration_api_ms
                turns = [int]$final.num_turns; isError = [bool]$final.is_error; models = $mu
            } | ConvertTo-Json -Depth 5 -Compress | ForEach-Object { [IO.File]::WriteAllText($j.UsageFile, $_, $utf8) }
        }
    }
} catch { $out = $raw.ToString() }   # JSON ilegible: se conserva la salida íntegra para que se vea el error
Add-Live @{ kind = 'end'; ok = [bool]($final -and -not $final.is_error); costUSD = $(if ($final) { [double]$final.total_cost_usd } else { 0 }) }
[IO.File]::WriteAllText($j.OutFile, $out, $utf8)
exit $code
