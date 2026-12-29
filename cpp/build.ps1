# Builds cpp\build\seek.exe with MSVC, finding Visual Studio's own CMake and Ninja.
$ErrorActionPreference = 'Stop'
$vs = & "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe" -latest -products * -property installationPath
$cmd = "call `"$vs\VC\Auxiliary\Build\vcvars64.bat`" >nul && " +
    "cmake -S `"$PSScriptRoot`" -B `"$PSScriptRoot\build`" -G Ninja -DCMAKE_BUILD_TYPE=Release && " +
    "cmake --build `"$PSScriptRoot\build`""
cmd /c $cmd
exit $LASTEXITCODE
