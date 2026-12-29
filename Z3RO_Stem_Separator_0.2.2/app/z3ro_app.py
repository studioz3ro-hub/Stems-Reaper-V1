from __future__ import annotations

import os
import sys
import queue
import threading
import traceback
import subprocess
import logging
import shutil
import tempfile
import json
import time
from datetime import datetime, timezone
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

APP_NAME = "Z3RO Stem Splitter"
VERSION = "0.2.8"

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

        ttk.Label(outer, text="Z3RO STEM SPLITTER", font=("Segoe UI", 20, "bold")).pack(anchor="w")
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
        self.progress_value = tk.IntVar(value=0)
        self.progress = ttk.Progressbar(outer, mode="determinate", maximum=100, variable=self.progress_value)
        self.progress.pack(fill="x", pady=(16, 4))
        self.progress_label = tk.StringVar(value="0%")
        ttk.Label(outer, textvariable=self.progress_label, foreground="#666").pack(anchor="e")
        ttk.Label(outer, textvariable=self.status, wraplength=660).pack(anchor="w")

        ttk.Separator(outer).pack(fill="x", pady=(20, 12))
        ttk.Label(outer, text="Na primeira utilização, o modelo de IA é baixado e armazenado no computador. Nas próximas separações, ele será reutilizado. Durante a preparação do modelo, a biblioteca não fornece percentual de download; a barra avança durante a inferência.",
                  wraplength=660, foreground="#666").pack(anchor="w")
        ttk.Label(outer, text="Versão 0.2.8 • Windows 10/11 64 bits • CPU",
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
        self.progress_value.set(0)
        self.progress_label.set("Preparando…")
        self.status.set("Preparando o motor de IA. Se for o primeiro uso, o modelo será baixado; essa etapa não oferece percentual confiável.")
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

            self.events.put(("status", "Verificando e carregando o modelo de IA. No primeiro uso, os arquivos do modelo serão baixados…"))
            separator = Separator(
                output_dir=str(out),
                output_format="WAV",
                model_file_dir=str(model_dir),
                log_level=logging.INFO,
            )
            separator.load_model(model_filename=model_file)

            # audio-separator 0.34.1 sets set_progress_bar=None in its Demucs adapter.
            # Inject the adapter's chunk-progress callback at that call site.
            from audio_separator.separator.architectures import demucs_separator as demucs_arch
            original_apply_model = demucs_arch.apply_model
            progress_state = {"value": 0}

            def report_demucs_progress(start_value, chunk_progress):
                try:
                    value = int(max(0.0, min(0.99, float(start_value) + float(chunk_progress))) * 100)
                except (TypeError, ValueError):
                    return
                value = max(progress_state["value"], value)
                progress_state["value"] = value
                self.events.put(("progress", value))

            def apply_model_with_progress(*args, **kwargs):
                if kwargs.get("set_progress_bar") is None:
                    kwargs["set_progress_bar"] = report_demucs_progress
                return original_apply_model(*args, **kwargs)

            self.events.put(("status", "Modelo carregado. Iniciando separação por IA…"))
            demucs_arch.apply_model = apply_model_with_progress
            try:
                outputs = separator.separate(str(src))
            finally:
                demucs_arch.apply_model = original_apply_model

            self.events.put(("progress", 95))
            self.events.put(("status", "Separação concluída. Organizando os quatro arquivos WAV…"))
            files = []
            stem_names = {
                "bass": "Bass.wav",
                "drums": "Drums.wav",
                "other": "Other.wav",
                "vocals": "Vocals.wav",
            }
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

            self.events.put(("progress", 100))
            self.events.put(("done", files, str(out.resolve())))
        except Exception:
            self.events.put(("error", traceback.format_exc()))

    def _poll(self):
        try:
            while True:
                event = self.events.get_nowait()
                if event[0] == "status":
                    self.status.set(event[1])
                elif event[0] == "progress":
                    value = max(0, min(100, int(event[1])))
                    self.progress_value.set(value)
                    self.progress_label.set(f"{value}%")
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
        import inspect
        from audio_separator.separator.architectures import demucs_separator as demucs_arch
        if "set_progress_bar" not in inspect.signature(demucs_arch.apply_model).parameters:
            raise RuntimeError("A versão do Demucs incluída não oferece o callback de progresso esperado.")
        print(f"Z3RO Stem Splitter {VERSION}")
        print(f"Python: {sys.version.split()[0]}")
        print(f"PyTorch: {torch.__version__}")
        print("Audio Separator: import OK")
        print(f"FFmpeg executable: {ffmpeg_exe}")
        print(ffmpeg_version)
        print("Device: CPU (forced by this build)")

        # Verify the exact line-based protocol consumed by the REAPER Lua bridge.
        with tempfile.TemporaryDirectory(prefix="z3ro_bridge_test_") as temp_dir:
            status_path = Path(temp_dir) / ".z3ro_job.json"
            expected_files = [
                str(Path(temp_dir) / "Vocals.wav"),
                str(Path(temp_dir) / "Drums.wav"),
                str(Path(temp_dir) / "Bass.wav"),
                str(Path(temp_dir) / "Other.wav"),
            ]
            write_reaper_status(status_path, "completed", 100, "bridge self-test", expected_files)
            status_lines = status_path.with_suffix(".status").read_text(encoding="utf-8").splitlines()
            file_lines = status_path.with_suffix(".files").read_text(encoding="utf-8").splitlines()
            if "status=completed" not in status_lines or "progress=100" not in status_lines:
                raise RuntimeError("REAPER status protocol self-test failed.")
            if len(file_lines) != 4 or not all("|" in line for line in file_lines):
                raise RuntimeError("REAPER stem file-map self-test failed.")
        print("REAPER bridge status protocol: OK")
        return 0
    except Exception:
        traceback.print_exc()
        return 1



def write_reaper_status(status_file: Path, status: str, progress: int, message: str,
                        files: list[str] | None = None) -> None:
    """Atomically publish a small JSON status file for the REAPER Lua bridge."""
    status_file.parent.mkdir(parents=True, exist_ok=True)
    updated_at = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
    pid = os.getpid()
    payload = {
        "version": VERSION,
        "pid": pid,
        "updated_at": updated_at,
        "status": status,
        "progress": max(0, min(100, int(progress))),
        "message": message,
        "files": files or [],
    }
    temporary = status_file.with_name(status_file.name + ".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    os.replace(temporary, status_file)

    # Simple key=value protocol for the embedded REAPER Lua runtime.
    # Keep JSON as well for diagnostics and future integrations.
    text_status = status_file.with_suffix(".status")
    safe_message = str(message).replace("\r", " ").replace("\n", " ").replace("|", "/")
    text_payload = (
        f"pid={pid}\n"
        f"updated_at={updated_at}\n"
        f"status={status}\n"
        f"progress={max(0, min(100, int(progress)))}\n"
        f"message={safe_message}\n"
    )
    text_tmp = text_status.with_name(text_status.name + ".tmp")
    text_tmp.write_text(text_payload, encoding="utf-8")
    os.replace(text_tmp, text_status)

    if files is not None:
        files_path = status_file.with_suffix(".files")
        files_tmp = files_path.with_name(files_path.name + ".tmp")
        rows = []
        for file_path in files:
            name = Path(file_path).name
            if "|" not in name and "\n" not in file_path and "\r" not in file_path:
                rows.append(f"{name}|{file_path}")
        files_tmp.write_text("\n".join(rows) + ("\n" if rows else ""), encoding="utf-8")
        os.replace(files_tmp, files_path)


def run_reaper_job(src_text: str, out_text: str, model_file: str, mode: int = 5) -> int:
    """Headless separation entry point controlled by the REAPER integration."""
    configure_gui_stdio()
    src = Path(src_text.strip('"')).expanduser().resolve()
    out = Path(out_text.strip('"')).expanduser().resolve()
    status_file = out / ".z3ro_job.json"

    started_at = time.perf_counter()
    timings = {}
    metrics_file = out / ".z3ro_job.metrics"

    def publish_metrics():
        rows = [f"{key}={value:.3f}" for key, value in timings.items()]
        rows.append(f"total_elapsed={time.perf_counter() - started_at:.3f}")
        temp = metrics_file.with_name(metrics_file.name + ".tmp")
        temp.write_text("\n".join(rows) + "\n", encoding="utf-8")
        os.replace(temp, metrics_file)

    try:
        if not src.is_file():
            raise FileNotFoundError(f"Arquivo de entrada não encontrado: {src}")
        if model_file not in {"htdemucs.yaml", "htdemucs_ft.yaml", "htdemucs_6s.yaml"}:
            raise ValueError(f"Modelo não permitido: {model_file}")
        if not isinstance(mode, int) or not 1 <= mode <= 5:
            raise ValueError(f"Modo inválido: {mode}. Os valores permitidos são de 1 a 5.")

        if mode in (4, 5) and model_file != "htdemucs_6s.yaml":
            model_file = "htdemucs_6s.yaml"
            write_reaper_status(
                status_file, "preparing", 0,
                f"Modo {mode} requer seis stems; modelo alterado automaticamente para htdemucs_6s.yaml"
            )

        out.mkdir(parents=True, exist_ok=True)
        write_reaper_status(status_file, "preparing", 0, f"Preparando o motor de IA (modo {mode})")

        cpu_threads = max(1, min(4, int(os.environ.get("Z3RO_CPU_THREADS", "2"))))
        os.environ["OMP_NUM_THREADS"] = str(cpu_threads)
        os.environ["MKL_NUM_THREADS"] = str(cpu_threads)
        os.environ["OPENBLAS_NUM_THREADS"] = str(cpu_threads)
        import torch
        torch.set_num_threads(cpu_threads)
        try:
            torch.set_num_interop_threads(1)
        except RuntimeError:
            pass
        timings["cpu_threads"] = float(cpu_threads)
        timings["torch_interop_threads"] = 1.0

        configure_ffmpeg()
        from audio_separator.separator import Separator
        model_dir = app_data_dir() / "models"
        model_dir.mkdir(parents=True, exist_ok=True)
        write_reaper_status(status_file, "loading", 0,
                            "Verificando e carregando o modelo; a primeira execução pode baixar arquivos")

        phase_started = time.perf_counter()
        separator = Separator(
            output_dir=str(out),
            output_format="WAV",
            model_file_dir=str(model_dir),
            log_level=logging.INFO,
        )
        separator.load_model(model_filename=model_file)
        timings["model_load_seconds"] = time.perf_counter() - phase_started
        publish_metrics()

        from audio_separator.separator.architectures import demucs_separator as demucs_arch
        original_apply_model = demucs_arch.apply_model
        progress_state = {"value": 0}

        def report_demucs_progress(start_value, chunk_progress):
            try:
                value = int(max(0.0, min(0.99, float(start_value) + float(chunk_progress))) * 100)
                value = max(progress_state["value"], value)
                if value != progress_state["value"]:
                    progress_state["value"] = value
                    write_reaper_status(status_file, "processing", value, "Separando áudio por IA")
            except (TypeError, ValueError, OSError):
                return

        def apply_model_with_progress(*args, **kwargs):
            if kwargs.get("set_progress_bar") is None:
                kwargs["set_progress_bar"] = report_demucs_progress
            return original_apply_model(*args, **kwargs)

        write_reaper_status(status_file, "processing", 0, "Modelo carregado; iniciando separação")
        phase_started = time.perf_counter()
        demucs_arch.apply_model = apply_model_with_progress
        try:
            outputs = separator.separate(str(src))
        finally:
            demucs_arch.apply_model = original_apply_model

        stem_names = {
            "drums": "Drums.wav",
            "bass": "Bass.wav",
            "guitar": "Guitar.wav",
            "vocals": "Vocals.wav",
            "other": "other_raw.wav",
            "piano": "piano_raw.wav",
        }
        import re
        generated_files = []
        for item in outputs or []:
            candidate = Path(item)
            if not candidate.is_absolute():
                candidate = out / candidate
            if not candidate.is_file():
                continue

            match = re.search(
                r"\\((Drums|Bass|Guitar|Vocals|Other|Piano)\\)",
                candidate.name,
                re.IGNORECASE,
            )
            if match:
                target = out / stem_names[match.group(1).lower()]
                if candidate.resolve() != target.resolve():
                    if target.exists():
                        raise FileExistsError(
                            f"O arquivo {target.name} já existe na pasta de destino. "
                            "Use uma pasta de trabalho exclusiva para esta tarefa."
                        )
                    candidate.rename(target)
                    candidate = target
            generated_files.append(candidate.resolve())

        expected_raw_names = (
            set(stem_names.values())
            if model_file == "htdemucs_6s.yaml"
            else {"Drums.wav", "Bass.wav", "Vocals.wav", "other_raw.wav"}
        )
        required_raw = {out / name for name in expected_raw_names}
        actual_raw = {path.resolve() for path in generated_files}
        missing_raw = {path.name for path in required_raw if path.resolve() not in actual_raw}
        if missing_raw:
            raise RuntimeError(
                "O modelo de seis stems não produziu todos os arquivos esperados: "
                + ", ".join(sorted(missing_raw))
            )

        # Mix stem files in floating point, requiring identical sample rate and
        # channel count. If the sum exceeds full scale, attenuate the whole mix
        # proportionally so its peak remains below clipping.
        import numpy as np
        import soundfile as sf

        def read_stem(path: Path):
            audio, sample_rate = sf.read(str(path), dtype="float32", always_2d=True)
            if audio.size == 0:
                raise RuntimeError(f"Stem vazio: {path.name}")
            return audio, sample_rate

        def sum_stems(input_paths: list[Path], output_path: Path):
            reference_audio, reference_rate = read_stem(input_paths[0])
            mix = reference_audio.astype(np.float64, copy=True)
            for input_path in input_paths[1:]:
                audio, sample_rate = read_stem(input_path)
                if sample_rate != reference_rate:
                    raise RuntimeError(
                        f"Sample rate incompatível em {input_path.name}: "
                        f"{sample_rate} Hz; esperado {reference_rate} Hz."
                    )
                if audio.shape[1] != mix.shape[1]:
                    raise RuntimeError(
                        f"Número de canais incompatível em {input_path.name}: "
                        f"{audio.shape[1]}; esperado {mix.shape[1]}."
                    )
                if audio.shape[0] != mix.shape[0]:
                    raise RuntimeError(
                        f"Duração incompatível em {input_path.name}: "
                        f"{audio.shape[0]} frames; esperado {mix.shape[0]}."
                    )
                mix += audio.astype(np.float64, copy=False)

            peak = float(np.max(np.abs(mix)))
            if peak > 0.999:
                mix *= 0.999 / peak
            sf.write(str(output_path), mix.astype(np.float32), reference_rate, subtype="PCM_24")
            return output_path.resolve()

        other_inputs = [out / "other_raw.wav"]
        if (model_file == "htdemucs_6s.yaml":
            other_inputs.append(out / "piano_raw.wav")
        other_path = sum_stems(other_inputs, out / "Other.wav")

        mode_stem = {
            1: "Vocals.wav",
            2: "Drums.wav",
            3: "Bass.wav",
            4: "Guitar.wav",
        }
        raw_by_name = {path.name: path for path in generated_files}
        raw_by_name["Other.wav"] = other_path

        if mode == 5:
            selected_files = [
                out / "Drums.wav",
                out / "Bass.wav",
                out / "Guitar.wav",
                out / "Vocals.wav",
                other_path,
            ]
        else:
            selected_name = mode_stem[mode]
            playback_inputs = [
                raw_by_name[name]
                for name in ("Drums.wav", "Bass.wav", "Guitar.wav", "Vocals.wav", "other_raw.wav", "piano_raw.wav")
                if name in raw_by_name and name != selected_name
            ]
            playback_path = sum_stems(playback_inputs, out / "Playback.wav")
            selected_files = [out / selected_name, playback_path]

        files = [str(path.resolve()) for path in selected_files]
        timings["output_finalize_seconds"] = time.perf_counter() - phase_started
        publish_metrics()
        write_reaper_status(
            status_file, "completed", 100,
            f"Separação concluída no modo {mode}", files
        )
        return 0
    except Exception as exc:
        detail = traceback.format_exc()
        try:
            write_reaper_status(status_file, "error", 0, str(exc) + "\n" + detail[-5000:])
        except Exception:
            pass
        return 1


def main():
    configure_gui_stdio()
    if "--self-test" in sys.argv:
        raise SystemExit(self_test())

    if "--reaper-job" in sys.argv:
        import argparse

        parser = argparse.ArgumentParser(description="Z3RO Stem Splitter REAPER job")
        parser.add_argument(
            "--reaper-job",
            nargs=3,
            metavar=("SRC", "OUT", "MODEL"),
            required=True,
            help="Executa a separação em modo headless para o REAPER",
        )
        parser.add_argument(
            "--mode",
            type=int,
            choices=range(1, 6),
            default=5,
            metavar="1..5",
            help="Modo de execução (padrão: 5)",
        )
        args = parser.parse_args()
        src, out, model_file = args.reaper_job
        raise SystemExit(run_reaper_job(src, out, model_file, mode=args.mode))

    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
