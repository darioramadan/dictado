"""Barra flotante del dictado (variante A diseñada con Gemini/Nano Banana, inspirada en Rayo Flow).

Pastilla de vidrio casi negra, micrófono azul y barritas hielo→azul que siguen la voz. Se dibuja con GDI+
(viene con Windows) sobre una ventana "layered": bordes suavizados, transparencia real y sombra.
Sin foco, sin botón en la barra de tareas y los clics la atraviesan.

Estados (los pone dictado.py en `estado['modo']`): oculto | grabando | procesando | listo | error.
Medidas en píxeles lógicos (se escalan con el DPI del monitor donde está el mouse).
"""
import ctypes, math, time
from ctypes import wintypes as wt

import config

user32 = ctypes.WinDLL('user32', use_last_error=True)
gdi32 = ctypes.WinDLL('gdi32')
gdip = ctypes.WinDLL('gdiplus')
kernel32 = ctypes.WinDLL('kernel32')
try:
    shcore = ctypes.WinDLL('shcore')
except OSError:
    shcore = None

V, F, I, U = ctypes.c_void_p, ctypes.c_float, ctypes.c_int, ctypes.c_uint
PV = ctypes.POINTER(V)


class PointF(ctypes.Structure):
    _fields_ = [('x', F), ('y', F)]


class StartupInput(ctypes.Structure):
    _fields_ = [('version', ctypes.c_uint32), ('cb', V), ('nobg', wt.BOOL), ('nocodecs', wt.BOOL)]


class BLEND(ctypes.Structure):
    _fields_ = [('op', ctypes.c_byte), ('flags', ctypes.c_byte), ('alpha', ctypes.c_ubyte), ('fmt', ctypes.c_byte)]


class BMIH(ctypes.Structure):
    _fields_ = [('biSize', wt.DWORD), ('biWidth', ctypes.c_long), ('biHeight', ctypes.c_long),
                ('biPlanes', wt.WORD), ('biBitCount', wt.WORD), ('biCompression', wt.DWORD),
                ('biSizeImage', wt.DWORD), ('biXPelsPerMeter', ctypes.c_long), ('biYPelsPerMeter', ctypes.c_long),
                ('biClrUsed', wt.DWORD), ('biClrImportant', wt.DWORD)]


class MONITORINFO(ctypes.Structure):
    _fields_ = [('cbSize', wt.DWORD), ('rcMonitor', wt.RECT), ('rcWork', wt.RECT), ('dwFlags', wt.DWORD)]


def _sig(dll, nombre, *args, res=I):
    f = getattr(dll, nombre)
    f.argtypes, f.restype = list(args), res
    return f


_sig(gdip, 'GdiplusStartup', ctypes.POINTER(ctypes.c_size_t), ctypes.POINTER(StartupInput), V)
_sig(gdip, 'GdipCreateBitmapFromScan0', I, I, I, I, V, PV)
_sig(gdip, 'GdipGetImageGraphicsContext', V, PV)
_sig(gdip, 'GdipSetSmoothingMode', V, I)
_sig(gdip, 'GdipSetPixelOffsetMode', V, I)
_sig(gdip, 'GdipGraphicsClear', V, U)
_sig(gdip, 'GdipResetWorldTransform', V)
_sig(gdip, 'GdipTranslateWorldTransform', V, F, F, I)
_sig(gdip, 'GdipScaleWorldTransform', V, F, F, I)
_sig(gdip, 'GdipCreatePath', I, PV)
_sig(gdip, 'GdipDeletePath', V)
_sig(gdip, 'GdipAddPathArc', V, F, F, F, F, F, F)
_sig(gdip, 'GdipClosePathFigure', V)
_sig(gdip, 'GdipFillPath', V, V, V)
_sig(gdip, 'GdipDrawPath', V, V, V)
_sig(gdip, 'GdipCreateSolidFill', U, PV)
_sig(gdip, 'GdipCreateLineBrush', ctypes.POINTER(PointF), ctypes.POINTER(PointF), U, U, I, PV)
_sig(gdip, 'GdipDeleteBrush', V)
_sig(gdip, 'GdipCreatePen1', U, F, I, PV)
_sig(gdip, 'GdipSetPenStartCap', V, I)
_sig(gdip, 'GdipSetPenEndCap', V, I)
_sig(gdip, 'GdipSetPenLineJoin', V, I)
_sig(gdip, 'GdipDeletePen', V)
_sig(gdip, 'GdipDrawLine', V, V, F, F, F, F)
_sig(gdip, 'GdipDrawLines', V, V, ctypes.POINTER(PointF), I)
_sig(gdip, 'GdipDrawArc', V, V, F, F, F, F, F, F)
_sig(gdip, 'GdipFillEllipse', V, V, F, F, F, F)
_sig(gdip, 'GdipDeleteGraphics', V)
_sig(gdip, 'GdipDisposeImage', V)

WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)


class WNDCLASSW(ctypes.Structure):
    _fields_ = [('style', wt.UINT), ('proc', WNDPROC), ('ce', I), ('we', I), ('inst', wt.HINSTANCE),
                ('icon', wt.HICON), ('cur', wt.HANDLE), ('bg', wt.HBRUSH), ('menu', wt.LPCWSTR), ('name', wt.LPCWSTR)]


_sig(user32, 'DefWindowProcW', wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM, res=ctypes.c_ssize_t)
_sig(user32, 'RegisterClassW', ctypes.POINTER(WNDCLASSW), res=wt.ATOM)
_sig(user32, 'CreateWindowExW', wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, I, I, I, I, wt.HWND, wt.HMENU,
     wt.HINSTANCE, V, res=wt.HWND)
_sig(user32, 'UpdateLayeredWindow', wt.HWND, wt.HDC, ctypes.POINTER(wt.POINT), ctypes.POINTER(wt.SIZE), wt.HDC,
     ctypes.POINTER(wt.POINT), wt.COLORREF, ctypes.POINTER(BLEND), wt.DWORD, res=wt.BOOL)
_sig(user32, 'ShowWindow', wt.HWND, I, res=wt.BOOL)
_sig(user32, 'SetWindowPos', wt.HWND, wt.HWND, I, I, I, I, U, res=wt.BOOL)
_sig(user32, 'SetTimer', wt.HWND, ctypes.c_size_t, U, V, res=ctypes.c_size_t)
_sig(user32, 'GetMessageW', ctypes.POINTER(wt.MSG), wt.HWND, U, U, res=wt.BOOL)
_sig(user32, 'DispatchMessageW', ctypes.POINTER(wt.MSG), res=ctypes.c_ssize_t)
_sig(user32, 'MonitorFromPoint', wt.POINT, wt.DWORD, res=wt.HMONITOR)
_sig(user32, 'GetMonitorInfoW', wt.HMONITOR, ctypes.POINTER(MONITORINFO), res=wt.BOOL)
_sig(user32, 'GetCursorPos', ctypes.POINTER(wt.POINT), res=wt.BOOL)
_sig(kernel32, 'GetModuleHandleW', wt.LPCWSTR, res=wt.HMODULE)
if shcore:
    _sig(shcore, 'GetDpiForMonitor', wt.HMONITOR, I, ctypes.POINTER(U), ctypes.POINTER(U))
_sig(gdi32, 'CreateCompatibleDC', wt.HDC, res=wt.HDC)
_sig(gdi32, 'CreateDIBSection', wt.HDC, V, U, PV, wt.HANDLE, wt.DWORD, res=wt.HBITMAP)
_sig(gdi32, 'SelectObject', wt.HDC, wt.HGDIOBJ, res=wt.HGDIOBJ)
_sig(gdi32, 'DeleteObject', wt.HGDIOBJ, res=wt.BOOL)

# --- Diseño (variante A) ---------------------------------------------------
AZUL = (77, 163, 255)           # #4DA3FF (antes ámbar #FFC738)
HIELO = (225, 238, 255)         # #E1EEFF
ROJO = (255, 107, 74)           # #FF6B4A
PW, PH = 110.0, 34.0            # pastilla abierta (grabando / transcribiendo)
IW, IH = 46.0, 9.0              # pastilla en reposo (como la de Wispr: avisa que la app está prendida)
W, H = 160, 64                  # ventana (deja lugar para la sombra)
CX = W / 2
TOPE = 8.0                      # borde de arriba de la pastilla dentro de la ventana; crece hacia abajo
MARGEN = 6                      # px entre el borde de arriba de la pantalla y la pastilla
N_BARRAS, PASO, BMIN, BMAX = 9, 6.0, 3.0, 18.0
T_ABRE, T_CIERRA, T_CAMBIO = 0.28, 0.26, 0.15


def argb(rgb, a):
    a = max(0, min(255, int(a)))
    return (a << 24) | (rgb[0] << 16) | (rgb[1] << 8) | rgb[2]


def mezcla(c1, c2, t):
    return tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))


def ease_out(p):  # ~cubic-bezier(0.22, 1, 0.36, 1)
    return 1 - (1 - p) ** 4


def ease_in_out(p):
    return 3 * p * p - 2 * p * p * p


def lerp(a, b, t):
    return a + (b - a) * t


def lapiz(color, ancho):
    p = V()
    gdip.GdipCreatePen1(color, ancho, 0, ctypes.byref(p))  # UnitWorld: escala con la transformación
    gdip.GdipSetPenStartCap(p, 2)
    gdip.GdipSetPenEndCap(p, 2)
    gdip.GdipSetPenLineJoin(p, 2)
    return p


def dibujar_microfono(g, x, y, color, ancho=1.5, tachado=False):
    """Micrófono de trazo fino (~14 px de alto) centrado en (x, y). También lo usa el ícono (dibujo.py)."""
    p = lapiz(color, ancho)
    path = V()  # cápsula vertical: dos arcos y dos rectas
    gdip.GdipCreatePath(0, ctypes.byref(path))
    gdip.GdipAddPathArc(path, x - 2.6, y - 6.8, 5.2, 5.2, 180, 180)
    gdip.GdipAddPathArc(path, x - 2.6, y - 1.6, 5.2, 5.2, 0, 180)
    gdip.GdipClosePathFigure(path)
    gdip.GdipDrawPath(g, p, path)
    gdip.GdipDeletePath(path)
    gdip.GdipDrawArc(g, p, x - 5.0, y - 4.4, 10.0, 9.0, 0, 180)  # soporte en U
    gdip.GdipDrawLine(g, p, x, y + 4.6, x, y + 6.8)                # pie
    gdip.GdipDrawLine(g, p, x - 2.6, y + 6.8, x + 2.6, y + 6.8)    # base
    if tachado:
        gdip.GdipDrawLine(g, p, x - 5.5, y - 6.5, x + 5.5, y + 6.5)
    gdip.GdipDeletePen(p)


class RECT(ctypes.Structure):
    _fields_ = [('left', ctypes.c_long), ('top', ctypes.c_long), ('right', ctypes.c_long), ('bottom', ctypes.c_long)]


_sig(user32, 'GetForegroundWindow', res=wt.HWND)
_sig(user32, 'GetWindowRect', wt.HWND, ctypes.POINTER(RECT), res=wt.BOOL)
_sig(user32, 'GetClassNameW', wt.HWND, wt.LPWSTR, I, res=I)
_sig(user32, 'MonitorFromWindow', wt.HWND, wt.DWORD, res=wt.HMONITOR)


def pantalla_completa():
    """True si la ventana de adelante ocupa todo su monitor (video, presentación, juego): ahí no se muestra
    la pastilla en reposo."""
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return False
    clase = ctypes.create_unicode_buffer(64)
    user32.GetClassNameW(hwnd, clase, 64)
    if clase.value in ('Progman', 'WorkerW', 'Shell_TrayWnd', 'DictadoBarra'):
        return False
    r = RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    mi = MONITORINFO(ctypes.sizeof(MONITORINFO))
    user32.GetMonitorInfoW(user32.MonitorFromWindow(hwnd, 2), ctypes.byref(mi))
    m = mi.rcMonitor
    return r.left <= m.left and r.top <= m.top and r.right >= m.right and r.bottom >= m.bottom


class Barra:
    def __init__(self, estado, log):
        self.estado, self.log = estado, log
        try:
            ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # per-monitor v2
        except Exception:
            pass
        tok = ctypes.c_size_t()
        gdip.GdiplusStartup(ctypes.byref(tok), ctypes.byref(StartupInput(1, None, False, False)), None)
        self.proc = WNDPROC(self._wndproc)
        inst = kernel32.GetModuleHandleW(None)
        user32.RegisterClassW(ctypes.byref(WNDCLASSW(proc=self.proc, inst=inst, name='DictadoBarra')))
        # LAYERED | TRANSPARENT (clics la atraviesan) | TOPMOST | TOOLWINDOW (sin botón) | NOACTIVATE (sin foco)
        ex = 0x80000 | 0x20 | 0x8 | 0x80 | 0x08000000
        self.hwnd = user32.CreateWindowExW(ex, 'DictadoBarra', 'Dictado', 0x80000000, 0, 0, W, H,
                                           None, None, inst, None)
        self.dc = gdi32.CreateCompatibleDC(None)
        self.escala, self.bmp, self.g = None, None, None
        self.pos = wt.POINT(0, 0)
        # animación
        self.visible = False         # la ventana está mostrada
        self.vis, self.vis_dir, self.vis_t0 = 0.0, 0, 0.0   # 0 = en reposo, 1 = abierta
        self.revisado, self.sucio, self.oculta_pc = 0.0, True, False
        self.version_cfg = config.VERSION
        self.contenido, self.anterior, self.cambio_t0 = 'grabando', None, 0.0
        self.alturas = [BMIN] * N_BARRAS
        self.nivel = 0.0
        self.t_prev = time.time()
        self.error_t0 = 0.0
        user32.SetTimer(self.hwnd, 1, 15, None)

    # --- ventana ----------------------------------------------------------
    def _wndproc(self, hwnd, msg, wp, lp):
        if msg == 0x0113:  # WM_TIMER
            try:
                self._cuadro()
            except Exception as e:
                self.log(f'error en barra: {e}')
            return 0
        return user32.DefWindowProcW(hwnd, msg, wp, lp)

    def correr(self):
        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.DispatchMessageW(ctypes.byref(msg))

    def _ubicar(self):
        """Arriba al centro del monitor donde está el mouse."""
        pt = wt.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        mon = user32.MonitorFromPoint(pt, 2)
        mi = MONITORINFO(ctypes.sizeof(MONITORINFO))
        user32.GetMonitorInfoW(mon, ctypes.byref(mi))
        dpi = 96
        if shcore:
            dx, dy = U(), U()
            if shcore.GetDpiForMonitor(mon, 0, ctypes.byref(dx), ctypes.byref(dy)) == 0:
                dpi = dx.value
        s = dpi / 96
        if s != self.escala:
            self._superficie(s)
        r = mi.rcWork
        pw = int(W * s)
        pos = wt.POINT((r.left + r.right - pw) // 2, r.top + int((MARGEN - TOPE) * s))
        if (pos.x, pos.y) != (self.pos.x, self.pos.y):
            self.pos, self.sucio = pos, True

    def _superficie(self, s):
        self.escala = s
        if self.bmp:
            gdi32.DeleteObject(self.bmp)
        self.pw, self.ph = int(W * s), int(H * s)
        bmi = BMIH(ctypes.sizeof(BMIH), self.pw, -self.ph, 1, 32, 0)
        bits = V()
        self.bmp = gdi32.CreateDIBSection(self.dc, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
        self.bits = bits  # para las capturas de herramientas/capturas_barra.py
        gdi32.SelectObject(self.dc, self.bmp)
        gimg, g = V(), V()
        gdip.GdipCreateBitmapFromScan0(self.pw, self.ph, self.pw * 4, 0xE200B, bits, ctypes.byref(gimg))  # PARGB
        gdip.GdipGetImageGraphicsContext(gimg, ctypes.byref(g))
        gdip.GdipSetSmoothingMode(g, 4)    # antialias
        gdip.GdipSetPixelOffsetMode(g, 4)  # half: líneas nítidas
        self.g = g
        self.sucio = True

    def _presentar(self, opacidad):
        blend = BLEND(0, 0, int(255 * max(0.0, min(1.0, opacidad))), 1)
        user32.UpdateLayeredWindow(self.hwnd, None, ctypes.byref(self.pos), ctypes.byref(wt.SIZE(self.pw, self.ph)),
                                   self.dc, ctypes.byref(wt.POINT(0, 0)), 0, ctypes.byref(blend), 2)

    # --- primitivas GDI+ --------------------------------------------------
    def _pastilla_path(self, x, y, w, h):
        p = V()
        gdip.GdipCreatePath(0, ctypes.byref(p))
        gdip.GdipAddPathArc(p, x, y, h, h, 90, 180)
        gdip.GdipAddPathArc(p, x + w - h, y, h, h, 270, 180)
        gdip.GdipClosePathFigure(p)
        return p

    def _relleno(self, color):
        b = V()
        gdip.GdipCreateSolidFill(color, ctypes.byref(b))
        return b

    def _lapiz(self, color, ancho):
        return lapiz(color, ancho)

    def _linea(self, color, ancho, x1, y1, x2, y2):
        p = self._lapiz(color, ancho)
        gdip.GdipDrawLine(self.g, p, x1, y1, x2, y2)
        gdip.GdipDeletePen(p)

    def _punto(self, color, x, y, d):
        b = self._relleno(color)
        gdip.GdipFillEllipse(self.g, b, x - d / 2, y - d / 2, d, d)
        gdip.GdipDeleteBrush(b)

    def _microfono(self, x, y, rgb, a, tachado=False):
        dibujar_microfono(self.g, x, y, argb(rgb, a), 1.5, tachado)

    def _tilde(self, x, y, rgb, a):
        p = self._lapiz(argb(rgb, a), 1.8)
        pts = (PointF * 3)(PointF(x - 6, y + 0.2), PointF(x - 1.8, y + 4.2), PointF(x + 6.5, y - 4.5))
        gdip.GdipDrawLines(self.g, p, pts, 3)
        gdip.GdipDeletePen(p)

    # --- cuadro -------------------------------------------------------------
    def _cuadro(self):
        ahora = time.time()
        dt, self.t_prev = min(0.1, ahora - self.t_prev), ahora
        modo = self.estado['modo']
        if modo in ('listo', 'error') and ahora > self.estado.get('hasta', 0):
            modo = self.estado['modo'] = 'oculto'
        quiere = modo != 'oculto'

        # cada ~0,5 s: monitor del mouse, seguir arriba de todo y esconderse en pantalla completa
        if ahora - self.revisado > 0.5:
            self.revisado = ahora
            if self.vis <= 0:
                self._ubicar()
            if self.version_cfg != config.VERSION:  # cambiaron los ajustes (pausa, pastilla en reposo)
                self.version_cfg, self.sucio = config.VERSION, True
            # en reposo no se muestra si se apagó la pastilla o hay algo en pantalla completa
            self.oculta_pc = not quiere and self.vis <= 0 and (not config.CFG['pastilla'] or pantalla_completa())
            if self.visible:
                user32.SetWindowPos(self.hwnd, wt.HWND(-1), 0, 0, 0, 0, 0x1 | 0x2 | 0x10)  # topmost, sin foco
        if self.oculta_pc:
            if self.visible:
                user32.ShowWindow(self.hwnd, 0)
                self.visible = False
            return
        if not self.visible:
            if self.escala is None:
                self._ubicar()
            user32.SetWindowPos(self.hwnd, wt.HWND(-1), 0, 0, 0, 0, 0x1 | 0x2 | 0x10 | 0x40)  # mostrar sin foco
            self.visible, self.sucio = True, True

        # abrir / cerrar (la pastilla en reposo se estira hasta la pastilla completa)
        if quiere and self.vis_dir != 1 and self.vis < 1:
            if self.vis <= 0:
                self._ubicar()
                self.alturas = [BMIN] * N_BARRAS
                self.contenido, self.anterior = modo, None
            self.vis_dir, self.vis_t0 = 1, ahora - self.vis * T_ABRE
        elif not quiere and self.vis_dir != -1 and self.vis > 0:
            self.vis_dir, self.vis_t0 = -1, ahora - (1 - self.vis) * T_CIERRA
        if self.vis_dir == 1:
            self.vis = min(1.0, (ahora - self.vis_t0) / T_ABRE)
            if self.vis >= 1:
                self.vis_dir = 0
        elif self.vis_dir == -1:
            self.vis = max(0.0, 1 - (ahora - self.vis_t0) / T_CIERRA)
            if self.vis <= 0:
                self.vis_dir, self.sucio = 0, True
        if self.vis <= 0 and self.vis_dir == 0 and not self.sucio:
            return  # en reposo no hay nada que redibujar
        self.sucio = False

        # cambio de contenido con fundido cruzado
        if quiere and modo != self.contenido:
            self.anterior, self.contenido, self.cambio_t0 = self.contenido, modo, ahora
            if modo == 'error':
                self.error_t0 = ahora
        cambio = min(1.0, (ahora - self.cambio_t0) / T_CAMBIO) if self.anterior else 1.0
        if cambio >= 1:
            self.anterior = None

        # barritas: ataque 70 ms, caída 140 ms
        rms = self.estado.get('nivel', 0.0) if self.contenido == 'grabando' else 0.0
        objetivo_nivel = min(1.0, (rms * 9) ** 0.7)
        self.nivel += (objetivo_nivel - self.nivel) * (1 - math.exp(-dt / (0.07 if objetivo_nivel > self.nivel else 0.14)))
        for i in range(N_BARRAS):
            forma = math.exp(-((i - (N_BARRAS - 1) / 2) / 2.6) ** 2)  # campana: más altas en el centro
            onda = 0.72 + 0.28 * math.sin(ahora * (7.0 + i * 1.7) + i * 1.3)
            obj = BMIN + (BMAX - BMIN) * self.nivel * forma * onda
            tau = 0.07 if obj > self.alturas[i] else 0.14
            self.alturas[i] += (obj - self.alturas[i]) * (1 - math.exp(-dt / tau))

        e = ease_out(self.vis) if self.vis_dir == 1 else ease_in_out(self.vis)
        dx = 0.0
        if self.contenido == 'error' and ahora - self.error_t0 < 0.24:
            t = (ahora - self.error_t0) / 0.24
            dx = 3 * math.sin(t * math.pi * 4) * (1 - t)

        g, s = self.g, self.escala
        gdip.GdipGraphicsClear(g, 0)
        gdip.GdipResetWorldTransform(g)
        gdip.GdipScaleWorldTransform(g, s, s, 0)
        gdip.GdipTranslateWorldTransform(g, dx, 0, 0)
        w, h = lerp(IW, PW, e), lerp(IH, PH, e)
        self._dibujar_pastilla(w, h, e)
        # el contenido aparece recién cuando la pastilla ya se estiró, y crece un poco desde el centro
        ac = max(0.0, (e - 0.45) / 0.55) ** 1.5
        if ac > 0:
            cy, k = TOPE + h / 2, lerp(0.7, 1.0, e)
            gdip.GdipTranslateWorldTransform(g, CX, cy, 0)
            gdip.GdipScaleWorldTransform(g, k, k, 0)
            gdip.GdipTranslateWorldTransform(g, -CX, -cy, 0)
            if self.anterior:
                self._dibujar_contenido(self.anterior, (1 - cambio) * ac, ahora, cy)
            self._dibujar_contenido(self.contenido, cambio * ac, ahora, cy)
        # en pausa, la pastilla en reposo queda más tenue
        self._presentar(1.0 if self.vis > 0 or config.CFG['activo'] else 0.4)

    def _dibujar_pastilla(self, w, h, e):
        g = self.g
        x0, y0 = CX - w / 2, TOPE
        # sombra suave (crece con la pastilla): capas que se agrandan y se desvanecen, corridas hacia abajo
        for k in range(10, 0, -1):
            p = self._pastilla_path(x0 - k, y0 - k + 4, w + 2 * k, h + 2 * k)
            b = self._relleno(argb((0, 0, 0), lerp(4, 14, e) * (1 - k / 11)))
            gdip.GdipFillPath(g, b, p)
            gdip.GdipDeleteBrush(b)
            gdip.GdipDeletePath(p)
        p = self._pastilla_path(x0, y0, w, h)
        # vidrio: degradé vertical apenas más claro arriba
        b = V()
        gdip.GdipCreateLineBrush(ctypes.byref(PointF(0, y0)), ctypes.byref(PointF(0, y0 + h + 0.01)),
                                 argb((26, 27, 33), lerp(225, 248, e)), argb((11, 12, 15), lerp(225, 248, e)), 0,
                                 ctypes.byref(b))
        gdip.GdipFillPath(g, b, p)
        gdip.GdipDeleteBrush(b)
        error = self.contenido == 'error' and e > 0
        borde = ROJO if error else (255, 255, 255)
        # en reposo el borde se ve más (como la de Wispr); abierta, apenas un filo
        lp = self._lapiz(argb(borde, 97 if error else lerp(120, 34, e)), lerp(1.0, 0.9, e))
        gdip.GdipDrawPath(g, lp, p)
        gdip.GdipDeletePen(lp)
        gdip.GdipDeletePath(p)
        if e > 0.3:  # brillo especular arriba
            self._linea(argb((255, 255, 255), 22 * e), 0.8, x0 + h / 2, y0 + 1.2, x0 + w - h / 2, y0 + 1.2)

    def _dibujar_contenido(self, modo, a, ahora, cy):
        if a <= 0:
            return
        x0 = CX - PW / 2
        mic_x, ondas_x = x0 + 12 + 7, x0 + 30 + (PW - 30 - 12) / 2
        if modo == 'grabando':
            self._microfono(mic_x, cy, AZUL, 255 * a)
            for i, h in enumerate(self.alturas):
                x = ondas_x + (i - (N_BARRAS - 1) / 2) * PASO
                t = (h - BMIN) / (BMAX - BMIN)
                col = mezcla(HIELO, AZUL, min(1.0, t * 1.2))
                largo = max(0.01, h - 2)  # las puntas redondeadas suman 1 px de cada lado
                self._linea(argb(col, (165 + 90 * t) * a), 2.0, x, cy - largo / 2, x, cy + largo / 2)
        elif modo == 'procesando':
            self._microfono(mic_x, cy, (255, 255, 255), 90 * a)
            for i in range(3):
                fase = ((ahora - i * 0.15) % 0.9) / 0.9
                b = 0.35 + 0.65 * (0.5 - 0.5 * math.cos(fase * 2 * math.pi))
                self._punto(argb(HIELO, 255 * b * a), ondas_x + (i - 1) * 9.5, cy, 3.5 + 0.6 * b)
        elif modo == 'listo':
            self._tilde(CX, cy, AZUL, 255 * a)
        elif modo == 'error':
            self._microfono(mic_x, cy, ROJO, 255 * a, tachado=True)
            for i in range(N_BARRAS):
                x = ondas_x + (i - (N_BARRAS - 1) / 2) * PASO
                self._punto(argb(ROJO, 150 * a), x, cy, 2.2)
