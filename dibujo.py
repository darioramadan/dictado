"""Dibujos con GDI+ fuera de pantalla: el ícono de la app (.ico y bandeja) e imágenes suavizadas para la ventana
de ajustes (interruptores, botones, teclas), que Tk sola dibuja con bordes serruchados.
"""
import base64, ctypes, os, struct, zlib
from ctypes import wintypes as wt

from barra import V, F, PointF, StartupInput, gdip, argb, dibujar_microfono, AZUL

_iniciado = False


def _iniciar():
    global _iniciado
    if not _iniciado:
        tok = ctypes.c_size_t()
        gdip.GdiplusStartup(ctypes.byref(tok), ctypes.byref(StartupInput(1, None, False, False)), None)
        _iniciado = True


def render(w, h, fn):
    """Dibuja con fn(g) en un lienzo transparente de w×h px y devuelve RGBA (sin premultiplicar, de arriba abajo)."""
    _iniciar()
    buf = (ctypes.c_ubyte * (w * h * 4))()
    img, g = V(), V()
    gdip.GdipCreateBitmapFromScan0(w, h, w * 4, 0xE200B, buf, ctypes.byref(img))  # PARGB
    gdip.GdipGetImageGraphicsContext(img, ctypes.byref(g))
    gdip.GdipSetSmoothingMode(g, 4)
    gdip.GdipSetPixelOffsetMode(g, 4)
    fn(g)
    gdip.GdipDeleteGraphics(g)
    gdip.GdipDisposeImage(img)
    bgra = bytes(buf)
    out = bytearray(len(bgra))
    for i in range(0, len(bgra), 4):
        b, gg, r, a = bgra[i], bgra[i + 1], bgra[i + 2], bgra[i + 3]
        if a:
            if a < 255:
                r, gg, b = min(255, r * 255 // a), min(255, gg * 255 // a), min(255, b * 255 // a)
            out[i:i + 4] = bytes((r, gg, b, a))
    return out


def png(w, h, rgba):
    filas = b''.join(b'\0' + bytes(rgba[y * w * 4:(y + 1) * w * 4]) for y in range(h))

    def trozo(tipo, datos):
        return struct.pack('>I', len(datos)) + tipo + datos + struct.pack('>I', zlib.crc32(tipo + datos) & 0xFFFFFFFF)
    return (b'\x89PNG\r\n\x1a\n' + trozo(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0))
            + trozo(b'IDAT', zlib.compress(filas, 6)) + trozo(b'IEND', b''))


def png_b64(w, h, fn):
    return base64.b64encode(png(w, h, render(w, h, fn)))


# --- Formas ------------------------------------------------------------------------------
def camino_redondeado(x, y, w, h, r):
    r = max(0.01, min(r, w / 2, h / 2))
    p = V()
    gdip.GdipCreatePath(0, ctypes.byref(p))
    gdip.GdipAddPathArc(p, x, y, 2 * r, 2 * r, 180, 90)
    gdip.GdipAddPathArc(p, x + w - 2 * r, y, 2 * r, 2 * r, 270, 90)
    gdip.GdipAddPathArc(p, x + w - 2 * r, y + h - 2 * r, 2 * r, 2 * r, 0, 90)
    gdip.GdipAddPathArc(p, x, y + h - 2 * r, 2 * r, 2 * r, 90, 90)
    gdip.GdipClosePathFigure(p)
    return p


def redondeado(g, x, y, w, h, r, relleno=None, borde=None, ancho=1.0):
    p = camino_redondeado(x, y, w, h, r)
    if relleno is not None:
        b = V()
        gdip.GdipCreateSolidFill(relleno, ctypes.byref(b))
        gdip.GdipFillPath(g, b, p)
        gdip.GdipDeleteBrush(b)
    if borde is not None:
        lp = V()
        gdip.GdipCreatePen1(borde, ancho, 0, ctypes.byref(lp))
        gdip.GdipDrawPath(g, lp, p)
        gdip.GdipDeletePen(lp)
    gdip.GdipDeletePath(p)


def circulo(g, cx, cy, r, color):
    b = V()
    gdip.GdipCreateSolidFill(color, ctypes.byref(b))
    gdip.GdipFillEllipse(g, b, cx - r, cy - r, 2 * r, 2 * r)
    gdip.GdipDeleteBrush(b)


# --- Ícono ---------------------------------------------------------------------------------
def dibujar_icono(n):
    """Cuadrado redondeado casi negro con el micrófono azul (como la pastilla). Diseñado en 24×24."""
    def fn(g):
        gdip.GdipScaleWorldTransform(g, n / 24, n / 24, 0)
        redondeado(g, 0.5, 0.5, 23, 23, 6.5, argb((22, 23, 28), 255), argb((255, 255, 255), 40), 1.0)
        dibujar_microfono(g, 12, 12.2, argb(AZUL, 255), 2.0 if n < 40 else 1.7)
    return render(n, n, fn)


def _entrada_ico(n, rgba):
    """Imagen de un .ico: BITMAPINFOHEADER + BGRA de abajo hacia arriba + máscara AND vacía."""
    cab = struct.pack('<IiiHHIIiiII', 40, n, 2 * n, 1, 32, 0, 0, 0, 0, 0, 0)
    filas = []
    for y in range(n - 1, -1, -1):
        fila = bytearray(rgba[y * n * 4:(y + 1) * n * 4])
        fila[0::4], fila[2::4] = fila[2::4], fila[0::4]  # RGBA -> BGRA
        filas.append(bytes(fila))
    mascara = b'\0' * (((n + 31) // 32) * 4 * n)
    return cab + b''.join(filas) + mascara


def guardar_ico(ruta=None, tamanos=(16, 20, 24, 32, 40, 48, 64, 256)):
    from config import ICONO
    ruta = ruta or ICONO
    imgs = [(n, _entrada_ico(n, dibujar_icono(n))) for n in tamanos]
    cab = struct.pack('<HHH', 0, 1, len(imgs))
    desplazamiento = 6 + 16 * len(imgs)
    dirs, datos = b'', b''
    for n, d in imgs:
        dirs += struct.pack('<BBBBHHII', n % 256, n % 256, 0, 0, 1, 32, len(d), desplazamiento + len(datos))
        datos += d
    with open(ruta, 'wb') as f:
        f.write(cab + dirs + datos)


def asegurar_ico():
    from config import ICONO
    if not os.path.exists(ICONO):
        guardar_ico()


_u = ctypes.WinDLL('user32')
_u.CreateIconFromResourceEx.argtypes = [ctypes.c_char_p, wt.DWORD, wt.BOOL, wt.DWORD, ctypes.c_int, ctypes.c_int,
                                        wt.UINT]
_u.CreateIconFromResourceEx.restype = wt.HICON


def hicon(n):
    d = _entrada_ico(n, dibujar_icono(n))
    return _u.CreateIconFromResourceEx(d, len(d), True, 0x00030000, n, n, 0)
