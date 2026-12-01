$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$mutex = $null
try {
    $appPid = [int]$env:DICTATION_UNINSTALL_PID
    if (Get-Process -Id $appPid -ErrorAction SilentlyContinue) {
        Wait-Process -Id $appPid -Timeout 10 -ErrorAction Stop
    }
    $created = $false
    $mutex = [Threading.Mutex]::new($false, 'Local\Dictation.App', [ref]$created)
    if (-not $created) {
        throw 'Закройте приложение «VoiceLine» и повторите удаление.'
    }

    $destination = Join-Path $env:LOCALAPPDATA 'Dictation'
    $shortcut = Join-Path ([Environment]::GetFolderPath('Programs')) 'VoiceLine.lnk'
    foreach ($path in $destination, $shortcut) {
        for ($attempt = 0; (Test-Path -LiteralPath $path) -and $attempt -lt 5; $attempt++) {
            try {
                Remove-Item -LiteralPath $path -Recurse -Force
            } catch {
                if ($attempt -eq 4) { throw }
                Start-Sleep -Milliseconds 400
            }
        }
    }
    Write-Host 'Приложение «VoiceLine», его модели, настройки и ярлык удалены.' -ForegroundColor Green
    Start-Sleep -Seconds 2
} catch {
    Write-Host "Не удалось удалить все файлы. $($_.Exception.Message)" -ForegroundColor Red
    Read-Host 'Нажмите Enter, чтобы закрыть окно' | Out-Null
} finally {
    if ($mutex) { $mutex.Dispose() }
    Remove-Item -LiteralPath $env:DICTATION_UNINSTALL_SCRIPT -Force -ErrorAction SilentlyContinue
}
