param(
    [Parameter(Mandatory)]
    [ValidateSet('1', '2', '3', '4', '5', '6', '7', '8', '9')]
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

function Set-FlatConfigValues([string] $content, [hashtable] $values, [string] $separator) {
    foreach ($key in $values.Keys) {
        $pattern = '(?mi)^([ \t]*' + [regex]::Escape($key) + $separator + ')[^\r\n]*'
        $matches = [regex]::Matches($content, $pattern)
        if ($matches.Count -ne 1) {
            throw "Параметр $key найден $($matches.Count) раз(а) вместо 1. Настройки не записаны."
        }
        $content = [regex]::Replace($content, $pattern, '${1}' + $values[$key])
    }
    return $content
}

function Set-IniSectionValues([string] $content, [string] $section, [hashtable] $values) {
    $secPattern = '(?ms)(^\[' + [regex]::Escape($section) + '\]\r?\n)(.*?)(?=^\[|\z)'
    $secMatch = [regex]::Match($content, $secPattern)
    if (-not $secMatch.Success) {
        throw "Секция [$section] не найдена в dgVoodoo.conf."
    }
    $body = $secMatch.Groups[2].Value
    foreach ($key in $values.Keys) {
        $keyPattern = '(?mi)^([ \t]*' + [regex]::Escape($key) + '[ \t]*=[ \t]*)[^\r\n]*'
        $m = [regex]::Matches($body, $keyPattern)
        if ($m.Count -ne 1) {
            throw "В секции [$section] параметр $key найден $($m.Count) раз(а) вместо 1."
        }
        $body = [regex]::Replace($body, $keyPattern, '${1}' + $values[$key])
    }
    return $content.Substring(0, $secMatch.Groups[2].Index) + $body + $content.Substring($secMatch.Groups[2].Index + $secMatch.Groups[2].Length)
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
        $hasOn = [IO.File]::Exists($on)
        $hasOff = [IO.File]::Exists($off)
        if ($hasOn -and $hasOff) {
            throw 'Обнаружены одновременно dxgi.dll и dxgi.dll.disabled. Удалите лишний файл в папке Game.'
        }
        if ($hasOn) {
            [IO.File]::Move($on, $off)
            Write-Host 'ReShade отключен.'
        } elseif ($hasOff) {
            [IO.File]::Move($off, $on)
            Write-Host 'ReShade включен.'
        } else {
            throw 'Файлы ReShade (dxgi.dll) не найдены в папке Game.'
        }
        exit 0
    }

    # Автоопределение 4K-монитора для безопасного MSAA в режиме Авто
    Add-Type -AssemblyName System.Windows.Forms
    $scrW = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds.Width
    $scrH = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds.Height
    $autoAa = if ($scrW -ge 3840 -or $scrH -ge 2160) { '4x' } else { '8x' }

    # Пресеты:
    # 1 = 1600x900 UI, полный экран, 3D Авто (max, 4x на 4K / 8x до 2K)
    # 2 = 1280x720 UI, полный экран, 3D Авто
    # 3 = 1600x900 UI, окно, 3D Авто
    # 4 = 1280x720 UI, окно, 3D Авто
    # 6 = Full HD 1080p (1920x1080 3D + 8x MSAA), полный экран, 1600x900 UI
    # 7 = 2K QHD 1440p (2560x1440 3D + 8x MSAA), полный экран, 1600x900 UI
    # 8 = 4K Ultra HD (3840x2160 3D + 2x MSAA облегчённый), полный экран, 1600x900 UI
    # 9 = 4K-ТВ с дивана (3840x2160 3D + 2x MSAA), полный экран, крупный 1280x720 UI
    $wide = $Preset -in '1', '3', '6', '7', '8'
    $fullscreen = $Preset -in '1', '2', '6', '7', '8', '9'
    $width, $height = if ($wide) { 1600, 900 } else { 1280, 720 }
    $mode = $fullscreen.ToString().ToLowerInvariant()
    $attributes = if ($fullscreen) { 'fake' } else { '' }
    $display = if ($fullscreen) { 'полный экран' } else { 'окно' }

    $render3d = 'max'
    $aa = $autoAa
    $vram = '1024'
    $renderLabel = "Авто 3D (max, $autoAa MSAA)"
    switch ($Preset) {
        '6' { $render3d = '1920x1080'; $aa = '8x'; $vram = '1024'; $renderLabel = 'Full HD 3D (1920x1080, 8x MSAA)' }
        '7' { $render3d = '2560x1440'; $aa = '8x'; $vram = '1024'; $renderLabel = '2K QHD 3D (2560x1440, 8x MSAA)' }
        '8' { $render3d = '3840x2160'; $aa = '2x'; $vram = '1024'; $renderLabel = '4K Ultra HD 3D (3840x2160, 2x MSAA)' }
        '9' { $render3d = '3840x2160'; $aa = '2x'; $vram = '1024'; $renderLabel = '4K-ТВ 3D (3840x2160, 2x MSAA)' }
    }

    $engineIni = Join-Path $game 'engine.ini'
    $wrapperIni = Join-Path $game 'dgVoodoo.conf'
    $engineText = Set-FlatConfigValues (Read-Config $engineIni) @{
        WINDOW_WIDTH = $width
        WINDOW_HEIGHT = $height
        WINDOW_MODE = 0
        BPP = 16
    } '[ \t]+'

    $wrapperText = Read-Config $wrapperIni
    $wrapperText = Set-IniSectionValues $wrapperText 'General' @{
        OutputAPI = 'd3d11_fl11_0'
        FullScreenMode = $mode
        CaptureMouse = $mode
        CenterAppWindow = 'false'
    }
    $wrapperText = Set-IniSectionValues $wrapperText 'GeneralExt' @{
        FullscreenAttributes = $attributes
        SystemHookFlags = 'gdi'
        FPSLimit = '60'
    }
    $wrapperText = Set-IniSectionValues $wrapperText 'DirectX' @{
        VRAM = $vram
        Resolution = $render3d
        Antialiasing = $aa
        AppControlledScreenMode = $mode
    }
    $wrapperText = Set-IniSectionValues $wrapperText 'DirectXExt' @{
        ExtraEnumeratedResolutions = '1920x1080@60, 2560x1440@60, 3440x1440@60, 3840x2160@60, max@60'
    }

    Write-Configs $engineIni $wrapperIni $engineText $wrapperText
    Write-Host "Настройки записаны. UI ${width}x$height, $display, $renderLabel."
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
} finally {
    if ($locked) {
        $mutex.ReleaseMutex()
    }
    $mutex.Dispose()
}
