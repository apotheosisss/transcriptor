"""Ventana del transcriptor. Se empaqueta como Transcriptor.exe con crear_exe.bat."""

import ctypes
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

# Un .exe sin consola no tiene salida estándar y algunas librerías la necesitan.
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")

from tkinterdnd2 import DND_FILES, TkinterDnD

import transcribir as motor

FONDO, TINTA, SUAVE = "#ffffff", "#1c2430", "#5b6675"
AZUL, AZUL_CLARO = "#1f5fbf", "#eaf1fb"


class Detenido(Exception):
    pass


class Ventana:
    def __init__(self, raiz):
        self.raiz = raiz
        self.pendientes = queue.Queue()  # audios por transcribir
        self.eventos = queue.Queue()  # avisos del hilo de trabajo a la ventana
        self.detener = threading.Event()
        self.modelo = None
        self.ultimo_txt = None
        self.fin_anterior = None
        self.construir()
        threading.Thread(target=self.trabajar, daemon=True).start()
        self.atender_eventos()

    # --- Aspecto ---

    def construir(self):
        r = self.raiz
        r.title("Transcriptor")
        r.configure(bg=FONDO, padx=20, pady=20)
        escala = r.winfo_fpixels("1i") / 96
        r.geometry(f"{int(680 * escala)}x{int(620 * escala)}")
        r.minsize(int(480 * escala), int(440 * escala))
        r.columnconfigure(0, weight=1)
        r.rowconfigure(3, weight=1)

        self.zona = tk.Button(
            r, text="Arrastra aquí tus audios\no haz clic para elegirlos",
            command=self.elegir, font=("Segoe UI", 15), fg=AZUL, bg=AZUL_CLARO,
            activebackground="#d8e6f9", activeforeground=AZUL,
            relief="flat", bd=0, pady=30, cursor="hand2",
        )
        self.zona.grid(row=0, column=0, sticky="ew")
        r.drop_target_register(DND_FILES)
        r.dnd_bind("<<Drop>>", lambda e: self.agregar(r.tk.splitlist(e.data)))

        self.estado = tk.Label(r, text="Listo para empezar.", font=("Segoe UI", 10),
                               fg=SUAVE, bg=FONDO, anchor="w", justify="left")
        self.estado.grid(row=1, column=0, sticky="ew", pady=(14, 6))
        self.estado.bind("<Configure>", lambda e: self.estado.configure(wraplength=e.width))
        self.barra = ttk.Progressbar(r, maximum=100)
        self.barra.grid(row=2, column=0, sticky="ew")

        marco = tk.Frame(r, bg=FONDO)
        marco.grid(row=3, column=0, sticky="nsew", pady=14)
        marco.columnconfigure(0, weight=1)
        marco.rowconfigure(0, weight=1)
        self.texto = tk.Text(marco, wrap="word", font=("Segoe UI", 11), fg=TINTA, bg=FONDO,
                             relief="solid", bd=1, padx=12, pady=10, spacing2=3, height=4)
        self.texto.grid(row=0, column=0, sticky="nsew")
        self.texto.tag_configure("titulo", font=("Segoe UI", 11, "bold"))
        self.texto.tag_configure("error", foreground="#b3261e")
        desplazar = ttk.Scrollbar(marco, command=self.texto.yview)
        desplazar.grid(row=0, column=1, sticky="ns")
        self.texto.configure(yscrollcommand=desplazar.set)

        botones = tk.Frame(r, bg=FONDO)
        botones.grid(row=4, column=0, sticky="ew")
        self.boton_copiar = ttk.Button(botones, text="Copiar texto", command=self.copiar)
        self.boton_carpeta = ttk.Button(botones, text="Abrir carpeta",
                                        command=self.abrir_carpeta, state="disabled")
        self.boton_detener = ttk.Button(botones, text="Detener",
                                        command=self.pedir_detener, state="disabled")
        self.boton_copiar.pack(side="left", ipadx=8, ipady=3)
        self.boton_carpeta.pack(side="left", padx=8, ipadx=8, ipady=3)
        self.boton_detener.pack(side="right", ipadx=8, ipady=3)

    def escribir(self, texto, estilo=()):
        al_final = self.texto.yview()[1] > 0.99
        self.texto.insert("end", texto, estilo)
        if al_final:
            self.texto.see("end")

    # --- Acciones ---

    def elegir(self):
        patrones = " ".join(f"*{e}" for e in sorted(motor.EXTENSIONES))
        self.agregar(filedialog.askopenfilenames(
            parent=self.raiz, title="Elige los audios",
            filetypes=[("Audio y video", patrones), ("Todos los archivos", "*.*")]))

    def agregar(self, rutas):
        if not rutas:
            return
        audios = motor.reunir_archivos(rutas)
        if not audios:
            self.estado.configure(text="No encontré audios ahí.")
            return
        self.detener.clear()
        for audio in audios:
            self.pendientes.put(audio)
        self.boton_detener.configure(state="normal")

    def copiar(self):
        self.raiz.clipboard_clear()
        self.raiz.clipboard_append(self.texto.get("1.0", "end").strip())
        self.boton_copiar.configure(text="Copiado")
        self.raiz.after(1500, lambda: self.boton_copiar.configure(text="Copiar texto"))

    def abrir_carpeta(self):
        subprocess.Popen(f'explorer /select,"{self.ultimo_txt}"')

    def pedir_detener(self):
        self.detener.set()
        while not self.pendientes.empty():
            try:
                self.pendientes.get_nowait()
            except queue.Empty:
                break
        self.boton_detener.configure(state="disabled")
        self.estado.configure(text="Deteniendo...")

    # --- Hilo de trabajo: no toca la ventana, solo envía eventos ---

    def trabajar(self):
        aviso = ""

        def avisar(mensaje):
            nonlocal aviso
            aviso = mensaje
            self.eventos.put(("estado", mensaje))

        def al_avanzar(segmento, avance):
            if self.detener.is_set():
                raise Detenido
            self.eventos.put(("segmento", segmento, avance))

        while True:
            audio = self.pendientes.get()
            try:
                if self.modelo is None:
                    self.eventos.put(("cargando",))
                    self.modelo = motor.cargar_modelo(avisar=avisar)
                if self.detener.is_set():
                    raise Detenido
                self.eventos.put(("inicio", audio, aviso))
                segmentos, _ = motor.transcribir(
                    self.modelo, audio, motor.leer_vocabulario(), al_avanzar)
                if segmentos:
                    txt, _ = motor.guardar(audio, segmentos)
                    self.eventos.put(("listo", txt))
                else:
                    self.eventos.put(("error", "No detecté voz en este audio."))
            except Detenido:
                self.eventos.put(("detenido",))
                continue
            except Exception as error:  # un audio dañado no debe detener al resto
                que = ("No pude transcribir este audio; puede estar dañado."
                       if self.modelo else "No pude cargar el modelo de transcripción.")
                self.eventos.put(("error", f"{que}\nDetalle: {error}"))
            if self.pendientes.empty():
                self.eventos.put(("fin",))

    def atender_eventos(self):
        while True:
            try:
                nombre, *datos = self.eventos.get_nowait()
            except queue.Empty:
                break
            getattr(self, f"al_{nombre}")(*datos)
        self.raiz.after(100, self.atender_eventos)

    def al_estado(self, mensaje):
        self.estado.configure(text=mensaje)

    def al_cargando(self):
        self.estado.configure(text="Preparando el transcriptor, tarda unos segundos...")
        self.barra.configure(mode="indeterminate")
        self.barra.start(15)

    def al_inicio(self, audio, aviso):
        self.barra.stop()
        self.barra.configure(mode="determinate", value=0)
        self.estado.configure(text=f"Transcribiendo {audio.name}\n{aviso}".strip())
        if self.texto.get("1.0", "end").strip():
            self.escribir("\n\n")
        self.escribir(audio.name + "\n", "titulo")
        self.fin_anterior = None

    def al_segmento(self, segmento, avance):
        inicio, fin, texto = segmento
        self.escribir(motor.separador(self.fin_anterior, inicio) + texto)
        self.fin_anterior = fin
        self.barra.configure(value=avance)

    def al_listo(self, txt):
        self.ultimo_txt = txt
        self.barra.configure(value=100)
        self.boton_carpeta.configure(state="normal")

    def al_error(self, mensaje):
        self.escribir(mensaje, "error")

    def reposo(self, mensaje):
        self.barra.stop()
        self.barra.configure(mode="determinate")
        if self.pendientes.empty():
            self.boton_detener.configure(state="disabled")
        self.estado.configure(text=mensaje)

    def al_detenido(self):
        self.reposo("Detenido. El audio que estaba a medias no se guardó.")
        self.barra.configure(value=0)

    def al_fin(self):
        self.reposo("Terminado. El texto quedó guardado junto a cada audio."
                    if self.ultimo_txt else "Terminado, pero no hubo texto para guardar.")
        self.barra.configure(value=100)  # stop() la deja en cero


def main():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass
    raiz = TkinterDnD.Tk()
    icono = Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / "icono.ico"
    if icono.exists():
        raiz.iconbitmap(default=str(icono))
    ventana = Ventana(raiz)
    ventana.agregar(sys.argv[1:])  # audios soltados sobre el ícono del .exe
    raiz.mainloop()
    os._exit(0)  # corta una transcripción en curso al cerrar la ventana


if __name__ == "__main__":
    main()
