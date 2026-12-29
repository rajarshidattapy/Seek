# Builds blood\build\seek.exe. Clang 16 or newer has to be on PATH, or named by BLOOD_CC.
$ErrorActionPreference = 'Stop'
$blood = if (Get-Command blood -ErrorAction SilentlyContinue) { 'blood' } else { "$env:LOCALAPPDATA\Programs\Blood\bin\blood.exe" }
Push-Location $PSScriptRoot
try {
    New-Item -ItemType Directory -Force build | Out-Null
    & $blood build seek.main -o build\seek.exe
    exit $LASTEXITCODE
} finally { Pop-Location }
