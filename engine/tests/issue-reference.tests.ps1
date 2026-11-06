. (Join-Path (Split-Path $PSScriptRoot) 'scripts\issue-reference.ps1')
$ErrorActionPreference = 'Stop'

function Check($Name, $Condition) {
    if (-not $Condition) { throw "Failed: $Name" }
}

Check 'qualified reference preserves owner and repository' ((Get-TaskIssueReference -Text 'issue: https://github.com/example/project/issues/42') -eq 'example/project#42')
Check 'reference to the current repository is concise' ((Get-TaskIssueReference -Text 'issue: https://github.com/example/project/issues/42' -Repository 'example/project') -eq '#42')
Check 'foreign issue remains repository-qualified' ((Get-TaskIssueReference -Text 'issue: https://github.com/other/project/issues/42' -Repository 'example/project') -eq 'other/project#42')
Check 'task without issue link has no reference' ($null -eq (Get-TaskIssueReference -Text 'id: T-42'))

function Test-InvalidIssueUrl($Url) {
    $failed = $false
    try { Get-TaskIssueReference -Text "issue: $Url" | Out-Null } catch { $failed = $true }
    return $failed
}
Check 'rejects a GitHub pull URL' (Test-InvalidIssueUrl 'https://github.com/example/project/pull/42')
Check 'rejects a non-GitHub issue URL' (Test-InvalidIssueUrl 'https://example.invalid/issues/42')
Check 'rejects a zero issue number' (Test-InvalidIssueUrl 'https://github.com/example/project/issues/0')
Write-Output 'Issue references: all checks passed, no remote operations'
