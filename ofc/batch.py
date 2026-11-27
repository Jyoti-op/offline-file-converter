"""Batch mode: a pool of worker threads, one job per file."""
from __future__ import annotations

import threading
import traceback
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, Signal

from . import engines


class JobSignals(QObject):
    progress = Signal(int, float)            # job id, 0..1
    finished = Signal(int, str, str, list)   # job id, state(done/failed/cancelled), message, outputs


class ConvertJob(QRunnable):
    def __init__(self, job_id: int, src: Path, target: str, out_dir: Path,
                 quality: str, cancel: threading.Event):
        super().__init__()
        self.job_id, self.src, self.target = job_id, src, target
        self.out_dir, self.quality, self.cancel = out_dir, quality, cancel
        self.signals = JobSignals()

    def run(self) -> None:
        try:
            outs = engines.convert(self.src, self.target, self.out_dir, self.quality,
                                   progress=lambda f: self.signals.progress.emit(self.job_id, f),
                                   cancel=self.cancel)
            self.signals.finished.emit(self.job_id, "done", "Done", [str(p) for p in outs])
        except engines.Cancelled:
            self.signals.finished.emit(self.job_id, "cancelled", "Cancelled", [])
        except engines.ConversionError as e:
            self.signals.finished.emit(self.job_id, "failed", str(e), [])
        except Exception as e:  # never let one bad file kill the batch
            traceback.print_exc()
            self.signals.finished.emit(self.job_id, "failed", f"Unexpected error: {e}", [])


class DocBatchJob(QRunnable):
    """Many Word/Excel/PowerPoint files through one LibreOffice launch (much faster)."""

    def __init__(self, entries: list[tuple[int, engines.DocItem]], cancel: threading.Event):
        super().__init__()
        self.ids = [e[0] for e in entries]
        self.items = [e[1] for e in entries]
        self.cancel = cancel
        self.signals = JobSignals()

    def run(self) -> None:
        reported: set[int] = set()

        def on_start(i: int) -> None:
            self.signals.progress.emit(self.ids[i], 0.4)

        def on_done(i: int, outs: list, err: str | None) -> None:
            reported.add(i)
            if err:
                self.signals.finished.emit(self.ids[i], "failed", err, [])
            else:
                self.signals.finished.emit(self.ids[i], "done", "Done", [str(p) for p in outs])

        state, msg = "cancelled", "Cancelled"
        try:
            engines.libreoffice_batch(self.items, on_start, on_done, self.cancel)
        except engines.Cancelled:
            pass
        except Exception as e:
            traceback.print_exc()
            state, msg = "failed", f"Unexpected error: {e}"
        for i, job_id in enumerate(self.ids):  # everything must report exactly once
            if i not in reported:
                self.signals.finished.emit(job_id, state, msg, [])


class MergeJob(QRunnable):
    def __init__(self, files: list[Path], dest: Path, cancel: threading.Event):
        super().__init__()
        self.files, self.dest, self.cancel = files, dest, cancel
        self.signals = JobSignals()

    def run(self) -> None:
        try:
            engines.merge_to_pdf(self.files, self.dest,
                                 progress=lambda f: self.signals.progress.emit(-1, f),
                                 cancel=self.cancel)
            self.signals.finished.emit(-1, "done", "Merged", [str(self.dest)])
        except engines.Cancelled:
            self.dest.unlink(missing_ok=True)
            self.signals.finished.emit(-1, "cancelled", "Cancelled", [])
        except Exception as e:
            self.dest.unlink(missing_ok=True)
            self.signals.finished.emit(-1, "failed", str(e), [])
