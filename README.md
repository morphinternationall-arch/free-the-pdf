# 🔓 FREE THE PDF

App sencilla para **quitar las contraseñas de tus propios PDFs** — tanto la de
**apertura** como la de **edición/permisos** (por ejemplo estados de cuenta del
banco, cuya clave suele derivarse de un dato que conoces, como el RFC).
Funciona en **Windows** y **Mac**.

> ⚠️ **Uso legítimo.** Úsala solo con documentos que te pertenecen o que estás
> autorizado a abrir. No sirve para “romper” documentos de terceros.

![Vista de FREE THE PDF](docs/preview.png)

---

## Opción A — Descargar la app (lo más fácil, sin instalar nada técnico)

1. Ve a la pestaña **[Releases](../../releases)**.
2. Descarga el archivo de tu sistema:
   - **Windows:** `FREE-THE-PDF-Windows.zip`
   - **Mac:** `FREE-THE-PDF-macOS.zip`
3. Descomprime y abre la aplicación **FREE THE PDF**.

*(En Mac, la primera vez: clic derecho → Abrir, para saltar el aviso de
desarrollador no identificado.)*

## Opción B — Ejecutar desde el código (si ya tienes Python)

1. Descarga este repositorio.
2. Abre el instalador de tu sistema con doble clic:
   - **Windows:** `FREE-THE-PDF-Windows.bat`
   - **Mac:** `FREE-THE-PDF-Mac.command`
     *(si no abre: en Terminal `chmod +x FREE-THE-PDF-Mac.command` una vez)*

Instala lo necesario la primera vez y abre la app.

---

## Cómo se usa

1. **Arrastra y suelta** tus PDFs o carpetas en la zona de la app (o usa los
   botones *Agregar PDF…* / *Agregar carpeta…*). Puedes soltar **varios a la
   vez**, y las carpetas se procesan **en lote, incluidas las subcarpetas**.
2. Escribe el **RFC o la contraseña** (si la conoces). Para estados de cuenta
   del banco, suele ser el RFC del titular — la app prueba automáticamente sus
   variantes (mayúsculas, con y sin homoclave).
3. (Opcional) Añade **pistas** separadas por coma: nombres, años…
4. Marca si quieres **reemplazar los originales** o **crear copias “ SIN CLAVE ”**.
5. Pulsa **Desbloquear**.

> El arrastrar y soltar usa `tkinterdnd2`. Si no está instalado, la app funciona
> igual con los botones.

### Los dos tipos de contraseña (ambos soportados)

| Tipo | Qué pasa | ¿Necesitas la clave? |
|------|----------|----------------------|
| **Apertura** | El PDF te pide clave al abrirlo | Sí — escríbela o deja que la app pruebe variantes del RFC/pistas |
| **Edición / permisos** | El PDF abre, pero no deja editar, imprimir o copiar | **No** — la app la quita sola |

La app detecta automáticamente cuál tiene cada PDF y hace lo correcto.

### En lote desde la terminal

```bash
# Toda una carpeta (recursivo); crea copias « SIN CLAVE »
python pdf_recover.py "C:\ruta\a\carpeta" -w RFCDELAEMPRESA

# …o reemplazando los originales
python pdf_recover.py "C:\ruta\a\carpeta" -w RFCDELAEMPRESA --replace
```

---

## ¿Y la versión de línea de comandos?

Incluimos `pdf_recover.py`, una herramienta de terminal para ataques de
diccionario con mutaciones (útil cuando no recuerdas la contraseña exacta):

```bash
python pdf_recover.py documento.pdf -w palabra -y 2023 --leet --combine
```

Soporta cifrado **RC4 y AES-128/256** vía [pikepdf](https://github.com/pikepdf/pikepdf).
Nota: va a ~200–300 claves/s, ideal para pistas dirigidas, no para claves largas
aleatorias (para eso, `hashcat` con GPU).

---

## Licencia

MIT — ver [LICENSE](LICENSE). Hecho con cariño para liberar PDFs atrapados.
