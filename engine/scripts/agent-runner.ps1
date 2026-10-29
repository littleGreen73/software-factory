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
$a = @('-p', '--output-format', 'json', '--model', $j.Model, '--setting-sources', 'project', '--no-session-persistence', '--strict-mcp-config',
       '--allowedTools', $j.Tools, '--disallowedTools', $j.Deny)
$ErrorActionPreference = 'Continue'   # el stderr de un ejecutable nativo no debe abortar el runner
$code = 0
$raw = $prompt | & $bin @a 2>&1 | Out-String
$code = $LASTEXITCODE
# Con --output-format json claude devuelve el texto en `result` y el consumo en `usage`/`modelUsage`/`total_cost_usd`.
# El texto va a OutFile como antes (los agentes y los contratos no cambian); el consumo, a UsageFile. Si no es JSON, se deja tal cual.
$out = $raw
try {
    $i = $raw.IndexOf('{'); $k = $raw.LastIndexOf('}')
    if ($i -ge 0 -and $k -gt $i) {
        $r = $raw.Substring($i, $k - $i + 1) | ConvertFrom-Json
        if ($r.PSObject.Properties['result']) {
            $out = [string]$r.result
            if ($j.UsageFile) {
                $mu = @{}
                if ($r.PSObject.Properties['modelUsage'] -and $r.modelUsage) {
                    foreach ($p in $r.modelUsage.PSObject.Properties) {
                        $mu[$p.Name] = @{ input = [int]$p.Value.inputTokens; output = [int]$p.Value.outputTokens; cacheRead = [int]$p.Value.cacheReadInputTokens; cacheWrite = [int]$p.Value.cacheCreationInputTokens; costUSD = [double]$p.Value.costUSD }
                    }
                }
                [pscustomobject]@{
                    costUSD = [double]$r.total_cost_usd; durationMs = [int]$r.duration_ms; apiMs = [int]$r.duration_api_ms
                    turns = [int]$r.num_turns; isError = [bool]$r.is_error; models = $mu
                } | ConvertTo-Json -Depth 5 -Compress | ForEach-Object { [IO.File]::WriteAllText($j.UsageFile, $_, $utf8) }
            }
        }
    }
} catch { $out = $raw }   # JSON ilegible: se conserva la salida íntegra para que se vea el error
[IO.File]::WriteAllText($j.OutFile, $out, $utf8)
exit $code
