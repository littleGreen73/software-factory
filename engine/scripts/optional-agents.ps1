# Contratos de asesores: JSON estricto, sin aplicar las propuestas al proyecto.
$OptionalAgentNames = @('triaje', 'documentation', 'release_manager', 'knowledge_curator')
function Test-OptionalAgentContract($Name, $Text) {
    try { $o = ConvertFrom-Json -InputObject $Text -ErrorAction Stop }
    catch { return $false }
    if ($null -eq $o -or $o -isnot [pscustomobject]) { return $false }
    $fields = switch ($Name) {
        'triaje' { @('tier', 'motivo', 'evidencias', 'dudas') }
        'documentation' { @('audiencia', 'documentos', 'dudas') }
        'release_manager' { @('version', 'tipo', 'notas', 'bloqueos') }
        'knowledge_curator' { @('lecciones', 'propuestas', 'dudas') }
        default { return $false }
    }
    if (@($o.PSObject.Properties).Count -ne $fields.Count) { return $false }
    foreach ($f in $fields) { if (-not $o.PSObject.Properties[$f]) { return $false } }
    $arrays = switch ($Name) {
        'triaje' { @('evidencias', 'dudas') }
        'documentation' { @('documentos', 'dudas') }
        'release_manager' { @('notas', 'bloqueos') }
        'knowledge_curator' { @('lecciones', 'propuestas', 'dudas') }
    }
    foreach ($f in $arrays) {
        if ($o.$f -isnot [array]) { return $false }
        foreach ($item in $o.$f) { if ($item -isnot [string] -or -not $item.Trim()) { return $false } }
    }
    switch ($Name) {
        'triaje' {
            return (($o.tier -is [int] -or $o.tier -is [long]) -and $o.tier -ge 0 -and $o.tier -le 3 -and
                $o.motivo -is [string] -and [bool]$o.motivo.Trim() -and $o.evidencias.Count -gt 0)
        }
        'documentation' { return ($o.audiencia -is [string] -and $o.audiencia -cin @('interna', 'externa', 'ambas') -and $o.documentos.Count -gt 0) }
        'release_manager' {
            $semver = '^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)'
            return ($o.version -is [string] -and $o.tipo -is [string] -and $o.notas.Count -gt 0 -and
                (($o.tipo -ceq 'estable' -and $o.bloqueos.Count -eq 0 -and $o.version -cmatch "$semver$") -or
                 ($o.tipo -ceq 'rc' -and $o.version -cmatch "$semver-rc\.(0|[1-9]\d*)$")))
        }
        'knowledge_curator' { return ($o.lecciones.Count -gt 0 -or $o.dudas.Count -gt 0) }
    }
}
