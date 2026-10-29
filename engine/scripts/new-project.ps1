# Crea un proyecto nuevo de la factory desde template/ y lo registra en engine/projects.json
param(
    [Parameter(Mandatory)][string]$Name,
    [string]$Dir,                  # por defecto: <PROYECTOS>\factory-projects\<Name>
    [string]$TargetRepo,           # repo git existente; si se omite se crea uno vacío en <Home>\target
    [string]$TestCmd = 'npm test',
    [switch]$NoRegister            # no lo anota en engine/projects.json (p. ej. proyectos temporales de la regresión)
)
$ErrorActionPreference = 'Stop'
$EngineDir = Split-Path $PSScriptRoot
$Repo = Split-Path $EngineDir
if (-not $Dir) { $Dir = Join-Path (Split-Path $Repo) "factory-projects\$Name" }
if (Test-Path $Dir) { throw "Ya existe $Dir" }
New-Item -ItemType Directory -Force $Dir | Out-Null
Copy-Item (Join-Path $Repo 'template\vault') (Join-Path $Dir 'vault') -Recurse
Copy-Item (Join-Path $Repo 'template\factory.psd1') $Dir
(Get-Content (Join-Path $Dir 'factory.psd1') -Raw).Replace("'npm test'", "'$TestCmd'") | Set-Content (Join-Path $Dir 'factory.psd1') -Encoding utf8
git -C (Join-Path $Dir 'vault') init -q -b main
git -C (Join-Path $Dir 'vault') add -A
git -C (Join-Path $Dir 'vault') -c user.name=factory -c user.email=factory@local commit -qm "Bóveda inicial desde plantilla"
$t = Join-Path $Dir 'target'
if ($TargetRepo) { git clone -q $TargetRepo $t }
else {
    New-Item -ItemType Directory $t | Out-Null
    git -C $t init -q -b main
    git -C $t -c user.name=factory -c user.email=factory@local commit -q --allow-empty -m "Repo inicial"
}
if (-not $NoRegister) {
    $f = Join-Path $EngineDir 'projects.json'
    $reg = if (Test-Path $f) { Get-Content $f -Raw | ConvertFrom-Json } else { [pscustomobject]@{} }
    $reg | Add-Member -NotePropertyName $Name -NotePropertyValue $Dir -Force
    $reg | ConvertTo-Json | Set-Content $f -Encoding utf8
}
Write-Host "Proyecto '$Name' creado en $Dir"
