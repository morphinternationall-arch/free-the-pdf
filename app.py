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
import subprocess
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

# ------------------------------- paleta -------------------------------- #
BG = "#ffffff"      # fondo
SURF = "#f9fafb"    # superficies suaves (log)
ACC = "#10b981"     # acento (verde)
ACCD = "#059669"    # acento oscuro (hover)
TXT = "#111827"     # texto
MUT = "#6b7280"     # texto tenue
BORD = "#e5e7eb"    # bordes
TINT = "#ecfdf5"    # verde muy claro (zona de soltar)
TINTB = "#a7f3d0"   # borde verde claro
VIEW_BAR = "#111827"
VIEW_BG = "#1f2937"


def apply_theme(root):
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except Exception:
        pass
    root.configure(bg=BG)
    base_font = ("Segoe UI", 10)
    style.configure(".", background=BG, foreground=TXT, font=base_font,
                    bordercolor=BORD, focuscolor=ACC)
    style.configure("TFrame", background=BG)
    style.configure("TLabel", background=BG, foreground=TXT)
    style.configure("Muted.TLabel", background=BG, foreground=MUT)
    style.configure("Title.TLabel", background=BG, foreground=TXT,
                    font=("Segoe UI", 19, "bold"))
    # botones
    style.configure("TButton", background="#f3f4f6", foreground=TXT,
                    borderwidth=1, relief="flat", padding=(10, 6))
    style.map("TButton",
              background=[("active", "#e5e7eb"), ("pressed", "#e5e7eb")],
              bordercolor=[("!disabled", BORD)])
    style.configure("Accent.TButton", background=ACC, foreground="#ffffff",
                    font=("Segoe UI", 10, "bold"), borderwidth=0, padding=(16, 9))
    style.map("Accent.TButton",
              background=[("active", ACCD), ("pressed", ACCD),
                          ("disabled", "#9ca3af")])
    # entradas
    style.configure("TEntry", fieldbackground="#ffffff", bordercolor=BORD,
                    lightcolor=BORD, darkcolor=BORD, padding=5)
    style.configure("TCheckbutton", background=BG, foreground=TXT)
    style.map("TCheckbutton", background=[("active", BG)])
    style.configure("TRadiobutton", background=BG, foreground=TXT)
    style.map("TRadiobutton", background=[("active", BG)])
    # notebook
    style.configure("TNotebook", background=BG, borderwidth=0, tabmargins=(0, 4, 0, 0))
    style.configure("TNotebook.Tab", background=BG, foreground=MUT,
                    padding=(14, 7), borderwidth=0, font=("Segoe UI", 10))
    style.map("TNotebook.Tab",
              background=[("selected", BG)],
              foreground=[("selected", ACCD)],
              font=[("selected", ("Segoe UI", 10, "bold"))])
    style.configure("TPanedwindow", background=BORD)


class App(_BASE):
    def __init__(self):
        super().__init__()
        self.title("FREE THE PDF")
        self.geometry("1080x720")
        self.minsize(940, 640)
        apply_theme(self)
        self.items: list[str] = []
        self.replace = tk.BooleanVar(value=False)
        self.doc = None
        self.page_idx = 0
        self.zoom = 1.0
        self._imgref = None
        self._cancel = threading.Event()
        self.custom_wordlist = None
        self._spin_on = False
        self._spin_angle = 0
        self._spin_tries = 0
        self._spin_last = ""
        self._build()

    # ------------------------------- layout ------------------------------- #
    def _build(self):
        head = ttk.Frame(self)
        head.pack(fill="x", padx=18, pady=(14, 6))
        ttk.Label(head, text="🔓", font=("Segoe UI", 20)).pack(side="left")
        box = ttk.Frame(head); box.pack(side="left", padx=10)
        ttk.Label(box, text="FREE THE PDF", style="Title.TLabel").pack(anchor="w")
        ttk.Label(box, text="Caja de herramientas para tus PDFs — con visor incluido.",
                  style="Muted.TLabel").pack(anchor="w")
        ttk.Separator(self).pack(fill="x", padx=18)

        main = ttk.Panedwindow(self, orient="horizontal")
        main.pack(fill="both", expand=True, padx=14, pady=12)
        left = ttk.Frame(main, padding=(0, 0, 10, 0))
        right = ttk.Frame(main)
        main.add(left, weight=0)
        main.add(right, weight=1)
        self._build_left(left)
        self._build_viewer(right)

    def _build_left(self, left):
        left.configure(width=470)
        hint = ("⬇   Arrastra aquí tus PDFs o carpetas" if HAS_DND
                else "Usa los botones para agregar PDFs o carpetas")
        self.drop = tk.Label(left, text=hint, height=2, fg=ACCD, bg=TINT,
                             bd=0, highlightthickness=1, highlightbackground=TINTB,
                             font=("Segoe UI", 10, "bold"))
        self.drop.pack(fill="x", pady=(0, 8))
        if HAS_DND:
            self.drop.drop_target_register(DND_FILES)
            self.drop.dnd_bind("<<Drop>>", self.on_drop)

        row = ttk.Frame(left); row.pack(fill="x")
        ttk.Button(row, text="Agregar PDF…", command=self.add_file).pack(side="left")
        ttk.Button(row, text="Agregar carpeta…", command=self.add_folder).pack(side="left", padx=6)
        ttk.Button(row, text="Limpiar", command=self.clear).pack(side="left")

        self.listbox = tk.Listbox(left, height=5, bd=0, relief="flat",
                                  highlightthickness=1, highlightbackground=BORD,
                                  selectbackground=ACC, selectforeground="#ffffff",
                                  activestyle="none", font=("Segoe UI", 9),
                                  fg=TXT, bg="#ffffff")
        self.listbox.pack(fill="x", pady=8)
        self.listbox.bind("<<ListboxSelect>>", self.on_select)

        ttk.Checkbutton(left, text="Reemplazar originales (si no, crea copias nuevas)",
                        variable=self.replace).pack(anchor="w")

        self.nb = nb = ttk.Notebook(left)
        nb.pack(fill="x", pady=(10, 8))
        self._tab_liberar(nb)
        self._tab_proteger(nb)
        self._tab_unir(nb)
        self._tab_dividir(nb)
        self._tab_comprimir(nb)
        self._tab_metadatos(nb)
        self._tab_adivinar(nb)

        ttk.Label(left, text="Registro", style="Muted.TLabel").pack(anchor="w")
        self.log = scrolledtext.ScrolledText(left, height=8, state="disabled",
                                             font=("Consolas", 9), relief="flat",
                                             bd=0, bg=SURF, fg="#374151",
                                             highlightthickness=1, highlightbackground=BORD)
        self.log.pack(fill="both", expand=True, pady=(2, 0))

    def _tab(self, nb, title):
        f = ttk.Frame(nb, padding=14)
        nb.add(f, text=title)
        return f

    def _tab_liberar(self, nb):
        f = self._tab(nb, "Liberar")
        ttk.Label(f, text="Quita la contraseña de apertura y/o de edición.").pack(anchor="w")
        ttk.Label(f, text="Contraseña (si la conoces):", style="Muted.TLabel").pack(anchor="w", pady=(10, 2))
        self.clave = ttk.Entry(f, width=40); self.clave.pack(anchor="w")
        ttk.Label(f, text="Pistas extra, separadas por coma (opcional):",
                  style="Muted.TLabel").pack(anchor="w", pady=(8, 2))
        self.pistas = ttk.Entry(f, width=40); self.pistas.pack(anchor="w")
        ttk.Button(f, text="Desbloquear", style="Accent.TButton",
                   command=lambda: self._go(self._do_liberar)).pack(anchor="w", pady=12)

    def _tab_proteger(self, nb):
        f = self._tab(nb, "Proteger")
        ttk.Label(f, text="Pone contraseña de apertura (AES-256).").pack(anchor="w")
        ttk.Label(f, text="Nueva contraseña:", style="Muted.TLabel").pack(anchor="w", pady=(10, 2))
        self.newpw = ttk.Entry(f, width=40, show="•"); self.newpw.pack(anchor="w")
        self.showpw = tk.BooleanVar(value=False)
        ttk.Checkbutton(f, text="Mostrar", variable=self.showpw,
                        command=lambda: self.newpw.config(show="" if self.showpw.get() else "•")
                        ).pack(anchor="w", pady=(4, 0))
        ttk.Button(f, text="Proteger", style="Accent.TButton",
                   command=lambda: self._go(self._do_proteger)).pack(anchor="w", pady=12)

    def _tab_unir(self, nb):
        f = self._tab(nb, "Unir")
        ttk.Label(f, text="Une TODOS los PDFs de la lista en uno solo,\n"
                          "en el orden en que aparecen.", justify="left").pack(anchor="w")
        ttk.Button(f, text="Unir en un PDF…", style="Accent.TButton",
                   command=lambda: self._go(self._do_unir)).pack(anchor="w", pady=12)

    def _tab_dividir(self, nb):
        f = self._tab(nb, "Dividir")
        self.split_mode = tk.StringVar(value="pagina")
        ttk.Radiobutton(f, text="Una página por archivo", variable=self.split_mode,
                        value="pagina").pack(anchor="w")
        ttk.Radiobutton(f, text="Por rangos:", variable=self.split_mode,
                        value="rango").pack(anchor="w", pady=(4, 0))
        self.rangos = ttk.Entry(f, width=28); self.rangos.pack(anchor="w", padx=24, pady=(2, 0))
        ttk.Label(f, text="ej.  1-3,5,8-10", style="Muted.TLabel").pack(anchor="w", padx=24)
        ttk.Button(f, text="Dividir", style="Accent.TButton",
                   command=lambda: self._go(self._do_dividir)).pack(anchor="w", pady=12)

    def _tab_comprimir(self, nb):
        f = self._tab(nb, "Comprimir")
        ttk.Label(f, text="Optimiza y reduce el tamaño de cada PDF.\n"
                          "Si no logra reducir, deja el original intacto.",
                  justify="left").pack(anchor="w")
        ttk.Button(f, text="Comprimir", style="Accent.TButton",
                   command=lambda: self._go(self._do_comprimir)).pack(anchor="w", pady=12)

    def _tab_metadatos(self, nb):
        f = self._tab(nb, "Metadatos")
        ttk.Label(f, text="Borra autor, título, software y datos XMP.").pack(anchor="w")
        ttk.Button(f, text="Ver metadatos del seleccionado",
                   command=self._do_ver_meta).pack(anchor="w", pady=(10, 4))
        ttk.Button(f, text="Limpiar metadatos", style="Accent.TButton",
                   command=lambda: self._go(self._do_metadatos)).pack(anchor="w", pady=(2, 0))

    def _tab_adivinar(self, nb):
        f = self._tab(nb, "Adivinar")
        ttk.Label(f, text="Para cuando NO conoces la contraseña de apertura.\n"
                          "Usa diccionarios incluidos + tus pistas (pestaña Liberar),\n"
                          "en varios núcleos. Puedes cancelar cuando quieras.",
                  justify="left").pack(anchor="w")

        self.use_dic = tk.BooleanVar(value=True)
        self.mutate = tk.BooleanVar(value=True)
        self.use_pins = tk.BooleanVar(value=False)
        ttk.Checkbutton(f, text="Usar diccionarios incluidos (todos)",
                        variable=self.use_dic).pack(anchor="w", pady=(10, 0))
        ttk.Checkbutton(f, text="Aplicar mutaciones (años, símbolos, leet)",
                        variable=self.mutate).pack(anchor="w")

        pins = ttk.Frame(f); pins.pack(anchor="w", pady=(2, 0))
        ttk.Checkbutton(pins, text="Probar PINs numéricos de",
                        variable=self.use_pins).pack(side="left")
        self.pin_min = ttk.Entry(pins, width=3); self.pin_min.insert(0, "4")
        self.pin_min.pack(side="left", padx=3)
        ttk.Label(pins, text="a").pack(side="left")
        self.pin_max = ttk.Entry(pins, width=3); self.pin_max.insert(0, "5")
        self.pin_max.pack(side="left", padx=3)
        ttk.Label(pins, text="dígitos").pack(side="left")

        self.wl_label = ttk.Label(f, text="Diccionario propio: (ninguno)",
                                  style="Muted.TLabel")
        self.wl_label.pack(anchor="w", pady=(6, 0))
        ttk.Button(f, text="Cargar diccionario propio… (opcional)",
                   command=self._pick_wordlist).pack(anchor="w", pady=(2, 0))

        cpu = ttk.Frame(f); cpu.pack(anchor="w", pady=(10, 0))
        ttk.Label(cpu, text="Núcleos de CPU:", style="Muted.TLabel").pack(side="left")
        self.cpu_scale = ttk.Scale(cpu, from_=1, to=core.max_workers(),
                                   length=130, command=self._cpu_update)
        self.cpu_scale.set(core.recommended_workers())
        self.cpu_scale.pack(side="left", padx=6)
        self.cpu_lbl = ttk.Label(cpu, text="", style="Muted.TLabel")
        self.cpu_lbl.pack(side="left")
        self._cpu_update(None)

        # El círculo y su etiqueta solo se muestran mientras se adivina
        # (se empaquetan en _spin_start), para no ocupar espacio en reposo.
        self.spin = tk.Canvas(f, width=120, height=120, highlightthickness=0, bg=BG)
        self.prog_lbl = ttk.Label(f, text="", style="Muted.TLabel", anchor="center")

        btns = ttk.Frame(f); btns.pack(anchor="w", pady=10)
        self.btn_guess = ttk.Button(btns, text="Intentar adivinar", style="Accent.TButton",
                                    command=self._go_guess)
        self.btn_guess.pack(side="left")
        self.btn_cancel = ttk.Button(btns, text="Cancelar", command=self._cancel_guess,
                                     state="disabled")
        self.btn_cancel.pack(side="left", padx=8)
        ttk.Button(btns, text="Exportar hash (GPU)",
                   command=self._do_export_hash).pack(side="left")

    def _cpu_update(self, _evt):
        n = max(1, round(self.cpu_scale.get()))
        tot = core.cpu_total()
        self.cpu_lbl.config(text=f"{n} de {tot}  (~{round(n * 100 / tot)}%)")

    # ------------------------------- visor ------------------------------- #
    def _build_viewer(self, right):
        bar = tk.Frame(right, bg=VIEW_BAR, height=42)
        bar.pack(fill="x")

        def vb(txt, cmd):
            return tk.Button(bar, text=txt, command=cmd, bd=0, relief="flat",
                             bg="#374151", fg="#ffffff", activebackground="#4b5563",
                             activeforeground="#ffffff", font=("Segoe UI", 11),
                             width=3, cursor="hand2")
        vb("◀", self.prev_page).pack(side="left", padx=(8, 2), pady=6)
        vb("▶", self.next_page).pack(side="left")
        self.pagelbl = tk.Label(bar, text="—", bg=VIEW_BAR, fg="#e5e7eb",
                                font=("Segoe UI", 10), width=12)
        self.pagelbl.pack(side="left", padx=8)
        vb("–", lambda: self.set_zoom(0.8)).pack(side="left")
        vb("+", lambda: self.set_zoom(1.25)).pack(side="left", padx=2)

        wrap = tk.Frame(right, bg=VIEW_BG)
        wrap.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(wrap, bg=VIEW_BG, highlightthickness=0)
        vsb = ttk.Scrollbar(wrap, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)

        msg = ("Selecciona un PDF de la lista\npara verlo aquí." if HAS_VIEWER
               else "Visor no disponible\n(instala pypdfium2 para activarlo).")
        self.canvas.create_text(200, 140, text=msg, fill="#9ca3af", width=320,
                                justify="center", font=("Segoe UI", 11), tags="ph")

    def _load_viewer(self, path):
        if not HAS_VIEWER:
            return
        try:
            if self.doc is not None:
                self.doc.close()
            self.doc = pdfium.PdfDocument(path)
            self.page_idx = 0
            self.zoom = 1.0
            self.render_page()
        except Exception:
            self.doc = None
            self.canvas.delete("all")
            self.canvas.create_text(200, 140,
                text="🔒 No se puede previsualizar\n(¿tiene contraseña de apertura?\nLibéralo primero).",
                fill="#e5e7eb", width=320, justify="center", font=("Segoe UI", 11))
            self.pagelbl.config(text="—")

    def render_page(self):
        if not self.doc:
            return
        n = len(self.doc)
        self.page_idx = max(0, min(self.page_idx, n - 1))
        page = self.doc[self.page_idx]
        w_pt, h_pt = page.get_size()
        cw = max(self.canvas.winfo_width(), 320)
        scale = (cw - 40) / w_pt * self.zoom
        scale = max(0.2, min(scale, 5.0))
        pil = page.render(scale=scale).to_pil()
        self._imgref = ImageTk.PhotoImage(pil)
        self.canvas.delete("all")
        self.canvas.create_image(cw // 2, 16, anchor="n", image=self._imgref)
        self.canvas.configure(scrollregion=(0, 0, cw, pil.height + 32))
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
                "Sin contraseña solo podré quitar restricciones de EDICIÓN "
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

    # --------------------------- adivinar (sin clave) -------------------- #
    def _pick_wordlist(self):
        p = filedialog.askopenfilename(title="Elige un diccionario (.txt)",
                                       filetypes=[("Texto", "*.txt"), ("Todos", "*.*")])
        if p:
            self.custom_wordlist = p
            self.wl_label.config(text=f"Diccionario propio: {os.path.basename(p)}")

    def _go_guess(self):
        pdfs = [p for p in self._pdfs() if core.pdf_status(p) == "apertura"]
        if not pdfs:
            self.write("No hay PDFs con contraseña de apertura en la lista.")
            return
        wl = core.bundled_wordlists() if self.use_dic.get() else []
        if self.custom_wordlist:
            wl = wl + [self.custom_wordlist]
        pmin = pmax = 0
        if self.use_pins.get():
            try:
                pmin = int(self.pin_min.get()); pmax = int(self.pin_max.get())
            except ValueError:
                self.write("PINs: escribe números válidos (ej. 4 y 6)."); return
        if not wl and not pmin and not self.clave.get().strip() and not self.pistas.get().strip():
            self.write("Activa el diccionario, los PINs, o escribe alguna pista."); return

        self._cancel.clear()
        self.btn_guess.config(state="disabled")
        self.btn_cancel.config(state="normal")
        self._spin_start()
        hints = ", ".join(x for x in (self.clave.get(), self.pistas.get()) if x.strip())
        args = (pdfs, wl, self.mutate.get(), pmin, pmax, hints)
        threading.Thread(target=self._do_adivinar, args=args, daemon=True).start()

    def _cancel_guess(self):
        self._cancel.set()
        self.write("Cancelando…")

    def _guess_progress(self, tries, last):
        self.after(0, self._set_progress, tries, last)

    def _set_progress(self, tries, last):
        self._spin_tries = tries
        self._spin_last = last
        self.prog_lbl.config(text=f"última: {last[:24]}")

    # --- círculo de doble anillo (dibujado en Canvas) ---
    def _spin_start(self):
        self._spin_on = True
        self._spin_tries = 0
        self._spin_last = ""
        self.spin.pack(pady=(10, 2))      # mostrar el círculo
        self.prog_lbl.pack()
        self._spin_tick()

    def _spin_stop(self):
        self._spin_on = False
        self.spin.delete("all")
        self.spin.pack_forget()           # ocultarlo en reposo
        self.prog_lbl.pack_forget()
        self.prog_lbl.config(text="")

    def _spin_tick(self):
        if not self._spin_on:
            return
        self._spin_angle = (self._spin_angle + 9) % 360
        a = self._spin_angle
        c = self.spin
        c.delete("all")
        # anillo exterior (verde) y anillo interior (verde claro), sentidos opuestos
        c.create_arc(14, 14, 106, 106, start=a, extent=150, style="arc",
                     outline=ACC, width=7)
        c.create_arc(30, 30, 90, 90, start=-int(a * 1.4) % 360, extent=130,
                     style="arc", outline=TINTB, width=6)
        c.create_text(60, 54, text=f"{self._spin_tries:,}", fill=TXT,
                      font=("Segoe UI", 15, "bold"))
        c.create_text(60, 74, text="probando", fill=MUT, font=("Segoe UI", 8))
        self.after(33, self._spin_tick)

    def _do_adivinar(self, pdfs, wl, mutate, pmin, pmax, hints):
        try:
            self.write(f"— Adivinar: {len(pdfs)} PDF(s) con clave de apertura —")
            found = 0
            for p in pdfs:
                nm = os.path.basename(p)
                self.write(f"  probando {nm} …")
                it = core.iter_guess(hints, wl, mutate, pmin, pmax)
                workers = max(1, round(self.cpu_scale.get()))
                pw, tries, canc = core.crack(
                    p, it, should_cancel=self._cancel.is_set,
                    on_progress=self._guess_progress, workers=workers,
                    processes=True)
                if canc:
                    self.write(f"✋ cancelado en {nm} (tras {tries:,} intentos)")
                    break
                if pw is not None:
                    core.apply_unlock(p, pw, self.replace.get())
                    found += 1
                    self.write(f"✔ ENCONTRADA: «{pw}»  ({tries:,} intentos)  {nm}")
                else:
                    self.write(f"✘ sin suerte en {nm} ({tries:,} intentos)")
            self.write(f"Adivinadas: {found}")
        except Exception as e:
            self.write(f"ERROR: {e}")
        finally:
            self.after(0, self._guess_done)

    def _guess_done(self):
        self._spin_stop()
        self.btn_guess.config(state="normal")
        self.btn_cancel.config(state="disabled")

    # --------------------------- exportar hash (GPU) --------------------- #
    def _do_export_hash(self):
        pdfs = [p for p in self._pdfs() if core.pdf_status(p) == "apertura"]
        if not pdfs:
            messagebox.showinfo("FREE THE PDF",
                                "No hay PDFs con contraseña de apertura en la lista.")
            return
        out = filedialog.asksaveasfilename(
            title="Guardar hash para hashcat/John", defaultextension=".hash",
            initialfile="pdf.hash", filetypes=[("Hash", "*.hash"), ("Todos", "*.*")])
        if not out:
            return
        lines, mode = [], None
        for p in pdfs:
            try:
                h, m, _info = core.extract_pdf_hash(p)
                lines.append(h); mode = m
                self.write(f"🔑 hash de {os.path.basename(p)}  (hashcat -m {m})")
            except Exception as e:
                self.write(f"✘ {os.path.basename(p)}: {e}")
        if not lines:
            return
        with open(out, "w", encoding="ascii") as fh:
            fh.write("\n".join(lines) + "\n")
        self.write(f"Guardado: {out}")
        cmd = f'hashcat -m {mode} -a 0 "{out}" diccionario.txt'
        self.write("Para GPU:  " + cmd)
        hc = core.find_hashcat()
        if hc and messagebox.askyesno(
                "hashcat detectado",
                f"Encontré hashcat:\n{hc}\n\n¿Lanzarlo ahora con un diccionario?"):
            wl = filedialog.askopenfilename(
                title="Diccionario para hashcat",
                filetypes=[("Texto", "*.txt"), ("Todos", "*.*")])
            if wl:
                self._run_hashcat(hc, mode, out, wl)
        elif not hc:
            self.write("hashcat no detectado. Instálalo y corre el comando de arriba "
                       "(nota: el hash es experimental; si no lo acepta, usa pdf2john).")

    def _run_hashcat(self, hc, mode, hashfile, wl):
        args = [hc, "-m", str(mode), "-a", "0", hashfile, wl]
        try:
            kw = {}
            if os.name == "nt":
                kw["creationflags"] = subprocess.CREATE_NEW_CONSOLE
            subprocess.Popen(args, cwd=os.path.dirname(hc) or None, **kw)
            self.write("🚀 hashcat lanzado en una ventana aparte.")
        except Exception as e:
            self.write(f"✘ No pude lanzar hashcat: {e}")


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()   # necesario para multiproceso en el .exe
    App().mainloop()
