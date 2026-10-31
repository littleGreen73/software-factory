# Review integrity and diff_matches_claims: local Git fixtures, no AI calls.
param([string]$TempRoot = $env:TEMP)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'helpers.ps1')

function Run-Mutation($d, $body, $agent = 'REVIEWER') {
    $hook = Join-Path $d 'mutation.ps1'
    Set-Content $hook ("param(`$wt)`n" + $body) -Encoding UTF8
    $key = "FACTORY_AGENT_STUB_HOOK_$agent"
    [Environment]::SetEnvironmentVariable($key, $hook)
    try { Run-Stage $d 'review' }
    finally { [Environment]::SetEnvironmentVariable($key, $null) }
}

Write-Host 'Review: preserves pre-existing staged, unstaged, untracked and ignored files'
$d = New-Case 'integrity-dirty' 'src\ok.js' 'export const a = 1;'
$wt = Join-Path $d 'work\T-9'
Set-Content (Join-Path $wt 'a.txt') 'staged'
git -C $wt add a.txt
Set-Content (Join-Path $wt 'a.txt') 'unstaged'
Set-Content (Join-Path $wt 'personal.txt') 'personal'
Set-Content (Join-Path $wt '.gitignore') 'local.txt'
Set-Content (Join-Path $wt 'local.txt') 'ignored'
$before = git -C $wt status --porcelain=v1 --untracked-files=all | Out-String
$index = git -C $wt show ':a.txt' | Out-String
$r = Run-Mutation $d @'
Set-Content (Join-Path $wt 'a.txt') 'unauthorized'
Remove-Item (Join-Path $wt 'personal.txt')
Set-Content (Join-Path $wt 'local.txt') 'unauthorized ignored'
Set-Content (Join-Path $wt 'new.txt') 'unauthorized new'
git -C $wt add -A
'@
Check 'review fails and restores' ($r.guard -eq 'revisor-modifico' -and $r.restaurado)
Check 'status restored' ($before -eq (git -C $wt status --porcelain=v1 --untracked-files=all | Out-String))
Check 'index restored' ($index -eq (git -C $wt show ':a.txt' | Out-String))
Check 'unstaged restored' ((Get-Content (Join-Path $wt 'a.txt') -Raw).Trim() -eq 'unstaged')
Check 'untracked restored' ((Get-Content (Join-Path $wt 'personal.txt') -Raw).Trim() -eq 'personal')
Check 'ignored restored' ((Get-Content (Join-Path $wt 'local.txt') -Raw).Trim() -eq 'ignored')
Check 'new file removed' (-not (Test-Path (Join-Path $wt 'new.txt')))
Check 'phase blocked' ((Get-Content (Join-Path $d '.factory\state.json') -Raw | ConvertFrom-Json).nextStage -eq 'block')

Write-Host 'Review: commits and branch switches are restored'
$d = New-Case 'integrity-head' 'src\ok.js' 'export const a = 1;'
$wt = Join-Path $d 'work\T-9'
$head = git -C $wt rev-parse HEAD
$r = Run-Mutation $d @'
git -C $wt checkout -q -b unauthorized
Set-Content (Join-Path $wt 'src\ok.js') 'bad'
git -C $wt add -A
git -C $wt -c user.name=t -c user.email=t@t commit -q -m unauthorized
'@
Check 'commit restored' ($r.restaurado -and (git -C $wt rev-parse HEAD) -eq $head)
Check 'branch restored' ((git -C $wt branch --show-current) -eq 'factory/T-9')

Write-Host 'Verifier is also read-only'
$d = New-Case 'integrity-verifier' 'src\ok.js' 'export const a = 1;'
(Get-Content (Join-Path $d 'factory.psd1') -Raw) -replace 'VerifyFindings = \$false', 'VerifyFindings = $true' | Set-Content (Join-Path $d 'factory.psd1') -Encoding UTF8
$hook = Join-Path $d 'mutation.ps1'
Set-Content $hook 'param($wt); Set-Content (Join-Path $wt "new.txt") "bad"' -Encoding UTF8
$env:FACTORY_AGENT_STUB_HOOK_VERIFIER = $hook
$env:FACTORY_AGENT_STUB_VERIFIER = "H1: REFUTADO | exists`nVERIFICACION: HECHA"
try { $r = Run-Stage $d 'review' "HALLAZGO: blocker | 95 | src/ok.js:1 | missing test | evidence | fix`nVEREDICTO: FALLOS`nRIESGO: bajo" }
finally { Remove-Item Env:\FACTORY_AGENT_STUB_HOOK_VERIFIER, Env:\FACTORY_AGENT_STUB_VERIFIER }
Check 'verifier fails and restores' ($r.guard -eq 'revisor-modifico' -and $r.restaurado -and $r.agente -eq 'verificador')

Write-Host 'Read-only Git commands do not fail review'
$d = New-Case 'integrity-readonly' 'src\ok.js' 'export const a = 1;'
$r = Run-Mutation $d @'
git -C $wt status --porcelain
git -C $wt diff main...HEAD
'@
Check 'read-only review accepted' ($r.ok -and -not $r.guard)

$d = New-Case 'integrity-exception' 'src\ok.js' 'export const a = 1;'
$r = Run-Mutation $d @'
Set-Content (Join-Path $wt 'new.txt') 'bad'
throw 'Agent failed after writing'
'@
Check 'mutation restored even when agent throws' ($r.guard -eq 'revisor-modifico' -and $r.restaurado)

$d = New-Case 'integrity-file-directory' 'src\ok.js' 'export const a = 1;'
$r = Run-Mutation $d @'
Remove-Item (Join-Path $wt 'a.txt')
New-Item -ItemType Directory (Join-Path $wt 'a.txt') | Out-Null
Set-Content (Join-Path $wt 'a.txt\new.txt') 'bad'
'@
Check 'file replaced with directory is restored' ($r.restaurado -and (Test-Path (Join-Path $d 'work\T-9\a.txt') -PathType Leaf))

Write-Host 'Claims: exact, missing, extra, absent, corrected and exhausted'
$d = New-Case 'claims' 'src\ok.js' 'export const a = 1;'
$r = Run-Stage $d 'build' "FICHEROS: .\src\ok.js`nRESULTADO: LISTO"
Check 'matching normalized list accepted' ($r.ready -and $r.claims -eq 'coincide')
$d = New-Case 'claims-missing' 'src\ok.js' 'export const a = 1;'
$r = Run-Stage $d 'build' "FICHEROS: nonexistent.js`nRESULTADO: LISTO"
Check 'wrong claims rejected' (-not $r.ready -and $r.claims -eq 'no-coincide')
$st = Get-Content (Join-Path $d '.factory\state.json') -Raw | ConvertFrom-Json
Check 'both differences recorded' ($st.claims.faltan -contains 'nonexistent.js' -and $st.claims.sobran -contains 'src/ok.js')
Check 'feedback explicit' ((Get-Content (Join-Path $d '.factory\logs\T-9-feedback.txt') -Raw) -match 'diff_matches_claims')
$r = Run-Stage $d 'build' "FICHEROS: src/ok.js`nRESULTADO: LISTO"
Check 'corrected claims accepted' ($r.ready)
$d = New-Case 'claims-absent' 'src\ok.js' 'export const a = 1;'
$r = Run-Stage $d 'build' 'RESULTADO: LISTO'
Check 'absent claims rejected' (-not $r.ready -and $r.claims -eq 'sin-declaracion')
$r = Run-Stage $d 'build' "FICHEROS: ninguno`nRESULTADO: LISTO"
Check 'exhausted claims block' ($r.exhausted -and -not $r.ready)

$d = New-Case 'claims-dirty' 'src\ok.js' 'export const a = 1;'
Set-Content (Join-Path $d 'work\T-9\src\ok.js') 'uncommitted'
$r = Run-Stage $d 'build' "FICHEROS: src/ok.js`nRESULTADO: LISTO"
Check 'uncommitted changes rejected even with exact claims' (-not $r.ready)

$d = New-Case 'claims-rename' 'src\ok.js' 'export const a = 1;'
$wt = Join-Path $d 'work\T-9'
git -C $wt mv a.txt renamed.txt
git -C $wt -c user.name=t -c user.email=t@t commit -q -m rename
$r = Run-Stage $d 'build' "FICHEROS: src/ok.js, a.txt, renamed.txt`nRESULTADO: LISTO"
Check 'renames declare both source and destination' ($r.ready)

if ($fail) { Write-Host "$fail checks failed"; exit 1 }
Write-Host 'Todo OK'
