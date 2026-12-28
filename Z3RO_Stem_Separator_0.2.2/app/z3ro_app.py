from __future__ import annotations

import os
import sys
import queue
import threading
import traceback
import subprocess
import logging
import shutil
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

APP_NAME = "Z3RO Stem Separator"
VERSION = "0.2.7"

# These are actual model filenames recognized by audio-separator.
MODELS = {
    "4 stems — Voz, bateria, baixo e outros (recomendado)": "htdemucs.yaml",
    "4 stems — Maior qualidade, mais lento": "htdemucs_ft.yaml",
    "6 stems — Voz, bateria, baixo, guitarra, piano e outros": "htdemucs_6s.yaml",
}


def configure_gui_stdio() -> None:
    """Provide safe output streams for console-oriented libraries in a windowed EXE."""
    # PyInstaller windowed builds may set stdout/stderr to None. tqdm (used
    # while audio-separator downloads model metadata) expects a writable stream.
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")


def configure_ffmpeg() -> str:
    """Expose the bundled FFmpeg as the exact ffmpeg.exe command expected by audio-separator."""
    import imageio_ffmpeg

    bundled_ffmpeg = Path(imageio_ffmpeg.get_ffmpeg_exe()).resolve()
    if not bundled_ffmpeg.is_file():
        raise FileNotFoundError(f"FFmpeg bundled binary not found: {bundled_ffmpeg}")

    # audio-separator invokes the literal command "ffmpeg"; imageio-ffmpeg's
    # bundled binary has a versioned filename. Copy it to a stable ffmpeg.exe.
    ffmpeg_dir = app_data_dir() / "tools"
    ffmpeg_dir.mkdir(parents=True, exist_ok=True)
    ffmpeg_exe = ffmpeg_dir / "ffmpeg.exe"
    if (not ffmpeg_exe.is_file()
            or ffmpeg_exe.stat().st_size != bundled_ffmpeg.stat().st_size):
        shutil.copy2(bundled_ffmpeg, ffmpeg_exe)

    os.environ["PATH"] = str(ffmpeg_dir) + os.pathsep + os.environ.get("PATH", "")
    os.environ["IMAGEIO_FFMPEG_EXE"] = str(ffmpeg_exe)
    return str(ffmpeg_exe)


def app_data_dir() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    path = base / "Z3RO" / "StemSeparator"
    path.mkdir(parents=True, exist_ok=True)
    return path


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title(f"{APP_NAME} — {VERSION}")
        self.root.geometry("720x500")
        self.root.minsize(640, 460)
        self.root.protocol("WM_DELETE_WINDOW", self._close)

        self.events: queue.Queue = queue.Queue()
        self.input_path = tk.StringVar()
        self.output_path = tk.StringVar()
        self.model_label = tk.StringVar(value=next(iter(MODELS)))
        self.status = tk.StringVar(value="Selecione uma música para começar.")
        self.busy = False
        self.worker: threading.Thread | None = None

        self._build()
        self.root.after(150, self._poll)

    def _build(self):
        outer = ttk.Frame(self.root, padding=22)
        outer.pack(fill="both", expand=True)

        ttk.Label(outer, text="Z3RO STEM SEPARATOR", font=("Segoe UI", 20, "bold")).pack(anchor="w")
        ttk.Label(outer, text="Separação de áudio por IA • processamento local no computador",
                  foreground="#666").pack(anchor="w", pady=(2, 22))

        ttk.Label(outer, text="Música de origem").pack(anchor="w")
        row = ttk.Frame(outer)
        row.pack(fill="x", pady=(5, 15))
        ttk.Entry(row, textvariable=self.input_path).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="Procurar…", command=self._choose_input).pack(side="left", padx=(8, 0))

        ttk.Label(outer, text="Pasta onde salvar os stems").pack(anchor="w")
        row = ttk.Frame(outer)
        row.pack(fill="x", pady=(5, 15))
        ttk.Entry(row, textvariable=self.output_path).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="Escolher…", command=self._choose_output).pack(side="left", padx=(8, 0))

        ttk.Label(outer, text="Tipo de separação").pack(anchor="w")
        ttk.Combobox(outer, textvariable=self.model_label, values=list(MODELS), state="readonly").pack(fill="x", pady=(5, 18))

        self.go = ttk.Button(outer, text="SEPARAR MÚSICA", command=self._start)
        self.go.pack(fill="x", ipady=9)
        self.progress = ttk.Progressbar(outer, mode="indeterminate")
        self.progress.pack(fill="x", pady=(16, 9))
        ttk.Label(outer, textvariable=self.status, wraplength=660).pack(anchor="w")

        ttk.Separator(outer).pack(fill="x", pady=(20, 12))
        ttk.Label(outer, text="Na primeira utilização, o aplicativo precisa baixar o modelo de IA. Esse download pode ser grande. Depois, o modelo fica armazenado no computador.",
                  wraplength=660, foreground="#666").pack(anchor="w")
        ttk.Label(outer, text="Versão 0.2.7 • Windows 10/11 64 bits • CPU",
                  foreground="#777").pack(side="bottom", anchor="w", pady=(14, 0))

    def _choose_input(self):
        selected = filedialog.askopenfilename(
            title="Selecione a música",
            filetypes=[("Arquivos de áudio", "*.wav *.mp3 *.flac *.m4a *.aac *.ogg *.aiff *.aif"), ("Todos os arquivos", "*.*")],
        )
        if selected:
            self.input_path.set(selected)
            if not self.output_path.get().strip():
                self.output_path.set(str(Path(selected).parent / f"{Path(selected).stem}_Z3RO_Stems"))

    def _choose_output(self):
        selected = filedialog.askdirectory(title="Escolha a pasta de destino")
        if selected:
            self.output_path.set(selected)

    def _start(self):
        if self.busy:
            return
        src_text = self.input_path.get().strip().strip('"')
        out_text = self.output_path.get().strip().strip('"')
        if not src_text or not Path(src_text).is_file():
            messagebox.showerror(APP_NAME, "Selecione um arquivo de áudio existente.")
            return
        if not out_text:
            messagebox.showerror(APP_NAME, "Escolha uma pasta para salvar os stems.")
            return

        src, out = Path(src_text), Path(out_text)
        if src.suffix.lower() not in {".wav", ".mp3", ".flac", ".m4a", ".aac", ".ogg", ".aiff", ".aif"}:
            if not messagebox.askyesno(APP_NAME, "A extensão do arquivo não está na lista usual. Tentar processar mesmo assim?"):
                return

        self.busy = True
        self.go.config(state="disabled")
        self.progress.start(12)
        self.status.set("Preparando o motor de IA. O primeiro uso pode levar mais tempo para baixar o modelo…")
        model_file = MODELS[self.model_label.get()]
        self.worker = threading.Thread(target=self._worker, args=(src, out, model_file), daemon=True)
        self.worker.start()

    def _worker(self, src: Path, out: Path, model_file: str):
        try:
            configure_gui_stdio()
            # Keep CPU use bounded for older dual-core machines.
            os.environ["OMP_NUM_THREADS"] = "2"
            os.environ["MKL_NUM_THREADS"] = "2"
            os.environ["OPENBLAS_NUM_THREADS"] = "2"
            import torch
            torch.set_num_threads(2)

            ffmpeg_exe = configure_ffmpeg()
            self.events.put(("status", f"FFmpeg integrado: {Path(ffmpeg_exe).name}. Carregando o motor de IA…"))
            from audio_separator.separator import Separator
            out.mkdir(parents=True, exist_ok=True)
            model_dir = app_data_dir() / "models"
            model_dir.mkdir(parents=True, exist_ok=True)

            self.events.put(("status", "Carregando o modelo de separação…"))
            separator = Separator(
                output_dir=str(out),
                output_format="WAV",
                model_file_dir=str(model_dir),
                log_level=logging.INFO,
            )
            separator.load_model(model_filename=model_file)
            self.events.put(("status", "Separando a música. O tempo depende da duração do áudio e do computador…"))
            outputs = separator.separate(str(src))

            files = []
            stem_names = {"bass": "Bass.wav", "drums": "Drums.wav",
                          "other": "Other.wav", "vocals": "Vocals.wav"}
            for item in outputs or []:
                candidate = Path(item)
                if not candidate.is_absolute():
                    candidate = out / candidate
                if not candidate.is_file():
                    continue

                # Keep only the stem identity; remove source title and model suffix.
                import re
                match = re.search(r"\\((Bass|Drums|Other|Vocals)\\)", candidate.name, re.IGNORECASE)
                if match:
                    target = out / stem_names[match.group(1).lower()]
                    if candidate.resolve() != target.resolve():
                        if target.exists():
                            raise FileExistsError(
                                f"O arquivo {target.name} já existe na pasta de destino. "
                                "Escolha uma pasta vazia para evitar sobrescrever stems anteriores."
                            )
                        candidate.rename(target)
                        candidate = target
                files.append(str(candidate.resolve()))

            self.events.put(("done", files, str(out.resolve())))
        except Exception:
            self.events.put(("error", traceback.format_exc()))

    def _poll(self):
        try:
            while True:
                event = self.events.get_nowait()
                if event[0] == "status":
                    self.status.set(event[1])
                elif event[0] == "done":
                    self._finish()
                    files, out = event[1], event[2]
                    if files:
                        self.status.set(f"Concluído: {len(files)} stem(s) salvo(s) em {out}")
                        messagebox.showinfo(APP_NAME, "Separação concluída.\n\n" + "\n".join(Path(x).name for x in files))
                    else:
                        self.status.set("O processamento terminou, mas nenhum arquivo foi identificado.")
                        messagebox.showwarning(APP_NAME, f"Verifique a pasta de saída:\n{out}")
                elif event[0] == "error":
                    self._finish()
                    log_path = app_data_dir() / "Z3RO_error.log"
                    log_path.write_text(event[1], encoding="utf-8")
                    self.status.set("Falha na separação. O registro técnico foi salvo.")
                    messagebox.showerror(APP_NAME, f"Ocorreu um erro durante a separação.\n\nRegistro técnico:\n{log_path}\n\n{event[1][-1800:]}")
        except queue.Empty:
            pass
        self.root.after(150, self._poll)

    def _finish(self):
        self.busy = False
        self.progress.stop()
        self.go.config(state="normal")

    def _close(self):
        if self.busy:
            if not messagebox.askyesno(APP_NAME, "A separação ainda está em andamento. Fechar pode interromper o processamento. Deseja fechar mesmo assim?"):
                return
        self.root.destroy()


def self_test() -> int:
    """Smoke-test the frozen runtime without opening the graphical interface."""
    try:
        ffmpeg_exe = configure_ffmpeg()
        ffmpeg_check = subprocess.run(
            [ffmpeg_exe, "-version"],
            capture_output=True,
            text=True,
            timeout=20,
            check=True,
        )
        ffmpeg_version = (ffmpeg_check.stdout.splitlines() or ["FFmpeg version unavailable"])[0]
        import torch
        from audio_separator.separator import Separator
        print(f"Z3RO Stem Separator {VERSION}")
        print(f"Python: {sys.version.split()[0]}")
        print(f"PyTorch: {torch.__version__}")
        print("Audio Separator: import OK")
        print(f"FFmpeg executable: {ffmpeg_exe}")
        print(ffmpeg_version)
        print("Device: CPU (forced by this build)")
        return 0
    except Exception:
        traceback.print_exc()
        return 1


def main():
    configure_gui_stdio()
    if "--self-test" in sys.argv:
        raise SystemExit(self_test())
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
