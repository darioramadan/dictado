# Dictado

Dictado por voz para Windows, al estilo de Wispr Flow, pero gratis. Mantenés **Ctrl + Windows**, hablás, soltás, y
el texto aparece pegado donde está el cursor (Word, Excel, el navegador, WhatsApp, lo que sea).

- Transcribe con **Whisper large-v3-turbo en Groq** (plan gratis: ~1 s por dictado).
- Limpia el texto con IA: saca muletillas, pone puntuación y, si te corregís al hablar ("el martes, no, mejor el
  jueves"), deja solo lo corregido. Pensado para español rioplatense (voseo), también anda en inglés.
- Pastilla flotante arriba al centro que se estira cuando hablás, con barritas que siguen tu voz.
- Ícono al lado del reloj y una ventana para cambiar el atajo, el micrófono, el idioma, cargar un diccionario de
  palabras propias y ver el historial.
- Solo Python y lo que ya trae Windows: no instala paquetes ni programas `.exe`.

![Ventana de ajustes](diseno/ventana_ajustes.png)

## Cómo se usa

| Teclas | Qué hace |
|---|---|
| Mantener **Ctrl + Win** | Graba mientras las tenés apretadas; al soltar, transcribe y pega |
| **Doble toque** de Ctrl + Win | Manos libres: sigue grabando sin apretar nada. Otro doble toque lo corta y pega |
| **Esc** mientras graba | Cancela, no pega nada |

El atajo se cambia en la ventana (Ajustes → Atajo para dictar → Cambiar). Si usás Wispr Flow, que también usa
Ctrl + Win, cerralo o elegí otro atajo para que no se pisen.

## Instalación

### Opción A: que lo instale Claude Code

Abrí Claude Code en la carpeta donde quieras dejarlo y pedile:

> Instalame Dictado desde https://github.com/darioramadan/dictado siguiendo su CLAUDE.md

Va a clonar el repo, revisar Python y abrir la app. La clave de Groq la pegás vos en la ventana de Dictado (no hace
falta dársela a Claude).

### Opción B: a mano

1. **Python 3.12 o más nuevo.** En una terminal: `winget install Python.Python.3.14` (o bajalo de python.org).
   No hace falta instalar ningún paquete.
2. **Bajá el código:** `git clone https://github.com/darioramadan/dictado` (o "Code → Download ZIP" y
   descomprimilo donde quieras dejarlo).
3. **Abrilo** desde una terminal en esa carpeta: `pythonw dictado.py` (con `pythonw` no queda una ventana negra
   abierta). Las próximas veces se abre desde el menú Inicio: buscá "Dictado".
   Aparece el ícono al lado del reloj (si no lo ves, está debajo de la flechita ^) y se abre la ventana.
4. **Clave de Groq (gratis):** creá una cuenta en [console.groq.com](https://console.groq.com), andá a
   **API Keys → Create API Key**, copiala y pegala en la ventana: Ajustes → Clave de Groq.
5. En Ajustes prendé **Iniciar con Windows**. Para tenerlo en la barra de tareas: menú Inicio → clic derecho en
   Dictado → Anclar a la barra de tareas.

Listo: mantené Ctrl + Win y hablá.

## Privacidad

- Tu clave de Groq se guarda solo en tu compu, en `%APPDATA%\Dictado\groq.env`, nunca en la carpeta del código.
  También se puede usar la variable de entorno `GROQ_API_KEY`.
- El audio viaja a Groq para transcribirse (igual que con Wispr viaja a sus servidores). No se guarda audio.
- El historial de dictados y los ajustes quedan en `%APPDATA%\Dictado` y se pueden apagar o borrar desde la ventana.

## Límites conocidos

- Plan gratis de Groq: 100 dictados por día, que se recuperan de a poco (uno cada ~14 min). Si se agota la limpieza
  con IA, pega el texto sin pulir. El cupo que queda se anota en `%APPDATA%\Dictado\groq_limites.json`.
- No pega en programas abiertos como administrador (Windows lo bloquea).
- Si tenías una imagen copiada, se pierde al dictar (el portapapeles se restaura solo si era texto).
- Sin internet no transcribe. Alternativa: Win + H, el dictado de Windows.

## Qué hay en la carpeta

| Archivo | Qué es |
|---|---|
| `dictado.py` | La app: atajo de teclado, micrófono, Groq y pegado |
| `barra.py` | La pastilla flotante (dibujada con GDI+) |
| `bandeja.py` | El ícono al lado del reloj y su menú |
| `ajustes.py` | La ventana (inicio, diccionario, ajustes) |
| `config.py` | Ajustes compartidos, clave y accesos directos |
| `dibujo.py` | Dibuja el ícono y las piezas redondeadas de la ventana |
| `diseno/` | Diseño de la pastilla y capturas |
| `herramientas/` | Scripts de prueba (demo de la barra, diagnóstico de teclas) |

Para probar la transcripción sin micrófono: `python dictado.py --prueba audio.wav` (WAV mono de 16 kHz).

Idea inspirada en [Rayo Flow](https://github.com/GBurgardt/rayo-flow) (que es solo para Mac).
