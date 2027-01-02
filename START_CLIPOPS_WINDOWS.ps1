# Windows launcher for ClipOps Studio. Prefers native Python 3.11+ and FFmpeg/FFprobe
# when installed locally, and falls back to WSL2 Ubuntu. Never exposes a public server
# or uses paid APIs.
$ErrorActionPreference = 'Stop'

$project = (Resolve-Path $PSScriptRoot).Path
$port = 8765
if ($env:CLIPOPS_PORT) {
    $parsedPort = 0
    if (-not [int]::TryParse($env:CLIPOPS_PORT, [ref]$parsedPort) -or $parsedPort -lt 1 -or $parsedPort -gt 65535) {
        throw "Invalid CLIPOPS_PORT '$($env:CLIPOPS_PORT)'. Use an integer between 1 and 65535."
    }
    $port = $parsedPort
}
if (-not $env:LOCALAPPDATA) {
    throw 'LOCALAPPDATA is not set. Set CLIPOPS_PROJECT_DIR explicitly.'
}
$workspace = if ($env:CLIPOPS_PROJECT_DIR) {
    $env:CLIPOPS_PROJECT_DIR
} else {
    Join-Path $env:LOCALAPPDATA 'ClipOps\Workspace'
}

function Test-Python311 {
    param([string]$Candidate)
    if (-not $Candidate -or -not (Test-Path $Candidate)) { return $false }
    try {
        & $Candidate -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" 2>$null
        return $LASTEXITCODE -eq 0
    } catch {
        return $false
    }
}

# 1) Prefer native Windows runtime when Python 3.11+, FFmpeg and FFprobe are available.
$venvPython = Join-Path $project '.venv\Scripts\python.exe'
$nativePython = $null
if (Test-Python311 $venvPython) {
    $nativePython = $venvPython
} else {
    $pyCmd = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($pyCmd -and $pyCmd.Source -notlike '*WindowsApps*' -and (Test-Python311 $pyCmd.Source)) {
        $nativePython = $pyCmd.Source
    }
}

$ffmpegExe = $null
$ffprobeExe = $null
$ffmpegCmd = Get-Command ffmpeg.exe -ErrorAction SilentlyContinue
$ffprobeCmd = Get-Command ffprobe.exe -ErrorAction SilentlyContinue
if ($ffmpegCmd -and $ffprobeCmd) {
    $ffmpegExe = $ffmpegCmd.Source
    $ffprobeExe = $ffprobeCmd.Source
} else {
    $localFfmpeg = Get-ChildItem (Join-Path $env:LOCALAPPDATA 'ClipOpsTools\ffmpeg-package') `
        -Filter 'ffmpeg.exe' -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($localFfmpeg) {
        $probeCandidate = Join-Path $localFfmpeg.DirectoryName 'ffprobe.exe'
        if (Test-Path $probeCandidate) {
            $ffmpegExe = $localFfmpeg.FullName
            $ffprobeExe = $probeCandidate
            $env:PATH = "$($localFfmpeg.DirectoryName);$env:PATH"
        }
    }
}

if ($nativePython -and $ffmpegExe -and $ffprobeExe) {
    if (-not (Test-Python311 $venvPython)) {
        Write-Host 'Creating local ClipOps virtual environment (.venv)...'
        & $nativePython -m venv (Join-Path $project '.venv')
        if ($LASTEXITCODE -ne 0) { throw 'Failed to create .venv.' }
        $nativePython = $venvPython
    }
    $reqFile = Join-Path $project 'requirements-pilot.txt'
    & $nativePython -c "import PIL" 2>$null
    if ($LASTEXITCODE -ne 0 -and (Test-Path $reqFile)) {
        Write-Host 'Installing ClipOps Python dependencies...'
        & $nativePython -m pip install --disable-pip-version-check -r $reqFile
        if ($LASTEXITCODE -ne 0) { throw 'Failed to install ClipOps Python requirements.' }
    }
    New-Item -ItemType Directory -Path $workspace -Force | Out-Null
    $env:PYTHONUTF8 = '1'
    Write-Host "Starting ClipOps Studio natively on http://127.0.0.1:$port"
    & $nativePython (Join-Path $project 'studio.py') --root $workspace --port $port --open
    if ($LASTEXITCODE -ne 0) {
        throw "ClipOps exited with code $LASTEXITCODE. Run Health check or inspect local logs."
    }
    exit 0
}

# 2) Fallback: WSL2 Ubuntu pilot launcher.
if (-not (Get-Command wsl.exe -ErrorAction SilentlyContinue)) {
    throw 'Install native Python 3.11+ and FFmpeg/FFprobe (winget install Python.Python.3.11 Gyan.FFmpeg), or install WSL2 Ubuntu using wsl --install -d Ubuntu.'
}
$linuxPath = (& wsl.exe wslpath -a $project | Out-String).Trim()
if (-not $linuxPath -or $LASTEXITCODE -ne 0) {
    throw 'Could not resolve the extracted project folder inside WSL2. Install native Python 3.11+ and FFmpeg/FFprobe or configure WSL2 Ubuntu.'
}
$escaped = $linuxPath.Replace("'", "'\''")
Write-Host 'Starting ClipOps locally via WSL2. Open http://127.0.0.1:8765 in your Windows browser.'
& wsl.exe --exec bash -lc "cd '$escaped' && bash ./START_CLIPOPS_AUTOUPDATE.sh"
if ($LASTEXITCODE -ne 0) {
    throw "ClipOps exited with code $LASTEXITCODE. Check Python, FFmpeg and Ubuntu packages."
}
