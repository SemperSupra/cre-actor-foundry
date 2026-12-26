$ErrorActionPreference='Stop'
Import-Module "$PSScriptRoot/LocalLease.psm1"
$p=[guid]::NewGuid().ToString('N')
$s=ConvertTo-SecureString 'synthetic-only' -AsPlainText -Force
function Expect($result,$status) {
 if ($result.Status -ne $status -or ($result|ConvertTo-Json) -match 'synthetic-only') {throw $status}
 "PASS $status"
}
try {
 Expect (Invoke-LocalLease Status $p model-api) MISSING
 Expect (Invoke-LocalLease Enroll $p model-api -Secret $s) ENROLLED
 Expect (Invoke-LocalLease Status $p model-api) CURRENT
 Expect (Invoke-LocalLease Status $p service-api) MISSING
 Expect (Invoke-LocalLease Status $p work-sso) DELEGATED
 $denied=$false
 try {Invoke-LocalLease Enroll $p work-sso -Secret $s} catch {$denied=$true}
 if (!$denied) {throw 'sso'}
 Expect (Invoke-LocalLease Enroll $p model-api -Secret $s -Seconds 1) ENROLLED
 Start-Sleep -Seconds 2
 Expect (Invoke-LocalLease Status $p model-api) EXPIRED
 $file=Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) "LocalLease-v1/lease-$p.model-api"
 [IO.File]::WriteAllBytes($file,[byte[]](1,2,3))
 Expect (Invoke-LocalLease Status $p model-api) UNAVAILABLE
} finally {
 $s.Dispose()
 Expect (Invoke-LocalLease Forget $p model-api) REMOVED
}
Expect (Invoke-LocalLease Status $p model-api) MISSING
