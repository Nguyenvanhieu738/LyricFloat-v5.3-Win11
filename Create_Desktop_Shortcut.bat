@echo off
chcp 65001 >nul
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$dir = '%~dp0'.TrimEnd('\'); $ws = New-Object -ComObject WScript.Shell; $sc = $ws.CreateShortcut([Environment]::GetFolderPath('Desktop') + '\LyricFloat v5.3.lnk'); $sc.TargetPath = Join-Path $dir 'Run_LyricFloat.bat'; $sc.WorkingDirectory = $dir; $sc.Description = 'LyricFloat v5.3 - Loi nhac 3D & Pixel Mascot'; $sc.Save()"
echo Da tao shortcut LyricFloat v5.3 ngoai Desktop!
pause
