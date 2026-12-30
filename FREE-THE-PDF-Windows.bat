@echo off
title FREE THE PDF
cd /d "%~dp0"

REM Usa el lanzador 'py' si existe; si no, 'python'
where py >nul 2>nul && (set "PY=py") || (set "PY=python")

REM Instala dependencias solo si faltan (pikepdf + arrastrar/soltar + visor)
%PY% -c "import pikepdf, tkinterdnd2, pypdfium2, PIL" 2>nul || (
  echo Instalando dependencias ^(solo la primera vez^)...
  %PY% -m pip install --user pikepdf tkinterdnd2 pypdfium2 pillow
)

REM Abre la app sin ventana negra de consola
start "" %PY%w app.py
