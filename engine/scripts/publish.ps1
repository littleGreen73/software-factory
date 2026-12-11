# Publica en GitHub lo que la factory ha hecho: empuja las ramas factory/T-xxx de las tareas hechas y abre un PR EN BORRADOR por tarea.
# Los PR se apilan (cada uno sobre el anterior si depende de él) para que se vea solo el cambio de cada tarea; si la tarea viene de una issue
# (`issue:` en su cabecera o una issue con título «[T-xxx] …»), el PR lleva `Closes #N`. Nunca fusiona, nunca fuerza el push y nunca toca la rama principal.
# Sin -Publicar solo SIMULA: cuenta lo que haría y no escribe nada.
param([Parameter(Mandatory)][string]$Project, [switch]$Publicar)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'project.ps1')
. (Join-Path $PSScriptRoot 'issue-reference.ps1')
$utf8 = [Text.UTF8Encoding]::new($false)
$OutputEncoding = $utf8; [Console]::OutputEncoding = $utf8
$env:GIT_TERMINAL_PROMPT = '0'                                              # sin credenciales no debe quedarse esperando una contraseña
$P = Resolve-Project $Project
$Cfg = $P.Cfg; $Target = $P.Target; $Vault = $P.Vault
$gh = if ($env:FACTORY_GH_BIN) { $env:FACTORY_GH_BIN } else { 'gh' }       # FACTORY_GH_BIN: solo para tests del motor
$remote = if ($Cfg.ContainsKey('PrRemote')) { $Cfg.PrRemote } else { 'origin' }
$baseBranch = if ($Cfg.ContainsKey('BaseBranch')) { $Cfg.BaseBranch } else { 'main' }
$autoBajo = $Cfg.ContainsKey('AutoMergeBajo') -and [bool]$Cfg.AutoMergeBajo   # riesgo bajo: PR listo + auto-merge de GitHub (se fusiona solo cuando pasan los checks obligatorios)
$bitacora = Join-Path $Vault '03_Arquitectura_y_Codigo\BITACORA.md'

function G { $ErrorActionPreference = 'Continue'; $o = & git -C $Target @args 2>&1 | Out-String; $script:GitExit = $LASTEXITCODE; return $o }
function InvokeGh { $ErrorActionPreference = 'Continue'; Push-Location $Target; try { $o = & $gh @args 2>&1 | Out-String; $script:GhExit = $LASTEXITCODE } finally { Pop-Location }; return $o }

$url = (G remote get-url $remote).Trim()
if ($GitExit -ne 0 -or -not $url) { throw "El repo de trabajo no tiene el remoto '$remote'." }
if ($url -notmatch '^(https://github\.com/|git@github\.com:|ssh://git@github\.com/)' -and -not $env:FACTORY_PUBLISH_ANY_REMOTE) {
    throw "El remoto '$remote' apunta a $url, que no es GitHub. Cámbialo con: git -C `"$Target`" remote set-url $remote https://github.com/<dueño>/<repo>.git"
}
$slug = if ($url -match 'github\.com[:/]([^/]+/[^/]+?)(\.git)?/?$') { $Matches[1] } else { '' }
$repoArg = if ($slug) { @('--repo', $slug) } else { @() }
G fetch $remote | Out-Null
Write-Host "$(if ($Publicar) { 'PUBLICANDO' } else { 'SIMULACIÓN (no se escribe nada)' }) · remoto $remote = $url · base $baseBranch"

# Tareas hechas por la factory con rama propia (las marcadas a mano o sin rama no se publican)
$done = Join-Path $Vault '03_Arquitectura_y_Codigo\tasks\done'
$cand = @()
foreach ($f in (Get-ChildItem $done -Filter 'T-*.md' -ErrorAction SilentlyContinue)) {
    $txt = Get-Content $f.FullName -Raw -Encoding UTF8
    if ($txt -match '(?m)^cierre:\s*manual' -or $txt -match '(?m)^stub:\s*true') { continue }
    $id = if ($txt -match '(?m)^id:\s*(T-\d+)') { $Matches[1] } else { ($f.BaseName -replace '^(T-\d+).*', '$1') }
    $branch = "factory/$id"
    G rev-parse --verify --quiet "refs/heads/$branch" | Out-Null
    if ($GitExit -ne 0) { Write-Host "Omitida ${id}: no hay rama $branch en el repo de trabajo"; continue }
    $ahead = [int](G rev-list --count "$remote/$baseBranch..$branch").Trim()
    if ($ahead -eq 0) { Write-Host "Omitida ${id}: la rama no añade nada a $baseBranch"; continue }
    $cand += [pscustomobject]@{ Id = $id; Branch = $branch; Ahead = $ahead; Txt = $txt }
}
$cand = @($cand | Sort-Object Ahead)
if (-not $cand.Count) { Write-Host 'No hay tareas hechas por la factory pendientes de publicar.'; exit 0 }

$abiertas = @()
$j = InvokeGh pr list @repoArg --state open --json headRefName
if ($GhExit -eq 0 -and $j.Trim()) { $abiertas = @(($j | ConvertFrom-Json) | ForEach-Object { $_.headRefName }) }
$usage = Join-Path $P.FDir 'usage.jsonl'
$publicadas = @()

foreach ($c in $cand) {
    $id = $c.Id
    $ya = InvokeGh pr list @repoArg --state all --head $c.Branch --json 'number,url,state'
    $yaPr = if ($GhExit -eq 0 -and $ya.Trim()) { @($ya | ConvertFrom-Json) } else { @() }
    if ($yaPr.Count) { Write-Host "Omitida ${id}: ya tiene el PR #$($yaPr[0].number) ($($yaPr[0].state.ToLower())) $($yaPr[0].url)"; continue }

    # Base apilada: la rama más cercana (ya publicada o de esta tanda) que sea ancestro de esta; si no hay, la rama principal
    $base = $baseBranch; $mejor = 0
    foreach ($o in (@($abiertas) + @($publicadas))) {
        if ($o -eq $c.Branch) { continue }
        G rev-parse --verify --quiet "refs/heads/$o" | Out-Null
        if ($GitExit -ne 0) { continue }
        G merge-base --is-ancestor $o $c.Branch | Out-Null
        if ($GitExit -ne 0) { continue }
        $n = [int](G rev-list --count "$remote/$baseBranch..$o").Trim()
        if ($n -gt $mejor -and $n -lt $c.Ahead) { $base = $o; $mejor = $n }
    }

    # Riesgo con el que la factory cerró la tarea (última entrada de la bitácora); si no consta, se trata como alto
    $riesgo = 'alto'
    if (Test-Path $bitacora) { $rm = [regex]::Matches((Get-Content $bitacora -Raw -Encoding UTF8), "(?m)^#### \[[^\]]*\] - $([regex]::Escape($id))(?!\d)[^\r\n]*\r?\n[^\r\n]*?Riesgo: (\w+)"); if ($rm.Count) { $riesgo = $rm[$rm.Count - 1].Groups[1].Value } }
    $auto = $autoBajo -and $riesgo -eq 'bajo'
    $modoPr = if ($auto) { 'listo, auto-merge' } else { 'borrador' }
    $titulo = if ($c.Txt -match '(?m)^titulo:\s*"?(.+?)"?\s*$') { ($Matches[1] -replace '[\r\n]+', ' ').Trim() } else { $id }
    $spec = if ($c.Txt -match '(?m)^spec:\s*(SPEC-\d+)') { $Matches[1] } else { 'escrita por la factory' }
    $issue = Get-TaskIssueReference -Text $c.Txt -Repository $slug
    if (-not $issue) {
        $ij = InvokeGh issue list @repoArg --state all --search "$id in:title" --json 'number,title'
        if ($GhExit -eq 0 -and $ij.Trim()) { $m = @($ij | ConvertFrom-Json) | Where-Object { $_.title -match "^\[$id\]" } | Select-Object -First 1; if ($m) { $issue = "#$($m.number)" } }
    }
    $coste = 0.0; $llamadas = 0
    if (Test-Path $usage) { foreach ($l in (Get-Content $usage -Encoding UTF8)) { if ($l -match "`"task`":`"$id`"") { try { $r = $l.TrimStart([char]0xFEFF) | ConvertFrom-Json; $coste += [double]$r.costUSD; $llamadas++ } catch { } } } }

    if (-not $Publicar) {
        Write-Host "Se publicaría ${id}: rama $($c.Branch) → PR $(if ($auto) { 'listo con auto-merge' } else { 'en borrador' }) sobre $base$(if ($issue) { " (Closes $issue)" })"
        $publicadas += $c.Branch; continue
    }

    $push = G push $remote $c.Branch
    if ($GitExit -ne 0) { Write-Host "ERROR ${id}: no se pudo empujar $($c.Branch): $($push.Trim())"; continue }
    Write-Host "Rama $($c.Branch) empujada"
    $body = "Generado por la Software Factory (tarea **$id**). **Requiere revisión humana antes de fusionar.**`n`n" +
            "- **Tarea:** $titulo`n- **Spec:** $spec`n- **Riesgo:** $riesgo · revisión del reviewer OK · tests en verde antes de cerrar`n" +
            "- **Coste de agentes:** $llamadas llamada(s) · `$$('{0:N2}' -f $coste) de lista (con suscripción es una medida relativa)`n" +
            "- **Rama:** ``$($c.Branch)``, construida en un worktree aislado por el builder y revisada por el reviewer.`n"
    if ($base -ne $baseBranch) { $body += "`n**Apilado:** este PR se basa en ``$base``; fusiona primero el anterior (al borrar su rama GitHub reapunta este a ``$baseBranch``).`n" }
    if ($issue) { $body += "`nCloses $issue`n" }
    $tmp = Join-Path ([IO.Path]::GetTempPath()) "factory-pr-$id.md"
    [IO.File]::WriteAllText($tmp, $body, $utf8)
    try {
        $out = InvokeGh pr create @repoArg $(if (-not $auto) { '--draft' }) --base $base --head $c.Branch --title "factory ${id}: $titulo" --body-file $tmp
        if ($GhExit -ne 0) { Write-Host "ERROR ${id}: la rama se empujó pero gh pr create falló: $($out.Trim())"; continue }
        $pr = ($out -split "`r?`n" | Where-Object { $_ -match '^https://\S+' } | Select-Object -Last 1)
        Write-Host "PR $id → $pr ($modoPr, base $base$(if ($issue) { ", Closes $issue" }))"
        if ($auto) {
            $mo = InvokeGh pr merge $pr --auto --squash
            if ($GhExit -eq 0) { Write-Host "Auto-merge activado en ${id}: GitHub lo fusionará cuando pasen los checks obligatorios" }
            else { Write-Host "Aviso ${id}: el PR queda abierto sin auto-merge ($($mo.Trim())). Activa la protección de la rama (check obligatorio) o fusiónalo a mano" }
        }
        $publicadas += $c.Branch
    } finally { Remove-Item $tmp -ErrorAction SilentlyContinue }
}
Write-Host "Fin: $($publicadas.Count) tarea(s) $(if ($Publicar) { 'publicadas' } else { 'para publicar' })."
