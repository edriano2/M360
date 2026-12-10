@echo off
setlocal
cls
if not exist "%~dp0Executar_Dashboard.vbs" (
  echo Inicializador nao encontrado. Extraia o ZIP completo.
  pause
  exit /b 1
)
wscript.exe "%~dp0Executar_Dashboard.vbs"
endlocal
