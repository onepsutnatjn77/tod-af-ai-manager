@echo off
REM Tat Manager GUI + helper may khach. KHONG tat server GPU.
powershell -NoProfile -Command "try { Invoke-RestMethod http://127.0.0.1:17860/shutdown -TimeoutSec 3 | Out-Null } catch {}; Get-CimInstance Win32_Process -Filter \"Name='pythonw.exe' OR Name='python.exe'\" | Where-Object { $_.CommandLine -match 'ai_manager.py' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }; Write-Host done"
