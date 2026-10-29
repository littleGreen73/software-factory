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
$a = @('-p', '--model', $j.Model, '--setting-sources', 'project', '--no-session-persistence', '--strict-mcp-config',
       '--allowedTools', $j.Tools, '--disallowedTools', $j.Deny)
$ErrorActionPreference = 'Continue'   # el stderr de un ejecutable nativo no debe abortar el runner
$out = $prompt | & $bin @a 2>&1 | Out-String
[IO.File]::WriteAllText($j.OutFile, $out, $utf8)
exit $LASTEXITCODE
