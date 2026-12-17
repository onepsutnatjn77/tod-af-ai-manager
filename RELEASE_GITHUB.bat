@echo off
chcp 65001 >nul
cd /d D:\affinity-dev\ai-manager
echo ============================================================
echo   Phat hanh Affinity AI Manager len GitHub Releases
echo   Repo: onepsutnatjn77/tod-af-ai-manager
echo ============================================================
echo.
set /p VER=Nhap phien ban moi (de trong = giu nguyen version.json): 
set /p TITLE=Nhap tieu de ban cap nhat (de trong = giu nguyen): 
set /p NOTES=Nhap ghi chu thay doi (de trong = giu nguyen): 
set /p DO_BUILD=Build lai EXE truoc khi upload? (Y/N, mac dinh Y): 
if /i "%DO_BUILD%"=="" set DO_BUILD=Y

set ARGS=
if /i "%DO_BUILD%"=="Y" set ARGS=%ARGS% --build
if not "%VER%"=="" set ARGS=%ARGS% --version "%VER%"
if not "%TITLE%"=="" set ARGS=%ARGS% --title "%TITLE%"
if not "%NOTES%"=="" set ARGS=%ARGS% --notes "%NOTES%"

echo.
echo Dang dong goi va upload tu dong len GitHub Releases...
D:\affinity-dev\ai-manager-venv\Scripts\python.exe release_github.py %ARGS%
echo.
pause
