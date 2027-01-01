[CmdletBinding()]
param([string]$RepoPath = $PSScriptRoot)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$wsl = Get-Command wsl.exe -ErrorAction SilentlyContinue
if (-not $wsl) {
    throw 'WSL is not installed. ClipOps Windows mode uses WSL2; install Ubuntu first with: wsl --install -d Ubuntu'
}
$scriptPath = Join-Path $RepoPath 'tools/install-local-ai-wsl.sh'
$linuxPath = (& wsl.exe wslpath -a $scriptPath | Out-String).Trim()
if (-not $linuxPath -or $LASTEXITCODE -ne 0) {
    throw 'Could not map the WSL model installer into the default Linux distribution.'
}
$escaped = $linuxPath.Replace("'", "'\''")
Write-Host 'Installing the local Qwen model inside WSL so ClipOps can reach it on Linux loopback.'
& wsl.exe --exec bash -lc "bash '$escaped'"
if ($LASTEXITCODE -ne 0) {
    throw "WSL local AI installer exited with code $LASTEXITCODE."
}
