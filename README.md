# 🔓 FREE THE PDF

Caja de herramientas **sencilla** para tus PDFs, con **visor incluido**.
Funciona en **Windows** y **Mac**.

> ⚠️ **Uso legítimo.** Úsala solo con documentos que te pertenecen o que estás
> autorizado a abrir. No sirve para “romper” documentos de terceros.

![Vista de FREE THE PDF](docs/preview.png)

## Qué hace

| Herramienta | Descripción |
|-------------|-------------|
| 🔓 **Liberar** | Quita la contraseña de **apertura** y/o la de **edición/permisos** |
| 🔒 **Proteger** | Pone contraseña de apertura (AES-256) |
| 🔗 **Unir** | Combina varios PDFs en uno |
| ✂️ **Dividir** | Separa por página o por rangos (`1-3,5,8-10`) |
| 🗜️ **Comprimir** | Optimiza y reduce el tamaño (si no reduce, deja el original intacto) |
| 🧹 **Metadatos** | Borra autor, título, software y datos XMP |
| 🔎 **Adivinar** | Si **no** conoces la clave de apertura: la busca con un **diccionario incluido** + mutaciones y PINs (con progreso y cancelar) |
| 👁️ **Visor** | Previsualiza las páginas, con navegación y zoom |

Todo funciona **en lote** (varios archivos y carpetas, incluidas subcarpetas),
con **arrastrar y soltar**, y puedes elegir **reemplazar los originales** o
**crear copias nuevas**.

---

## Opción A — Descargar la app (lo más fácil)

1. Ve a **[Releases](../../releases)**.
2. Descarga el de tu sistema:
   - **Windows:** `FREE-THE-PDF-Windows.zip`
   - **Mac:** `FREE-THE-PDF-macOS.zip`
3. Descomprime y abre **FREE THE PDF**.

*(En Mac, la primera vez: clic derecho → Abrir, para saltar el aviso de
desarrollador no identificado.)*

## Opción B — Ejecutar desde el código (si ya tienes Python)

Doble clic en el instalador de tu sistema (instala lo necesario y abre la app):
- **Windows:** `FREE-THE-PDF-Windows.bat`
- **Mac:** `FREE-THE-PDF-Mac.command`  *(primera vez: `chmod +x FREE-THE-PDF-Mac.command`)*

O manual:
```bash
pip install -r requirements.txt
python app.py
```

---

## Cómo se usa

1. **Arrastra y suelta** tus PDFs o carpetas (o usa *Agregar PDF… / carpeta…*).
   Las carpetas se procesan en lote, incluidas subcarpetas.
2. Selecciona un PDF en la lista para **verlo** en el panel derecho.
3. Abre la **pestaña** de la acción que quieras y pulsa su botón.
4. Marca **“Reemplazar originales”** si no quieres copias nuevas.

### Los dos tipos de contraseña (ambos soportados)

| Tipo | Qué pasa | ¿Necesitas la clave? |
|------|----------|----------------------|
| **Apertura** | El PDF pide clave al abrirlo | Sí — escríbela o deja que pruebe variantes de la contraseña/pistas |
| **Edición / permisos** | Abre, pero no deja editar/imprimir/copiar | **No** — se quita sola |

#### ¿No recuerdas la contraseña de apertura?

Usa la pestaña **Adivinar**. Trae **varios diccionarios incluidos** (no
necesitas conseguir nada), les aplica mutaciones (años, símbolos, leet,
mayúsculas) y, si quieres, prueba **PINs numéricos**. Usa **todos los núcleos**
de tu CPU. Tiene un círculo de progreso con el contador y botón de cancelar.

**Diccionarios incluidos** (ver `wordlists/CREDITS.md`): una lista propia en
español más listas curadas de **[SecLists](https://github.com/danielmiessler/SecLists)**
(MIT): top 10k, darkweb-10k, probable-12k, NCSC-100k y xato-100k. En la descarga
de Windows se añade suelta la de **1 millón**.

**¿Quieres una lista más grande (p. ej. rockyou)?** No hace falta recompilar:
copia tu `.txt` dentro de la carpeta **`wordlists/`** que está **junto al
ejecutable** y la app la usará automáticamente.

> **La verdad sobre la velocidad.** El límite NO es leer la lista (eso es
> instantáneo), sino la prueba **AES** de cada contraseña: ~200 claves/s por
> núcleo (~500/s en paralelo). Cambiar el formato del `.txt` no acelera nada.
> Por eso es un ataque **dirigido**: funciona con contraseñas comunes o
> cercanas a tus pistas, no con claves largas y aleatorias. Para fuerza bruta
> masiva de verdad (millones/seg) se usa **hashcat/John con GPU**, que es una
> herramienta aparte.

---

## Versión de terminal (CLI)

`pdf_recover.py` recupera la contraseña de apertura por diccionario con
mutaciones (útil cuando no la recuerdas), y también en lote:

```bash
python pdf_recover.py documento.pdf -w palabra -y 2023 --leet --combine
python pdf_recover.py "C:\ruta\a\carpeta" -w RFCDELAEMPRESA --replace
```

Soporta **RC4 y AES-128/256** vía [pikepdf](https://github.com/pikepdf/pikepdf).
A ~200–300 claves/s: ideal para pistas dirigidas, no para claves largas
aleatorias (para eso, `hashcat` con GPU).

---

## Dependencias

- `pikepdf` — obligatorio (manipulación de PDFs)
- `tkinterdnd2` — opcional (arrastrar y soltar)
- `pypdfium2` + `pillow` — opcional (visor integrado)

Si faltan las opcionales, la app sigue funcionando (sin esa comodidad).

## Licencia

MIT — ver [LICENSE](LICENSE). Hecho con cariño para liberar PDFs atrapados.
