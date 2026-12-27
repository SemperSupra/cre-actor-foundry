#requires -Version 5.1
[CmdletBinding()]
param([switch]$SelfTest)
$ErrorActionPreference='Stop'
$steps=@('browser','gateway','resource_list','launch','desktop')
function Get-StageReceipt([object[]]$Events) {
    $previous=-1L
    $i=0
    $times=@()
    foreach ($event in $Events) {
        if ($i -ge $steps.Count -or $event.Stage -cne $steps[$i] -or
            ($event.Ms -isnot [long] -and $event.Ms -isnot [int]) -or
            $event.Ms -le $previous -or $event.Code -cnotin @('ok','timeout','error','unknown')) { throw 'Invalid observation' }
        $times+=($event.Ms-[Math]::Max(0L,$previous))
        $previous=$event.Ms
        if ($event.Code -cne 'ok') {
            if ($i+1 -ne $Events.Count) {throw 'Unexpected continuation'}
            return [pscustomobject]@{Stage=$steps[$i];Outcome=$event.Code;IntervalsMs=$times}
        }
        $i++
    }
    if ($i -ne $steps.Count) {throw 'Incomplete observations'}
    [pscustomobject]@{Stage='desktop';Outcome='observed_only';IntervalsMs=$times}
}
if ($SelfTest) {
    $events=@()
    for ($i=0;$i -lt 5;$i++) {
        foreach ($code in 'timeout','error','unknown') {
            $end=@{Stage=$steps[$i];Code=$code;Ms=100*($i+1)}
            $r=Get-StageReceipt ($events+@($end))
            if ($r.Stage -ne $steps[$i] -or $r.Outcome -ne $code -or $r.IntervalsMs[-1] -ne 100) {throw 'classification'}
        }
        $events+=@{Stage=$steps[$i];Ms=100*($i+1);Code='ok'}
    }
    if ((Get-StageReceipt $events).Outcome -ne 'observed_only') {throw 'complete'}
    foreach ($bad in @(@{Stage='gateway';Ms=100;Code='ok'},@{Stage='browser';Ms=100;Code='timeout'},@{Stage='browser';Ms=0;Code='invalid'},@{Stage='browser';Ms=-1;Code='ok'})) {
        $rejected=$false
        try { $null=Get-StageReceipt (@($bad)+$events) } catch { $rejected=$true }
        if (!$rejected) {throw 'invalid accepted'}
    }
    'PASS 15 stop paths, 4 malformed paths, 1 complete observation'
    exit 0
}
$clock=[Diagnostics.Stopwatch]::StartNew()
$events=@()
foreach ($step in $steps) {
    $code=Read-Host "Observed $step result (ok/timeout/error/unknown only)"
    if ($code -cnotin @('ok','timeout','error','unknown')) {$code='unknown'}
    $events+=@{Stage=$step;Ms=$clock.ElapsedMilliseconds;Code=$code}
    if ($code -cne 'ok') {break}
}
Get-StageReceipt $events | ConvertTo-Json -Compress
