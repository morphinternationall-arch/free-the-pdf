#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""
FREE THE PDF - operaciones sobre PDFs (sin interfaz).

Todo lo que manipula PDFs vive aquí para poder probarlo sin abrir la ventana:
  - desbloquear: quita contraseña de apertura y/o de edición/permisos
  - proteger:    pone contraseña (AES-256)
  - unir:        combina varios PDFs en uno
  - dividir:     por página o por rangos
  - comprimir:   reduce el tamaño
  - limpiar_metadatos: borra autor, software, XMP, etc.

Uso legítimo: solo con documentos que te pertenecen o estás autorizado a abrir.
"""

from __future__ import annotations
import os
import sys
import pikepdf


# --------------------------------------------------------------------------- #
# Utilidades
# --------------------------------------------------------------------------- #
def pdf_status(path: str) -> str:
    """'abierto' (sin protección) | 'permisos' (solo edición) | 'apertura'."""
    try:
        with pikepdf.open(path) as pdf:
            return "permisos" if pdf.is_encrypted else "abierto"
    except pikepdf.PasswordError:
        return "apertura"


def collect_pdfs(targets) -> list[str]:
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
                    if f.lower().endswith(".pdf") and not _is_output(f):
                        add(os.path.join(root, f))
    return sorted(out)


_SUFFIXES = (" SIN CLAVE", " PROTEGIDO", " COMPRIMIDO", " SIN METADATOS", " UNIDO")


def _is_output(name: str) -> bool:
    up = name.upper()
    return any(s.strip() in up for s in _SUFFIXES)


def _suffixed(path: str, suffix: str) -> str:
    if path.lower().endswith(".pdf"):
        return path[:-4] + suffix + ".pdf"
    return path + suffix + ".pdf"


def _finalize(src_path: str, tmp_path: str, replace: bool, suffix: str) -> str:
    """Coloca el resultado: reemplaza el original o crea copia con sufijo."""
    dst = src_path if replace else _suffixed(src_path, suffix)
    os.replace(tmp_path, dst)   # el original ya está cerrado
    return dst


# --------------------------------------------------------------------------- #
# Candidatos de contraseña (para desbloqueo)
# --------------------------------------------------------------------------- #
def build_candidates(clave: str, pistas: str) -> list[str]:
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


# --------------------------------------------------------------------------- #
# Operaciones
# --------------------------------------------------------------------------- #
def unlock_file(path: str, candidates, replace: bool):
    """Quita AMBOS tipos de contraseña. Devuelve (estado, detalle).
    estado: 'abierto' | 'permisos' | 'ok' | 'falla'."""
    try:
        with pikepdf.open(path) as pdf:
            encriptado = pdf.is_encrypted
        if not encriptado:
            return ("abierto", "sin ninguna protección")
        pw = ""   # permisos/edición: abre sin clave
    except pikepdf.PasswordError:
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

    tmp = path + ".ftp.tmp"
    with pikepdf.open(path, password=pw) as pdf:
        pdf.save(tmp)   # sin encryption= => quita toda protección
    out = _finalize(path, tmp, replace, " SIN CLAVE")
    return ("permisos" if pw == "" else "ok", out if pw == "" else pw)


def protect_file(path: str, password: str, replace: bool) -> str:
    """Pone contraseña de apertura (AES-256). El PDF debe abrir sin clave."""
    if not password:
        raise ValueError("Falta la contraseña para proteger.")
    tmp = path + ".ftp.tmp"
    with pikepdf.open(path) as pdf:   # requiere que abra sin clave
        pdf.save(tmp, encryption=pikepdf.Encryption(
            user=password, owner=password, R=6))
    return _finalize(path, tmp, replace, " PROTEGIDO")


def merge(paths, out_path: str) -> str:
    """Une varios PDFs en uno, en el orden dado."""
    dst = pikepdf.new()
    for p in paths:
        with pikepdf.open(p) as src:
            dst.pages.extend(src.pages)
    dst.save(out_path)
    dst.close()
    return out_path


def _parse_ranges(spec: str, n_pages: int):
    """'1-3,5,8-10' -> [(1,3),(5,5),(8,10)] (1-based, inclusive, acotado)."""
    ranges = []
    for part in spec.replace(" ", "").split(","):
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            a = int(a); b = int(b)
        else:
            a = b = int(part)
        a = max(1, a); b = min(n_pages, b)
        if a <= b:
            ranges.append((a, b))
    return ranges


def split(path: str, out_dir: str | None = None, ranges: str | None = None):
    """Divide un PDF. Devuelve la lista de archivos creados.
    - ranges None -> una página por archivo
    - ranges '1-3,5' -> un archivo por rango
    """
    base_dir = out_dir or os.path.dirname(path) or "."
    stem = os.path.splitext(os.path.basename(path))[0]
    created = []
    with pikepdf.open(path) as src:
        n = len(src.pages)
        if ranges:
            groups = _parse_ranges(ranges, n)
            for (a, b) in groups:
                dst = pikepdf.new()
                for i in range(a - 1, b):
                    dst.pages.append(src.pages[i])
                name = f"{stem} p{a}-{b}.pdf" if b > a else f"{stem} p{a}.pdf"
                outp = os.path.join(base_dir, name)
                dst.save(outp); dst.close()
                created.append(outp)
        else:
            width = len(str(n))
            for i in range(n):
                dst = pikepdf.new()
                dst.pages.append(src.pages[i])
                outp = os.path.join(base_dir, f"{stem} p{str(i + 1).zfill(width)}.pdf")
                dst.save(outp); dst.close()
                created.append(outp)
    return created


def compress_file(path: str, replace: bool):
    """Reduce el tamaño. Devuelve (ruta_salida, bytes_antes, bytes_despues)."""
    before = os.path.getsize(path)
    tmp = path + ".ftp.tmp"
    with pikepdf.open(path) as pdf:
        pdf.remove_unreferenced_resources()
        save_kw = dict(compress_streams=True,
                       object_stream_mode=pikepdf.ObjectStreamMode.generate,
                       linearize=True)
        try:
            pdf.save(tmp, recompress_flate=True, **save_kw)
        except TypeError:
            pdf.save(tmp, **save_kw)   # versión de pikepdf sin recompress_flate
    after = os.path.getsize(tmp)
    if after >= before:
        os.remove(tmp)                 # no mejora: no tocar el original
        return (path, before, before)
    out = _finalize(path, tmp, replace, " COMPRIMIDO")
    return (out, before, after)


def clean_metadata(path: str, replace: bool) -> str:
    """Borra metadatos: docinfo (autor, título, software) y XMP."""
    tmp = path + ".ftp.tmp"
    with pikepdf.open(path) as pdf:
        try:
            del pdf.Root.Metadata     # flujo XMP
        except (KeyError, AttributeError):
            pass
        pdf.docinfo = pdf.make_indirect(pikepdf.Dictionary())   # limpia /Info
        pdf.save(tmp)
    return _finalize(path, tmp, replace, " SIN METADATOS")


def read_metadata(path: str) -> dict:
    """Devuelve los metadatos visibles (para mostrarlos)."""
    info = {}
    with pikepdf.open(path) as pdf:
        for k, v in dict(pdf.docinfo).items():
            info[str(k).lstrip("/")] = str(v)
    return info


# --------------------------------------------------------------------------- #
# Modo "No la conozco": diccionario incluido + mutaciones + PINs
# --------------------------------------------------------------------------- #
def resource_dir() -> str:
    """Carpeta de recursos (funciona también dentro del .exe/.app de PyInstaller)."""
    base = getattr(sys, "_MEIPASS", None)
    return base or os.path.dirname(os.path.abspath(__file__))


def wordlist_dirs() -> list[str]:
    """Carpetas donde buscar diccionarios: la de recursos (incluidos dentro
    del .exe/.app) y una carpeta 'wordlists' suelta JUNTO al ejecutable, para
    que el usuario pueda añadir listas grandes (rockyou, etc.) sin recompilar."""
    dirs = [os.path.join(resource_dir(), "wordlists")]
    if getattr(sys, "frozen", False):
        dirs.append(os.path.join(os.path.dirname(sys.executable), "wordlists"))
    return [d for d in dirs if os.path.isdir(d)]


def bundled_wordlists() -> list[str]:
    """Rutas de todos los diccionarios .txt disponibles, sin duplicar por
    nombre (la copia suelta junto al .exe tiene prioridad)."""
    seen: set[str] = set()
    out: list[str] = []
    for d in wordlist_dirs():
        for f in sorted(os.listdir(d)):
            if f.lower().endswith(".txt") and f not in seen:
                seen.add(f)
                out.append(os.path.join(d, f))
    return out


_LEET = str.maketrans("aeios", "@3105")


def _mutations(word: str):
    """Variantes típicas de una palabra (mayúsculas, años, símbolos, leet)."""
    word = word.strip()
    if not word or word.startswith("#"):
        return
    forms = {word, word.lower(), word.capitalize(), word.upper()}
    for f in forms:
        yield f
        for s in ("!", ".", "@", "*", "123", "1234"):
            yield f + s
        for y in range(2015, 2028):
            yield f"{f}{y}"
            yield f"{f}{y}!"
    leet = word.lower().translate(_LEET)
    if leet != word.lower():
        yield leet
        yield leet + "!"


def iter_guess(hints: str = "", wordlist_paths=None, mutate: bool = True,
               pin_min: int = 0, pin_max: int = 0):
    """Genera candidatos en orden: pistas -> diccionario(s) -> PINs numéricos."""
    for c in build_candidates(hints, hints):   # pistas del usuario primero
        yield c

    for wp in (wordlist_paths or []):
        try:
            with open(wp, "r", encoding="utf-8", errors="ignore") as fh:
                for line in fh:
                    w = line.strip()
                    if not w or w.startswith("#"):
                        continue
                    if mutate:
                        yield from _mutations(w)
                    else:
                        yield w
        except OSError:
            continue

    if pin_min and pin_max and pin_min <= pin_max:
        for d in range(pin_min, pin_max + 1):
            for n in range(10 ** d):
                yield str(n).zfill(d)


def cpu_total() -> int:
    return os.cpu_count() or 1


def recommended_workers() -> int:
    """Núcleos recomendados: ~75% de la CPU (deja la máquina usable)."""
    return max(1, round(cpu_total() * 0.75))


def max_workers() -> int:
    """Tope sugerido: ~80% de la CPU."""
    return max(1, round(cpu_total() * 0.80))


# Worker de multiprocessing (nivel de módulo, picklable).
_MP_PATH = None


def _mp_init(path):
    global _MP_PATH
    _MP_PATH = path


def _mp_try(pw):
    try:
        with pikepdf.open(_MP_PATH, password=pw):
            return (pw, True)
    except pikepdf.PasswordError:
        return (pw, False)
    except Exception:
        return (pw, False)


def crack(path: str, candidates, should_cancel=None, on_progress=None,
          workers: int = 1, processes: bool = False):
    """Prueba candidatos contra el PDF. Devuelve (password|None, intentos,
    cancelado:bool). El límite real es el AES del PDF, así que acelera, pero
    no linealmente.
    - processes=True usa varios PROCESOS (un núcleo cada uno); si falla,
      cae automáticamente a hilos.
    - processes=False usa hilos."""
    if processes and workers and workers > 1:
        try:
            return _crack_mp(path, candidates, should_cancel, on_progress,
                             workers)
        except Exception:
            pass   # respaldo seguro: hilos
    if workers and workers > 1:
        return _crack_parallel(path, candidates, should_cancel, on_progress,
                               workers)
    tries = 0
    for pw in candidates:
        if should_cancel is not None and should_cancel():
            return (None, tries, True)
        tries += 1
        if on_progress is not None and tries % 200 == 0:
            on_progress(tries, pw)
        try:
            with pikepdf.open(path, password=pw):
                return (pw, tries, False)
        except pikepdf.PasswordError:
            continue
    return (None, tries, False)


def _crack_parallel(path, candidates, should_cancel, on_progress, workers):
    import threading
    from concurrent.futures import ThreadPoolExecutor

    it = iter(candidates)
    it_lock = threading.Lock()
    cnt_lock = threading.Lock()
    stop = threading.Event()
    found = [None]
    tries = [0]

    def next_candidate():
        with it_lock:
            try:
                return next(it)
            except StopIteration:
                return None

    def worker():
        while not stop.is_set():
            if should_cancel is not None and should_cancel():
                stop.set()
                return
            pw = next_candidate()
            if pw is None:
                return
            with cnt_lock:
                tries[0] += 1
                n = tries[0]
            if on_progress is not None and n % 200 == 0:
                on_progress(n, pw)
            try:
                with pikepdf.open(path, password=pw):
                    found[0] = pw
                    stop.set()
                    return
            except pikepdf.PasswordError:
                pass

    with ThreadPoolExecutor(max_workers=workers) as ex:
        for fut in [ex.submit(worker) for _ in range(workers)]:
            fut.result()

    cancelled = (found[0] is None and should_cancel is not None
                 and should_cancel())
    return (found[0], tries[0], cancelled)


def _crack_mp(path, candidates, should_cancel, on_progress, workers):
    """Motor por PROCESOS (un núcleo cada uno). Lazy sobre el iterador."""
    import multiprocessing as mp
    ctx = mp.get_context("spawn")
    pool = ctx.Pool(workers, initializer=_mp_init, initargs=(path,))
    tries = 0
    found = None
    try:
        for (pw, ok) in pool.imap_unordered(_mp_try, candidates, chunksize=64):
            tries += 1
            if on_progress is not None and tries % 200 == 0:
                on_progress(tries, pw)
            if ok:
                found = pw
                break
            if should_cancel is not None and should_cancel():
                break
    finally:
        pool.terminate()
        pool.join()
    cancelled = (found is None and should_cancel is not None
                 and should_cancel())
    return (found, tries, cancelled)


def apply_unlock(path: str, password: str, replace: bool) -> str:
    """Guarda el PDF descifrado usando una contraseña ya encontrada."""
    tmp = path + ".ftp.tmp"
    with pikepdf.open(path, password=password) as pdf:
        pdf.save(tmp)
    return _finalize(path, tmp, replace, " SIN CLAVE")


# --------------------------------------------------------------------------- #
# Exportar "hash" del PDF para GPU (hashcat / John).  Lee el diccionario
# /Encrypt directamente de los bytes (no necesita la contraseña).
# --------------------------------------------------------------------------- #
import re as _re
import shutil as _shutil


def _read_pdf_string(data: bytes, i: int):
    """Lee una cadena PDF en la posición i: <hex> o (literal con escapes).
    Devuelve (bytes, siguiente_índice)."""
    while i < len(data) and data[i] in b" \t\r\n\f\x00":
        i += 1
    c = data[i:i + 1]
    if c == b"<":
        j = data.index(b">", i + 1)
        hx = bytes(x for x in data[i + 1:j] if x not in b" \t\r\n")
        if len(hx) % 2:
            hx += b"0"
        return bytes.fromhex(hx.decode("ascii")), j + 1
    if c == b"(":
        out = bytearray()
        depth = 1
        k = i + 1
        simple = {0x6e: 0x0a, 0x72: 0x0d, 0x74: 0x09, 0x62: 0x08,
                  0x66: 0x0c, 0x28: 0x28, 0x29: 0x29, 0x5c: 0x5c}
        while k < len(data) and depth > 0:
            ch = data[k]
            if ch == 0x5c:                      # backslash
                nxt = data[k + 1]
                if nxt in simple:
                    out.append(simple[nxt]); k += 2
                elif 0x30 <= nxt <= 0x37:       # octal (1-3 dígitos)
                    o = chr(nxt); k += 2; cnt = 1
                    while cnt < 3 and k < len(data) and 0x30 <= data[k] <= 0x37:
                        o += chr(data[k]); k += 1; cnt += 1
                    out.append(int(o, 8) & 0xFF)
                elif nxt in (0x0a, 0x0d):       # continuación de línea
                    k += 2
                    if nxt == 0x0d and k < len(data) and data[k] == 0x0a:
                        k += 1
                else:
                    out.append(nxt); k += 2
            elif ch == 0x28:                    # (
                depth += 1; out.append(ch); k += 1
            elif ch == 0x29:                    # )
                depth -= 1
                if depth > 0:
                    out.append(ch)
                k += 1
            else:
                out.append(ch); k += 1
        return bytes(out), k
    return b"", i


def _find_value_string(body: bytes, key: bytes):
    """Busca /O, /U, /OE, /UE (clave exacta, no /OE cuando pides /O)."""
    m = _re.search(key + rb"(?![A-Za-z])", body)
    if not m:
        return b""
    return _read_pdf_string(body, m.end())[0]


def extract_pdf_hash(path: str):
    """Devuelve (hash_estilo_$pdf$, modo_hashcat, info) para un PDF con
    contraseña de apertura. Lanza ValueError si no se puede."""
    data = open(path, "rb").read()
    mref = _re.search(rb"/Encrypt\s+(\d+)\s+\d+\s+R", data)
    if not mref:
        raise ValueError("El PDF no tiene contraseña de apertura (sin /Encrypt).")
    num = mref.group(1)
    mobj = _re.search(rb"(?<![0-9])" + _re.escape(num) + rb"\s+0\s+obj(.*?)endobj",
                      data, _re.S)
    body = mobj.group(1) if mobj else data

    def _int(key, default=None):
        m = _re.search(key + rb"\s*(-?\d+)", body)
        return int(m.group(1)) if m else default

    V = _int(rb"/V", 0) or 0
    R = _int(rb"/R", 0) or 0
    # Longitud de clave en BITS (no confundir con el /Length en bytes del
    # crypt filter). Se deduce de V/R para evitar ese error.
    if R >= 5 or V >= 5:
        length = 256
    elif V == 4:
        length = 128
    elif V == 2:
        length = _int(rb"/Length", 128) or 128
    else:
        length = 40
    P = _int(rb"/P", 0) or 0
    em = 0 if _re.search(rb"/EncryptMetadata\s+false", body) else 1
    O = _find_value_string(body, rb"/O")
    U = _find_value_string(body, rb"/U")
    if not O or not U or not R:
        raise ValueError("No pude leer los campos de cifrado del PDF.")

    mid = _re.search(rb"/ID\s*\[", data)
    idb = _read_pdf_string(data, mid.end())[0] if mid else b""

    # P como entero con signo de 32 bits
    P = (P & 0xFFFFFFFF)
    if P >= 0x80000000:
        P -= 0x100000000

    if R >= 5:
        U = U[:48]; O = O[:48]
    else:
        U = U[:32]; O = O[:32]

    mode = {2: 10400, 3: 10500, 4: 10500, 5: 10600, 6: 10700}.get(R, 10500)
    h = (f"$pdf${V}*{R}*{length}*{P}*{em}*"
         f"{len(idb)}*{idb.hex()}*"
         f"{len(U)}*{U.hex()}*"
         f"{len(O)}*{O.hex()}")
    info = {"V": V, "R": R, "length": length, "mode": mode}
    return h, mode, info


def find_hashcat():
    return _shutil.which("hashcat") or _shutil.which("hashcat.exe")


def find_john():
    return _shutil.which("john") or _shutil.which("john.exe")
