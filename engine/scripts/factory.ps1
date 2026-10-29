# Orquestador por etapas. n8n llama a cada etapa y lee el JSON de stdout.
# Uso: powershell -NoProfile -File factory.ps1 -Stage next|spec|build|review|gate|finish
param(
  [Parameter(Mandatory)][string]$Project,   # nombre registrado en engine/projects.json o ruta a la carpeta del proyecto
  [Parameter(Mandatory)][ValidateSet('next','spec','build','review','gate','block','finish')][string]$Stage
)
$ErrorActionPreference = 'Stop'
$EngineDir = Split-Path $PSScriptRoot
. (Join-Path $PSScriptRoot 'project.ps1')
$P = Resolve-Project $Project
$Cfg = $P.Cfg; $Vault = $P.Vault; $Target = $P.Target; $Work = $P.Work
$StateFile = Join-Path $P.FDir 'state.json'
$LogDir = Join-Path $P.FDir 'logs'
New-Item -ItemType Directory -Force $LogDir, $Work | Out-Null

function Get-State { if (Test-Path $StateFile) { Get-Content $StateFile -Raw | ConvertFrom-Json } else { [pscustomobject]@{} } }
function Save-State($s) { $s | ConvertTo-Json -Depth 5 | Set-Content $StateFile -Encoding utf8 }
function Set-Prop($s, $k, $v) { if ($s.PSObject.Properties[$k]) { $s.$k = $v } else { $s | Add-Member $k $v } }
function Out-Json($o) { $o | ConvertTo-Json -Compress -Depth 5 }

# Lanza un agente con claude -p (login OAuth ya hecho con `claude login`)
function Invoke-Agent($Name, $Workdir, $Extra, $Tools, $AddDirs) {
    $prompt = (Get-Content (Join-Path $Vault "prompts\$Name.md") -Raw) + "`n`n---`n" + $Extra
    $log = Join-Path $LogDir ("{0:yyyyMMdd-HHmmss}-{1}.log" -f (Get-Date), $Name)
    Push-Location $Workdir
    try {
        $args = @('-p', '--allowedTools', $Tools)
        foreach ($d in $AddDirs) { $args += @('--add-dir', $d) }
        $out = $prompt | & claude @args 2>&1 | Out-String
    } finally { Pop-Location }
    Set-Content $log $out -Encoding utf8
    return $out
}

$s = Get-State
switch ($Stage) {
  'next' {
    $task = Get-ChildItem (Join-Path $Vault '03_Arquitectura_y_Codigo\tasks\pending') -Filter *.md |
            Where-Object { $_.Name -notlike '_*' } | Sort-Object Name | Select-Object -First 1
    if (-not $task) { Out-Json @{ empty = $true }; exit 0 }
    $txt = Get-Content $task.FullName -Raw
    $id = if ($txt -match '(?m)^id:\s*(\S+)') { $Matches[1] } else { $task.BaseName }
    $risk = if ($txt -match '(?m)^riesgo:\s*(alto)') { 'alto' } else { 'bajo' }
    Save-State ([pscustomobject]@{ task = $task.FullName; id = $id; declaredRisk = $risk; round = 0 })
    Out-Json @{ empty = $false; id = $id; risk = $risk }
  }
  'spec' {
    $out = Invoke-Agent 'spec_writer' $Vault "Tarea: $($s.task)" 'Read,Write,Edit,Glob,Grep,Bash(git add:*),Bash(git commit:*),Bash(git status:*)' @()
    if ($out -match '(?m)^SPEC:\s*(.+)$') { Set-Prop $s spec $Matches[1].Trim(); Save-State $s; Out-Json @{ blocked = $false; spec = $s.spec } }
    else { Out-Json @{ blocked = $true } }
  }
  'build' {
    $wt = Join-Path (Join-Path $Root $Cfg.Work) $s.id
    if ($s.round -eq 0) { git -C $Target worktree add $wt -b "factory/$($s.id)" $Cfg.BaseBranch | Out-Null; Set-Prop $s worktree $wt }
    $fb = Join-Path $LogDir "$($s.id)-feedback.txt"
    $extra = "Spec: $(Join-Path $Vault $s.spec)`nTests: $($Cfg.TestCmd)`nTarea: $($s.id)"
    if (Test-Path $fb) { $extra += "`nFallos del reviewer a corregir:`n" + (Get-Content $fb -Raw) }
    $out = Invoke-Agent 'builder' $s.worktree $extra 'Read,Write,Edit,Glob,Grep,Bash(git add:*),Bash(git commit:*),Bash(git status:*),Bash(git diff:*),Bash(npm:*),Bash(node:*)' @($Vault)
    $s.round++; Save-State $s
    Out-Json @{ ready = ($out -match '(?m)^RESULTADO:\s*LISTO'); round = $s.round }
  }
  'review' {
    $extra = "Spec: $(Join-Path $Vault $s.spec)`nBase: $($Cfg.BaseBranch)"
    $out = Invoke-Agent 'reviewer' $s.worktree $extra 'Read,Glob,Grep,Bash(git diff:*),Bash(git log:*),Bash(git status:*)' @($Vault)
    $ok = $out -match '(?m)^VEREDICTO:\s*OK'
    $risk = if ($out -match '(?m)^RIESGO:\s*alto') { 'alto' } else { 'bajo' }
    $fb = Join-Path $LogDir "$($s.id)-feedback.txt"
    if ($ok) { Remove-Item $fb -ErrorAction SilentlyContinue } else { Set-Content $fb $out -Encoding utf8 }
    Set-Prop $s reviewRisk $risk; Save-State $s
    Out-Json @{ ok = $ok; risk = $risk; round = $s.round; exhausted = (-not $ok -and $s.round -ge $Cfg.MaxRounds) }
  }
  'gate' {
    $tl = Join-Path $LogDir "$($s.id)-tests.log"
    $proc = Start-Process cmd -ArgumentList '/c', "$($Cfg.TestCmd) > `"$tl`" 2>&1" -WorkingDirectory $s.worktree -Wait -PassThru -WindowStyle Hidden
    $code = $proc.ExitCode
    if ($code -ne 0) { Set-Content (Join-Path $LogDir "$($s.id)-feedback.txt") ("Los tests fallan:`n" + ((Get-Content $tl -Tail 40) -join "`n")) -Encoding utf8 }
    Out-Json @{ passed = ($code -eq 0); exhausted = ($code -ne 0 -and $s.round -ge $Cfg.MaxRounds) }
  }
  'block' {
    $date = Get-Date -Format 'yyyy-MM-dd'
    $note = Join-Path $Vault "revisar\$date-$($s.id)-bloqueada.md"
    Set-Content $note "# Tarea $($s.id) bloqueada`n`nAgotadas $($Cfg.MaxRounds) vueltas o spec ambigua. Ver engine/logs/ y la rama factory/$($s.id).`n" -Encoding utf8
    Add-Content (Join-Path $Vault 'log.md') "- $date · factory $($s.id) · BLOQUEADA (ver revisar/)" -Encoding utf8
    Remove-Item $StateFile -ErrorAction SilentlyContinue
    Out-Json @{ blocked = $true }
  }
  'finish' {
    $risk = if ($s.declaredRisk -eq 'alto' -or $s.reviewRisk -eq 'alto') { 'alto' } else { 'bajo' }
    $date = Get-Date -Format 'yyyy-MM-dd'
    $resultado = 'merge'
    if ($risk -eq 'bajo') {
      git -C $Target merge --no-ff "factory/$($s.id)" -m "factory: $($s.id)" | Out-Null
      git -C $Target worktree remove $s.worktree --force
    } else {
      $resultado = 'pr-pendiente'   # rama factory/<id> queda para revisión humana (gh pr create al tener remoto)
    }
    Move-Item $s.task (Join-Path $Vault '03_Arquitectura_y_Codigo\tasks\done') -Force
    $entry = "`n#### [$date] - $($s.id)`n- Spec: [[$([IO.Path]::GetFileNameWithoutExtension($s.spec))]] · Rama: factory/$($s.id) · Revisión: OK en $($s.round) vuelta(s) · Riesgo: $risk → $resultado`n"
    Add-Content (Join-Path $Vault '03_Arquitectura_y_Codigo\BITACORA.md') $entry -Encoding utf8
    Add-Content (Join-Path $Vault 'log.md') "- $date · factory $($s.id) · $resultado" -Encoding utf8
    Remove-Item $StateFile -ErrorAction SilentlyContinue
    Out-Json @{ done = $true; risk = $risk; result = $resultado }
  }
}
