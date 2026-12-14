"""Ventana de Dictado: inicio (estadísticas e historial), diccionario y ajustes (atajo, micrófono, idioma...).

Es un proceso aparte que solo vive mientras la ventana está abierta: la app que escucha el teclado (dictado.py) sigue
liviana. Guarda en config.json y la app lo relee sola. Una sola ventana a la vez.
Abrir: clic en el ícono de la bandeja, el menú Inicio, o `pythonw ajustes.py`.
"""
import ctypes, os, queue, subprocess, sys, threading, time, tkinter as tk
from ctypes import wintypes as wt
from tkinter import font as tkfont

import config

user32 = ctypes.WinDLL('user32', use_last_error=True)
kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
kernel32.CreateMutexW.restype = wt.HANDLE
user32.FindWindowW.restype = wt.HWND
user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
user32.SetForegroundWindow.argtypes = [wt.HWND]
user32.GetParent.argtypes = [wt.HWND]
user32.GetParent.restype = wt.HWND

TITULO = 'Dictado'

# Colores (los de la pastilla)
BG, LADO, TARJETA, LINEA = '#0E0F12', '#131418', '#18191E', '#26282F'
TXT, TENUE, TENUE2 = '#ECEDEF', '#8B8E98', '#5D6069'
AZUL, AZUL_CLARO, ROJO, VERDE = '#4DA3FF', '#7DBBFF', '#FF6B4A', '#4ADE80'
AVISO, AVISO_OSC = '#FFC738', '#2A2414'  # amarillo solo para avisos y pausa
HOVER = '#1F2026'


def hex_rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


# --- Gancho para capturar el atajo (se traga las teclas: Win no abre Inicio, Alt no abre menús) ----------------
HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wt.WPARAM, wt.LPARAM)
user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wt.HINSTANCE, wt.DWORD]
user32.SetWindowsHookExW.restype = wt.HHOOK
user32.CallNextHookEx.argtypes = [wt.HHOOK, ctypes.c_int, wt.WPARAM, wt.LPARAM]
user32.CallNextHookEx.restype = ctypes.c_ssize_t
user32.UnhookWindowsHookEx.argtypes = [wt.HHOOK]
user32.GetMessageW.argtypes = [ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT]
user32.PostThreadMessageW.argtypes = [wt.DWORD, wt.UINT, wt.WPARAM, wt.LPARAM]


class KBD(ctypes.Structure):
    _fields_ = [('vk', wt.DWORD), ('scan', wt.DWORD), ('flags', wt.DWORD), ('time', wt.DWORD),
                ('extra', ctypes.c_size_t)]


class Capturador:
    """Mientras captura, todas las teclas son para nosotros. Termina al soltar todo (o con Esc: cancela)."""

    def __init__(self):
        self.q = queue.Queue()
        self.proc = HOOKPROC(self._cb)
        self.tid = None

    def empezar(self):
        self.abajo, self.todas, self.listo = set(), [], False
        threading.Thread(target=self._correr, daemon=True).start()

    def cancelar(self):
        if self.tid:
            user32.PostThreadMessageW(self.tid, 0x12, 0, 0)  # WM_QUIT

    def _correr(self):
        self.tid = kernel32.GetCurrentThreadId()
        h = user32.SetWindowsHookExW(13, self.proc, None, 0)
        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            pass
        user32.UnhookWindowsHookEx(h)
        self.tid = None

    def _terminar(self, resultado):
        if not self.listo:
            self.listo = True
            self.q.put(resultado)
            user32.PostQuitMessage(0)

    def _cb(self, n, wp, lp):
        if n == 0:
            kb = ctypes.cast(lp, ctypes.POINTER(KBD)).contents
            if not kb.flags & 0x10:  # inyectadas no
                abajo = wp in (0x100, 0x104)
                vk = kb.vk
                if abajo:
                    if vk == 0x1B and not self.abajo:
                        self._terminar(None)
                    elif vk not in self.abajo:
                        self.abajo.add(vk)
                        if vk not in self.todas:
                            self.todas.append(vk)
                else:
                    self.abajo.discard(vk)
                    if not self.abajo and self.todas:
                        self._terminar(list(self.todas))
                return 1
        return user32.CallNextHookEx(None, n, wp, lp)


# --- Ventana ------------------------------------------------------------------------------------------------
class App:
    def __init__(self):
        self.cfg = config.cargar()
        r = self.root = tk.Tk()
        r.withdraw()
        r.title(TITULO)
        r.configure(bg=BG)
        self.S = r.winfo_fpixels('1i') / 96
        familias = set(tkfont.families())
        self.fam = 'Segoe UI Variable Text' if 'Segoe UI Variable Text' in familias else 'Segoe UI'
        self.fam_d = 'Segoe UI Variable Display' if 'Segoe UI Variable Display' in familias else self.fam
        self.imgs = {}
        self.cap = Capturador()
        try:
            import dibujo
            self.dibujo = dibujo
            dibujo.asegurar_ico()
            r.iconbitmap(default=config.ICONO)
        except Exception:
            self.dibujo = None

        w, h = self.px(880), self.px(600)
        sw, sh = r.winfo_screenwidth(), r.winfo_screenheight()
        r.geometry(f'{w}x{h}+{(sw - w) // 2}+{max(0, (sh - h) // 2 - self.px(20))}')
        r.minsize(self.px(760), self.px(480))

        self._lado()
        self.cuerpo = tk.Frame(r, bg=BG)
        self.cuerpo.pack(side='left', fill='both', expand=True)
        self.paginas = {'inicio': self._pagina_inicio(), 'diccionario': self._pagina_diccionario(),
                        'ajustes': self._pagina_ajustes()}
        self.ir('inicio')
        r.deiconify()
        r.update_idletasks()
        self._barra_titulo_oscura()
        r.lift()
        r.focus_force()
        r.after(400, self._latido)
        r.bind_all('<MouseWheel>', self._rueda)

    # --- utilidades ---------------------------------------------------------------------------------------
    def px(self, n):
        return int(round(n * self.S))

    def f(self, tam, peso='normal', display=False):
        return (self.fam_d if display else self.fam, -self.px(tam * 4 / 3), peso)  # en px: admite medios puntos

    def _barra_titulo_oscura(self):
        try:
            hwnd = user32.GetParent(self.root.winfo_id())
            v = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(v), 4)  # modo oscuro
            color = ctypes.c_int(0x00120F0E)  # COLORREF de BG (0x00BBGGRR)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(color), 4)  # Win11: color del título
        except Exception:
            pass

    def imagen(self, clave, w, h, fn):
        """PhotoImage suavizada (GDI+) cacheada; None si no hay GDI+."""
        if clave not in self.imgs:
            if not self.dibujo:
                return None
            self.imgs[clave] = tk.PhotoImage(data=self.dibujo.png_b64(w, h, fn))
        return self.imgs[clave]

    def caja(self, w, h, r, relleno, borde=None, clave=None):
        d = self.dibujo
        if not d:
            return None
        from barra import argb
        rel = argb(hex_rgb(relleno), 255) if relleno else None
        bor = argb(hex_rgb(borde), 255) if borde else None
        s = self.S

        def fn(g):
            d.redondeado(g, 0.5, 0.5, w - 1, h - 1, r * s, rel, bor, max(1.0, s))
        return self.imagen(clave or ('caja', w, h, r, relleno, borde), w, h, fn)

    def _rueda(self, e):
        w = self.root.winfo_containing(e.x_root, e.y_root)
        while w is not None and not hasattr(w, '_desplazable'):
            w = w.master
        if w is not None:
            w.yview_scroll(int(-e.delta / 120) * 3, 'units')

    # --- barra lateral --------------------------------------------------------------------------------------
    def _lado(self):
        lado = tk.Frame(self.root, bg=LADO, width=self.px(210))
        lado.pack(side='left', fill='y')
        lado.pack_propagate(False)
        tk.Frame(self.root, bg=LINEA, width=1).pack(side='left', fill='y')
        cab = tk.Frame(lado, bg=LADO)
        cab.pack(fill='x', padx=self.px(18), pady=(self.px(22), self.px(26)))
        if self.dibujo:
            n = self.px(28)
            ico = self.imagen('logo', n, n, lambda g: self._dibujar_logo(g, n))
            tk.Label(cab, image=ico, bg=LADO).pack(side='left')
        tk.Label(cab, text='Dictado', font=self.f(15, 'bold', True), fg=TXT, bg=LADO).pack(side='left',
                                                                                         padx=(self.px(10), 0))
        self.nav = {}
        for clave, texto in (('inicio', 'Inicio'), ('diccionario', 'Diccionario'), ('ajustes', 'Ajustes')):
            b = tk.Label(lado, text=texto, font=self.f(10.5), fg=TENUE, bg=LADO, anchor='w',
                         padx=self.px(14), pady=self.px(8), cursor='hand2')
            b.pack(fill='x', padx=self.px(10), pady=self.px(1))
            b.bind('<Button-1>', lambda e, c=clave: self.ir(c))
            b.bind('<Enter>', lambda e, c=clave: self._nav_color(c, True))
            b.bind('<Leave>', lambda e, c=clave: self._nav_color(c, False))
            self.nav[clave] = b
        pie = tk.Frame(lado, bg=LADO)
        pie.pack(side='bottom', fill='x', padx=self.px(18), pady=self.px(18))
        self.estado_lbl = tk.Label(pie, font=self.f(9), bg=LADO, anchor='w', justify='left')
        self.estado_lbl.pack(fill='x')
        self.atajo_lbl = tk.Label(pie, font=self.f(9), fg=TENUE2, bg=LADO, anchor='w', justify='left')
        self.atajo_lbl.pack(fill='x', pady=(self.px(2), 0))
        self._pie()

    def _dibujar_logo(self, g, n):
        from barra import gdip
        gdip.GdipScaleWorldTransform(g, n / 24, n / 24, 0)
        from barra import argb, dibujar_microfono, AZUL as AM
        self.dibujo.redondeado(g, 0.5, 0.5, 23, 23, 6.5, argb((24, 25, 30), 255), argb((255, 255, 255), 30), 1.0)
        dibujar_microfono(g, 12, 12.2, argb(AM, 255), 1.7)

    def _nav_color(self, clave, encima):
        b = self.nav[clave]
        if clave == self.actual:
            b.configure(bg=HOVER, fg=TXT)
        else:
            b.configure(bg=HOVER if encima else LADO, fg=TXT if encima else TENUE)

    def ir(self, clave):
        self.actual = clave
        for c in self.nav:
            self._nav_color(c, False)
        for c, p in self.paginas.items():
            if c == clave:
                p.pack(fill='both', expand=True)
            else:
                p.pack_forget()
        if clave == 'inicio':
            self._cargar_historial(forzar=True)

    def _pie(self):
        corriendo = bool(config.ventana_app())
        if not corriendo:
            self.estado_lbl.configure(text='●  Apagado', fg=ROJO)
        elif self.cfg['activo']:
            self.estado_lbl.configure(text='●  Escuchando el atajo', fg=VERDE)
        else:
            self.estado_lbl.configure(text='●  En pausa', fg=AVISO)
        self.atajo_lbl.configure(text=f"Mantené {config.nombre_atajo(self.cfg['atajo'])} y hablá")
        if hasattr(self, 'aviso_apagado'):
            if corriendo:
                self.aviso_apagado.pack_forget()
            elif not self.aviso_apagado.winfo_ismapped():
                self.aviso_apagado.pack(fill='x', padx=self.px(36), pady=(self.px(18), 0),
                                        before=self.paginas[self.actual])

    def _latido(self):
        self._pie()
        if self.actual == 'inicio':
            self._cargar_historial()
        self.root.after(1500, self._latido)

    # --- piezas -----------------------------------------------------------------------------------------------
    def pagina(self, titulo, sub):
        marco = tk.Frame(self.cuerpo, bg=BG)
        lienzo = tk.Canvas(marco, bg=BG, highlightthickness=0, bd=0)
        lienzo._desplazable = True
        barra = tk.Scrollbar(marco, orient='vertical', command=lienzo.yview, width=self.px(10))
        lienzo.configure(yscrollcommand=lambda a, b: (barra.set(a, b),
                                                       barra.pack_forget() if (float(a), float(b)) == (0.0, 1.0)
                                                       else barra.pack(side='right', fill='y')))
        lienzo.pack(side='left', fill='both', expand=True)
        dentro = tk.Frame(lienzo, bg=BG)
        win = lienzo.create_window(0, 0, window=dentro, anchor='nw')
        dentro.bind('<Configure>', lambda e: lienzo.configure(scrollregion=lienzo.bbox('all')))
        lienzo.bind('<Configure>', lambda e: lienzo.itemconfigure(win, width=e.width))
        cont = tk.Frame(dentro, bg=BG)
        cont.pack(fill='both', expand=True, padx=self.px(36), pady=(self.px(30), self.px(30)))
        tk.Label(cont, text=titulo, font=self.f(20, 'bold', True), fg=TXT, bg=BG, anchor='w').pack(fill='x')
        if sub:
            tk.Label(cont, text=sub, font=self.f(10), fg=TENUE, bg=BG, anchor='w', justify='left',
                     wraplength=self.px(560)).pack(fill='x', pady=(self.px(4), 0))
        return marco, cont

    def tarjeta(self, padre, titulo=None):
        if titulo:
            tk.Label(padre, text=titulo.upper(), font=self.f(8.5, 'bold'), fg=TENUE2, bg=BG, anchor='w'
                     ).pack(fill='x', pady=(self.px(24), self.px(8)))
        t = tk.Frame(padre, bg=TARJETA, highlightthickness=1, highlightbackground=LINEA, highlightcolor=LINEA)
        t.pack(fill='x')
        t._filas = 0
        return t

    def fila(self, tarjeta, titulo, desc=''):
        if tarjeta._filas:
            tk.Frame(tarjeta, bg=LINEA, height=1).pack(fill='x', padx=self.px(18))
        tarjeta._filas += 1
        f = tk.Frame(tarjeta, bg=TARJETA)
        f.pack(fill='x')
        der = tk.Frame(f, bg=TARJETA)  # primero el control: si falta lugar, se achica el texto y no el botón
        der.pack(side='right', padx=(0, self.px(18)))
        izq = tk.Frame(f, bg=TARJETA)
        izq.pack(side='left', fill='x', expand=True, padx=(self.px(18), self.px(12)), pady=self.px(13))
        tk.Label(izq, text=titulo, font=self.f(10.5), fg=TXT, bg=TARJETA, anchor='w').pack(fill='x')
        d = None
        if desc:
            d = tk.Label(izq, text=desc, font=self.f(9), fg=TENUE, bg=TARJETA, anchor='w', justify='left',
                         wraplength=self.px(380))
            d.pack(fill='x', pady=(self.px(2), 0))
            izq.bind('<Configure>', lambda e, d=d: d.configure(wraplength=max(self.px(120), e.width)))
        return der, d

    def interruptor(self, padre, valor, al_cambiar):
        w, h = self.px(40), self.px(22)
        c = tk.Canvas(padre, width=w, height=h, bg=TARJETA, highlightthickness=0, bd=0, cursor='hand2')
        estado = {'v': valor, 'pos': 1.0 if valor else 0.0}
        PASOS = 8

        def imagen(k):
            p = k / PASOS
            s = self.S

            def fn(g):
                from barra import argb, lerp
                apagado, prendido = (52, 54, 62), hex_rgb(AZUL)
                col = tuple(int(lerp(apagado[i], prendido[i], p)) for i in range(3))
                self.dibujo.redondeado(g, 0.5, 0.5, w - 1, h - 1, (h - 1) / 2, argb(col, 255))
                r = h / 2 - 3 * s
                cx = lerp(h / 2, w - h / 2, p)
                perilla = tuple(int(lerp(a, b, p)) for a, b in zip((200, 202, 208), (20, 20, 22)))
                self.dibujo.circulo(g, cx, h / 2, r, argb(perilla, 255))
            return self.imagen(('int', w, h, k), w, h, fn)

        def dibujar():
            c.delete('all')
            k = round(estado['pos'] * PASOS)
            img = imagen(k) if self.dibujo else None
            if img:
                c.create_image(0, 0, image=img, anchor='nw')
            else:
                c.create_rectangle(0, 0, w, h, fill=AZUL if estado['v'] else LINEA, outline='')

        def animar():
            obj = 1.0 if estado['v'] else 0.0
            d = obj - estado['pos']
            if abs(d) < 0.01:
                estado['pos'] = obj
                dibujar()
                return
            estado['pos'] += d * 0.45
            dibujar()
            c.after(14, animar)

        def clic(e):
            estado['v'] = not estado['v']
            animar()
            al_cambiar(estado['v'])

        c.bind('<Button-1>', clic)
        dibujar()
        return c

    def boton(self, padre, texto, accion, primario=False, bg=TARJETA, chico=False):
        fnt = tkfont.Font(family=self.fam, size=-self.px((9 if chico else 9.5) * 4 / 3), weight='bold' if primario else 'normal')
        w = fnt.measure(texto) + self.px(26 if not chico else 20)
        h = self.px(30 if not chico else 26)
        c = tk.Canvas(padre, width=w, height=h, bg=bg, highlightthickness=0, bd=0, cursor='hand2')
        rel, rel_h = (AZUL, AZUL_CLARO) if primario else ('#24262D', '#2E3038')
        borde = None if primario else '#30323A'
        fg = '#08111F' if primario else TXT

        def pintar(encima):
            c.delete('all')
            img = self.caja(w, h, 8, rel_h if encima else rel, borde)
            if img:
                c.create_image(0, 0, image=img, anchor='nw')
            else:
                c.create_rectangle(0, 0, w, h, fill=rel_h if encima else rel, outline='')
            c.create_text(w / 2, h / 2, text=texto, fill=fg, font=fnt)
        pintar(False)
        c.bind('<Enter>', lambda e: pintar(True))
        c.bind('<Leave>', lambda e: pintar(False))
        c.bind('<Button-1>', lambda e: accion())
        c._fnt = fnt
        return c

    def teclas(self, padre, fichas, bg=TARJETA, tam=10):
        """Dibuja el atajo como teclas sueltas."""
        fnt = tkfont.Font(family=self.fam, size=-self.px(tam * 4 / 3), weight='bold')
        h = self.px(tam * 2.9)
        sep = self.px(6)
        anchos = [max(h, fnt.measure(config.nombre_tecla(f)) + self.px(tam * 1.8)) for f in fichas]
        c = tk.Canvas(padre, width=max(1, sum(anchos) + sep * (len(anchos) - 1)), height=h + self.px(3),
                      bg=bg, highlightthickness=0, bd=0)
        x = 0
        for f, w in zip(fichas, anchos):
            sombra = self.caja(w, h, 7, '#0B0C0E', None)
            cara = self.caja(w, h - self.px(2), 7, '#2A2C34', '#3A3D46')
            if sombra and cara:
                c.create_image(x, self.px(3), image=sombra, anchor='nw')
                c.create_image(x, 0, image=cara, anchor='nw')
            else:
                c.create_rectangle(x, 0, x + w, h, fill='#2A2C34', outline='#3A3D46')
            c.create_text(x + w / 2, (h - self.px(2)) / 2, text=config.nombre_tecla(f), fill=TXT, font=fnt)
            x += w + sep
        c._fnt = fnt
        return c

    def menu(self, padre, opciones, actual, al_elegir):
        """Botón que despliega una lista. opciones: [(valor, texto)]."""
        texto = dict(opciones).get(actual, opciones[0][1])
        b = self.boton(padre, (texto if len(texto) <= 34 else texto[:33] + '…') + '   ▾', lambda: None)

        def abrir():
            m = tk.Menu(self.root, tearoff=0, bg=TARJETA, fg=TXT, activebackground=HOVER, activeforeground=TXT,
                        font=self.f(10), bd=0)
            for v, t in opciones:
                m.add_command(label=('✓  ' if v == actual else '     ') + t, command=lambda v=v: al_elegir(v))
            m.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height() + self.px(2))
        b.bind('<Button-1>', lambda e: abrir())
        return b

    def guardar(self, **cambios):
        self.cfg = config.cargar()  # por si la bandeja cambió algo (p. ej. la pausa) con la ventana abierta
        self.cfg.update(cambios)
        config.guardar(self.cfg)
        self._pie()

    # --- Inicio ----------------------------------------------------------------------------------------------
    def _pagina_inicio(self):
        marco, cont = self.pagina('Inicio', None)
        self.aviso_apagado = tk.Frame(self.cuerpo, bg=AVISO_OSC, highlightthickness=1, highlightbackground='#5A4A1A')
        tk.Label(self.aviso_apagado, text='Dictado está apagado: el atajo no hace nada.', font=self.f(10),
                 fg=AVISO, bg=AVISO_OSC).pack(side='left', padx=self.px(16), pady=self.px(10))
        self.boton(self.aviso_apagado, 'Encender', self.encender, primario=True, bg=AVISO_OSC, chico=True
                   ).pack(side='right', padx=self.px(12))

        hero = tk.Frame(cont, bg=BG)
        hero.pack(fill='x', pady=(self.px(10), 0))
        self.hero_teclas = tk.Frame(hero, bg=BG)
        self.hero_teclas.pack(side='left')
        tk.Label(hero, text='mantené y hablá · soltá y se pega', font=self.f(10.5), fg=TENUE, bg=BG
                 ).pack(side='left', padx=self.px(14))
        self._hero()
        tk.Label(cont, text='Doble toque: manos libres (otro doble toque lo corta)    ·    Esc: cancelar',
                 font=self.f(9), fg=TENUE2, bg=BG, anchor='w').pack(fill='x', pady=(self.px(10), 0))

        nums = tk.Frame(cont, bg=BG)
        nums.pack(fill='x', pady=(self.px(24), 0))
        self.stats = {}
        for i, (clave, rotulo) in enumerate((('palabras', 'palabras dictadas'), ('semana', 'palabras esta semana'),
                                             ('ahorro', 'minutos ahorrados'))):
            t = tk.Frame(nums, bg=TARJETA, highlightthickness=1, highlightbackground=LINEA)
            t.pack(side='left', fill='x', expand=True, padx=(0 if i == 0 else self.px(10), 0))
            v = tk.Label(t, text='0', font=self.f(20, 'bold', True), fg=TXT, bg=TARJETA, anchor='w')
            v.pack(fill='x', padx=self.px(16), pady=(self.px(12), 0))
            tk.Label(t, text=rotulo, font=self.f(9), fg=TENUE, bg=TARJETA, anchor='w').pack(
                fill='x', padx=self.px(16), pady=(0, self.px(12)))
            self.stats[clave] = v

        cab = tk.Frame(cont, bg=BG)
        cab.pack(fill='x', pady=(self.px(26), self.px(8)))
        tk.Label(cab, text='HISTORIAL', font=self.f(8.5, 'bold'), fg=TENUE2, bg=BG).pack(side='left')
        tk.Label(cab, text='clic para copiar', font=self.f(8.5), fg=TENUE2, bg=BG).pack(side='left',
                                                                                         padx=self.px(8))
        self.boton(cab, 'Borrar historial', self.borrar_historial, bg=BG, chico=True).pack(side='right')
        self.lista = tk.Frame(cont, bg=BG)
        self.lista.pack(fill='x')
        self.hist_mtime = None
        return marco

    def _hero(self):
        for w in self.hero_teclas.winfo_children():
            w.destroy()
        self.teclas(self.hero_teclas, config.ordenar(self.cfg['atajo']), bg=BG, tam=13).pack()

    def _cargar_historial(self, forzar=False):
        try:
            m = os.stat(config.HISTORIAL).st_mtime_ns
        except OSError:
            m = 0
        if m == self.hist_mtime and not forzar:
            return
        self.hist_mtime = m
        h = config.leer_historial()
        palabras = sum(len(e['texto'].split()) for e in h)
        semana = sum(len(e['texto'].split()) for e in h if e['t'] > time.time() - 7 * 86400)
        seg = sum(e.get('seg', 0) for e in h)
        ahorro = max(0, palabras / 40 - seg / 60)  # escribiendo a ~40 palabras por minuto
        self.stats['palabras'].configure(text=f'{palabras:,}'.replace(',', '.'))
        self.stats['semana'].configure(text=f'{semana:,}'.replace(',', '.'))
        self.stats['ahorro'].configure(text=f'{ahorro:.0f}')
        for w in self.lista.winfo_children():
            w.destroy()
        if not h:
            msg = ('Todavía no dictaste nada.' if self.cfg['historial']
                   else 'El historial está apagado (se prende en Ajustes).')
            tk.Label(self.lista, text=msg, font=self.f(10), fg=TENUE, bg=BG, anchor='w').pack(fill='x')
            return
        t = tk.Frame(self.lista, bg=TARJETA, highlightthickness=1, highlightbackground=LINEA)
        t.pack(fill='x')
        hoy = time.strftime('%Y-%m-%d')
        for i, e in enumerate(h[:60]):
            if i:
                tk.Frame(t, bg=LINEA, height=1).pack(fill='x', padx=self.px(18))
            f = tk.Frame(t, bg=TARJETA, cursor='hand2')
            f.pack(fill='x')
            dia = time.strftime('%Y-%m-%d', time.localtime(e['t']))
            cuando = time.strftime('%H:%M' if dia == hoy else '%d/%m %H:%M', time.localtime(e['t']))
            hora = tk.Label(f, text=cuando, font=self.f(9), fg=TENUE2, bg=TARJETA, width=11, anchor='nw')
            hora.pack(side='left', anchor='n', padx=(self.px(18), 0), pady=self.px(11))
            txt = tk.Label(f, text=e['texto'], font=self.f(10), fg=TXT, bg=TARJETA, anchor='w', justify='left',
                           wraplength=self.px(470))
            txt.pack(side='left', fill='x', expand=True, padx=(self.px(8), self.px(18)), pady=self.px(11))
            for w in (f, hora, txt):
                w.bind('<Button-1>', lambda ev, e=e, f=f, txt=txt: self.copiar(e['texto'], f, txt))
                w.bind('<Enter>', lambda ev, ws=(f, hora, txt): [x.configure(bg=HOVER) for x in ws])
                w.bind('<Leave>', lambda ev, ws=(f, hora, txt): [x.configure(bg=TARJETA) for x in ws])

    def copiar(self, texto, fila, etiqueta):
        self.root.clipboard_clear()
        self.root.clipboard_append(texto)
        original = etiqueta.cget('text')
        etiqueta.configure(text='Copiado ✓', fg=AZUL)
        self.root.after(900, lambda: etiqueta.winfo_exists() and etiqueta.configure(text=original, fg=TXT))

    def borrar_historial(self):
        config.borrar_historial()
        self._cargar_historial(forzar=True)

    def encender(self):
        subprocess.Popen([config.pythonw(), os.path.join(config.DIR, 'dictado.py'), '--inicio'], cwd=config.DIR,
                         creationflags=0x08000000)
        self.root.after(1500, self._pie)

    # --- Diccionario -------------------------------------------------------------------------------------
    def _pagina_diccionario(self):
        marco, cont = self.pagina('Diccionario', 'Nombres, marcas, siglas o palabras técnicas que tienen que salir '
                                                 'escritas así, tal cual. Se le pasan a Whisper y a la limpieza.')
        fila = tk.Frame(cont, bg=BG)
        fila.pack(fill='x', pady=(self.px(22), self.px(14)))
        marco_e = tk.Frame(fila, bg=TARJETA, highlightthickness=1, highlightbackground=LINEA,
                           highlightcolor=AZUL)
        marco_e.pack(side='left', fill='x', expand=True)
        self.entrada = tk.Entry(marco_e, font=self.f(10.5), bg=TARJETA, fg=TXT, insertbackground=AZUL,
                                relief='flat', bd=0)
        self.entrada.pack(fill='x', padx=self.px(12), pady=self.px(8))
        self.entrada.bind('<Return>', lambda e: self.agregar_palabra())
        self.entrada.bind('<FocusIn>', lambda e: marco_e.configure(highlightbackground=AZUL))
        self.entrada.bind('<FocusOut>', lambda e: marco_e.configure(highlightbackground=LINEA))
        self.boton(fila, 'Agregar', self.agregar_palabra, primario=True, bg=BG).pack(side='left',
                                                                                   padx=(self.px(10), 0))
        self.palabras = tk.Frame(cont, bg=BG)
        self.palabras.pack(fill='x')
        self._palabras()
        return marco

    def _palabras(self):
        for w in self.palabras.winfo_children():
            w.destroy()
        lista = self.cfg['diccionario']
        if not lista:
            tk.Label(self.palabras, text='Vacío por ahora. Ejemplo: nombres de clientes, de productos o siglas de tu trabajo.', font=self.f(10),
                     fg=TENUE, bg=BG, anchor='w').pack(fill='x')
            return
        t = tk.Frame(self.palabras, bg=TARJETA, highlightthickness=1, highlightbackground=LINEA)
        t.pack(fill='x')
        for i, p in enumerate(lista):
            if i:
                tk.Frame(t, bg=LINEA, height=1).pack(fill='x', padx=self.px(18))
            f = tk.Frame(t, bg=TARJETA)
            f.pack(fill='x')
            tk.Label(f, text=p, font=self.f(10.5), fg=TXT, bg=TARJETA, anchor='w').pack(
                side='left', fill='x', expand=True, padx=self.px(18), pady=self.px(10))
            x = tk.Label(f, text='✕', font=self.f(10), fg=TENUE2, bg=TARJETA, cursor='hand2')
            x.pack(side='right', padx=self.px(18))
            x.bind('<Button-1>', lambda e, p=p: self.quitar_palabra(p))
            x.bind('<Enter>', lambda e, x=x: x.configure(fg=ROJO))
            x.bind('<Leave>', lambda e, x=x: x.configure(fg=TENUE2))

    def agregar_palabra(self):
        p = self.entrada.get().strip()
        self.entrada.delete(0, 'end')
        nuevas = [x.strip() for x in p.split(',') if x.strip()]
        lista = list(self.cfg['diccionario'])
        for x in nuevas:
            if x.lower() not in (y.lower() for y in lista):
                lista.append(x)
        if lista != self.cfg['diccionario']:
            self.guardar(diccionario=lista)
            self._palabras()

    def quitar_palabra(self, p):
        self.guardar(diccionario=[x for x in self.cfg['diccionario'] if x != p])
        self._palabras()

    # --- Ajustes ---------------------------------------------------------------------------------------------
    def _pagina_ajustes(self):
        marco, cont = self.pagina('Ajustes', None)

        t = self.tarjeta(cont, 'Atajo')
        der, _ = self.fila(t, 'Atajo para dictar', 'Mantenelo apretado mientras hablás; al soltarlo se pega el '
                                                  'texto. Con doble toque queda grabando hasta otro doble toque.')
        self.atajo_cont = tk.Frame(der, bg=TARJETA)
        self.atajo_cont.pack(side='left', padx=(0, self.px(12)))
        self.btn_cambiar = self.boton(der, 'Cambiar', self.cambiar_atajo)
        self.btn_cambiar.pack(side='left')
        self.atajo_msg = tk.Label(t, text='', font=self.f(9), bg=TARJETA, anchor='w', justify='left',
                                  wraplength=self.px(560))
        self._mostrar_atajo()

        der, _ = self.fila(t, 'Dictado activo', 'Apagalo para pausar sin cerrar la app.')
        self.interruptor(der, self.cfg['activo'], lambda v: self.guardar(activo=v)).pack()

        t = self.tarjeta(cont, 'Voz y texto')
        der, _ = self.fila(t, 'Micrófono')
        self.mic_cont = der
        self._menu_mic()
        der, _ = self.fila(t, 'Idioma', 'En "automático" Whisper detecta el idioma de cada dictado.')
        self.idioma_cont = der
        self._menu_idioma()
        der, _ = self.fila(t, 'Pulir el texto con IA', 'Saca muletillas, corrige puntuación y se queda con lo que '
                                                       'corregiste al hablar. Apagado, pega lo que entendió Whisper.')
        self.interruptor(der, self.cfg['limpieza'], lambda v: self.guardar(limpieza=v)).pack()

        t = self.tarjeta(cont, 'App')
        der, _ = self.fila(t, 'Iniciar con Windows', 'Se abre sola (sin ventana) al prender la compu.')
        self.interruptor(der, config.inicio_con_windows(), self.inicio_windows).pack()
        der, _ = self.fila(t, 'Pastilla arriba en reposo', 'La rayita del borde de arriba que avisa que la app '
                                                          'está prendida. Al dictar aparece igual.')
        self.interruptor(der, self.cfg['pastilla'], lambda v: self.guardar(pastilla=v)).pack()
        der, _ = self.fila(t, 'Sonidos', 'Avisos suaves al empezar, terminar y cancelar.')
        self.interruptor(der, self.cfg['sonidos'], lambda v: self.guardar(sonidos=v)).pack()
        der, _ = self.fila(t, 'Guardar historial', 'Solo en esta compu (%APPDATA%\\Dictado).')
        self.interruptor(der, self.cfg['historial'], lambda v: self.guardar(historial=v)).pack()

        t = self.tarjeta(cont, 'Transcripción')
        der, _ = self.fila(t, 'Clave de Groq (Whisper large-v3-turbo)',
                           'Gratis en console.groq.com → API Keys. Se guarda solo en esta compu '
                           '(%APPDATA%\\Dictado\\groq.env) y se usa únicamente para hablar con Groq.')
        self.clave_cont = der
        self._clave()

        abajo = tk.Frame(cont, bg=BG)
        abajo.pack(fill='x', pady=(self.px(26), 0))
        self.boton(abajo, 'Abrir carpeta', lambda: os.startfile(config.DIR), bg=BG, chico=True).pack(side='left')
        self.boton(abajo, 'Ver registro', lambda: os.startfile(os.path.join(config.DIR, 'dictado.log')),
                   bg=BG, chico=True).pack(side='left', padx=self.px(8))
        self.boton(abajo, 'Salir de Dictado', self.salir_app, bg=BG, chico=True).pack(side='right')
        return marco

    def _clave(self, editando=False):
        for w in self.clave_cont.winfo_children():
            w.destroy()
        if config.leer_clave() and not editando:
            tk.Label(self.clave_cont, text='Configurada ✓', font=self.f(9.5), fg=VERDE, bg=TARJETA
                     ).pack(side='left', padx=(0, self.px(12)))
            self.boton(self.clave_cont, 'Cambiar', lambda: self._clave(True)).pack(side='left')
            return
        marco = tk.Frame(self.clave_cont, bg='#111216', highlightthickness=1, highlightbackground=LINEA,
                         highlightcolor=AZUL)
        marco.pack(side='left', padx=(0, self.px(10)))
        e = tk.Entry(marco, font=self.f(10), bg='#111216', fg=TXT, insertbackground=AZUL, relief='flat', bd=0,
                     show='•', width=24)
        e.pack(padx=self.px(10), pady=self.px(6))
        e.focus_set()

        def guardar():
            v = e.get().strip()
            if v:
                config.guardar_clave(v)
                self._clave()
        e.bind('<Return>', lambda ev: guardar())
        self.boton(self.clave_cont, 'Guardar', guardar, primario=True).pack(side='left')

    def _mostrar_atajo(self, fichas=None, mensaje='', color=TENUE):
        for w in self.atajo_cont.winfo_children():
            w.destroy()
        if fichas == 'esperando':
            tk.Label(self.atajo_cont, text='Apretá la combinación…', font=self.f(10, 'bold'), fg=AZUL,
                     bg=TARJETA).pack()
        else:
            self.teclas(self.atajo_cont, config.ordenar(fichas or self.cfg['atajo'])).pack()
        if mensaje:
            self.atajo_msg.configure(text=mensaje, fg=color)
            if not self.atajo_msg.winfo_ismapped():
                self.atajo_msg.pack(fill='x', padx=self.px(18), pady=(0, self.px(12)),
                                    after=self.atajo_cont.master.master)
        else:
            self.atajo_msg.pack_forget()

    def cambiar_atajo(self):
        if self.cap.tid:
            return
        self._mostrar_atajo('esperando', 'Apretá todas las teclas juntas y soltalas. Esc para cancelar. '
                                         'Mientras tanto el teclado no escribe.', TENUE)
        self.cap.empezar()
        self.cap_limite = time.time() + 15
        self.root.after(50, self._esperar_atajo)

    def _esperar_atajo(self):
        try:
            vks = self.cap.q.get_nowait()
        except queue.Empty:
            if time.time() > self.cap_limite:
                self.cap.cancelar()
                self._mostrar_atajo(None, 'Se canceló (pasaron 15 segundos).', TENUE)
                return
            self.root.after(50, self._esperar_atajo)
            return
        if vks is None:
            self._mostrar_atajo()
            return
        fichas = config.ordenar([config.ficha_de_vk(v) for v in vks])
        ok, msg = config.validar(fichas)
        if not ok:
            self._mostrar_atajo(None, f'{config.nombre_atajo(fichas)}: {msg}', ROJO)
            return
        self.guardar(atajo=fichas)
        self._hero()
        self._mostrar_atajo(None, ('⚠  ' + msg) if msg else 'Listo, ya funciona.', AVISO if msg else VERDE)

    def _menu_mic(self):
        for w in self.mic_cont.winfo_children():
            w.destroy()
        ops = [('', 'Predeterminado de Windows')] + [(n, n) for n in config.microfonos()]
        self.menu(self.mic_cont, ops, self.cfg['microfono'],
                  lambda v: (self.guardar(microfono=v), self._menu_mic())).pack()

    def _menu_idioma(self):
        for w in self.idioma_cont.winfo_children():
            w.destroy()
        ops = [('es', 'Español'), ('en', 'English'), ('auto', 'Automático')]
        self.menu(self.idioma_cont, ops, self.cfg['idioma'],
                  lambda v: (self.guardar(idioma=v), self._menu_idioma())).pack()

    def inicio_windows(self, si):
        try:
            config.poner_inicio_con_windows(si)
        except Exception:
            pass

    def salir_app(self):
        config.avisar_app(config.WM_SALIR)
        self.root.after(700, self._pie)


def main():
    kernel32.CreateMutexW(None, False, 'Local\\DictadoAjustes')
    if ctypes.get_last_error() == 183:  # ya hay una ventana abierta: se trae al frente
        h = user32.FindWindowW('TkTopLevel', TITULO)
        if h:
            user32.ShowWindow(h, 9)  # SW_RESTORE
            user32.SetForegroundWindow(h)
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # nítida en pantallas con escala
    except Exception:
        pass
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('Dictado.Ajustes')  # su ícono en la barra
    except Exception:
        pass
    App().root.mainloop()


if __name__ == '__main__':
    main()
