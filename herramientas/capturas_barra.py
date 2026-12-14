# Dibuja la pastilla en cada estado sobre un fondo liso y guarda diseno/captura_<estado>.png (ampliadas x3).
# Sin capturar la pantalla: no sale nada de lo que haya abierto atrás. Uso: python herramientas/capturas_barra.py
import ctypes, math, os, sys, time
DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, DIR)
import config, dibujo
from barra import Barra
FONDO = (32, 33, 36)
estado = {'modo': 'oculto', 'nivel': 0.0}
b = Barra(estado, print)


def guardar(nombre, zoom=3):
    w, h = b.pw, b.ph
    raw = ctypes.string_at(b.bits, w * h * 4)  # BGRA premultiplicado
    rgba = bytearray()
    for y in range(h):
        fila = bytearray()
        for x in range(w):
            i = (y * w + x) * 4
            bb, g, r, a = raw[i:i + 4]
            px = bytes((r + FONDO[0] * (255 - a) // 255, g + FONDO[1] * (255 - a) // 255,
                        bb + FONDO[2] * (255 - a) // 255, 255))
            fila += px * zoom
        rgba += bytes(fila) * zoom
    with open(os.path.join(DIR, 'diseno', f'captura_{nombre}.png'), 'wb') as f:
        f.write(dibujo.png(w * zoom, h * zoom, rgba))


def correr(seg, nivel=None):
    t0 = time.time()
    while time.time() - t0 < seg:
        if nivel:
            estado['nivel'] = nivel(time.time() - t0)
        b.sucio = True
        b._cuadro()
        time.sleep(0.015)


correr(0.3); guardar('reposo')
estado['modo'] = 'grabando'; correr(1.2, lambda t: 0.05 + 0.04 * math.sin(t * 6)); guardar('grabando')
estado['modo'] = 'procesando'; correr(0.5); guardar('procesando')
estado.update(modo='listo', hasta=time.time() + 5); correr(0.5); guardar('listo')
estado.update(modo='error', hasta=time.time() + 5); correr(0.6); guardar('error')
print('ok, escala', b.escala)
