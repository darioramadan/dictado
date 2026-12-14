# Diagnóstico (usado para la ruedita del Redragon): anota (sin letras ni números) qué llega por el gancho de teclado y por Raw Input HID de consumo.
import ctypes, sys, time
from ctypes import wintypes as wt
LOG = sys.argv[1]  # Uso: pythonw diagnostico_teclas.py salida.log ; apretar las teclas; después matar el proceso
u = ctypes.WinDLL('user32', use_last_error=True)
def log(m):
    with open(LOG, 'a', encoding='utf-8') as f: f.write(time.strftime('%H:%M:%S ') + m + '\n')
class KBD(ctypes.Structure):
    _fields_ = [('vk', wt.DWORD), ('scan', wt.DWORD), ('flags', wt.DWORD), ('time', wt.DWORD), ('extra', ctypes.c_size_t)]
HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wt.WPARAM, wt.LPARAM)
u.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wt.HINSTANCE, wt.DWORD]; u.SetWindowsHookExW.restype = wt.HHOOK
u.CallNextHookEx.argtypes = [wt.HHOOK, ctypes.c_int, wt.WPARAM, wt.LPARAM]; u.CallNextHookEx.restype = ctypes.c_ssize_t
def cb(n, wp, lp):
    kb = ctypes.cast(lp, ctypes.POINTER(KBD)).contents
    v = kb.vk
    if wp in (0x100, 0x104) and not (0x30 <= v <= 0x5A or 0x60 <= v <= 0x6F or 0xBA <= v <= 0xE2 or v in (0x20, 0x0D, 0x08)) or v in (0x5B, 0x5C):
        log(f'GANCHO vk=0x{v:02X} scan=0x{kb.scan:X} flags=0x{kb.flags:X} {"down" if wp in (0x100,0x104) else "up"}')
    return u.CallNextHookEx(None, n, wp, lp)
proc = HOOKPROC(cb)
WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
u.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]; u.DefWindowProcW.restype = ctypes.c_ssize_t
class RIH(ctypes.Structure): _fields_ = [('type', wt.DWORD), ('size', wt.DWORD), ('dev', wt.HANDLE), ('wp', wt.WPARAM)]
def wndproc(h, m, wp, lp):
    if m == 0x00FF:  # WM_INPUT
        sz = wt.UINT(0); u.GetRawInputData(wt.HANDLE(lp), 0x10000003, None, ctypes.byref(sz), ctypes.sizeof(RIH))
        buf = ctypes.create_string_buffer(sz.value); u.GetRawInputData(wt.HANDLE(lp), 0x10000003, buf, ctypes.byref(sz), ctypes.sizeof(RIH))
        hdr = RIH.from_buffer_copy(buf); off = ctypes.sizeof(RIH)
        if hdr.type == 2:
            size, count = int.from_bytes(buf.raw[off:off+4], 'little'), int.from_bytes(buf.raw[off+4:off+8], 'little')
            log(f'RAW-HID dev={hdr.dev} datos={buf.raw[off+8:off+8+size*count].hex()}')
    elif m == 0x0319:  # WM_APPCOMMAND
        log(f'APPCOMMAND cmd={(lp >> 16) & 0x0FFF}')
    return u.DefWindowProcW(h, m, wp, lp)
wp_ = WNDPROC(wndproc)
class WC(ctypes.Structure):
    _fields_ = [('style', wt.UINT), ('proc', WNDPROC), ('ce', ctypes.c_int), ('we', ctypes.c_int), ('inst', wt.HINSTANCE), ('icon', wt.HICON), ('cur', wt.HANDLE), ('bg', wt.HBRUSH), ('menu', wt.LPCWSTR), ('name', wt.LPCWSTR)]
wc = WC(proc=wp_, name='diagteclas'); u.RegisterClassW(ctypes.byref(wc))
u.CreateWindowExW.restype = wt.HWND
u.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID]
hwnd = u.CreateWindowExW(0, 'diagteclas', 'diag', 0, 0, 0, 0, 0, wt.HWND(-3), None, None, None)
class RID(ctypes.Structure): _fields_ = [('page', wt.USHORT), ('usage', wt.USHORT), ('flags', wt.DWORD), ('hwnd', wt.HWND)]
rid = RID(0x0C, 0x01, 0x100, hwnd)  # Consumer Control, RIDEV_INPUTSINK
log(f'inicio hwnd={hwnd} rawinput={u.RegisterRawInputDevices(ctypes.byref(rid), 1, ctypes.sizeof(RID))} hook={u.SetWindowsHookExW(13, proc, None, 0)}')
msg = wt.MSG()
while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
    u.TranslateMessage(ctypes.byref(msg)); u.DispatchMessageW(ctypes.byref(msg))
