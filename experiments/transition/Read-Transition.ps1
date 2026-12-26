function Read-Transition {
    param($View,$Gate,$Anchor,$Target,$Post,$Clock,[long]$Generation,[bool]$Sent)
    $View.Check()
    $ctx=$View.At($Anchor.Point,$Anchor.Tile)
    $hit=$View.At($Target.Point,$Target.Tile)
    $done=$View.At($Post.Point,$Post.Tile)
    $View.Check()
    if (-not $Sent -and (-not $ctx -or -not $hit -or $done -or -not $View.Still($Target.Point))) {return 'REACQUIRE'}
    return $Gate.Observe($Generation,$Clock.ElapsedMilliseconds,$true,$ctx,$hit,($done -and -not $ctx))
}
