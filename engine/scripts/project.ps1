# Resuelve un proyecto de la factory: engine/projects.json (nombre → carpeta) y <carpeta>/factory.psd1
function Get-Registry {
    $f = if ($env:FACTORY_REGISTRY) { $env:FACTORY_REGISTRY } else { Join-Path (Split-Path $PSScriptRoot) 'projects.json' }
    if (Test-Path $f) { Get-Content $f -Raw | ConvertFrom-Json } else { [pscustomobject]@{} }
}
function Resolve-Project([string]$Name) {
    if (Test-Path (Join-Path $Name 'factory.psd1')) { $home_ = (Resolve-Path $Name).Path }
    else {
        $reg = Get-Registry
        if (-not $reg.PSObject.Properties[$Name]) { throw "Proyecto '$Name' no registrado. Usa new-project.ps1 o pasa la ruta." }
        $home_ = $reg.$Name
    }
    $cfg = Import-PowerShellDataFile (Join-Path $home_ 'factory.psd1')
    [pscustomobject]@{
        Home = $home_; Cfg = $cfg
        Vault = Join-Path $home_ 'vault'; Target = Join-Path $home_ 'target'
        Work = Join-Path $home_ 'work'; FDir = Join-Path $home_ '.factory'
    }
}
