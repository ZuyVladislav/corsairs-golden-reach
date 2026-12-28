$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (-not (Test-Path $csc)) {
    throw "Не найден компилятор C# (.NET Framework 4.x): $csc"
}
& $csc /nologo /target:winexe /utf8output /codepage:65001 /optimize+ `
    "/win32icon:$root\Assets\launcher\golden_reach.ico" `
    "/resource:$root\Assets\launcher\launcher_banner.jpg,launcher_banner.jpg" `
    "/resource:$root\Assets\launcher\golden_reach.ico,golden_reach.ico" `
    /r:System.Windows.Forms.dll /r:System.Drawing.dll /r:System.IO.Compression.dll /r:System.IO.Compression.FileSystem.dll `
    "/out:$root\Золотой Предел.exe" `
    "$PSScriptRoot\GoldenReachLauncher.cs" `
    "$PSScriptRoot\GamepadBridge.cs"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Host "[LAUNCHER] Собрано: $root\Золотой Предел.exe"
