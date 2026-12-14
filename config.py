"""Ajustes compartidos entre la app (dictado.py) y la ventana de ajustes (ajustes.py).

Se guardan en %APPDATA%\\Dictado\\config.json (junto con historial.json). La ventana escribe el archivo y la app lo
relee sola en ~1 s: no hace falta reiniciar nada.
"""
import ctypes, json, os, re, subprocess, sys, time
from ctypes import wintypes as wt

DIR = os.path.dirname(os.path.abspath(__file__))
DATOS = os.path.join(os.environ.get('APPDATA') or DIR, 'Dictado')
ARCHIVO = os.path.join(DATOS, 'config.json')
HISTORIAL = os.path.join(DATOS, 'historial.json')
ICONO = os.path.join(DIR, 'dictado.ico')
CLAVE = os.path.join(DATOS, 'groq.env')
LIMITES = os.path.join(DATOS, 'groq_limites.json')  # cupo de Groq según la última respuesta (lo lee Uso IA)  # clave de Groq de esta compu: nunca dentro de la carpeta del código
PROGRAMAS = os.path.join(os.environ.get('APPDATA', ''), r'Microsoft\Windows\Start Menu\Programs')
ACCESO_INICIO = os.path.join(PROGRAMAS, 'Startup', 'Dictado.lnk')   # arranca con Windows (con --inicio)
ACCESO_MENU = os.path.join(PROGRAMAS, 'Dictado.lnk')                # menú Inicio: abre la ventana

# Mensajes a la ventana oculta de la bandeja (clase DictadoBandeja).
WM_ABRIR, WM_SALIR = 0x8000 + 2, 0x8000 + 3

DEFAULTS = {
    'atajo': ['ctrl', 'win'],  # Ctrl + Windows (como Wispr Flow); se cambia en la ventana
    'activo': True,           # False = en pausa
    'microfono': '',          # nombre del micrófono; '' = el predeterminado de Windows
    'idioma': 'es',           # es | en | auto
    'limpieza': True,         # pulir el texto con IA (muletillas, puntuación)
    'sonidos': True,
    'pastilla': True,         # pastilla en reposo arriba al centro
    'historial': True,
    'diccionario': [],        # palabras que tienen que salir bien escritas
}
CFG = dict(DEFAULTS)  # lo que usa la app; recargar() lo actualiza en el lugar
VERSION = 0           # sube con cada recarga (la barra lo mira para redibujarse)


def cargar():
    cfg = dict(DEFAULTS)
    try:
        with open(ARCHIVO, encoding='utf-8') as f:
            leido = json.load(f)
        for k, v in leido.items():
            if k in DEFAULTS and type(v) is type(DEFAULTS[k]):
                cfg[k] = v
    except (OSError, ValueError):
        pass
    if validar(cfg['atajo'])[0] is False:
        cfg['atajo'] = list(DEFAULTS['atajo'])
    return cfg


def guardar(cfg):
    os.makedirs(DATOS, exist_ok=True)
    tmp = ARCHIVO + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    os.replace(tmp, ARCHIVO)


def mtime():
    try:
        return os.stat(ARCHIVO).st_mtime_ns
    except OSError:
        return 0


def recargar():
    global VERSION
    CFG.update(cargar())
    VERSION += 1


# --- Teclas ---------------------------------------------------------------------
# Un atajo es una lista de "fichas": ctrl, shift, alt, win (cualquiera de los dos lados, salvo Alt: solo el izquierdo,
# porque AltGr se usa para escribir @) o una tecla puntual 'vkXX'.
GRUPOS = {'ctrl': (0xA2, 0xA3), 'shift': (0xA0, 0xA1), 'alt': (0xA4,), 'win': (0x5B, 0x5C)}
MODIFICADORAS = frozenset(v for vs in GRUPOS.values() for v in vs) | {0xA5, 0x10, 0x11, 0x12}
ORDEN = ['ctrl', 'shift', 'alt', 'win']
NOMBRES = {'ctrl': 'Ctrl', 'shift': 'Shift', 'alt': 'Alt', 'win': 'Win', 'altgr': 'AltGr'}
# Teclas que se pueden usar solas porque no sirven para escribir.
SUELTAS = set(range(0x70, 0x88)) | {0x13, 0x91, 0x2D, 0x5D, 0x2C} | set(range(0xA6, 0xB8))
PROHIBIDAS = {0x20: 'Espacio no: con el atajo apretado activa el modo manos libres.',
              0x1B: 'Esc no: cancela el dictado.'}
AVISOS = {
    frozenset({'ctrl', 'win'}): 'Es el atajo de Wispr Flow: si los dos están abiertos, se pisan.',
    frozenset({'ctrl', 'alt', 'win'}): 'Wispr Flow lo usa para su "lente": si los dos están abiertos, se pisan.',
    frozenset({'alt', 'shift'}): 'Windows lo usa para cambiar el idioma del teclado.',
    frozenset({'ctrl', 'shift'}): 'Windows lo usa para cambiar la distribución del teclado.',
}


def ficha_de_vk(vk):
    for nombre, vks in GRUPOS.items():
        if vk in vks:
            return nombre
    if vk == 0xA5:
        return 'altgr'
    if vk == 0x11:
        return 'ctrl'
    if vk == 0x10:
        return 'shift'
    return f'vk{vk:02X}'


def vk_de_ficha(f):
    return int(f[2:], 16) if f.startswith('vk') else None


def ordenar(fichas):
    unicas = list(dict.fromkeys(fichas))
    return sorted(unicas, key=lambda f: (ORDEN.index(f) if f in ORDEN else 9, f))


def grupos(atajo):
    """Atajo -> tupla de conjuntos de VK (hay que apretar una tecla de cada conjunto)."""
    return tuple(frozenset(GRUPOS[f]) if f in GRUPOS else frozenset({vk_de_ficha(f)}) for f in atajo)


def nombre_tecla(f):
    if f in NOMBRES:
        return NOMBRES[f]
    vk = vk_de_ficha(f)
    if vk is None:
        return f
    if 0x70 <= vk <= 0x87:
        return f'F{vk - 0x6F}'
    especiales = {0x13: 'Pausa', 0x91: 'Bloq Despl', 0x2D: 'Insert', 0x5D: 'Menú', 0x2C: 'Impr Pant',
                  0x08: 'Retroceso', 0x09: 'Tab', 0x0D: 'Enter', 0x2E: 'Supr', 0x14: 'Bloq Mayús'}
    if vk in especiales:
        return especiales[vk]
    if 0xA6 <= vk <= 0xB7:
        return 'Multimedia'
    try:
        u = ctypes.WinDLL('user32')
        sc = u.MapVirtualKeyW(vk, 0)
        buf = ctypes.create_unicode_buffer(32)
        if sc and u.GetKeyNameTextW(sc << 16, buf, 32):
            return buf.value.capitalize() if len(buf.value) > 1 else buf.value.upper()
    except Exception:
        pass
    return f'Tecla {vk}'


def nombre_atajo(atajo):
    return ' + '.join(nombre_tecla(f) for f in ordenar(atajo))


def validar(atajo):
    """-> (True, aviso o '') si sirve; (False, motivo) si no."""
    if not atajo:
        return False, 'Apretá al menos una tecla.'
    if 'altgr' in atajo:
        return False, 'AltGr no: se usa para escribir @ y otros símbolos. Usá el Alt de la izquierda.'
    mods = [f for f in atajo if f in GRUPOS]
    otras = [vk_de_ficha(f) for f in atajo if f not in GRUPOS]
    for vk in otras:
        if vk in PROHIBIDAS:
            return False, PROHIBIDAS[vk]
    if len(otras) > 1:
        return False, 'Usá como mucho una tecla común, combinada con Ctrl, Alt, Shift o Win.'
    if set(mods) == {'ctrl', 'alt'} and not otras:
        return False, 'Ctrl + Alt no: lo usás en Excel y Windows lo toma como AltGr.'
    if not otras and len(mods) < 2:
        return False, 'Una sola tecla como Ctrl o Alt se usa para todo: sumale otra (por ejemplo Alt + Win).'
    if otras and set(mods) <= {'shift'} and otras[0] not in SUELTAS:
        return False, 'Esa tecla la usás para escribir: combinala con Ctrl, Alt o Win.'
    return True, AVISOS.get(frozenset(atajo), '')


# --- Clave de Groq ----------------------------------------------------------------
# Se busca en: variable de entorno GROQ_API_KEY, %APPDATA%\\Dictado\\groq.env, ~/.claude/groq_transcribir/.env.
LUGARES_CLAVE = [CLAVE, os.path.expanduser(r'~\.claude\groq_transcribir\.env')]


def leer_clave():
    if os.environ.get('GROQ_API_KEY', '').strip():
        return os.environ['GROQ_API_KEY'].strip()
    for ruta in LUGARES_CLAVE:
        try:
            for linea in open(ruta, encoding='utf-8'):
                if linea.startswith('GROQ_API_KEY='):
                    valor = linea.split('=', 1)[1].strip().strip('"').strip("'")
                    if valor:
                        return valor
        except OSError:
            pass
    return ''


def guardar_clave(valor):
    os.makedirs(DATOS, exist_ok=True)
    with open(CLAVE, 'w', encoding='utf-8') as f:
        f.write('GROQ_API_KEY=' + valor.strip() + '\n')


def _segundos(texto):
    """'1h26m24s' / '7.66s' / '600ms' -> segundos."""
    total = 0.0
    for n, u in re.findall(r'(\d+(?:\.\d+)?)(ms|h|m|s)', texto or ''):
        total += float(n) * {'h': 3600, 'm': 60, 's': 1, 'ms': 0.001}[u]
    return total


def guardar_limites(nombre, cabeceras):
    """Anota el cupo diario de pedidos que informa Groq en cada respuesta (x-ratelimit-*-requests).
    nombre: 'transcripcion' o 'limpieza'. Nunca rompe el dictado."""
    try:
        limite = int(cabeceras.get('x-ratelimit-limit-requests'))
        quedan = int(cabeceras.get('x-ratelimit-remaining-requests'))
    except (TypeError, ValueError):
        return
    try:
        with open(LIMITES, encoding='utf-8') as f:
            datos = json.load(f)
    except (OSError, ValueError):
        datos = {}
    datos[nombre] = {'limite': limite, 'quedan': quedan, 't': time.time(),
                     'reinicio_s': _segundos(cabeceras.get('x-ratelimit-reset-requests'))}
    try:
        os.makedirs(DATOS, exist_ok=True)
        tmp = LIMITES + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(datos, f, indent=1)
        os.replace(tmp, LIMITES)
    except OSError:
        pass


# --- Historial ----------------------------------------------------------------------
def leer_historial():
    try:
        with open(HISTORIAL, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def agregar_historial(texto, segundos):
    if not CFG.get('historial', True):
        return
    h = leer_historial()
    h.insert(0, {'t': time.time(), 'texto': texto, 'seg': round(segundos, 1)})
    os.makedirs(DATOS, exist_ok=True)
    tmp = HISTORIAL + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(h[:300], f, ensure_ascii=False)
    os.replace(tmp, HISTORIAL)


def borrar_historial():
    try:
        os.remove(HISTORIAL)
    except OSError:
        pass


# --- Micrófonos ------------------------------------------------------------------------
class WAVEINCAPSW(ctypes.Structure):
    _fields_ = [('wMid', wt.WORD), ('wPid', wt.WORD), ('vDriverVersion', wt.UINT), ('szPname', wt.WCHAR * 32),
                ('dwFormats', wt.DWORD), ('wChannels', wt.WORD), ('wReserved1', wt.WORD)]


def microfonos():
    winmm = ctypes.WinDLL('winmm')
    nombres = []
    for i in range(winmm.waveInGetNumDevs()):
        caps = WAVEINCAPSW()
        if winmm.waveInGetDevCapsW(ctypes.c_size_t(i), ctypes.byref(caps), ctypes.sizeof(caps)) == 0:
            nombres.append(caps.szPname)
    return nombres


def indice_microfono(nombre):
    """Nombre guardado -> número de dispositivo para waveInOpen (WAVE_MAPPER si no está o es el predeterminado)."""
    if nombre:
        try:
            return microfonos().index(nombre)
        except ValueError:
            pass
    return 0xFFFFFFFF


# --- Accesos directos ---------------------------------------------------------------------
def pythonw():
    # El lanzador del instalador de Python sigue andando aunque se actualice la versión; si no está, el de ahora.
    lanzador = os.path.join(os.environ.get('LOCALAPPDATA', ''), r'Python\bin\pythonw.exe')
    if os.path.exists(lanzador):
        return lanzador
    exe = sys.executable
    w = os.path.join(os.path.dirname(exe), 'pythonw.exe')
    return w if os.path.exists(w) else exe


def crear_acceso(ruta, argumentos):
    def q(s):
        return "'" + s.replace("'", "''") + "'"
    script = os.path.join(DIR, 'dictado.py')
    ps = (f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut({q(ruta)});"
          f"$s.TargetPath={q(pythonw())};$s.Arguments={q(chr(34) + script + chr(34) + argumentos)};"
          f"$s.WorkingDirectory={q(DIR)};$s.IconLocation={q(ICONO + ',0')};"
          f"$s.Description='Dictado por voz';$s.Save()")
    subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', ps],
                   creationflags=0x08000000, check=True, timeout=30)


def inicio_con_windows():
    return os.path.exists(ACCESO_INICIO)


def poner_inicio_con_windows(si):
    if si:
        crear_acceso(ACCESO_INICIO, ' --inicio')
    elif os.path.exists(ACCESO_INICIO):
        os.remove(ACCESO_INICIO)


def asegurar_menu_inicio():
    if not os.path.exists(ACCESO_MENU):
        crear_acceso(ACCESO_MENU, '')


# --- Comunicación con la app ------------------------------------------------------------------
def ventana_app():
    u = ctypes.WinDLL('user32')
    u.FindWindowW.restype = wt.HWND
    return u.FindWindowW('DictadoBandeja', None)


def avisar_app(msg):
    h = ventana_app()
    if h:
        u = ctypes.WinDLL('user32')
        u.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
        u.PostMessageW(h, msg, 0, 0)
    return bool(h)
