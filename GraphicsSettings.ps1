param(
    [Parameter(Mandatory)]
    [ValidateSet('1', '2', '3', '4', '5')]
    [string] $Preset
)

$ErrorActionPreference = 'Stop'
$game = Join-Path $PSScriptRoot 'Game'
$engine = Join-Path $game 'ENGINE.exe'
$bytes = [Text.Encoding]::GetEncoding(28591)

function Read-Config([string] $path) {
    $content = $bytes.GetString([IO.File]::ReadAllBytes($path))
    $utf8Bom = $bytes.GetString([byte[]] (0xEF, 0xBB, 0xBF))
    if ($content.StartsWith($utf8Bom, [StringComparison]::Ordinal)) {
        return $content.Substring(3)
    }
    return $content
}

function Set-ConfigValues([string] $content, [hashtable] $values, [string] $separator) {
    foreach ($key in $values.Keys) {
        $pattern = '(?mi)^([ \t]*' + [regex]::Escape($key) + $separator + ')[^\r\n]*'
        if ($content -notmatch $pattern) {
            throw "Параметр $key не найден. Настройки не записаны."
        }
        $content = [regex]::Replace($content, $pattern, '${1}' + $values[$key])
    }
    return $content
}

function Write-Configs([string] $engineIni, [string] $wrapperIni, [string] $engineText, [string] $wrapperText) {
    $suffix = '.graphics-' + [guid]::NewGuid().ToString('N')
    $newEngine = $engineIni + $suffix
    $newWrapper = $wrapperIni + $suffix
    $backupEngine = $newEngine + '.bak'
    try {
        [IO.File]::WriteAllBytes($newEngine, $bytes.GetBytes($engineText))
        [IO.File]::WriteAllBytes($newWrapper, $bytes.GetBytes($wrapperText))
        [IO.File]::Replace($newEngine, $engineIni, $backupEngine)
        try {
            [IO.File]::Replace($newWrapper, $wrapperIni, [NullString]::Value)
        } catch {
            [IO.File]::Replace($backupEngine, $engineIni, [NullString]::Value)
            throw
        }
        Remove-Item -LiteralPath $backupEngine -ErrorAction SilentlyContinue
    } finally {
        Remove-Item -LiteralPath $newEngine, $newWrapper -ErrorAction SilentlyContinue
    }
}

$mutex = [Threading.Mutex]::new($false, 'Local\GoldenReachGraphicsSettings')
$locked = $false
try {
    try {
        $locked = $mutex.WaitOne(2000)
    } catch [Threading.AbandonedMutexException] {
        $locked = $true
    }
    if (!$locked) {
        throw 'В другом окне уже записываются настройки графики.'
    }
    if (![IO.File]::Exists($engine)) {
        throw 'Папка Game с установленной игрой не найдена.'
    }
    if (Get-Process -Name ENGINE -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $engine }) {
        throw 'Закройте игру перед сменой настроек графики.'
    }

    if ($Preset -eq '5') {
        $on = Join-Path $game 'dxgi.dll'
        $off = "$on.disabled"
        if ([IO.File]::Exists($on)) {
            [IO.File]::Move($on, $off)
            Write-Host 'ReShade отключен.'
        } else {
            [IO.File]::Move($off, $on)
            Write-Host 'ReShade включен.'
        }
        exit 0
    }

    $wide = $Preset -in '1', '3'
    $fullscreen = $Preset -in '1', '2'
    $width, $height = if ($wide) { 1600, 900 } else { 1280, 720 }
    $mode = $fullscreen.ToString().ToLowerInvariant()
    $attributes = if ($fullscreen) { 'fake' } else { '' }
    $display = if ($fullscreen) { 'полный экран' } else { 'окно' }
    $engineIni = Join-Path $game 'engine.ini'
    $wrapperIni = Join-Path $game 'dgVoodoo.conf'
    $engineText = Set-ConfigValues (Read-Config $engineIni) @{
        WINDOW_WIDTH = $width
        WINDOW_HEIGHT = $height
        WINDOW_MODE = 0
        BPP = 16
    } '[ \t]+'
    $wrapperText = Set-ConfigValues (Read-Config $wrapperIni) @{
        OutputAPI = 'd3d11_fl11_0'
        FullScreenMode = $mode
        AppControlledScreenMode = $mode
        FullscreenAttributes = $attributes
        CenterAppWindow = 'false'
        SystemHookFlags = 'gdi'
        CaptureMouse = $mode
        Resolution = 'max'
        Antialiasing = '8x'
        FPSLimit = 60
    } '[ \t]*=[ \t]*'
    Write-Configs $engineIni $wrapperIni $engineText $wrapperText
    Write-Host "Настройки записаны. ${width}x$height, $display."
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
} finally {
    if ($locked) {
        $mutex.ReleaseMutex()
    }
    $mutex.Dispose()
}
