# Synthetic only. No desktop calls or user state.
$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
. (Join-Path $PSScriptRoot 'Read-Transition.ps1')
Add-Type -Path (Join-Path $PSScriptRoot '../pixel/PixelGate.cs')
$observer = [pscustomobject]@{Values=@($true,$true,$false);Stable=$true}
$observer | Add-Member ScriptMethod Check {}
$observer | Add-Member ScriptMethod At {param($p,$t) return $this.Values[$p]}
$observer | Add-Member ScriptMethod Still {param($p) return $this.Stable}
$clock=[pscustomobject]@{ElapsedMilliseconds=0}
$marks=0..2 | ForEach-Object {[pscustomobject]@{Point=$_;Tile=$_}}
foreach ($case in 'normal','moved','timeout','lost','mixed','partial','lost-anchor','lost-target','after-only','late-generation') {
    $gate=[PixelTrial.Gate]::new()
    $issued=0
    for ($i=0;$i -lt 12;$i++) {
        $clock.ElapsedMilliseconds=220*$i
        $gen=1
        $observer.Stable=$case -ne 'moved'
        $observer.Values=@($true,$true,$false)
        if ($case -eq 'mixed') {$observer.Values=@($true,$true,$true)}
        if ($i -eq 1) {
            if ($case -eq 'lost-anchor') {$observer.Values[0]=$false}
            if ($case -eq 'lost-target') {$observer.Values[1]=$false}
            if ($case -eq 'after-only') {$observer.Values=@($false,$false,$true)}
            if ($case -eq 'late-generation') {$gen=2}
        }
        if ($i -ge 5) {
            if ($case -eq 'lost') {$gen=2}
            if ($case -eq 'normal') {$observer.Values=@($false,$false,$true)}
            if ($case -eq 'partial') {$observer.Values=@($true,$false,$true)}
        }
        $r=Read-Transition $observer $gate $marks[0] $marks[1] $marks[2] $clock $gen ($issued -gt 0)
        if ($r -eq 'ISSUE_ONCE') {$issued++}
        if ($r -in 'REACQUIRE','UNKNOWN_NO_REPLAY','EFFECT_OBSERVED') {break}
    }
    $final=$gate.End()
    if ($case -in 'moved','mixed','lost-anchor','lost-target','after-only','late-generation') {
        if ($r -ne 'REACQUIRE' -or $issued -ne 0) {throw $case}
    } elseif ($case -eq 'normal') {
        if ($final -ne 'EFFECT_OBSERVED' -or $issued -ne 1) {throw $case}
    } elseif ($final -ne 'UNKNOWN_NO_REPLAY' -or $issued -ne 1) {throw $case}
    Write-Output "PASS $case $final proposals=$issued"
}
