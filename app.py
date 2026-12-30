#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""
FREE THE PDF - caja de herramientas sencilla para tus PDFs, con visor incluido.

Izquierda: lista de archivos (arrastrar y soltar) + pestañas de acciones.
Derecha:   visor gratuito para ver las páginas.

Acciones: Liberar (quita contraseñas), Proteger, Unir, Dividir, Comprimir,
          Limpiar metadatos. Funcionan en lote (varios archivos y carpetas).

Uso legítimo: solo con documentos que te pertenecen o estás autorizado a abrir.
"""

from __future__ import annotations
import os
import threading
import tkinter as tk
from tkinter import ttk, filedialog, scrolledtext, messagebox

import freethepdf_core as core

# Arrastrar y soltar (opcional)
try:
    from tkinterdnd2 import TkinterDnD, DND_FILES
    _BASE = TkinterDnD.Tk
    HAS_DND = True
except Exception:
    _BASE = tk.Tk
    HAS_DND = False

# Visor (opcional)
try:
    import pypdfium2 as pdfium
    from PIL import ImageTk
    HAS_VIEWER = True
except Exception:
    HAS_VIEWER = False


class App(_BASE):
    def __init__(self):
        super().__init__()
        self.title("FREE THE PDF")
        self.geometry("1060x700")
        self.minsize(900, 620)
        self.items: list[str] = []
        self.replace = tk.BooleanVar(value=False)
        # estado del visor
        self.doc = None
        self.page_idx = 0
        self.zoom = 1.0
        self._imgref = None
        self._build()

    # ------------------------------- layout ------------------------------- #
    def _build(self):
        tk.Label(self, text="🔓  FREE THE PDF", font=("Segoe UI", 17, "bold")
                 ).pack(anchor="w", padx=12, pady=(10, 0))
        tk.Label(self, text="Caja de herramientas para tus PDFs — con visor incluido.",
                 fg="#555").pack(anchor="w", padx=12)

        main = tk.PanedWindow(self, orient="horizontal", sashwidth=6, bg="#ddd")
        main.pack(fill="both", expand=True, padx=10, pady=10)

        left = tk.Frame(main)
        right = tk.Frame(main, bg="#2b2b2b")
        main.add(left, minsize=430, width=470)
        main.add(right, minsize=360)

        self._build_left(left)
        self._build_viewer(right)

    def _build_left(self, left):
        # zona de soltar
        hint = ("⬇  Arrastra aquí tus PDFs o carpetas" if HAS_DND
                else "Usa los botones para agregar PDFs o carpetas")
        self.drop = tk.Label(left, text=hint, height=2, fg="#0a6", bg="#eef7f2",
                             relief="ridge", bd=2, font=("Segoe UI", 10, "bold"))
        self.drop.pack(fill="x", pady=(0, 4))
        if HAS_DND:
            self.drop.drop_target_register(DND_FILES)
            self.drop.dnd_bind("<<Drop>>", self.on_drop)

        row = tk.Frame(left); row.pack(fill="x")
        tk.Button(row, text="Agregar PDF…", command=self.add_file).pack(side="left")
        tk.Button(row, text="Agregar carpeta…", command=self.add_folder).pack(side="left", padx=6)
        tk.Button(row, text="Limpiar", command=self.clear).pack(side="left")

        self.listbox = tk.Listbox(left, height=5)
        self.listbox.pack(fill="x", pady=6)
        self.listbox.bind("<<ListboxSelect>>", self.on_select)

        tk.Checkbutton(left, text="Reemplazar originales (si no, crea copias nuevas)",
                       variable=self.replace).pack(anchor="w")

        # pestañas de acciones
        nb = ttk.Notebook(left)
        nb.pack(fill="x", pady=8)
        self._tab_liberar(nb)
        self._tab_proteger(nb)
        self._tab_unir(nb)
        self._tab_dividir(nb)
        self._tab_comprimir(nb)
        self._tab_metadatos(nb)

        tk.Label(left, text="Registro:", fg="#555").pack(anchor="w")
        self.log = scrolledtext.ScrolledText(left, height=8, state="disabled",
                                             font=("Consolas", 9))
        self.log.pack(fill="both", expand=True)

    def _tab(self, nb, title):
        f = tk.Frame(nb, padx=8, pady=8)
        nb.add(f, text=title)
        return f

    def _tab_liberar(self, nb):
        f = self._tab(nb, "Liberar")
        tk.Label(f, text="Quita contraseña de apertura y/o de edición.").pack(anchor="w")
        tk.Label(f, text="RFC o contraseña (si la conoces):").pack(anchor="w", pady=(6, 0))
        self.clave = tk.Entry(f, width=42); self.clave.pack(anchor="w")
        tk.Label(f, text="Pistas extra, separadas por coma (opcional):", fg="#555").pack(anchor="w", pady=(4, 0))
        self.pistas = tk.Entry(f, width=42); self.pistas.pack(anchor="w")
        tk.Button(f, text="Desbloquear  ▶", bg="#0a6", fg="white",
                  font=("Segoe UI", 10, "bold"),
                  command=lambda: self._go(self._do_liberar)).pack(anchor="w", pady=8)

    def _tab_proteger(self, nb):
        f = self._tab(nb, "Proteger")
        tk.Label(f, text="Pone contraseña de apertura (AES-256).").pack(anchor="w")
        tk.Label(f, text="Nueva contraseña:").pack(anchor="w", pady=(6, 0))
        self.newpw = tk.Entry(f, width=42, show="•"); self.newpw.pack(anchor="w")
        self.showpw = tk.BooleanVar(value=False)
        tk.Checkbutton(f, text="Mostrar", variable=self.showpw,
                       command=lambda: self.newpw.config(show="" if self.showpw.get() else "•")
                       ).pack(anchor="w")
        tk.Button(f, text="Proteger  🔒", bg="#0a6", fg="white",
                  font=("Segoe UI", 10, "bold"),
                  command=lambda: self._go(self._do_proteger)).pack(anchor="w", pady=8)

    def _tab_unir(self, nb):
        f = self._tab(nb, "Unir")
        tk.Label(f, text="Une TODOS los PDFs de la lista en uno solo,\n"
                         "en el orden en que aparecen.", justify="left").pack(anchor="w")
        tk.Button(f, text="Unir en un PDF…  🔗", bg="#0a6", fg="white",
                  font=("Segoe UI", 10, "bold"),
                  command=lambda: self._go(self._do_unir)).pack(anchor="w", pady=8)

    def _tab_dividir(self, nb):
        f = self._tab(nb, "Dividir")
        self.split_mode = tk.StringVar(value="pagina")
        tk.Radiobutton(f, text="Una página por archivo", variable=self.split_mode,
                       value="pagina").pack(anchor="w")
        tk.Radiobutton(f, text="Por rangos:", variable=self.split_mode,
                       value="rango").pack(anchor="w")
        self.rangos = tk.Entry(f, width=30); self.rangos.pack(anchor="w", padx=22)
        tk.Label(f, text="ej.  1-3,5,8-10", fg="#555").pack(anchor="w", padx=22)
        tk.Button(f, text="Dividir  ✂️", bg="#0a6", fg="white",
                  font=("Segoe UI", 10, "bold"),
                  command=lambda: self._go(self._do_dividir)).pack(anchor="w", pady=8)

    def _tab_comprimir(self, nb):
        f = self._tab(nb, "Comprimir")
        tk.Label(f, text="Optimiza y reduce el tamaño de cada PDF.\n"
                         "Si no logra reducir, deja el original intacto.",
                 justify="left").pack(anchor="w")
        tk.Button(f, text="Comprimir  🗜️", bg="#0a6", fg="white",
                  font=("Segoe UI", 10, "bold"),
                  command=lambda: self._go(self._do_comprimir)).pack(anchor="w", pady=8)

    def _tab_metadatos(self, nb):
        f = self._tab(nb, "Metadatos")
        tk.Label(f, text="Borra autor, título, software y datos XMP.").pack(anchor="w")
        tk.Button(f, text="Ver metadatos del seleccionado",
                  command=self._do_ver_meta).pack(anchor="w", pady=(6, 2))
        tk.Button(f, text="Limpiar metadatos  🧹", bg="#0a6", fg="white",
                  font=("Segoe UI", 10, "bold"),
                  command=lambda: self._go(self._do_metadatos)).pack(anchor="w", pady=6)

    # ------------------------------- visor ------------------------------- #
    def _build_viewer(self, right):
        bar = tk.Frame(right, bg="#2b2b2b"); bar.pack(fill="x")
        mk = lambda t, c: tk.Button(bar, text=t, command=c, width=3)
        mk("◀", self.prev_page).pack(side="left", padx=2, pady=4)
        mk("▶", self.next_page).pack(side="left")
        self.pagelbl = tk.Label(bar, text="—", bg="#2b2b2b", fg="white", width=12)
        self.pagelbl.pack(side="left", padx=6)
        mk("–", lambda: self.set_zoom(0.8)).pack(side="left")
        mk("+", lambda: self.set_zoom(1.25)).pack(side="left", padx=2)

        wrap = tk.Frame(right, bg="#2b2b2b")
        wrap.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(wrap, bg="#3a3a3a", highlightthickness=0)
        vsb = tk.Scrollbar(wrap, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)

        msg = ("Selecciona un PDF de la lista para verlo aquí."
               if HAS_VIEWER else
               "Visor no disponible (instala pypdfium2 para activarlo).")
        self.canvas.create_text(180, 120, text=msg, fill="#bbb", width=300,
                                font=("Segoe UI", 10), tags="placeholder")

    def _load_viewer(self, path):
        if not HAS_VIEWER:
            return
        try:
            if self.doc is not None:
                self.doc.close()
            self.doc = pdfium.PdfDocument(path)   # falla si tiene clave de apertura
            self.page_idx = 0
            self.zoom = 1.0
            self.render_page()
        except Exception:
            self.doc = None
            self.canvas.delete("all")
            self.canvas.create_text(180, 120,
                text="🔒 No se puede previsualizar\n(¿tiene contraseña de apertura?\nLibéralo primero).",
                fill="#ddd", width=320, justify="center", font=("Segoe UI", 10))
            self.pagelbl.config(text="—")

    def render_page(self):
        if not self.doc:
            return
        n = len(self.doc)
        self.page_idx = max(0, min(self.page_idx, n - 1))
        page = self.doc[self.page_idx]
        w_pt, h_pt = page.get_size()
        cw = max(self.canvas.winfo_width(), 300)
        scale = (cw - 24) / w_pt * self.zoom
        scale = max(0.2, min(scale, 5.0))
        pil = page.render(scale=scale).to_pil()
        self._imgref = ImageTk.PhotoImage(pil)
        self.canvas.delete("all")
        self.canvas.create_image(cw // 2, 10, anchor="n", image=self._imgref)
        self.canvas.configure(scrollregion=(0, 0, cw, pil.height + 20))
        self.pagelbl.config(text=f"{self.page_idx + 1} / {n}")

    def prev_page(self):
        if self.doc:
            self.page_idx -= 1; self.render_page()

    def next_page(self):
        if self.doc:
            self.page_idx += 1; self.render_page()

    def set_zoom(self, factor):
        if self.doc:
            self.zoom = max(0.3, min(self.zoom * factor, 4.0)); self.render_page()

    # ----------------------------- archivos ------------------------------ #
    def add_items(self, paths):
        added = 0
        for p in paths:
            p = p.strip()
            if p and (os.path.isfile(p) or os.path.isdir(p)) and p not in self.items:
                self.items.append(p)
                self.listbox.insert("end", p)
                added += 1
        if added:
            self.write(f"Añadidos {added} elemento(s). Total: {len(self.items)}")

    def on_drop(self, event):
        self.add_items(self.tk.splitlist(event.data))

    def add_file(self):
        self.add_items(filedialog.askopenfilenames(
            title="Elige uno o varios PDF", filetypes=[("PDF", "*.pdf")]))

    def add_folder(self):
        p = filedialog.askdirectory(title="Elige una carpeta con PDFs")
        if p:
            self.add_items([p])

    def clear(self):
        self.items.clear()
        self.listbox.delete(0, "end")

    def on_select(self, _evt):
        sel = self.listbox.curselection()
        if not sel:
            return
        path = self.items[sel[0]]
        if os.path.isfile(path):
            self._load_viewer(path)

    # ------------------------------ utilidades --------------------------- #
    def write(self, msg):
        self.log.configure(state="normal")
        self.log.insert("end", msg + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _pdfs(self):
        return core.collect_pdfs(list(self.items))

    def _go(self, func):
        if not self.items:
            messagebox.showwarning("FREE THE PDF", "Agrega al menos un PDF o carpeta.")
            return
        threading.Thread(target=func, daemon=True).start()

    # ------------------------------ acciones ----------------------------- #
    def _do_liberar(self):
        if not self.clave.get().strip() and not self.pistas.get().strip():
            if not messagebox.askyesno("FREE THE PDF",
                "Sin RFC/contraseña solo podré quitar restricciones de EDICIÓN "
                "y abrir los que no tengan clave de apertura. ¿Continuar?"):
                return
        cands = core.build_candidates(self.clave.get(), self.pistas.get())
        pdfs = self._pdfs()
        self.write(f"— Liberar: {len(pdfs)} PDF(s), {len(cands)} claves —")
        ap = perm = ya = fail = 0
        for p in pdfs:
            est, det = core.unlock_file(p, cands, self.replace.get())
            nm = os.path.basename(p)
            if est == "ok": ap += 1; self.write(f"✔ apertura quitada   {nm}")
            elif est == "permisos": perm += 1; self.write(f"🔧 edición liberada   {nm}")
            elif est == "abierto": ya += 1; self.write(f"· ya libre            {nm}")
            else: fail += 1; self.write(f"✘ sin suerte          {nm}")
        self.write(f"Apertura:{ap} · Edición:{perm} · ya libres:{ya} · sin suerte:{fail}")

    def _do_proteger(self):
        pw = self.newpw.get()
        if not pw:
            messagebox.showwarning("FREE THE PDF", "Escribe la contraseña nueva.")
            return
        ok = fail = 0
        for p in self._pdfs():
            nm = os.path.basename(p)
            if core.pdf_status(p) == "apertura":
                fail += 1; self.write(f"✘ ya tiene clave de apertura  {nm}"); continue
            try:
                core.protect_file(p, pw, self.replace.get()); ok += 1
                self.write(f"🔒 protegido          {nm}")
            except Exception as e:
                fail += 1; self.write(f"✘ error: {e}  {nm}")
        self.write(f"Protegidos:{ok} · omitidos:{fail}")

    def _do_unir(self):
        pdfs = self._pdfs()
        if len(pdfs) < 2:
            self.write("Necesito al menos 2 PDFs para unir."); return
        for p in pdfs:
            if core.pdf_status(p) == "apertura":
                self.write(f"✘ {os.path.basename(p)} tiene clave; libéralo primero."); return
        out = filedialog.asksaveasfilename(title="Guardar PDF unido",
                                           defaultextension=".pdf",
                                           filetypes=[("PDF", "*.pdf")])
        if not out:
            return
        core.merge(pdfs, out)
        self.write(f"🔗 Unidos {len(pdfs)} PDFs → {os.path.basename(out)}")

    def _do_dividir(self):
        rangos = self.rangos.get().strip() if self.split_mode.get() == "rango" else None
        total = 0
        for p in self._pdfs():
            if core.pdf_status(p) == "apertura":
                self.write(f"✘ {os.path.basename(p)} tiene clave; libéralo primero."); continue
            try:
                fs = core.split(p, ranges=rangos)
                total += len(fs)
                self.write(f"✂️ {os.path.basename(p)} → {len(fs)} archivo(s)")
            except Exception as e:
                self.write(f"✘ error: {e}")
        self.write(f"Total de archivos creados: {total}")

    def _do_comprimir(self):
        for p in self._pdfs():
            if core.pdf_status(p) == "apertura":
                self.write(f"✘ {os.path.basename(p)} tiene clave; libéralo primero."); continue
            out, b, a = core.compress_file(p, self.replace.get())
            nm = os.path.basename(p)
            if a < b:
                self.write(f"🗜️ {nm}: {b//1024} KB → {a//1024} KB  (-{100-a*100//b}%)")
            else:
                self.write(f"· {nm}: ya estaba optimizado")

    def _do_metadatos(self):
        ok = 0
        for p in self._pdfs():
            if core.pdf_status(p) == "apertura":
                self.write(f"✘ {os.path.basename(p)} tiene clave; libéralo primero."); continue
            core.clean_metadata(p, self.replace.get()); ok += 1
            self.write(f"🧹 metadatos borrados  {os.path.basename(p)}")
        self.write(f"Limpiados: {ok}")

    def _do_ver_meta(self):
        sel = self.listbox.curselection()
        if not sel:
            self.write("Selecciona un PDF en la lista."); return
        p = self.items[sel[0]]
        if not os.path.isfile(p) or core.pdf_status(p) == "apertura":
            self.write("No puedo leer metadatos (carpeta o con clave de apertura)."); return
        meta = core.read_metadata(p)
        self.write(f"— Metadatos de {os.path.basename(p)} —")
        if meta:
            for k, v in meta.items():
                self.write(f"   {k}: {v}")
        else:
            self.write("   (sin metadatos)")


if __name__ == "__main__":
    App().mainloop()
