# Muestra la barra en sus 4 estados y guarda capturas ampliadas x3 (b2_<estado>.png) en la carpeta indicada.
# Uso: python demo_barra.py C:\carpeta\de\salida   (cerrar la app de dictado antes no hace falta)
import sys, threading, time, math, subprocess, ctypes
sys.path.insert(0, __import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__))))
from barra import Barra
OUT = sys.argv[1]
estado = {'modo': 'oculto', 'nivel': 0.0}
b = Barra(estado, print)
orig = b._cuadro; tiempos = []
def medido():
    t = time.perf_counter(); orig(); tiempos.append(time.perf_counter() - t)
b._cuadro = medido
def shot(nombre):
    x, y, w, h = b.pos.x, b.pos.y, b.pw, b.ph
    subprocess.run(['powershell', '-NoProfile', '-c', f"Add-Type -AssemblyName System.Drawing; $bm=New-Object System.Drawing.Bitmap({w},{h}); $g=[System.Drawing.Graphics]::FromImage($bm); $g.CopyFromScreen({x},{y},0,0,$bm.Size); $z=New-Object System.Drawing.Bitmap({w*3},{h*3}); $g2=[System.Drawing.Graphics]::FromImage($z); $g2.InterpolationMode='NearestNeighbor'; $g2.DrawImage($bm,0,0,{w*3},{h*3}); $z.Save('{OUT}\\b2_{nombre}.png')"])
def guion():
    time.sleep(0.3); estado['modo'] = 'grabando'; t0 = time.time()
    while time.time() - t0 < 1.5:
        estado['nivel'] = 0.05 + 0.04 * math.sin((time.time() - t0) * 6); time.sleep(0.02)
    shot('grabando')
    estado['modo'] = 'procesando'; time.sleep(0.5); shot('procesando')
    estado.update(modo='listo', hasta=time.time() + 4); time.sleep(0.3); shot('listo')
    estado['modo']='oculto'; time.sleep(0.6)
    estado.update(modo='error', hasta=time.time() + 4); time.sleep(0.3); shot('error')
    time.sleep(1.5)
    print('escala', b.escala, 'frames', len(tiempos), f'ms promedio {1000*sum(tiempos)/len(tiempos):.2f} max {1000*max(tiempos):.2f}', 'visible al final', b.visible)
    ctypes.windll.user32.PostMessageW(b.hwnd, 0x12, 0, 0)
threading.Thread(target=guion, daemon=True).start()
b.correr()
