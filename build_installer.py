"""Build the single-file Windows release asset using Python 3."""
import argparse
import base64
from io import BytesIO
from pathlib import Path
import textwrap
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

SOURCE = Path(__file__).resolve().parent
PAYLOAD_FILES = (
    "Setup.ps1", "app.py", "interface.py", "field_popup.py",
    "artwork.py", "dictation.png", "dictation.ico", "voice-icons.png", "signal-panels.png", "surfaces.png",
    "hardware.py", "model_store.py", "tray.py", "dictation-tray.ico", "Uninstall.ps1", "requirements.txt",
)

POWERSHELL = """
$ErrorActionPreference = 'Stop'
$exitCode = 0
$temp = Join-Path ([IO.Path]::GetTempPath()) ('Dictation-' + [Guid]::NewGuid().ToString('N'))
try {
    $payload = -join ([IO.File]::ReadAllLines($env:DICTATION_SETUP_FILE) |
        Where-Object { $_.StartsWith('::PAYLOAD ') } |
        ForEach-Object { $_.Substring(10) })
    New-Item -ItemType Directory -Path $temp | Out-Null
    $archive = Join-Path $temp 'payload.zip'
    [IO.File]::WriteAllBytes($archive, [Convert]::FromBase64String($payload))
    $package = Join-Path $temp 'package'
    Expand-Archive -LiteralPath $archive -DestinationPath $package
    $setup = [IO.File]::ReadAllText((Join-Path $package 'Setup.ps1'))
    & ([ScriptBlock]::Create($setup)) -SourceDirectory $package
} catch {
    Write-Host $_.Exception.Message -ForegroundColor Red
    $exitCode = 1
} finally {
    if (Test-Path -LiteralPath $temp) {
        Remove-Item -LiteralPath $temp -Recurse -Force -ErrorAction SilentlyContinue
    }
}
exit $exitCode
"""


def build(output):
    payload = BytesIO()
    with ZipFile(payload, "w", compression=ZIP_DEFLATED, compresslevel=9) as archive:
        for name in PAYLOAD_FILES:
            archive.writestr(ZipInfo(name), (SOURCE / name).read_bytes(), ZIP_DEFLATED)
    data = base64.b64encode(payload.getvalue()).decode("ascii")
    command = base64.b64encode(POWERSHELL.encode("utf-16-le")).decode("ascii")
    lines = [
        "@echo off",
        "setlocal DisableDelayedExpansion",
        'set "DICTATION_SETUP_FILE=%~f0"',
        '"%SystemRoot%\\System32\\WindowsPowerShell\\v1.0\\powershell.exe" '
        f"-NoLogo -NoProfile -EncodedCommand {command}",
        "if errorlevel 1 (",
        "    pause",
        "    exit /b 1",
        ")",
        "exit /b 0",
        *("::PAYLOAD " + chunk for chunk in textwrap.wrap(data, 120)),
    ]
    output.write_bytes(("\r\n".join(lines) + "\r\n").encode("ascii"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", nargs="?", type=Path, default=Path("VoiceLine-Setup.cmd"))
    build(parser.parse_args().output)
