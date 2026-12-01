param([string]$SourceDirectory = $PSScriptRoot)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

function Find-Python312 {
    $launcher = Get-Command py.exe -ErrorAction SilentlyContinue
    if ($launcher) {
        # Windows PowerShell may report native stderr as a non-terminating error.
        $ErrorActionPreference = 'Continue'
        $path = & $launcher.Source -3.12-64 -c 'import sys; print(sys.executable)' 2>$null
        if ($LASTEXITCODE -eq 0 -and $path -and (Test-Path -LiteralPath $path)) {
            return $path
        }
    }

    $standardPath = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe'
    if (Test-Path -LiteralPath $standardPath) {
        return $standardPath
    }
}

Write-Host 'Установка приложения «VoiceLine»' -ForegroundColor Cyan
if ($env:PROCESSOR_ARCHITECTURE -ne 'AMD64' -and
    $env:PROCESSOR_ARCHITEW6432 -ne 'AMD64') {
    throw 'Для этого пакета требуется Windows 11 на процессоре x64.'
}
$appFiles = 'artwork.py', 'voice-icons.png', 'signal-panels.png', 'surfaces.png', 'dictation.png', 'dictation.ico', 'app.py', 'interface.py', 'field_popup.py', 'hardware.py', 'model_store.py', 'tray.py', 'Uninstall.ps1'
$appFiles += 'dictation-tray.ico'
foreach ($file in ($appFiles + 'requirements.txt')) {
    if (-not (Test-Path -LiteralPath (Join-Path $SourceDirectory $file))) {
        throw 'Файлы установки повреждены. Скачайте установщик заново.'
    }
}

$created = $false
$mutex = [Threading.Mutex]::new($false, 'Local\Dictation.App', [ref]$created)
if (-not $created) {
    $mutex.Dispose()
    throw 'Закройте приложение «VoiceLine» перед установкой.'
}
try {
    $destination = Join-Path $env:LOCALAPPDATA 'Dictation'
    $venv = Join-Path $destination '.venv'
    $python = Join-Path $venv 'Scripts\python.exe'
    $pythonw = Join-Path $venv 'Scripts\pythonw.exe'
    New-Item -ItemType Directory -Path $destination -Force | Out-Null

    Write-Host '[1/4] Подготовка Python'
    if (-not (Test-Path -LiteralPath $python)) {
        $basePython = Find-Python312
        if (-not $basePython) {
            $winget = Get-Command winget.exe -ErrorAction SilentlyContinue
            if ($winget) {
                Write-Host 'Скачиваем Python 3.12 через Windows Package Manager…'
                & $winget.Source install --id Python.Python.3.12 --exact --scope user --architecture x64 --accept-package-agreements --accept-source-agreements --disable-interactivity
                $basePython = Find-Python312
            }
        }
        if (-not $basePython) {
            throw 'Установите Python 3.12 x64 с python.org и снова откройте Dictation-Setup.cmd. Оставьте включённым компонент Python Launcher.'
        }
        & $basePython -m venv $venv
        if ($LASTEXITCODE -ne 0) { throw 'Не удалось подготовить Python.' }
    }

    Write-Host '[2/4] Установка распознавания речи и микрофона'
    & $python -m pip --disable-pip-version-check install --no-cache-dir --only-binary=:all: -r (Join-Path $SourceDirectory 'requirements.txt')
    if ($LASTEXITCODE -ne 0) { throw 'Не удалось скачать или установить компоненты. Проверьте подключение к интернету и повторите установку.' }
    & $python -c 'import tkinter, sounddevice, faster_whisper, comtypes, PIL.ImageTk'
    if ($LASTEXITCODE -ne 0) { throw 'Не удалось загрузить компоненты. Подробности указаны выше.' }

    Write-Host '[3/4] Копирование приложения и загрузка модели Whisper Small (~480 МБ)'
    Write-Host 'Модель Whisper Small поддерживает русский текст и перевод русской речи на английский.'
    foreach ($file in $appFiles) {
        Copy-Item -LiteralPath (Join-Path $SourceDirectory $file) -Destination $destination -Force
    }
    & $python (Join-Path $destination 'model_store.py') --provision
    if ($LASTEXITCODE -ne 0) { throw 'Не удалось скачать модель Whisper Small. Проверьте подключение и повторно запустите установщик.' }

    Write-Host '[4/4] Создание ярлыка в меню «Пуск»'
    $app = Join-Path $destination 'app.py'
    $programs = [Environment]::GetFolderPath('Programs')
    $shell = New-Object -ComObject WScript.Shell
    $shortcut = $shell.CreateShortcut((Join-Path $programs 'VoiceLine.lnk'))
    $shortcut.TargetPath = $pythonw
    $shortcut.Arguments = '"' + $app + '"'
    $shortcut.IconLocation = (Join-Path $destination 'dictation.ico') + ',0'
    $shortcut.WorkingDirectory = $destination
    $shortcut.Description = 'Голосовой ввод на русском'
    $shortcut.Save()
    foreach ($oldName in 'Диктовка.lnk', 'Вслух.lnk') {
        $legacy = Join-Path $programs $oldName
        if ((Test-Path -LiteralPath $legacy) -and $shell.CreateShortcut($legacy).TargetPath -eq $pythonw) {
            Remove-Item -LiteralPath $legacy
        }
    }
} finally {
    $mutex.Dispose()
}
Start-Process -FilePath $pythonw -ArgumentList $shortcut.Arguments -WorkingDirectory $destination
Write-Host 'Готово. Приложение «VoiceLine» открыто и доступно в меню «Пуск».'
