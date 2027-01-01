# Install/verify the pinned ClipOps local model through Ollama.
# No API key, hosted endpoint, or public Ollama binding is configured.
[CmdletBinding()]
param(
    [string]$Model = 'qwen3.5:4b',
    [int]$MaxModelSizeGB = 30
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$ollama = (Get-Command ollama -ErrorAction SilentlyContinue).Source
if (-not $ollama) {
    $candidate = Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe'
    if (Test-Path -LiteralPath $candidate -PathType Leaf) { $ollama = $candidate }
}
if (-not $ollama) {
    throw 'Ollama is not installed. Install the official Ollama desktop app, then rerun this script.'
}
$env:OLLAMA_HOST = '127.0.0.1:11434'
function Get-LocalTags {
    try {
        return Invoke-RestMethod -Method Get -Uri 'http://127.0.0.1:11434/api/tags' -TimeoutSec 3
    } catch { return $null }
}
$tags = Get-LocalTags
if (-not $tags) {
    Write-Host 'Starting Ollama on loopback only...'
    $existing = Get-Process -Name 'ollama' -ErrorAction SilentlyContinue
    if (-not $existing) {
        Start-Process -FilePath $ollama -ArgumentList 'serve' -WindowStyle Hidden
    }
    for ($i=0; $i -lt 30; $i++) {
        Start-Sleep -Seconds 2
        $tags = Get-LocalTags
        if ($tags) { break }
    }
}
if (-not $tags) { throw 'Ollama did not become available on 127.0.0.1:11434. Check the Ollama desktop app.' }
$installed = @($tags.models | Where-Object { $_.name -eq $Model -or $_.model -eq $Model } | Select-Object -First 1)
if ($installed.Count -eq 0) {
    Write-Host "Downloading $Model from Ollama..."
    & $ollama pull $Model
    if ($LASTEXITCODE -ne 0) { throw "Ollama pull failed with exit code $LASTEXITCODE." }
    $tags = Get-LocalTags
    $installed = @($tags.models | Where-Object { $_.name -eq $Model -or $_.model -eq $Model } | Select-Object -First 1)
}
if ($installed.Count -eq 0) { throw "Model $Model is not listed after download." }
$size = [int64]$installed[0].size
$maxBytes = [int64]$MaxModelSizeGB * 1GB
if ($size -le 0 -or $size -gt $maxBytes) {
    throw "Installed model size ($size bytes) violates the $MaxModelSizeGB GB cap."
}
$version = 'unknown'
try { $version = (Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/version' -TimeoutSec 3).version } catch {}
Write-Host "Local AI ready: $($installed[0].name) ($([math]::Round($size/1GB,2)) GB), Ollama $version."
Write-Host 'Endpoint: http://127.0.0.1:11434 (loopback only). No source media was uploaded.'
