# Windows launcher for ClipOps Studio. Prefers native Python 3.11+ and FFmpeg when
# installed locally, and falls back to WSL2 Ubuntu. Never exposes a public server or
# uses paid APIs.
$ErrorActionPreference = 'Stop'

$project = (Resolve-Path $PSScriptRoot).Path
$port = if ($env:CLIPOPS_PORT) { [int]$env:CLIPOPS_PORT } else { 8765 }
$workspace = if ($env:CLIPOPS_PROJECT_DIR) {
    $env:CLIPOPS_PROJECT_DIR
} else {
    Join-Path $env:LOCALAPPDATA 'ClipOps\Workspace'
}

# 1) Prefer native Windows runtime when Python 3.11+ and FFmpeg are available.
$venvPython = Join-Path $project '.venv\Scripts\python.exe'
$nativePython = $null
if (Test-Path $venvPython) {
    $nativePython = $venvPython
} else {
    $pyCmd = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($pyCmd -and $pyCmd.Source -notlike '*WindowsApps*') {
        $nativePython = $pyCmd.Source
    }
}

$ffmpegExe = $null
$ffmpegCmd = Get-Command ffmpeg.exe -ErrorAction SilentlyContinue
if ($ffmpegCmd) {
    $ffmpegExe = $ffmpegCmd.Source
} else {
    $localFfmpeg = Get-ChildItem (Join-Path $env:LOCALAPPDATA 'ClipOpsTools\ffmpeg-package') `
        -Filter 'ffmpeg.exe' -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($localFfmpeg) {
        $ffmpegExe = $localFfmpeg.FullName
        $env:PATH = "$($localFfmpeg.DirectoryName);$env:PATH"
    }
}

if ($nativePython -and $ffmpegExe) {
    if (-not (Test-Path $venvPython)) {
        Write-Host 'Creating local ClipOps virtual environment (.venv)...'
        & $nativePython -m venv (Join-Path $project '.venv')
        if ($LASTEXITCODE -ne 0) { throw 'Failed to create .venv.' }
        $nativePython = $venvPython
        $reqFile = Join-Path $project 'requirements-pilot.txt'
        if (Test-Path $reqFile) {
            & $nativePython -m pip install -r $reqFile
            if ($LASTEXITCODE -ne 0) { throw 'Failed to install ClipOps Python requirements.' }
        }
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
    throw 'Install native Python 3.11+ and FFmpeg (winget install Python.Python.3.11 Gyan.FFmpeg), or install WSL2 Ubuntu using wsl --install -d Ubuntu.'
}
$linuxPath = (& wsl.exe wslpath -a $project | Out-String).Trim()
if (-not $linuxPath -or $LASTEXITCODE -ne 0) {
    throw 'Could not resolve the extracted project folder inside WSL2. Install native Python 3.11+ and FFmpeg or configure WSL2 Ubuntu.'
}
$escaped = $linuxPath.Replace("'", "'\''")
Write-Host "Starting ClipOps locally via WSL2. Open http://127.0.0.1:$port in your Windows browser."
& wsl.exe --exec bash -lc "cd '$escaped' && bash ./START_CLIPOPS_AUTOUPDATE.sh"
if ($LASTEXITCODE -ne 0) {
    throw "ClipOps exited with code $LASTEXITCODE. Check Python, FFmpeg and Ubuntu packages."
}
