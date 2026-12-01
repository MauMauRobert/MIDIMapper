# Gera dist\MIDIMapper.exe
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not (Test-Path .venv)) {
    python -m venv .venv
    .\.venv\Scripts\python -m pip install --upgrade pip
    .\.venv\Scripts\pip install -r requirements.txt pyinstaller
}

New-Item -ItemType Directory -Force assets | Out-Null
.\.venv\Scripts\python -m midimapper.icon assets\icon.ico

.\.venv\Scripts\pyinstaller --noconfirm --clean --onefile --windowed `
    --name MIDIMapper `
    --icon assets\icon.ico `
    --add-data "midimapper\web;web" `
    --hidden-import mido.backends.rtmidi `
    --hidden-import pystray._win32 `
    --hidden-import pycaw.pycaw `
    --hidden-import obsws_python `
    run.pyw

Write-Host "`nPronto: dist\MIDIMapper.exe"
