"""Ícono de Dictado en la bandeja del sistema (al lado del reloj).

Clic: abre la ventana de ajustes. Clic derecho: Abrir / Pausar / Salir. Vive en el hilo principal (el mismo bucle de
mensajes que la barra). Su ventana oculta (clase DictadoBandeja) también recibe los avisos de otra copia de la app
(config.WM_ABRIR) y de la ventana de ajustes (config.WM_SALIR).
"""
import ctypes
from ctypes import wintypes as wt

import config, dibujo
from barra import WNDPROC, WNDCLASSW, user32, kernel32

shell32 = ctypes.WinDLL('shell32')


class GUID(ctypes.Structure):
    _fields_ = [('a', wt.DWORD), ('b', wt.WORD), ('c', wt.WORD), ('d', ctypes.c_ubyte * 8)]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [('cbSize', wt.DWORD), ('hWnd', wt.HWND), ('uID', wt.UINT), ('uFlags', wt.UINT),
                ('uCallbackMessage', wt.UINT), ('hIcon', wt.HICON), ('szTip', wt.WCHAR * 128), ('dwState', wt.DWORD),
                ('dwStateMask', wt.DWORD), ('szInfo', wt.WCHAR * 256), ('uVersion', wt.UINT),
                ('szInfoTitle', wt.WCHAR * 64), ('dwInfoFlags', wt.DWORD), ('guidItem', GUID),
                ('hBalloonIcon', wt.HICON)]


shell32.Shell_NotifyIconW.argtypes = [wt.DWORD, ctypes.POINTER(NOTIFYICONDATAW)]
user32.CreatePopupMenu.restype = wt.HMENU
user32.AppendMenuW.argtypes = [wt.HMENU, wt.UINT, ctypes.c_size_t, wt.LPCWSTR]
user32.SetMenuDefaultItem.argtypes = [wt.HMENU, wt.UINT, wt.UINT]
user32.TrackPopupMenu.argtypes = [wt.HMENU, wt.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.HWND, ctypes.c_void_p]
user32.DestroyMenu.argtypes = [wt.HMENU]
user32.SetForegroundWindow.argtypes = [wt.HWND]
user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.RegisterWindowMessageW.restype = wt.UINT
user32.GetSystemMetrics.argtypes = [ctypes.c_int]

WM_ICONO = 0x8000 + 1
NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP = 1, 2, 4
ABRIR, PAUSAR, SALIR = 1, 2, 3


class Bandeja:
    def __init__(self, log, abrir_ajustes):
        self.log, self.abrir_ajustes = log, abrir_ajustes
        self.taskbar_creada = user32.RegisterWindowMessageW('TaskbarCreated')  # el Explorador se reinició
        self.proc = WNDPROC(self._wndproc)
        inst = kernel32.GetModuleHandleW(None)
        user32.RegisterClassW(ctypes.byref(WNDCLASSW(proc=self.proc, inst=inst, name='DictadoBandeja')))
        self.hwnd = user32.CreateWindowExW(0, 'DictadoBandeja', 'Dictado', 0, 0, 0, 0, 0, None, None, inst, None)
        n = user32.GetSystemMetrics(49) or 16  # SM_CXSMICON
        self.icono = dibujo.hicon(n)
        self._poner(NIM_ADD)

    def _datos(self):
        d = NOTIFYICONDATAW()
        d.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        d.hWnd, d.uID = self.hwnd, 1
        d.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        d.uCallbackMessage, d.hIcon = WM_ICONO, self.icono
        atajo = config.nombre_atajo(config.CFG['atajo'])
        d.szTip = (f'Dictado: mantené {atajo} y hablá' if config.CFG['activo'] else 'Dictado (en pausa)')[:127]
        return d

    def _poner(self, que):
        if not shell32.Shell_NotifyIconW(que, ctypes.byref(self._datos())) and que == NIM_ADD:
            self.log('no se pudo poner el ícono en la bandeja')

    def actualizar(self):
        self._poner(NIM_MODIFY)

    def quitar(self):
        shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(self._datos()))

    def _menu(self):
        m = user32.CreatePopupMenu()
        user32.AppendMenuW(m, 0, ABRIR, 'Abrir Dictado')
        user32.AppendMenuW(m, 0x8 if not config.CFG['activo'] else 0, PAUSAR, 'Pausar dictado')  # MF_CHECKED
        user32.AppendMenuW(m, 0x800, 0, None)  # separador
        user32.AppendMenuW(m, 0, SALIR, 'Salir')
        user32.SetMenuDefaultItem(m, ABRIR, False)
        pt = wt.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        user32.SetForegroundWindow(self.hwnd)  # si no, el menú no se cierra al hacer clic afuera
        elegido = user32.TrackPopupMenu(m, 0x100 | 0x80 | 0x2, pt.x, pt.y, 0, self.hwnd, None)
        user32.PostMessageW(self.hwnd, 0, 0, 0)
        user32.DestroyMenu(m)
        if elegido == ABRIR:
            self.abrir_ajustes()
        elif elegido == PAUSAR:
            cfg = config.cargar()
            cfg['activo'] = not cfg['activo']
            config.guardar(cfg)  # la app lo toma al releer los ajustes
        elif elegido == SALIR:
            self.salir()

    def salir(self):
        self.log('cerrado desde el menú')
        self.quitar()
        user32.PostQuitMessage(0)

    def _wndproc(self, hwnd, msg, wp, lp):
        try:
            if msg == WM_ICONO:
                if lp in (0x202, 0x203):  # clic o doble clic
                    self.abrir_ajustes()
                elif lp == 0x205:  # clic derecho
                    self._menu()
                return 0
            if msg == config.WM_ABRIR:
                self.abrir_ajustes()
                return 0
            if msg == config.WM_SALIR:
                self.salir()
                return 0
            if msg == self.taskbar_creada and msg:
                self._poner(NIM_ADD)
                return 0
        except Exception as e:
            self.log(f'error en bandeja: {e}')
        return user32.DefWindowProcW(hwnd, msg, wp, lp)
