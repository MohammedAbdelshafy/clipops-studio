# Install a daily per-user ClipOps Social Intelligence task at 08:00 local time.
[CmdletBinding()]
param([string]$TaskName = 'ClipOps-Daily-Social-Intelligence')
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$python = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw 'ClipOps virtualenv is missing. Set up ClipOps first; this script will not install Python.'
}
$privateRoot = if ($env:CLIPOPS_PRIVATE_ROOT) { $env:CLIPOPS_PRIVATE_ROOT } else { Join-Path $HOME 'ClipOps-private' }
New-Item -ItemType Directory -Force -Path $privateRoot | Out-Null
$logDir = Join-Path $env:LOCALAPPDATA 'ClipOps\Logs'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$runner = Join-Path $PSScriptRoot 'run-social-intel-daily.ps1'
$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument (
    '-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "' + $runner + '" -ProjectRoot "' + $root + '" -PrivateRoot "' + $privateRoot + '"'
) -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger -Daily -At '8:00AM'
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 15)
$principal = New-ScheduledTaskPrincipal -UserId ([System.Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Description 'Read-only local ClipOps social intelligence. No posting or outbound actions.' -Force | Out-Null
Write-Host "Installed '$TaskName' for 08:00 local time."
Write-Host "Private report root: $privateRoot\.clipops-social-intel\reports"
Write-Host 'No platform credentials or publishing permissions are used.'
