"""Transcriptor de audio para español de Chile. Funciona en este equipo, sin subir los audios.

Uso:
  python transcribir.py                      abre una ventana para elegir archivos
  python transcribir.py audio.ogg otro.mp3   transcribe esos archivos
  python transcribir.py carpeta              transcribe todos los audios de la carpeta

Junto a cada audio deja un .txt (texto) y un .srt (subtítulos con tiempos).
"""

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

# El modelo y el vocabulario viven junto a Transcriptor.exe.
EMPAQUETADO = getattr(sys, "frozen", False)
if EMPAQUETADO:
    DATOS = Path(sys.executable).resolve().parent
else:
    DATOS = Path(__file__).resolve().parent / "Transcriptor"
EXTENSIONES = {
    ".ogg", ".oga", ".opus", ".mp3", ".m4a", ".aac", ".wav", ".flac", ".wma",
    ".amr", ".3gp", ".aiff", ".aif", ".webm", ".mka",
    ".mp4", ".mkv", ".mov", ".avi",
}
# Memoria libre (MiB) que necesita el modelo en la GPU. Windows no da error si
# falta: usa la RAM y todo se vuelve lentísimo, por eso se revisa antes.
VRAM_NECESARIA = 4000
VOCABULARIO = DATOS / "vocabulario.txt"


def preparar_cuda():
    """Hace visibles las DLL de NVIDIA que se instalan con pip."""
    if EMPAQUETADO:
        base = Path(sys._MEIPASS) / "nvidia"
    else:
        base = Path(sys.prefix) / "Lib" / "site-packages" / "nvidia"
    for carpeta in base.glob("*/bin"):
        os.add_dll_directory(str(carpeta))
        os.environ["PATH"] = f"{carpeta}{os.pathsep}{os.environ['PATH']}"


def vram_libre():
    try:
        salida = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=15, check=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout
        return int(salida.split()[0])
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return 0


def avisar_consola(mensaje):
    print(mensaje, flush=True)


def cargar_modelo(nombre="large-v3", dispositivo="auto", avisar=avisar_consola):
    preparar_cuda()
    from faster_whisper import WhisperModel

    local = DATOS / "modelos" / nombre
    if not (local / "model.bin").exists():
        from faster_whisper import download_model

        avisar(f"Descargando el modelo {nombre}, unos 3 GB (solo la primera vez)...")
        download_model(nombre, output_dir=str(local))

    if dispositivo == "auto":
        libre = vram_libre()
        dispositivo = "gpu" if libre >= VRAM_NECESARIA else "cpu"
        if dispositivo == "cpu" and libre:
            avisar("Tarjeta gráfica ocupada: uso el procesador, que es más lento. "
                   "Para ir más rápido, cierra los juegos y vuelve a abrir el programa.")

    if dispositivo == "gpu":
        try:
            import numpy as np

            modelo = WhisperModel(str(local), device="cuda", compute_type="int8_float16")
            # Las DLL de CUDA se cargan recién al usarlas: se prueba aquí para
            # poder cambiar a CPU antes de empezar.
            modelo.detect_language(np.zeros(16000, dtype=np.float32))
            avisar("Usando la tarjeta gráfica.")
            return modelo
        except (RuntimeError, ValueError, OSError) as error:
            avisar(f"No pude usar la tarjeta gráfica ({error}); sigo con el procesador.")

    hilos = max(1, (os.cpu_count() or 4) // 2)
    return WhisperModel(str(local), device="cpu", compute_type="int8", cpu_threads=hilos)


def leer_vocabulario():
    if not VOCABULARIO.exists():
        return None
    lineas = VOCABULARIO.read_text(encoding="utf-8-sig").splitlines()
    palabras = [l.strip() for l in lineas if l.strip() and not l.lstrip().startswith("#")]
    return ", ".join(palabras) or None


def reunir_archivos(rutas):
    archivos = []
    for ruta in map(Path, rutas):
        if ruta.is_dir():
            archivos += sorted(p for p in ruta.iterdir() if p.suffix.lower() in EXTENSIONES)
        elif ruta.is_file():
            archivos.append(ruta)
        else:
            print(f"No existe: {ruta}")
    return list(dict.fromkeys(p.resolve() for p in archivos))


def elegir_archivos():
    import tkinter
    from tkinter import filedialog

    raiz = tkinter.Tk()
    raiz.withdraw()
    raiz.attributes("-topmost", True)
    patrones = " ".join(f"*{e}" for e in sorted(EXTENSIONES))
    rutas = filedialog.askopenfilenames(
        title="Elige los audios que quieres transcribir",
        filetypes=[("Audio y video", patrones), ("Todos los archivos", "*.*")],
    )
    raiz.destroy()
    return rutas


def marca(segundos, decimales=True):
    ms = round(segundos * 1000)
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    if decimales:
        return f"{h:02}:{m:02}:{s:02},{ms:03}"
    return f"{h}:{m:02}:{s:02}" if h else f"{m:02}:{s:02}"


def a_srt(segmentos):
    return "\n".join(
        f"{i}\n{marca(ini)} --> {marca(fin)}\n{texto}\n"
        for i, (ini, fin, texto) in enumerate(segmentos, 1)
    )


def separador(fin_anterior, inicio):
    """Entre frases: párrafo nuevo tras una pausa de 2 segundos."""
    if fin_anterior is None:
        return ""
    return "\n\n" if inicio - fin_anterior >= 2 else " "


def a_texto(segmentos):
    partes, fin_anterior = [], None
    for ini, fin, texto in segmentos:
        partes.append(separador(fin_anterior, ini) + texto)
        fin_anterior = fin
    return "".join(partes) + "\n"


def ruta_salida(audio, extension):
    """No sobrescribe: si ya existe audio.txt, usa 'audio (2).txt'."""
    destino, n = audio.with_suffix(extension), 2
    while destino.exists():
        destino = audio.with_name(f"{audio.stem} ({n}){extension}")
        n += 1
    return destino


def mostrar_consola(segmento, avance):
    print(f"  {avance:3}% [{marca(segmento[0], False)}] {segmento[2]}", flush=True)


def transcribir(modelo, audio, vocabulario=None, al_avanzar=mostrar_consola):
    """Devuelve los segmentos (inicio, fin, texto) y la duración en segundos."""
    generador, info = modelo.transcribe(
        str(audio),
        language="es",
        beam_size=5,
        vad_filter=True,  # salta silencios, donde Whisper suele inventar texto
        condition_on_previous_text=False,  # evita que repita frases en bucle
        hotwords=vocabulario,
    )
    segmentos = []
    for s in generador:
        texto = s.text.strip()
        if texto:
            segmentos.append((s.start, s.end, texto))
            avance = min(100, round(100 * s.end / info.duration)) if info.duration else 100
            al_avanzar(segmentos[-1], avance)
    return segmentos, info.duration


def guardar(audio, segmentos):
    txt, srt = ruta_salida(audio, ".txt"), ruta_salida(audio, ".srt")
    txt.write_text(a_texto(segmentos), encoding="utf-8")
    srt.write_text(a_srt(segmentos), encoding="utf-8")
    return txt, srt


def main():
    for flujo in (sys.stdout, sys.stderr):
        flujo.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description="Transcribe audios en español de Chile.")
    p.add_argument("rutas", nargs="*", help="audios o carpetas")
    p.add_argument("--modelo", default="large-v3",
                   help="large-v3 (más preciso) o large-v3-turbo (más rápido)")
    p.add_argument("--dispositivo", choices=["auto", "gpu", "cpu"], default="auto")
    args = p.parse_args()

    archivos = reunir_archivos(args.rutas or elegir_archivos())
    if not archivos:
        print("No hay audios para transcribir.")
        return 1

    print("Cargando el modelo...", flush=True)
    modelo = cargar_modelo(args.modelo, args.dispositivo)
    vocabulario = leer_vocabulario()
    fallidos = 0
    for i, audio in enumerate(archivos, 1):
        print(f"\n[{i}/{len(archivos)}] {audio.name}", flush=True)
        inicio = time.time()
        try:
            segmentos, duracion = transcribir(modelo, audio, vocabulario)
            if not segmentos:
                print("  No detecté voz en este archivo.")
                continue
            txt, srt = guardar(audio, segmentos)
            print(f"  Listo: {marca(duracion, False)} de audio en {time.time() - inicio:.0f} s")
            print(f"  -> {txt}\n  -> {srt}")
        except Exception as error:  # un archivo dañado no debe detener al resto
            fallidos += 1
            print("  No pude transcribirlo; puede estar dañado o no tener audio."
                  f"\n  Detalle: {type(error).__name__}: {error}")
    print(f"\nTerminado: {len(archivos) - fallidos} de {len(archivos)} sin errores.")
    return 1 if fallidos else 0


if __name__ == "__main__":
    sys.exit(main())
