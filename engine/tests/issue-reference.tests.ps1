. (Join-Path (Split-Path $PSScriptRoot) 'scripts\issue-reference.ps1')
$ErrorActionPreference = 'Stop'
if ((Get-TaskIssueReference -Text 'issue: https://github.com/example/project/issues/42') -ne 'example/project#42') { throw 'Exact repository reference lost' }
if ((Get-TaskIssueReference -Text 'issue: https://github.com/example/project/issues/42' -Repository 'example/project') -ne '#42') { throw 'Local reference incorrect' }
if ((Get-TaskIssueReference -Text 'issue: https://github.com/other/project/issues/42' -Repository 'example/project') -ne 'other/project#42') { throw 'Foreign issue would close wrong number' }
if ($null -ne (Get-TaskIssueReference -Text 'id: T-42')) { throw 'Unlinked task must not close an issue' }
foreach ($url in @('https://github.com/example/project/pull/42', 'https://example.invalid/issues/42', 'https://github.com/example/project/issues/0')) {
    $failed = $false
    try { Get-TaskIssueReference -Text "issue: $url" | Out-Null } catch { $failed = $true }
    if (-not $failed) { throw 'Invalid issue accepted' }
}
Write-Output 'Issue references: all checks passed, no remote operations'
