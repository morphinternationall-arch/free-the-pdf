#!/bin/bash
# Doble clic en Mac para abrir FREE THE PDF.
cd "$(dirname "$0")" || exit 1

# Instala dependencias solo si faltan (pikepdf + arrastrar/soltar)
python3 -c "import pikepdf, tkinterdnd2" 2>/dev/null || {
  echo "Instalando dependencias (solo la primera vez)..."
  python3 -m pip install --user pikepdf tkinterdnd2
}

python3 app.py
