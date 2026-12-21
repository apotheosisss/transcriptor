# Transcriptor

Programa para Windows que convierte audios en texto, ajustado para español y probado con
voces de Chile. Funciona en tu propio equipo: los audios no se suben a internet.

![Ventana del programa](docs/captura.png)

- Lee ogg, opus (audios de WhatsApp), mp3, m4a, aac, wav, flac, wma, aiff, webm, mp4, mkv y mov.
  También acepta amr, 3gp y avi, aún sin probar.
- Guarda un `.txt` con el texto y un `.srt` con los tiempos junto a cada audio, sin sobrescribir.
- Usa la tarjeta gráfica NVIDIA si tiene unos 4 GB libres; si no, el procesador.
- Usa el modelo Whisper large-v3 mediante [faster-whisper](https://github.com/SYSTRAN/faster-whisper).

## Instalación

Necesitas Windows, [Python 3.12](https://www.python.org/downloads/), internet y unos 12 GB
libres durante la instalación.

1. Descarga este repositorio (**Code > Download ZIP**) y descomprímelo en una ruta corta,
   por ejemplo `C:\Transcriptor`.
2. Haz doble clic en `crear_exe.bat` y espera unos minutos.
3. Abre `Transcriptor\Transcriptor.exe`.

Con el primer audio se descarga el modelo, de unos 3 GB. Ocurre una sola vez.

Si mueves el programa, mueve la carpeta `Transcriptor` completa: el `.exe` no funciona solo.

## Uso

1. Arrastra tus audios o una carpeta a la ventana, o haz clic para elegirlos.
2. Pulsa **Copiar texto** cuando termine.

También puedes soltar los audios sobre el ícono del `.exe`.

Para mejorar la precisión, escribe en `Transcriptor\vocabulario.txt` los nombres propios o
modismos que se repiten en tus audios, uno por línea. Pocos y precisos.

### Desde la terminal

    .venv\Scripts\python.exe transcribir.py audio.ogg
    .venv\Scripts\python.exe transcribir.py carpeta --modelo large-v3-turbo

`large-v3-turbo` es más rápido y algo menos preciso.

## Precisión

En 40 frases de 16 hablantes del corpus
[Google Chilean Spanish](https://huggingface.co/datasets/ylacombe/google-chilean-spanish),
convertidas a .ogg, la diferencia por palabra fue de 3,5 %. Son frases leídas y grabadas con
claridad: con habla rápida, modismos, ruido o varias personas a la vez habrá más errores.

No distingue quién habla en cada momento.

## Código

| Archivo | Contenido |
|---|---|
| `ventana.py` | La ventana |
| `transcribir.py` | El motor y el uso por terminal |
| `crear_exe.bat` | Instala lo necesario y genera el `.exe` |
| `icono.py` | Dibuja `icono.ico` |
