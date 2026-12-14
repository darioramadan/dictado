# Dictado: notas para Claude Code

Dictado por voz para Windows (Wispr Flow casero): atajo de teclado → micrófono → Whisper en Groq → limpieza con
un LLM en Groq → Ctrl+V donde está el cursor. Python **solo biblioteca estándar** + APIs de Windows por ctypes.

## Si te piden instalarlo

1. Verificá que sea Windows 10/11 y que haya Python 3.12+ (`py --version` o `python --version`). Si no hay, ofrecé
   `winget install Python.Python.3.14`. **No instales paquetes con pip**: no hacen falta.
2. Cloná el repo donde la persona quiera (por defecto su carpeta de usuario o el Escritorio).
3. Abrí la app con `pythonw dictado.py` (desde la carpeta del repo). Al arrancar sin `--inicio` abre la ventana,
   genera `dictado.ico` y crea el acceso en el menú Inicio.
4. **La clave de Groq la carga la persona en la ventana** (Ajustes → Clave de Groq). No le pidas que te la pegue en
   el chat; si insiste, guardala vos con `config.guardar_clave()` (queda en `%APPDATA%\Dictado\groq.env`). Nunca la
   escribas dentro del repo ni la commitees. Se saca gratis en console.groq.com → API Keys.
5. Pedile que prenda "Iniciar con Windows" en Ajustes y que pruebe manteniendo Ctrl + Win. Si usa Wispr Flow, avisale
   que también usa Ctrl + Win: que lo cierre o elija otro atajo en la ventana.
6. Si algo falla: `dictado.log` en la carpeta del repo. Prueba sin micrófono: `python dictado.py --prueba x.wav`.

## Cómo está hecho

- `dictado.py`: gancho de teclado de bajo nivel (hilo propio, se reinstala cada 5 min), `Control` (micrófono con
  waveIn, buffers de 50 ms; queda abierto 3 min después de usarlo para arrancar al instante y con 0,3 s de audio
  previo), `trabajador` (Groq + pegado). Modos: mantener / doble toque (manos libres) / atajo + Espacio (manos
  libres). Esc cancela. Una sola instancia (mutex `Local\DictadoGroq`); una segunda copia le pide a la primera que
  abra la ventana (mensaje a la ventana oculta `DictadoBandeja`).
- `barra.py`: pastilla con GDI+ en una ventana layered (sin foco, los clics la atraviesan), arriba al centro del
  monitor del mouse; se esconde en pantalla completa.
- `bandeja.py`: ícono de la bandeja (Shell_NotifyIcon) en el hilo principal.
- `ajustes.py`: ventana Tk en **otro proceso** (solo vive mientras está abierta). Escribe
  `%APPDATA%\Dictado\config.json`; la app lo relee sola cada 0,7 s. Para cambiar el atajo usa su propio gancho que se
  traga las teclas mientras captura.
- `config.py`: ajustes, validación de atajos (bloquea AltGr, Espacio, Esc, una sola modificadora, Ctrl+Alt, letras
  solas), clave de Groq (variable `GROQ_API_KEY`, `%APPDATA%\Dictado\groq.env` o `~/.claude/groq_transcribir/.env`),
  historial y accesos directos (con PowerShell/WScript).
- `dibujo.py`: GDI+ fuera de pantalla para el ícono (`.ico` y bandeja) y las imágenes suavizadas de la ventana.
- Modelos: `whisper-large-v3-turbo` y `openai/gpt-oss-20b` (limpieza; si falla, se pega el texto crudo).

## Reglas

- Nada de dependencias externas ni ejecutables propios: con Smart App Control prendido, Windows bloquea lo que no
  está firmado. Solo stdlib + ctypes.
- Datos de la persona (clave, historial, ajustes) solo en `%APPDATA%\Dictado`, nunca en el repo.
