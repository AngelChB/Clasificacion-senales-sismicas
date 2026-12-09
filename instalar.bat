@echo off
rem Preparación del entorno e instalación de dependencias
setlocal
cd /d "%~dp0"
echo Creando el entorno con Python 3.12...
py -3.12 -m venv venv
if errorlevel 1 goto error
"venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 goto error
"venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto error
echo Instalacion completada. Ejecuta iniciar.bat.
pause
exit /b 0
:error
echo La instalacion encontro un error. Revisa el mensaje anterior.
echo Comprueba que Python 3.12 de 64 bits y su lanzador py esten instalados.
pause
exit /b 1
