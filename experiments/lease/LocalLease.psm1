Set-StrictMode -Version Latest
$ErrorActionPreference='Stop'
if ([Environment]::OSVersion.Platform -ne 'Win32NT') {throw 'Windows required'}
Add-Type -AssemblyName System.Security
function Invoke-LocalLease {
 [CmdletBinding()]
 param([Parameter(Mandatory)][ValidateSet('Enroll','Status','Forget')][string]$Action,
 [Parameter(Mandatory)][ValidatePattern('^[a-zA-Z0-9_-]{1,48}$')][string]$Project,
 [Parameter(Mandatory)][ValidateSet('model-api','service-api','work-sso')][string]$Provider,
 [Security.SecureString]$Secret,[ValidateRange(1,86400)][int]$Seconds=3600)
 $Project=$Project.ToLowerInvariant()
 $Provider=$Provider.ToLowerInvariant()
 if ($Provider -eq 'work-sso') {
   if ($Action -ne 'Status' -or $Secret) {throw 'Managed sign-in only'}
   return [pscustomobject]@{Status='DELEGATED';Provider=$Provider;Project=$Project}
 }
 $dir=Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'LocalLease-v1'
 $name="lease-$Project.$Provider"
 $path=Join-Path $dir $name
 $entropy=[Text.Encoding]::UTF8.GetBytes("v1/$name")
 $status='MISSING'
 $buf=$null
 try {
   if ($Action -eq 'Forget') {
     [IO.File]::Delete($path)
     $status='REMOVED'
   } elseif ($Action -eq 'Enroll') {
     if (!$Secret -or $Secret.Length -gt 8192 -or $Secret.Length -eq 0) {throw 'Invalid key'}
     [void][IO.Directory]::CreateDirectory($dir)
     $expires=[DateTime]::UtcNow.AddSeconds($Seconds).Ticks
     $buf=[byte[]]::new(8+2*$Secret.Length)
     [BitConverter]::GetBytes($expires).CopyTo($buf,0)
     $ptr=[Runtime.InteropServices.Marshal]::SecureStringToBSTR($Secret)
     try {[Runtime.InteropServices.Marshal]::Copy($ptr,$buf,8,$buf.Length-8)}
     finally {[Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr)}
     $sealed=[Security.Cryptography.ProtectedData]::Protect($buf,$entropy,'CurrentUser')
     $tmp=Join-Path $dir ([IO.Path]::GetRandomFileName())
     try {
       [IO.File]::WriteAllBytes($tmp,$sealed)
       if ([IO.File]::Exists($path)) {[IO.File]::Replace($tmp,$path,[System.Management.Automation.Language.NullString]::Value)}
       else {[IO.File]::Move($tmp,$path)}
     } finally {if ([IO.File]::Exists($tmp)) {[IO.File]::Delete($tmp)}}
     $status='ENROLLED'
   } elseif ([IO.File]::Exists($path)) {
     try {
       $buf=[Security.Cryptography.ProtectedData]::Unprotect([IO.File]::ReadAllBytes($path),$entropy,'CurrentUser')
       if ($buf.Length -lt 10) {throw 'Invalid'}
       $status=if ([BitConverter]::ToInt64($buf,0) -gt [DateTime]::UtcNow.Ticks) {'CURRENT'} else {'EXPIRED'}
     } catch {$status='UNAVAILABLE'}
   }
 } finally {if ($null -ne $buf) {[Array]::Clear($buf,0,$buf.Length)}}
 [pscustomobject]@{Status=$status;Provider=$Provider;Project=$Project}
}
Export-ModuleMember -Function Invoke-LocalLease
