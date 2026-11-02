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
$provider = if ($j.PSObject.Properties['Provider'] -and $j.Provider) { [string]$j.Provider } else { 'claude' }
if ($provider -in @('openai-api', 'anthropic-api', 'gemini-api', 'deepseek-api')) {
    & node (Join-Path $PSScriptRoot 'api-runner.mjs') $Job
    exit $LASTEXITCODE
}
Add-Live @{ kind = 'start'; provider = $(if ($j.PSObject.Properties['Label'] -and $j.Label) { [string]$j.Label } else { $provider }); model = [string]$j.Model }

# Adaptador codex (OpenAI): `codex exec --json`. Mismas salidas que el de claude: texto final en OutFile, consumo en UsageFile y líneas en LiveFile.
# Los permisos de Claude (Tools/Deny) se traducen al sandbox de codex: con Edit/Write/Bash se escribe solo en el workdir; si no, solo lectura.
# El coste en dólares no lo da codex: costUSD = 0 (se cuentan tokens).
if ($provider -eq 'codex') {
    $cbin = if ($env:FACTORY_CODEX_BIN) { $env:FACTORY_CODEX_BIN } else { 'codex' }   # FACTORY_CODEX_BIN: solo para tests del motor
    $sandbox = if ([string]$j.Tools -match '(?i)\b(Edit|Write|MultiEdit)\b') { 'workspace-write' } else { 'read-only' }
    $lastMsg = "$($j.OutFile).last"
    $ca = @('exec', '--json', '--skip-git-repo-check', '-m', [string]$j.Model, '-s', $sandbox, '-o', $lastMsg, '-')
    $ErrorActionPreference = 'Continue'
    $raw = [Text.StringBuilder]::new(); $st = @{ msg = $null; turns = 0 }; $tok = @{ input = 0; output = 0; cacheRead = 0 }; $t0 = Get-Date
    $prompt | & $cbin @ca 2>&1 | ForEach-Object {
        $line = "$_"; [void]$raw.AppendLine($line); $t = $line.Trim()
        if (-not $t.StartsWith('{')) { return }
        try { $e = $t | ConvertFrom-Json } catch { return }
        switch -Wildcard ([string]$e.type) {
            'item.completed' {
                $it = $e.item
                if ($it.type -eq 'agent_message') { $st.msg = [string]$it.text; if ($st.msg.Trim()) { Add-Live @{ kind = 'text'; text = (Cut $st.msg 160) } } }
                elseif ($it.type -eq 'command_execution') { Add-Live @{ kind = 'tool'; name = 'Bash'; target = (Cut $it.command 120) } }
                elseif ($it.type -eq 'file_change') { Add-Live @{ kind = 'tool'; name = 'Edit'; target = (Cut (@($it.changes | ForEach-Object { $_.path }) -join ', ') 120) } }
            }
            'turn.completed' {
                $st.turns++
                if ($e.usage) { $tok.input += [int]$e.usage.input_tokens; $tok.output += [int]$e.usage.output_tokens; $tok.cacheRead += [int]$e.usage.cached_input_tokens }
            }
        }
    }
    $code = $LASTEXITCODE
    $turns = $st.turns; $msg = $st.msg
    $out = if (Test-Path $lastMsg) { [IO.File]::ReadAllText($lastMsg, $utf8) } elseif ($msg) { $msg } else { $raw.ToString() }
    Remove-Item $lastMsg -ErrorAction SilentlyContinue
    $ok = ($code -eq 0 -and $turns -gt 0)
    if ($j.UsageFile -and $turns -gt 0) {
        $ms = [int]((Get-Date) - $t0).TotalMilliseconds
        [pscustomobject]@{ costUSD = 0.0; durationMs = $ms; apiMs = $ms; turns = $turns; isError = (-not $ok)
            models = @{ ([string]$j.Model) = @{ input = $tok.input; output = $tok.output; cacheRead = $tok.cacheRead; cacheWrite = 0; costUSD = 0.0 } }
        } | ConvertTo-Json -Depth 5 -Compress | ForEach-Object { [IO.File]::WriteAllText($j.UsageFile, $_, $utf8) }
    }
    Add-Live @{ kind = 'end'; ok = $ok; costUSD = 0 }
    [IO.File]::WriteAllText($j.OutFile, $out, $utf8)
    exit $code
}

# Adaptador copilot (GitHub Copilot CLI): `copilot -p ... --output-format json` (login del propio CLI). El prompt (grande) se pasa como fichero para no chocar con
# el límite de la línea de comandos. Tools/Deny de Claude se traducen a --allow-tool/--deny-tool: Bash(cmd:*) -> shell(cmd), Edit/Write -> write.
# El consumo se mide en peticiones premium (usage.premiumRequests del evento final); el coste en dólares y los tokens no los da: 0.
if ($provider -eq 'copilot') {
    $cbin = if ($env:FACTORY_COPILOT_BIN) { $env:FACTORY_COPILOT_BIN } else { 'copilot' }   # FACTORY_COPILOT_BIN: solo para tests del motor
    function Convert-Perm($list) {
        $r = @()
        foreach ($x in ([string]$list -split ',(?![^()]*\))')) {
            $x = $x.Trim(); if (-not $x) { continue }
            if ($x -match '^Bash\((.*?)(:\*)?\)$') { $r += "shell($($Matches[1]))" }
            elseif ($x -eq 'Bash') { $r += 'shell' }
            elseif ($x -match '^(Edit|Write|MultiEdit|NotebookEdit)$') { $r += 'write' }
        }
        return @($r | Select-Object -Unique)
    }
    $ca = @('-p', "Lee el fichero '$($j.PromptFile)' y cumple sus instrucciones al pie de la letra. Tu respuesta final debe terminar con las líneas de formato que ese fichero exige.",
            '--output-format', 'json', '--model', [string]$j.Model, '--no-ask-user', '--no-auto-update', '--no-color', '--add-dir', (Split-Path $j.PromptFile))
    foreach ($p in (Convert-Perm $j.Tools)) { $ca += @('--allow-tool', $p) }
    foreach ($p in (Convert-Perm $j.Deny)) { $ca += @('--deny-tool', $p) }
    $ErrorActionPreference = 'Continue'
    $raw = [Text.StringBuilder]::new(); $st = @{ msg = $null; premium = 0; exit = $null; err = $false }; $t0 = Get-Date
    & $cbin @ca 2>&1 | ForEach-Object {
        $line = "$_"; [void]$raw.AppendLine($line); $t = $line.Trim()
        if (-not $t.StartsWith('{')) { return }
        try { $e = $t | ConvertFrom-Json } catch { return }
        switch ([string]$e.type) {
            'assistant.message' {
                if ([string]$e.data.content) { $st.msg = [string]$e.data.content; Add-Live @{ kind = 'text'; text = (Cut $st.msg 160) } }
            }
            'tool.execution_start' { Add-Live @{ kind = 'tool'; name = [string]$e.data.toolName; target = (Get-Target $e.data.arguments) } }
            'result' { $st.exit = [int]$e.exitCode; if ($e.usage) { $st.premium = [double]$e.usage.premiumRequests } }
        }
    }
    $code = if ($null -ne $st.exit) { $st.exit } else { $LASTEXITCODE }
    $out = if ($st.msg) { $st.msg } else { $raw.ToString() }
    $ok = ($code -eq 0 -and [bool]$st.msg)
    if ($j.UsageFile -and $null -ne $st.exit) {
        $ms = [int]((Get-Date) - $t0).TotalMilliseconds
        [pscustomobject]@{ costUSD = 0.0; premiumRequests = $st.premium; durationMs = $ms; apiMs = $ms; turns = 1; isError = (-not $ok)
            models = @{ ([string]$j.Model) = @{ input = 0; output = 0; cacheRead = 0; cacheWrite = 0; costUSD = 0.0 } }
        } | ConvertTo-Json -Depth 5 -Compress | ForEach-Object { [IO.File]::WriteAllText($j.UsageFile, $_, $utf8) }
    }
    Add-Live @{ kind = 'end'; ok = $ok; costUSD = 0 }
    [IO.File]::WriteAllText($j.OutFile, $out, $utf8)
    exit $code
}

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
