[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$ProjectRoot,
    [Parameter(Mandatory=$true)][string]$PrivateRoot
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$python = Join-Path $ProjectRoot '.venv\Scripts\python.exe'
$script = Join-Path $ProjectRoot 'clipops_social_intel.py'
$logDir = Join-Path $env:LOCALAPPDATA 'ClipOps\Logs'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$log = Join-Path $logDir 'social-intel.log'
$ErrorLog = Join-Path $logDir 'social-intel-error.log'
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) { throw 'ClipOps Python environment is missing.' }
if (-not (Test-Path -LiteralPath $script -PathType Leaf)) { throw 'ClipOps social-intel script is missing.' }
& $python $script --root $PrivateRoot *>> $log
if ($LASTEXITCODE -ne 0) {
    "Run failed at $(Get-Date -Format o); exit code $LASTEXITCODE" | Add-Content -LiteralPath $ErrorLog
    exit $LASTEXITCODE
}
