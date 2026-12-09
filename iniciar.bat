@echo off
rem Inicio del servidor web
setlocal
cd /d "%~dp0"
if not exist "venv\Scripts\python.exe" (
    echo Ejecuta instalar.bat primero.
    pause
    exit /b 1
)
echo Abre http://127.0.0.1:5000 en tu navegador.
echo Mantener esta ventana abierta permite que el servidor siga funcionando.
echo Cargando TensorFlow y preparando el servidor. Espera el mensaje Running on...
set TF_NUM_INTRAOP_THREADS=4
set TF_NUM_INTEROP_THREADS=2
set OMP_NUM_THREADS=4
"venv\Scripts\python.exe" -u app.py
pause
