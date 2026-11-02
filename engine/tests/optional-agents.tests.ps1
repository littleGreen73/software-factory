param([string]$TempRoot = $env:TEMP)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'helpers.ps1')
. (Join-Path (Split-Path $PSScriptRoot) 'scripts\optional-agents.ps1')
$samples = @{
    triaje = '{"tier":2,"motivo":"Contrato compartido","evidencias":["Solicitud: dos componentes"],"dudas":[]}'
    documentation = '{"audiencia":"ambas","documentos":["Destino: GUIA.md\n# Uso\nPropuesta."],"dudas":[]}'
    release_manager = '{"version":"1.1.0-rc.1","tipo":"rc","notas":["Capacidad compatible"],"bloqueos":["Falta aprobacion"]}'
    knowledge_curator = '{"lecciones":["Leccion con evidencia"],"propuestas":["Patron generico anonimizado"],"dudas":[]}'
}
$bad = @{
    triaje = '{"tier":4,"motivo":"No valido","evidencias":["Fuente"],"dudas":[]}'
    documentation = '{"audiencia":"publica","documentos":[],"dudas":[]}'
    release_manager = '{"version":"1.1.0","tipo":"estable","notas":["Entrega"],"bloqueos":["Tests fallan"]}'
    knowledge_curator = '{"lecciones":[],"propuestas":["Sin evidencia"],"dudas":[]}'
}
$d = New-Case 'optional' 'src\ok.js' 'export const a = 1;'
$cfg = Join-Path $d 'factory.psd1'
$originalCfg = Get-Content $cfg -Raw -Encoding UTF8
$env:FACTORY_PROMPT_CAPTURE = Join-Path $d 'capture'
try {
    foreach ($name in $OptionalAgentNames) {
        Write-Host "Contrato: $name"
        Check 'acepta JSON correcto' (Test-OptionalAgentContract $name $samples[$name])
        Check 'rechaza JSON incorrecto' (-not (Test-OptionalAgentContract $name $bad[$name]))
        Check 'rechaza texto libre' (-not (Test-OptionalAgentContract $name 'Hecho'))
        Check 'rechaza campos extra' (-not (Test-OptionalAgentContract $name ($samples[$name] -replace '}$', ',"applied":true}')))
        $env:FACTORY_AGENT_STUB = $samples[$name]
        $rejected = $false
        try { & $factory -Project $d -Stage assist -Agent $name -Note 'Evidencias sinteticas' | Out-Null }
        catch { $rejected = $_.Exception.Message -match 'desactivado' }
        Check 'desactivado por defecto' $rejected
        Check 'no invoca agente desactivado' (-not (Test-Path (Join-Path $env:FACTORY_PROMPT_CAPTURE "$name.txt")))
        Set-Content $cfg ($originalCfg -replace 'OptionalAgents = @\(\)', "OptionalAgents = @('$name')") -Encoding UTF8
        $stateBefore = Get-Content (Join-Path $d '.factory\state.json') -Raw
        $vaultBefore = @(Get-ChildItem (Join-Path $d 'vault') -Recurse -File | Get-FileHash | ForEach-Object { "$($_.Path):$($_.Hash)" }) -join "`n"
        $out = & $factory -Project $d -Stage assist -Agent $name -Note 'Evidencias sinteticas' | ConvertFrom-Json
        Check 'propuesta no aplicada' ($out.agent -eq $name -and $out.applied -eq $false)
        Check 'version frontmatter' ($out.metadata -match 'v1\.0\.0')
        Check 'modelo base frontmatter' ($out.metadata -match 'claude-sonnet-5-5')
        $prompt = Get-Content (Join-Path $env:FACTORY_PROMPT_CAPTURE "$name.txt") -Raw -Encoding UTF8
        Check 'solo herramientas de lectura' ($prompt -match '^TOOLS: Read,Glob,Grep\r?\n')
        Check 'recibe solicitud y contexto de boveda' ($prompt -match 'Evidencias sinteticas' -and $prompt -match 'CONVENCIONES|PRINCIPIOS')
        Check 'estado del pipeline intacto' ((Get-Content (Join-Path $d '.factory\state.json') -Raw) -eq $stateBefore)
        $vaultAfter = @(Get-ChildItem (Join-Path $d 'vault') -Recurse -File | Get-FileHash | ForEach-Object { "$($_.Path):$($_.Hash)" }) -join "`n"
        Check 'no escribe boveda' ($vaultBefore -eq $vaultAfter)
        $env:FACTORY_AGENT_STUB = $bad[$name]
        $rejected = $false
        try { & $factory -Project $d -Stage assist -Agent $name -Note 'Evidencias sinteticas' | Out-Null }
        catch { $rejected = $_.Exception.Message -match 'Salida invalida' }
        Check 'motor rechaza contrato incorrecto' $rejected
        $env:FACTORY_AGENT_STUB2 = $samples[$name]
        $retry = & $factory -Project $d -Stage assist -Agent $name -Note 'Evidencias sinteticas' | ConvertFrom-Json
        Check 'reutiliza reintento de contrato' ($retry.applied -eq $false -and $retry.agent -eq $name)
        Remove-Item Env:\FACTORY_AGENT_STUB2
        Set-Content $cfg $originalCfg -Encoding UTF8
    }
    Check 'tier no acepta texto' (-not (Test-OptionalAgentContract triaje ($samples.triaje -replace '"tier":2', '"tier":"2"')))
    Check 'SemVer rechaza ceros iniciales' (-not (Test-OptionalAgentContract release_manager ($samples.release_manager -replace '1.1.0-rc.1', '01.1.0-rc.1')))
    Check 'version y tipo deben coincidir' (-not (Test-OptionalAgentContract release_manager ($samples.release_manager -replace '1.1.0-rc.1', '1.1.0')))
} finally {
    Remove-Item Env:\FACTORY_AGENT_STUB, Env:\FACTORY_AGENT_STUB2, Env:\FACTORY_PROMPT_CAPTURE -ErrorAction SilentlyContinue
}
if ($fail) { throw "$fail comprobaciones fallidas" }
Write-Host 'Todo OK (sin llamadas IA)'
