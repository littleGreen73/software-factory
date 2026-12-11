# Resuelve un proyecto de la factory: engine/projects.json (nombre → carpeta) y <carpeta>/factory.psd1
function Get-Registry {
    $f = if ($env:FACTORY_REGISTRY) { $env:FACTORY_REGISTRY } else { Join-Path (Split-Path $PSScriptRoot) 'projects.json' }
    if (Test-Path $f) { Get-Content $f -Raw | ConvertFrom-Json } else { [pscustomobject]@{} }
}
# Intérprete del motor Python: FACTORY_PYTHON o el venv de engine\python\.venv. $null si no hay ninguno.
function Get-FactoryPython {
    if ($env:FACTORY_PYTHON) { return $env:FACTORY_PYTHON }
    $venv = Join-Path (Split-Path $PSScriptRoot) 'python\.venv\Scripts\python.exe'
    if (Test-Path $venv) { return $venv }
}
function Resolve-Project([string]$Name) {
    $byPath = Test-Path (Join-Path $Name 'factory.psd1')
    if ($byPath) { $home_ = (Resolve-Path $Name).Path }
    else {
        $reg = Get-Registry
        if (-not $reg.PSObject.Properties[$Name]) { throw "Proyecto '$Name' no registrado. Usa new-project.ps1 o pasa la ruta." }
        $home_ = $reg.$Name
    }
    $cfg = Import-PowerShellDataFile (Join-Path $home_ 'factory.psd1')
    # Sin clave Engine manda Python si está instalado; el motor Python solo trabaja con proyectos registrados.
    $engine_ = if ($cfg.ContainsKey('Engine')) { [string]$cfg.Engine } elseif (-not $byPath -and (Get-FactoryPython)) { 'py' } else { 'ps' }
    if ($engine_ -cnotin @('ps', 'py')) { throw "Engine no válido en factory.psd1: '$engine_'. Usa 'py' (Python) o 'ps' (PowerShell)." }
    [pscustomobject]@{
        Home = $home_; Cfg = $cfg; Engine = $engine_
        Vault = Join-Path $home_ 'vault'; Target = Join-Path $home_ 'target'
        Work = Join-Path $home_ 'work'; FDir = Join-Path $home_ '.factory'
    }
}
