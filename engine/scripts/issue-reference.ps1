function Get-TaskIssueReference {
    param([string]$Text, [string]$Repository = '')
    if ($Text -notmatch '(?m)^issue:\s*(\S+)\s*$') { return $null }
    $url = $Matches[1]
    if ($url -notmatch '^https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)/issues/([1-9]\d*)$') {
        throw 'El campo issue debe ser una URL completa de una issue de GitHub; revisa el enlace antes de publicar.'
    }
    $slug = "$($Matches[1])/$($Matches[2])"
    $number = $Matches[3]
    if ($Repository -and $slug -ieq $Repository) { return "#$number" }
    return "$slug#$number"
}
