#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""
pdf-recover: recuperación de la contraseña de apertura de PDFs propios.

Uso previsto: recuperar el acceso a documentos de los que tú eres el
propietario y cuya contraseña has olvidado. No lo uses contra archivos
que no te pertenezcan.

Estrategia:
  1. Prueba candidatos directamente contra el PDF con pikepdf (soporta
     RC4 y AES-128/256). No necesita John the Ripper ni hashcat.
  2. Genera candidatos a partir de "pistas" (palabras, fechas, números)
     aplicando mutaciones típicas: mayúsculas, leetspeak, sufijos/prefijos,
     años, combinaciones y palabra invertida.
  3. Opcionalmente consume un diccionario externo (rockyou, etc.) y/o
     prueba PINs numéricos por fuerza bruta.
"""

from __future__ import annotations

import argparse
import itertools
import sys
import time
from pathlib import Path

try:
    import pikepdf
except ImportError:
    sys.exit("Falta pikepdf. Instala con:  python -m pip install pikepdf")


LEET = {"a": "@4", "e": "3", "i": "1!", "o": "0", "s": "$5", "t": "7", "b": "8"}


# --------------------------------------------------------------------------- #
# Prueba de una contraseña contra el PDF
# --------------------------------------------------------------------------- #
def is_encrypted(path: str) -> bool:
    try:
        with pikepdf.open(path):
            return False  # abrió sin contraseña -> no cifrado (o sin user pw)
    except pikepdf.PasswordError:
        return True


def try_password(path: str, pw: str) -> bool:
    try:
        with pikepdf.open(path, password=pw):
            return True
    except pikepdf.PasswordError:
        return False


# --------------------------------------------------------------------------- #
# Mutaciones
# --------------------------------------------------------------------------- #
def case_variants(word: str):
    yield word
    yield word.lower()
    yield word.upper()
    yield word.capitalize()


def leet_variants(word: str, max_subs: int = 2):
    """Genera variantes leet sustituyendo hasta `max_subs` posiciones."""
    positions = [i for i, c in enumerate(word.lower()) if c in LEET]
    if not positions:
        return
    # elegir subconjuntos de posiciones a sustituir (1..max_subs)
    for r in range(1, min(max_subs, len(positions)) + 1):
        for combo in itertools.combinations(positions, r):
            # para cada posición, cada reemplazo posible
            choices = [LEET[word[i].lower()] for i in combo]
            for repl in itertools.product(*choices):
                chars = list(word)
                for pos, ch in zip(combo, repl):
                    chars[pos] = ch
                yield "".join(chars)


def affixed(word: str, prefixes, suffixes):
    yield word
    for s in suffixes:
        yield word + s
    for p in prefixes:
        yield p + word
    for p in suffixes:
        for s in suffixes:
            yield word + p + s  # dobles sufijos (ej. "Casa2024!")


def generate(bases, years, numbers, symbols, use_leet, combine, reverse,
             min_len, max_len):
    """Generador perezoso de candidatos, con deduplicado."""
    seen: set[str] = set()

    suffixes = [""]
    suffixes += [str(y) for y in years]
    suffixes += [str(n) for n in numbers]
    suffixes += list(symbols)
    # combinaciones número+símbolo frecuentes
    suffixes += [str(n) + s for n in numbers for s in symbols]
    suffixes += [str(y) + s for y in years for s in symbols]
    prefixes = [""] + list(symbols)

    roots = list(bases)
    if combine:
        roots += [a + b for a, b in itertools.permutations(bases, 2)]
    if reverse:
        roots += [b[::-1] for b in bases]

    def emit(cand: str):
        if not (min_len <= len(cand) <= max_len):
            return None
        if cand in seen:
            return None
        seen.add(cand)
        return cand

    for root in roots:
        case_opts = set(case_variants(root))
        if use_leet:
            for cv in list(case_opts):
                case_opts.update(leet_variants(cv))
        for form in case_opts:
            for cand in affixed(form, prefixes, suffixes):
                out = emit(cand)
                if out is not None:
                    yield out


def numeric_pins(min_digits: int, max_digits: int):
    for d in range(min_digits, max_digits + 1):
        for n in range(10 ** d):
            yield str(n).zfill(d)


def wordlist_iter(path: str):
    with open(path, "r", encoding="utf-8", errors="ignore") as fh:
        for line in fh:
            pw = line.rstrip("\n\r")
            if pw:
                yield pw


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def parse_args():
    p = argparse.ArgumentParser(
        description="Recupera la contraseña de apertura de un PDF propio.")
    p.add_argument("pdf", help="ruta a un PDF cifrado, o a una CARPETA (lote recursivo)")
    p.add_argument("-w", "--base-word", action="append", default=[],
                   metavar="PALABRA",
                   help="palabra base (repetible): nombres, mascotas, etc.")
    p.add_argument("-y", "--year", action="append", type=int, default=[],
                   metavar="AÑO", help="año significativo (repetible)")
    p.add_argument("-n", "--number", action="append", default=[],
                   metavar="NUM", help="número/sufijo frecuente (repetible)")
    p.add_argument("--symbols", default="!._-@#",
                   help="símbolos a probar como sufijo/prefijo (por defecto: !._-@#)")
    p.add_argument("--leet", action="store_true", help="activar variantes leetspeak")
    p.add_argument("--combine", action="store_true",
                   help="combinar pares de palabras base")
    p.add_argument("--reverse", action="store_true",
                   help="probar también las palabras invertidas")
    p.add_argument("--min-len", type=int, default=1)
    p.add_argument("--max-len", type=int, default=64)
    p.add_argument("--wordlist", help="diccionario externo (una contraseña por línea)")
    p.add_argument("--pins", metavar="MIN:MAX",
                   help="probar PINs numéricos, ej. 4:6 para 4 a 6 dígitos")
    p.add_argument("--max-tries", type=int, default=0,
                   help="límite de intentos (0 = sin límite)")
    p.add_argument("-q", "--quiet", action="store_true",
                   help="no mostrar progreso")
    p.add_argument("--replace", action="store_true",
                   help="en lote: reemplazar los originales (por defecto crea copias « SIN CLAVE »)")
    return p.parse_args()


def candidate_stream(args):
    """Encadena todas las fuentes de candidatos según los argumentos."""
    if args.wordlist:
        yield from wordlist_iter(args.wordlist)
    if args.base_word:
        yield from generate(
            bases=args.base_word, years=args.year, numbers=args.number,
            symbols=args.symbols, use_leet=args.leet, combine=args.combine,
            reverse=args.reverse, min_len=args.min_len, max_len=args.max_len)
    if args.pins:
        lo, hi = (int(x) for x in args.pins.split(":"))
        yield from numeric_pins(lo, hi)


def main():
    args = parse_args()
    target = Path(args.pdf)
    if not target.exists():
        sys.exit(f"No existe la ruta: {target}")

    if target.is_dir():
        run_batch(target, args)
    else:
        run_single(str(target), args)


def crack(path: str, args):
    """Prueba candidatos contra `path`. Devuelve (password|None, intentos)."""
    start = time.time()
    tries = 0
    for pw in candidate_stream(args):
        tries += 1
        if not args.quiet and tries % 500 == 0:
            rate = tries / (time.time() - start + 1e-9)
            print(f"    {tries:,} probados  ({rate:,.0f}/s)  último: {pw!r}",
                  file=sys.stderr)
        if try_password(path, pw):
            return pw, tries
        if args.max_tries and tries >= args.max_tries:
            break
    return None, tries


def decrypt(path: str, pw: str, replace: bool) -> str:
    """Escribe una copia descifrada; devuelve la ruta resultante."""
    if replace:
        tmp = path + ".freethepdf.tmp"
        with pikepdf.open(path, password=pw) as pdf:
            pdf.save(tmp)
        import os
        os.replace(tmp, path)   # el original ya está cerrado
        return path
    out = path[:-4] + " SIN CLAVE.pdf" if path.lower().endswith(".pdf") \
        else path + " SIN CLAVE.pdf"
    with pikepdf.open(path, password=pw) as pdf:
        pdf.save(out)
    return out


def pdf_status(path: str) -> str:
    """'abierto' (sin protección) | 'permisos' (solo edición) | 'apertura'."""
    try:
        with pikepdf.open(path) as pdf:
            return "permisos" if pdf.is_encrypted else "abierto"
    except pikepdf.PasswordError:
        return "apertura"


def run_single(pdf: str, args):
    st = pdf_status(pdf)
    if st == "abierto":
        print("Este PDF no tiene ninguna protección (apertura ni edición).")
        return
    if st == "permisos":
        out = decrypt(pdf, "", args.replace)   # abre sin clave; reguardar lo libera
        print(f"[+] Solo tenía contraseña de EDICIÓN/permisos. Quitada -> {out}")
        return
    # st == "apertura"
    print(f"[*] PDF con contraseña de apertura. Probando candidatos contra {pdf} ...")
    pw, tries = crack(pdf, args)
    if pw is None:
        print(f"\n[-] Sin suerte tras {tries:,} intentos.")
        print("    Añade más pistas (--base-word, --year, --number),")
        print("    activa --leet / --combine, o prueba un --wordlist mayor.")
        return
    print("\n" + "=" * 48)
    print(f"[+] CONTRASEÑA ENCONTRADA: {pw!r}  (tras {tries:,} intentos)")
    out = decrypt(pdf, pw, args.replace)       # quita apertura Y permisos
    print(f"[+] PDF descifrado guardado en: {out}")
    print("=" * 48)


def run_batch(folder: Path, args):
    pdfs = sorted(p for p in folder.rglob("*.pdf")
                  if "SIN CLAVE" not in p.name.upper())
    print(f"[*] Lote: {len(pdfs)} PDF(s) bajo {folder}")
    print("-" * 56)
    ap = perm = ya = fail = 0
    for p in pdfs:
        sp = str(p)
        rel = p.relative_to(folder)
        st = pdf_status(sp)
        if st == "abierto":
            ya += 1
            if not args.quiet:
                print(f"[ya libre  ] {rel}")
            continue
        if st == "permisos":
            decrypt(sp, "", args.replace)
            perm += 1
            print(f"[EDICION   ] {rel}")
            continue
        pw, tries = crack(sp, args)
        if pw is None:
            fail += 1
            print(f"[FALLA     ] {rel}  ({tries:,} intentos)")
            continue
        decrypt(sp, pw, args.replace)
        ap += 1
        print(f"[APERTURA {pw:<10}] {rel}")
    print("-" * 56)
    accion = "reemplazados" if args.replace else "copias « SIN CLAVE »"
    print(f"Apertura: {ap}  ·  Edición: {perm}  ·  ya libres: {ya}  ·  sin suerte: {fail}  ({accion})")


if __name__ == "__main__":
    main()
