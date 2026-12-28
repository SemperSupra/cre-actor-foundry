# Synthetic read-only Word probe, Windows PowerShell 5.1. No installation or activation.
[CmdletBinding()]
param([switch]$SelfTest,[switch]$DisposableLicensedHost)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
function Test-Grid($Table, [int]$Rows) {
    if ($Table.Rows.Count -ne $Rows -or $Table.Columns.Count -ne 2) { return $false }
    for ($i=1; $i -le $Rows; $i++) {
        for ($j=1; $j -le 2; $j++) {
            $value = $Table.Cell($i,$j).Range.Text
            if ($value -cne (('Cell{0:D2}' -f (2*($i-1)+$j-1)) + "`r`a")) { return $false }
        }
    }
    return $true
}
if ($SelfTest) {
    $mock = [pscustomobject]@{Rows=@(1,2,3); Columns=@(1,2); Bad=$false}
    $mock | Add-Member ScriptMethod Cell {
        param($i,$j)
        $v = @('Cell00','Cell01','Cell02','Cell03','Cell04','Cell05')[2*($i-1)+$j-1]
        if ($this.Bad -and $i -eq 3 -and $j -eq 2) { $v='Cell00' }
        [pscustomobject]@{Range=[pscustomobject]@{Text=$v+"`r`a"}}
    }
    if (!(Test-Grid $mock 3) -or (Test-Grid $mock 1)) { throw 'shape' }
    $mock.Bad=$true
    if (Test-Grid $mock 3) { throw 'value' }
    'PASS mock only, no Word opened'
    exit 0
}
if (!$DisposableLicensedHost) { throw 'Require approved offline disposable host with licensed Word' }
if (Get-Process -Name WINWORD -ErrorAction SilentlyContinue) { throw 'Existing Word session' }
$hashes = @{
    'r1t0.doc' = '0000000000000000000000000000000000000000000000000000000000000000'
    'r1t1.doc' = '0000000000000000000000000000000000000000000000000000000000000000'
    'r1t2.doc' = '0000000000000000000000000000000000000000000000000000000000000000'
    'r3t0.doc' = '0000000000000000000000000000000000000000000000000000000000000000'
    'r3t1.doc' = '0000000000000000000000000000000000000000000000000000000000000000'
    'r3t2.doc' = '0000000000000000000000000000000000000000000000000000000000000000'
}
function Confirm-Corpus {
    foreach ($name in $hashes.Keys) {
        $path = Join-Path $PSScriptRoot $name
        if ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -ne $hashes[$name]) { throw 'Fixture mismatch' }
    }
}
Confirm-Corpus
$results = @()
$word = New-Object -ComObject Word.Application
try {
    $word.AutomationSecurity = 3
    $oldLinks = $word.Options.UpdateLinksAtOpen
    $word.Options.UpdateLinksAtOpen = $false
    $word.DisplayAlerts = 0
    $word.Visible = $false
    $version = $word.Version
    $build = $word.Build
    foreach ($name in ($hashes.Keys | Sort-Object)) {
        $doc = $word.Documents.Open((Join-Path $PSScriptRoot $name),$false,$true,$false)
        try {
            $ok = $doc.ReadOnly -and ($doc.Tables.Count -eq 1) -and (Test-Grid ($doc.Tables.Item(1)) ([int]$name.Substring(1,1)))
            $results += [pscustomobject]@{file=$name;sha256=$hashes[$name];tables=$doc.Tables.Count;cellsMatch=$ok}
        } finally { $doc.Close(0) }
    }
} finally {
    if (Get-Variable -Name oldLinks -ErrorAction SilentlyContinue) { $word.Options.UpdateLinksAtOpen = $oldLinks }
    $word.Quit(0)
    [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($word)
}
Confirm-Corpus
[pscustomobject]@{scope='readback-only';version=$version;build=$build;results=$results} | ConvertTo-Json -Depth 5
if (@($results | Where-Object { !$_.cellsMatch }).Count) { exit 2 }
