# Crea un proyecto de la factory y lo registra en engine/projects.json.
#  - Nuevo del todo:       -Name demo
#  - Con repo existente:   -TargetRepo <url o carpeta>        (clon dedicado en <Dir>\target; la factory trabaja en worktrees factory/*)
#  - Con bóveda existente: -Vault <carpeta>                   (se ADOPTA: <Dir>\vault apunta a ella y solo se crea lo que falte; no se sobrescribe nada)
param(
    [Parameter(Mandatory)][string]$Name,
    [string]$Dir,                  # por defecto: <PROYECTOS>\factory-projects\<Name>
    [string]$TargetRepo,           # repo git existente (URL o carpeta); si se omite se crea uno vacío en <Dir>\target
    [switch]$LinkRepo,             # en vez de clonar, <Dir>\target apunta al repo local indicado (la factory crea sus ramas factory/* en él)
    [string]$Vault,                # bóveda de conocimiento existente que se adopta; si se omite se crea una desde la plantilla
    [string]$TestCmd = 'npm test',
    [string]$BaseBranch = 'main',
    [switch]$NoRegister            # no lo anota en engine/projects.json (p. ej. proyectos temporales de la regresión)
)
$ErrorActionPreference = 'Stop'
$EngineDir = Split-Path $PSScriptRoot
$Repo = Split-Path $EngineDir
if ($Name -notmatch '^[A-Za-z0-9][A-Za-z0-9_-]{0,40}$') { throw "Nombre no válido: '$Name' (letras, números, guiones; hasta 41 caracteres)" }
if ($TestCmd -match "['\r\n]" -or $TestCmd.Length -gt 200) { throw 'TestCmd no válido: sin comillas simples ni saltos de línea, máximo 200 caracteres' }
if ($BaseBranch -notmatch '^[A-Za-z0-9._/-]{1,60}$') { throw "BaseBranch no válido: '$BaseBranch'" }
if ($LinkRepo -and (-not $TargetRepo -or -not (Test-Path (Join-Path $TargetRepo '.git')))) { throw '-LinkRepo necesita -TargetRepo con una carpeta que sea un repo git local' }
if ($Vault -and -not (Test-Path $Vault -PathType Container)) { throw "No existe la bóveda $Vault" }
if (-not $Dir) { $Dir = Join-Path (Split-Path $Repo) "factory-projects\$Name" }
if (Test-Path $Dir) { throw "Ya existe $Dir" }
New-Item -ItemType Directory -Force $Dir | Out-Null

# --- Bóveda: adoptar la existente o copiar la plantilla ---
$v = Join-Path $Dir 'vault'
if ($Vault) {
    # Unión de directorio (no pide permisos de administrador): la bóveda sigue en su sitio y la factory la ve como <Dir>\vault
    New-Item -ItemType Junction -Path $v -Target (Resolve-Path $Vault).Path | Out-Null
    $req = Get-Content (Join-Path $EngineDir 'vault-required.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    $tpl = Join-Path $Repo 'template\vault'
    $creado = @()
    foreach ($d in $req.dirs) {
        $p = Join-Path $v $d
        if (-not (Test-Path $p)) { New-Item -ItemType Directory -Force $p | Out-Null; $creado += "$d/" }
    }
    foreach ($f in $req.files) {
        $p = Join-Path $v $f
        if (-not (Test-Path $p)) {
            $src = Join-Path $tpl $f
            if (Test-Path $src) { Copy-Item $src $p; $creado += $f }
        }
    }
    Write-Host "Bóveda adoptada: $((Resolve-Path $Vault).Path)"
    if ($creado.Count) { Write-Host "  Creado lo que faltaba ($($creado.Count)): $($creado -join ', ')" } else { Write-Host '  Ya tenía toda la estructura; no se ha creado nada.' }
    if ($creado -contains '03_Arquitectura_y_Codigo/CONVENCIONES.md') { Write-Host '  Aviso: CONVENCIONES.md es la plantilla; rellénala, es el contexto base de los agentes.' }
}
else {
    Copy-Item (Join-Path $Repo 'template\vault') $v -Recurse
    git -C $v init -q -b main
    git -C $v add -A
    git -C $v -c user.name=factory -c user.email=factory@local commit -qm "Bóveda inicial desde plantilla"
}

# --- Configuración ---
Copy-Item (Join-Path $Repo 'template\factory.psd1') $Dir
$cfgFile = Join-Path $Dir 'factory.psd1'
$cfg = (Get-Content $cfgFile -Raw -Encoding UTF8).Replace("'npm test'", "'$TestCmd'").Replace("BaseBranch = 'main'", "BaseBranch = '$BaseBranch'")
[IO.File]::WriteAllText($cfgFile, $cfg, [Text.UTF8Encoding]::new($true))

# --- Repo de trabajo ---
$t = Join-Path $Dir 'target'
if ($LinkRepo) { New-Item -ItemType Junction -Path $t -Target (Resolve-Path $TargetRepo).Path | Out-Null }
elseif ($TargetRepo) { git clone -q $TargetRepo $t }
else {
    New-Item -ItemType Directory $t | Out-Null
    git -C $t init -q -b main
    git -C $t -c user.name=factory -c user.email=factory@local commit -q --allow-empty -m "Repo inicial"
}

if (-not $NoRegister) {
    $f = if ($env:FACTORY_REGISTRY) { $env:FACTORY_REGISTRY } else { Join-Path $EngineDir 'projects.json' }
    $reg = if (Test-Path $f) { Get-Content $f -Raw | ConvertFrom-Json } else { [pscustomobject]@{} }
    $reg | Add-Member -NotePropertyName $Name -NotePropertyValue $Dir -Force
    $reg | ConvertTo-Json | Set-Content $f -Encoding utf8
}
Write-Host "Proyecto '$Name' creado en $Dir"
if ($Vault -or $LinkRepo) { Write-Host 'Para quitarlo: borra su línea de projects.json y la carpeta con «rmdir /s /q» (NO con Remove-Item -Recurse: seguiría las uniones y borraría la bóveda o el repo reales).' }
