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
    [switch]$SharedVault,          # la bóveda ya la usa otro proyecto (p. ej. un engine y la app, dos repos, una bóveda): cada tarea dirá de quién es con «proyecto: <nombre>»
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
# Bóveda compartida: dos proyectos pueden usar la misma bóveda (cada uno con su repo), pero hay que decirlo a propósito
function Get-RealDir($p) {
    $i = Get-Item -LiteralPath $p -Force
    if ($i.Target) { return (Resolve-Path ([string]($i.Target | Select-Object -First 1))).Path }
    return $i.FullName
}
function Set-CfgKey($file, $key, $literal) {   # cambia (o añade) una clave de un factory.psd1 conservando su comentario
    $txt = [IO.File]::ReadAllText($file, [Text.Encoding]::UTF8)
    $rx = "(?m)^(\s*$key\s*=\s*)[^\r\n#]*?(\s*(#.*)?)$"
    if ($txt -match $rx) { $txt = [regex]::Replace($txt, $rx, { param($m) $m.Groups[1].Value + $literal + $m.Groups[2].Value }, 1) }
    else { $txt = [regex]::Replace($txt, '\}\s*$', "    $key = $literal`r`n}") }
    [IO.File]::WriteAllText($file, $txt, [Text.UTF8Encoding]::new($true))
}
$regFile = if ($env:FACTORY_REGISTRY) { $env:FACTORY_REGISTRY } else { Join-Path $EngineDir 'projects.json' }
$comparten = @()
if ($Vault) {
    $realVault = Get-RealDir $Vault
    $regPrev = if (Test-Path $regFile) { Get-Content $regFile -Raw | ConvertFrom-Json } else { [pscustomobject]@{} }
    foreach ($pr in $regPrev.PSObject.Properties) {
        $vp = Join-Path $pr.Value 'vault'
        if ($pr.Name -ne $Name -and (Test-Path $vp) -and ((Get-RealDir $vp) -eq $realVault)) { $comparten += $pr }
    }
    if ($comparten.Count -and -not $SharedVault) { throw "Esa bóveda ya la usa el proyecto '$($comparten[0].Name)'. Si es a propósito (dos repos, una bóveda), añade -SharedVault." }
}
if ($SharedVault -and -not $Vault) { throw '-SharedVault necesita -Vault (la bóveda que se comparte)' }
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
$cfg = (Get-Content $cfgFile -Raw -Encoding UTF8).Replace("'npm test'", "'$TestCmd'").Replace("BaseBranch = 'main'", "BaseBranch = '$BaseBranch'").Replace("ProjectName     = ''", "ProjectName     = '$Name'")
if ($SharedVault) { $cfg = $cfg.Replace('SharedVault     = $false', 'SharedVault     = $true') }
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
    $f = $regFile
    $reg = if (Test-Path $f) { Get-Content $f -Raw | ConvertFrom-Json } else { [pscustomobject]@{} }
    $reg | Add-Member -NotePropertyName $Name -NotePropertyValue $Dir -Force
    $reg | ConvertTo-Json | Set-Content $f -Encoding utf8
}
if ($comparten.Count) {
    # Los proyectos que ya usaban la bóveda pasan a «compartida»: a partir de ahora solo ejecutan las tareas que digan «proyecto: <su nombre>»
    foreach ($o in $comparten) {
        $cf = Join-Path $o.Value 'factory.psd1'
        if (-not (Test-Path $cf)) { continue }
        Set-CfgKey $cf 'SharedVault' '$true'
        if ((Get-Content $cf -Raw) -notmatch "ProjectName\s*=\s*'[^']+'") { Set-CfgKey $cf 'ProjectName' "'$($o.Name)'" }
    }
    if ($comparten.Count -eq 1) {
        # Con un solo dueño anterior, sus tareas pendientes sin «proyecto:» eran suyas: se les anota para que sigan ejecutándose
        $pend = Join-Path $v '03_Arquitectura_y_Codigo\tasks\pending'
        $marcadas = @()
        if (Test-Path $pend) {
            foreach ($f2 in (Get-ChildItem $pend -Filter *.md | Where-Object { $_.Name -notlike '_*' })) {
                $txt = [IO.File]::ReadAllText($f2.FullName, [Text.Encoding]::UTF8)
                if ($txt -notmatch '(?m)^proyecto:' -and $txt -match '^(﻿)?---\r?\n') {
                    $txt = [regex]::Replace($txt, '^((﻿)?---\r?\n)', { param($m) $m.Groups[1].Value + "proyecto: $($comparten[0].Name)`n" }, 1)
                    [IO.File]::WriteAllText($f2.FullName, $txt, [Text.UTF8Encoding]::new($false)); $marcadas += $f2.BaseName
                }
            }
        }
        if ($marcadas.Count) { Write-Host "  Tareas pendientes marcadas como de '$($comparten[0].Name)' (proyecto:): $($marcadas -join ', ')" }
    }
    Write-Host "Bóveda COMPARTIDA con: $(($comparten | ForEach-Object Name) -join ', '). Cada tarea nueva debe llevar «proyecto: $Name» (o el del otro proyecto); las que no lo digan no se ejecutan. No lances las dos factories a la vez."
}
Write-Host "Proyecto '$Name' creado en $Dir\"
if ($Vault -or $LinkRepo) { Write-Host 'Para quitarlo: borra su línea de projects.json y la carpeta con «rmdir /s /q» (NO con Remove-Item -Recurse: seguiría las uniones y borraría la bóveda o el repo reales).' }
