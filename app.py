#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""
FREE THE PDF - app sencilla para quitar la contraseña de apertura de
PDFs propios (por ejemplo estados de cuenta, de los que conoces el dato
que usó el banco, como el RFC).

Ventana simple:
  1) Arrastra PDFs o carpetas a la zona de soltar (o usa los botones).
  2) Escribe el RFC o la contraseña (y pistas opcionales).
  3) Pulsa "Desbloquear".

Procesa varios archivos y carpetas enteras (incluidas subcarpetas) en lote.

Uso legítimo: solo con documentos que te pertenecen o estás autorizado a abrir.
"""

from __future__ import annotations
import os
import threading
import tkinter as tk
from tkinter import filedialog, scrolledtext, messagebox

try:
    import pikepdf
except ImportError:
    raise SystemExit("Falta pikepdf. Ejecuta el instalador o: pip install pikepdf")

# Arrastrar y soltar es opcional: si no está la librería, la app sigue
# funcionando con los botones de selección.
try:
    from tkinterdnd2 import TkinterDnD, DND_FILES
    _BASE = TkinterDnD.Tk
    HAS_DND = True
except Exception:
    _BASE = tk.Tk
    HAS_DND = False


# --------------------------- lógica de desbloqueo --------------------------- #
def build_candidates(clave: str, pistas: str) -> list[str]:
    """Genera posibles contraseñas a partir del dato principal y las pistas."""
    cands: list[str] = []

    def add(x: str):
        if x and x not in cands:
            cands.append(x)

    v = (clave or "").strip()
    if v:
        for t in (v, v.upper(), v.lower()):
            add(t)
            for n in (9, 10, 12, 13):   # truncaciones tipo RFC (bancos)
                if len(t) > n:
                    add(t[:n])

    years = [str(y) for y in range(2015, 2028)]
    syms = ["", "!", ".", "_", "-", "@", "#", "123", "1234"]
    for w in [p.strip() for p in (pistas or "").split(",") if p.strip()]:
        for f in {w, w.lower(), w.upper(), w.capitalize()}:
            add(f)
            for s in syms:
                add(f + s)
            for y in years:
                add(f + y)
                for s in ("", "!", "."):
                    add(f + y + s)
    return cands


def _write_decrypted(path: str, password: str, replace: bool):
    """Guarda el PDF sin cifrado. Cierra el original ANTES de reemplazar
    (Windows no permite mover sobre un archivo abierto)."""
    if replace:
        tmp = path + ".freethepdf.tmp"
        with pikepdf.open(path, password=password) as pdf:
            pdf.save(tmp)          # save() sin 'encryption=' elimina toda protección
        os.replace(tmp, path)
    else:
        out = path[:-4] + " SIN CLAVE.pdf" if path.lower().endswith(".pdf") \
            else path + " SIN CLAVE.pdf"
        with pikepdf.open(path, password=password) as pdf:
            pdf.save(out)


def unlock_file(path: str, candidates: list[str], replace: bool):
    """Quita AMBOS tipos de contraseña: de apertura y de permisos/edición.

    Devuelve (estado, detalle). estado:
      'abierto'  -> no tenía ninguna protección
      'permisos' -> tenía solo restricciones de edición/impresión (ya quitadas)
      'ok'       -> tenía contraseña de apertura (encontrada y quitada)
      'falla'    -> tiene clave de apertura y no se adivinó
    """
    # ¿Abre sin contraseña de apertura?
    try:
        with pikepdf.open(path) as pdf:
            encriptado = pdf.is_encrypted
        if not encriptado:
            return ("abierto", "sin ninguna protección")
        # Abre, pero está cifrado => solo contraseña de PERMISOS (edición/impresión).
        # Se quita reguardando sin cifrado; no hace falta adivinar nada.
        _write_decrypted(path, "", replace)
        return ("permisos", "restricciones de edición/impresión quitadas")
    except pikepdf.PasswordError:
        pass  # necesita contraseña de APERTURA

    # Buscar la contraseña de apertura entre los candidatos
    pw = None
    for c in candidates:
        try:
            with pikepdf.open(path, password=c):
                pw = c
                break
        except pikepdf.PasswordError:
            continue
    if pw is None:
        return ("falla", "ninguna contraseña funcionó")

    _write_decrypted(path, pw, replace)  # quita apertura Y permisos de una vez
    return ("ok", pw)


def collect_pdfs(targets: list[str]) -> list[str]:
    """Reúne todos los PDFs de una lista de archivos y/o carpetas (recursivo)."""
    seen: set[str] = set()
    out: list[str] = []

    def add(p: str):
        if p not in seen:
            seen.add(p)
            out.append(p)

    for t in targets:
        if os.path.isfile(t) and t.lower().endswith(".pdf"):
            add(t)
        elif os.path.isdir(t):
            for root, _, files in os.walk(t):
                for f in files:
                    if f.lower().endswith(".pdf") and "SIN CLAVE" not in f.upper():
                        add(os.path.join(root, f))
    return sorted(out)


# --------------------------------- interfaz --------------------------------- #
class App(_BASE):
    def __init__(self):
        super().__init__()
        self.title("FREE THE PDF")
        self.geometry("660x640")
        self.minsize(580, 600)
        self.items: list[str] = []
        self.replace = tk.BooleanVar(value=False)
        self._build()

    def _build(self):
        pad = dict(padx=12, pady=5)
        tk.Label(self, text="🔓  FREE THE PDF",
                 font=("Segoe UI", 18, "bold")).pack(anchor="w", **pad)
        tk.Label(self, text="Quita las contraseñas de tus PDFs: de apertura y de edición/permisos.",
                 fg="#555").pack(anchor="w", padx=12)

        # zona de soltar
        hint = ("⬇  Arrastra aquí tus PDFs o carpetas"
                if HAS_DND else
                "Usa los botones de abajo para agregar PDFs o carpetas")
        self.drop = tk.Label(self, text=hint, height=3, fg="#0a6",
                             bg="#eef7f2", relief="ridge", bd=2,
                             font=("Segoe UI", 11, "bold"))
        self.drop.pack(fill="x", padx=12, pady=(8, 4))
        if HAS_DND:
            self.drop.drop_target_register(DND_FILES)
            self.drop.dnd_bind("<<Drop>>", self.on_drop)

        # botones de añadir
        row = tk.Frame(self); row.pack(fill="x", padx=12)
        tk.Button(row, text="Agregar PDF…", command=self.add_file).pack(side="left")
        tk.Button(row, text="Agregar carpeta…", command=self.add_folder).pack(side="left", padx=6)
        tk.Button(row, text="Limpiar lista", command=self.clear).pack(side="left")

        # lista de elementos a procesar
        self.listbox = tk.Listbox(self, height=5)
        self.listbox.pack(fill="x", padx=12, pady=6)

        # pistas
        box = tk.LabelFrame(self, text="RFC o contraseña")
        box.pack(fill="x", **pad)
        tk.Label(box, text="RFC o contraseña (si la conoces):").pack(anchor="w", padx=8, pady=(8, 0))
        self.clave = tk.Entry(box, width=50)
        self.clave.pack(anchor="w", padx=8, pady=4)
        tk.Label(box, text="Pistas extra, separadas por coma (opcional): nombres, años…",
                 fg="#555").pack(anchor="w", padx=8)
        self.pistas = tk.Entry(box, width=50)
        self.pistas.pack(anchor="w", padx=8, pady=(4, 8))

        # opciones + acción
        box3 = tk.Frame(self); box3.pack(fill="x", **pad)
        tk.Checkbutton(box3, text="Reemplazar los originales (si no, crea copias « SIN CLAVE »)",
                       variable=self.replace).pack(anchor="w")
        self.btn = tk.Button(box3, text="Desbloquear  ▶", font=("Segoe UI", 11, "bold"),
                             bg="#0a6", fg="white", command=self.run)
        self.btn.pack(anchor="w", pady=6)

        self.log = scrolledtext.ScrolledText(self, height=10, state="disabled",
                                             font=("Consolas", 9))
        self.log.pack(fill="both", expand=True, padx=12, pady=(0, 12))

    # --- gestión de elementos ---
    def add_items(self, paths):
        added = 0
        for p in paths:
            p = p.strip()
            if p and (os.path.isfile(p) or os.path.isdir(p)) and p not in self.items:
                self.items.append(p)
                self.listbox.insert("end", p)
                added += 1
        if added:
            self.write(f"Añadidos {added} elemento(s). Total en lista: {len(self.items)}")

    def on_drop(self, event):
        # splitlist maneja rutas con espacios/llaves
        self.add_items(self.tk.splitlist(event.data))

    def add_file(self):
        paths = filedialog.askopenfilenames(title="Elige uno o varios PDF",
                                            filetypes=[("PDF", "*.pdf")])
        self.add_items(paths)

    def add_folder(self):
        p = filedialog.askdirectory(title="Elige una carpeta con PDFs")
        if p:
            self.add_items([p])

    def clear(self):
        self.items.clear()
        self.listbox.delete(0, "end")

    # --- utilidades ---
    def write(self, msg):
        self.log.configure(state="normal")
        self.log.insert("end", msg + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def run(self):
        if not self.items:
            messagebox.showwarning("FREE THE PDF",
                                   "Arrastra o agrega al menos un PDF o carpeta.")
            return
        if not self.clave.get().strip() and not self.pistas.get().strip():
            if not messagebox.askyesno(
                "FREE THE PDF",
                "No escribiste RFC/contraseña.\n\n"
                "Aun así puedo quitar las restricciones de EDICIÓN/impresión y "
                "abrir los PDFs que no tengan contraseña de apertura.\n\n"
                "¿Continuar de todos modos?"):
                return
        self.btn.configure(state="disabled", text="Trabajando…")
        threading.Thread(target=self._work, daemon=True).start()

    def _work(self):
        try:
            cands = build_candidates(self.clave.get(), self.pistas.get())
            pdfs = collect_pdfs(list(self.items))
            self.write(f"PDFs a revisar: {len(pdfs)}  ·  claves a probar: {len(cands)}")
            self.write("-" * 52)
            ok = perm = ya = fail = 0
            for p in pdfs:
                estado, detalle = unlock_file(p, cands, self.replace.get())
                name = os.path.basename(p)
                if estado == "ok":
                    ok += 1; self.write(f"✔ apertura quitada   {name}")
                elif estado == "permisos":
                    perm += 1; self.write(f"🔧 edición liberada   {name}")
                elif estado == "abierto":
                    ya += 1; self.write(f"· ya estaba libre     {name}")
                else:
                    fail += 1; self.write(f"✘ sin suerte (apertura)   {name}")
            self.write("-" * 52)
            self.write(f"Apertura: {ok}  ·  Edición: {perm}  ·  ya libres: {ya}  ·  sin suerte: {fail}")
            if fail:
                self.write("Consejo: añade más pistas o revisa el RFC/clave y reintenta.")
        except Exception as e:
            self.write(f"ERROR: {e}")
        finally:
            self.btn.configure(state="normal", text="Desbloquear  ▶")


if __name__ == "__main__":
    App().mainloop()
