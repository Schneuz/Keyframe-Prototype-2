"""
Erweiterte Pipeline-Architektur für Prototype 2 mit Block-basierter Konfiguration.

Diese Pipeline verwendet die neue Block-Architektur und kann sowohl die alte
als auch die neue Konfiguration handhaben.
"""

import asyncio
import os
import json
import time
from typing import Dict, List, Any, Optional, Tuple, Protocol, runtime_checkable
from pathlib import Path

from .interfaces import Frame, FrameSource, Preprocessor, Triage, SBDModel, EventSelector, Deduplicator, Exporter
# Hinweis: Block-Konfig-Klassen stammen aus der neuen Block-Architektur im Core
# und werden über das blocks-Paket bereitgestellt. Die konkreten Typen werden
# hier nur für Typ-Hinweise verwendet. Die Implementierungen leben in
# backend/core/blocks/*.
from .sources import PyAVFrameSource, OpenCVFileSource, SyntheticSource
from .blocks.base import BlockType
from .blocks.audio import AudioPeakBlock


# Typing-Only Protokolle für Block-Configs (verhindern Pyright-Fehler, keine Laufzeitbindung)
@runtime_checkable
class SourceBlockConfig(Protocol):
    type: BlockType
    enabled: bool
    source_type: str
    source_path: str
    period_ms: int
    downscale_enabled: bool
    downscale_width: int
    downscale_height: int


@runtime_checkable
class DownscaleBlockConfig(Protocol):
    type: BlockType
    enabled: bool
    target_width: int
    target_height: int


@runtime_checkable
class _FilterParam(Protocol):
    name: str
    parameters: Dict[str, Any]


@runtime_checkable
class FilterBlockConfig(Protocol):
    type: BlockType
    enabled: bool
    top_k_enabled: bool
    top_k: int
    skip_triage: bool
    def get_enabled_filters(self) -> List[_FilterParam]: ...


@runtime_checkable
class AIBlockConfig(Protocol):
    type: BlockType
    enabled: bool
    model_type: str
    threshold: float
    preprocessor_enabled: bool
    target_size: Any


@runtime_checkable
class ExportBlockConfig(Protocol):
    type: BlockType
    enabled: bool
    mode: str
    local_directory: Optional[str]
    include_metrics: bool
    include_filter_summary: bool
    image_format: str


@runtime_checkable
class PipelineConfig(Protocol):
    blocks: List[Any]
    def get_blocks_by_type(self, t: BlockType) -> List[Any]: ...
    def get_source_block(self) -> Optional[SourceBlockConfig]: ...
    def get_export_block(self) -> Optional[ExportBlockConfig]: ...
from .triage import AsyncTriageWorker
_HAS_TORCH_DEPS = None
def _ensure_torch_deps():
    global _HAS_TORCH_DEPS
    if _HAS_TORCH_DEPS is not None:
        return _HAS_TORCH_DEPS
    try:
        # Import nur prüfen, nicht global holen
        import torchvision  # noqa: F401
        import torch  # noqa: F401
        _HAS_TORCH_DEPS = True
    except Exception:
        _HAS_TORCH_DEPS = False
    return _HAS_TORCH_DEPS
from .selector import ThresholdSelector, PHADeduplicator
from ..services.exporter import RESTExporter
from collections import deque
from ..models import sbd as _models_auto_register  # ensure registration
from ..models.registry import ModelRegistry


class WindowManager:
    """Verwaltet Frame-Fenster für Top-K Selektion."""
    
    def __init__(self, window_size: int, top_k: int):
        self.window_size = window_size  # 0 = dynamisch (alle eingehenden Frames)
        self.top_k = top_k
        self.buffer: deque[Tuple[Frame, float]] = deque()  # (frame, score)
        self.current_window_frames = 0
        self.dynamic_window_size = 0  # Wird dynamisch gesetzt
        
    def set_dynamic_window_size(self, size: int):
        """Setzt die dynamische Fenster-Größe basierend auf eingehenden Frames."""
        self.dynamic_window_size = size
        if self.window_size == 0:  # Dynamischer Modus
            self.window_size = size
        
    def add_frame(self, frame: Frame, score: float) -> bool:
        """Fügt einen Frame zum Fenster hinzu. Gibt True zurück wenn Fenster voll ist."""
        self.buffer.append((frame, score))
        self.current_window_frames += 1
        return self.is_window_full()
        
    def is_window_full(self) -> bool:
        """Prüft ob das Fenster voll ist."""
        if self.window_size == 0:  # Dynamischer Modus - warte auf alle Frames
            return False  # Wird extern gesteuert
        return self.current_window_frames >= self.window_size
        
    def get_top_k_frames(self) -> List[Frame]:
        """Gibt die Top-K Frames aus dem aktuellen Fenster zurück."""
        if not self.buffer:
            return []
        # Sortiere nach Score (absteigend) und nimm die besten K
        sorted_buffer = sorted(list(self.buffer), key=lambda x: x[1], reverse=True)
        return [frame for frame, _ in sorted_buffer[:self.top_k]]
        
    def reset_window(self):
        """Setzt das Fenster für die nächste Charge zurück."""
        self.buffer.clear()
        self.current_window_frames = 0


class BlockBasedPipeline:
    """Pipeline die auf der neuen Block-Architektur basiert."""

    def __init__(self, config: 'PipelineConfig', legacy_config: Optional[Dict[str, Any]] = None):
        self.config = config
        self.legacy_config = legacy_config  # Für Abwärtskompatibilität

        # Komponenten die durch Blöcke konfiguriert werden
        self.source: Optional[FrameSource] = None
        self.preprocessor: Optional[Preprocessor] = None
        self.triage: Optional[Triage] = None
        self.model: Optional[SBDModel] = None
        self.selector: Optional[EventSelector] = None
        self.deduplicator: Optional[Deduplicator] = None
        self.exporter: Optional[Exporter] = None

        # Block-spezifische Komponenten
        self.downscale_component: Optional[Any] = None
        self.filter_components: List[Any] = []

        # Session-Management
        self.session_id: Optional[str] = None
        self.session_start_time: Optional[float] = None
        self.processed_frames = 0
        self.accepted_frames = 0
        
        # Analysis-Limit
        self._max_frames_to_process: int = 0  # 0 = unbegrenzt
        
        # Top-K Fenster-Manager
        self._triage_windows: Dict[int, WindowManager] = {}  # Block-Index -> WindowManager
        self._ai_windows: Dict[int, WindowManager] = {}  # Block-Index -> WindowManager
        
        # Custom Blocks
        self._custom_blocks: Dict[int, Any] = {}

        # Runtime-Zustand
        self._pause_event: Optional[asyncio.Event] = None
        self._running = False
        # Top-K Puffer je Stufe
        self._triage_buffer: list[tuple[Frame, float]] = []
        self._ai_buffer: list[tuple[Frame, float]] = []

    def _build_components_from_blocks(self) -> None:
        """Erstellt alle Komponenten basierend auf der Block-Konfiguration."""

        # Analysis-Limit Block
        analysis_limit_blocks = self.config.get_blocks_by_type(BlockType.ANALYSIS_LIMIT)
        if analysis_limit_blocks:
            self._max_frames_to_process = analysis_limit_blocks[0].max_frames

        # Source-Block
        source_block = self.config.get_source_block()
        if source_block:
            self._build_source(source_block)

        # Downscale-Block (als separates Preprocessing-Schritt)
        downscale_blocks = self.config.get_blocks_by_type(BlockType.DOWNSCALE)
        if downscale_blocks:
            self._build_downscale(downscale_blocks[0])

        # Alle Filter- und AI-Blöcke in konfigurierter Reihenfolge sammeln
        for i, block in enumerate(self.config.blocks):
            if block.type == BlockType.FILTER:
                self._build_filters(block)  # erlaubt mehrere Filterblöcke
                # Top-K Fenster-Manager für Filter
                if hasattr(block, 'top_k_enabled') and block.top_k_enabled:
                    # Fenster-Größe wird dynamisch auf Anzahl eingehender Frames gesetzt
                    self._triage_windows[i] = WindowManager(
                        window_size=0,  # Wird dynamisch gesetzt
                        top_k=getattr(block, 'top_k', 100)
                    )
            elif block.type == BlockType.AI:
                self._build_ai(block)      # erlaubt mehrere AI-Blöcke
                # Top-K Fenster-Manager für AI
                if hasattr(block, 'top_k_enabled') and block.top_k_enabled:
                    # Fenster-Größe wird dynamisch auf Anzahl eingehender Frames gesetzt
                    self._ai_windows[i] = WindowManager(
                        window_size=0,  # Wird dynamisch gesetzt
                        top_k=getattr(block, 'top_k', 100)
                    )
            elif block.type == BlockType.AUDIO_PEAK:
                self._custom_blocks[i] = AudioPeakBlock(block)
                self._custom_blocks[i].initialize()

        # Standard-Komponenten (falls nicht durch Blöcke überschrieben)
        if not self.preprocessor:
            self._build_default_preprocessor()

        if not self.triage:
            self._build_default_triage()

        if not self.model:
            self._build_default_model()

        if not self.selector:
            self._build_default_selector()

        if not self.deduplicator:
            self._build_default_deduplicator()

        # Export-Block
        export_block = self.config.get_export_block()
        if export_block:
            self._build_exporter(export_block)

    def _build_source(self, source_block: 'SourceBlockConfig') -> None:
        """Erstellt die Source-Komponente."""

        if source_block.source_type == "file":
            if source_block.downscale_enabled:
                # Verwende die Downscale-Parameter aus dem Source-Block
                downscale_w = source_block.downscale_width
                downscale_h = source_block.downscale_height
            else:
                downscale_w = downscale_h = None

            # PyAV bevorzugen, falls verfügbar (ohne statischen Import)
            try:
                import importlib
                importlib.import_module("av")
                self.source = PyAVFrameSource(
                    url=source_block.source_path,
                    period_ms=source_block.period_ms,
                    downscale_w=downscale_w,
                    downscale_h=downscale_h
                )
            except ImportError:
                self.source = OpenCVFileSource(
                    path=source_block.source_path,
                    period_ms=source_block.period_ms,
                    downscale_w=downscale_w,
                    downscale_h=downscale_h
                )

        elif source_block.source_type == "synthetic":
            self.source = SyntheticSource(
                count=1000,  # Standardwert
                width=320,
                height=240,
                period_ms=source_block.period_ms
            )

    def _build_downscale(self, downscale_block: 'DownscaleBlockConfig') -> None:
        """Erstellt eine separate Downscale-Komponente."""
        # Einfache Resize-Funktion für Downscaling
        def resize_frame(frame_data, target_size):
            import cv2
            import numpy as np

            if hasattr(frame_data, 'cpu'):  # Torch Tensor
                img = frame_data.cpu().numpy()
                if img.shape[0] == 3:  # CHW -> HWC
                    img = np.transpose(img, (1, 2, 0))
                # Konvertiere zu uint8 falls nötig
                if img.dtype != np.uint8:
                    img = (img * 255).astype(np.uint8)
            else:  # NumPy Array
                img = frame_data

            # Resize
            resized = cv2.resize(img, target_size, interpolation=cv2.INTER_AREA)
            return resized

        self.downscale_component = lambda frame_data: resize_frame(frame_data, (downscale_block.target_width, downscale_block.target_height))

    def _build_filters(self, filter_block: 'FilterBlockConfig') -> None:
        """Erstellt/erweitert die Filter (Triage). Unterstützt mehrere Filterblöcke.

        Jeder FilterBlock wird in die bestehende Triage (falls vorhanden) fusioniert, indem
        Parameter überschrieben/ergänzt werden.
        """
        enabled_filters = filter_block.get_enabled_filters()
        if not enabled_filters:
            return
        # Vorhandene Parameter aus bereits gebauter Triage nutzen
        base_params: dict[str, Any] = {}
        if isinstance(self.triage, AsyncTriageWorker):
            # extract nothing (keine öffentliche API) – wir überschreiben nur mit neuen Werten
            pass

        # Sammle Parameter aus diesem Block
        for filter_config in enabled_filters:
            fname = filter_config.name
            p = filter_config.parameters
            if fname == "MeanLuma":
                base_params["luma_min"] = p.get("min_y", 10.0)
                base_params["luma_max"] = p.get("max_y", 250.0)
            elif fname == "VarLuma":
                base_params["var_luma_min"] = p.get("min_var", 5.0)
            elif fname == "Saturation":
                base_params["sat_min"] = p.get("min_sat", 15.0)
            elif fname == "FrameDiff":
                base_params["diff_thr"] = p.get("diff_thr", 3.0)
                base_params["downscale_w"] = p.get("downscale", [64, 36])[0]
                base_params["downscale_h"] = p.get("downscale", [64, 36])[1]
            elif fname == "HistogramPeaks":
                base_params["hist_bins"] = p.get("bins", 8)
                base_params["hist_peak_min_fraction"] = p.get("peak_min_fraction", 0.2)
                base_params["hist_max_peaks"] = p.get("max_peaks", 6)
            elif fname == "BlurVariance":
                base_params["blur_thr_small"] = p.get("thr_small", 1200.0)

        # Optional: Triage komplett überspringen (Debug)
        self._skip_triage = bool(getattr(filter_block, 'skip_triage', False))
        # Erzeuge/ersetze die Triage mit zusammengeführten Parametern
        self.triage = AsyncTriageWorker(**base_params)
        # Top-K Einstellungen merken
        self._triage_topk = int(filter_block.top_k) if getattr(filter_block, 'top_k_enabled', False) else 0

    def _build_ai(self, ai_block: 'AIBlockConfig') -> None:
        """Erstellt die AI-Komponenten."""

        # Erstelle den Preprocessor für AI (lazy import)
        if ai_block.preprocessor_enabled:
            if _ensure_torch_deps():
                from .preprocess import TorchPreprocessor  # local import
                self.preprocessor = TorchPreprocessor(size=ai_block.target_size)
            else:
                self.preprocessor = None

        # Erstelle das AI-Modell
        if ai_block.model_type == "shot_boundary":
            if _ensure_torch_deps():
                # Erzeuge Modell über Registry
                registry = ModelRegistry()
                self.model = registry.create_model_instance(
                    "shot_boundary", threshold=getattr(ai_block, "threshold", 0.3)
                )
            else:
                self.model = None

        # TODO: Aesthetic Model hinzufügen

    def _build_default_preprocessor(self) -> None:
        """Erstellt einen Standard-Preprocessor."""
        if not self.preprocessor and _ensure_torch_deps():
            from .preprocess import TorchPreprocessor  # local import
            self.preprocessor = TorchPreprocessor(size=[128, 128])

    def _build_default_triage(self) -> None:
        """Erstellt eine Standard-Triage."""
        if not self.triage:
            self.triage = AsyncTriageWorker(
                luma_min=10.0,
                luma_max=250.0,
                var_luma_min=1000,
                sat_min=50.0,
                diff_thr=3.0,
                downscale_w=64,
                downscale_h=36,
                hist_bins=8,
                hist_peak_min_fraction=0.2,
                hist_max_peaks=8,
                blur_thr_small=3000.0
            )

    def _build_default_model(self) -> None:
        """Erstellt ein Standard-AI-Modell."""
        if not self.model and _ensure_torch_deps():
            registry = ModelRegistry()
            self.model = registry.create_model_instance("shot_boundary", threshold=0.3)

    def _build_default_selector(self) -> None:
        """Erstellt einen Standard-Selector."""
        if not self.selector:
            self.selector = ThresholdSelector()

    def _build_default_deduplicator(self) -> None:
        """Erstellt einen Standard-Deduplicator."""
        if not self.deduplicator:
            self.deduplicator = PHADeduplicator(eps=6, window=5)

    def _build_exporter(self, export_block: 'ExportBlockConfig') -> None:
        """Erstellt den Exporter basierend auf dem Export-Block."""

        # Verwende den erweiterten Exporter mit Session-Unterstützung
        self.exporter = SessionAwareExporter(
            export_block=export_block,
            session_id=self.session_id
        )

    def initialize(self) -> None:
        """Initialisiert die Pipeline mit allen Komponenten."""
        self._build_components_from_blocks()

        # Session-ID generieren falls nicht vorhanden
        if not self.session_id:
            timestamp = int(time.time())
            self.session_id = f"session_{timestamp}"

        # Verbinde Exporter mit Triage falls nötig
        if hasattr(self.triage, "set_exporter"):
            self.triage.set_exporter(self.exporter)

    async def run(self) -> None:
        """Führt die Pipeline aus."""
        if not self.source:
            raise ValueError("Keine Source konfiguriert")

        self._running = True
        self.session_start_time = time.perf_counter()
        self.processed_frames = 0
        self.accepted_frames = 0

        try:
            # Haupt-Pipeline-Loop
            frame_counter = 0
            first_frame = True

            async for frame in self.source.frames():
                if first_frame:
                    print(f"Pipeline: Erster Frame erhalten nach {time.perf_counter() - self.session_start_time:.2f}s")
                    first_frame = False

                frame_counter += 1
                frame.meta["frame_id"] = frame_counter
                frame.meta["session_id"] = self.session_id

                # Downscaling anwenden falls konfiguriert
                if self.downscale_component:
                    # Downscale-Komponente als Preprocessing-Schritt
                    if hasattr(self.downscale_component, '__call__'):
                        # Falls es sich um einen Frame-Prozessor handelt
                        frame.data = self.downscale_component(frame.data)
                    else:
                        # Falls es sich um einen Batch-Prozessor handelt
                        frame.data = self.downscale_component([frame.data])[0]

                # Frame durch Pipeline senden
                await self._process_frame(frame)

                self.processed_frames += 1

                # Analysis-Limit prüfen
                if self._max_frames_to_process > 0 and self.processed_frames >= self._max_frames_to_process:
                    print(f"Analysis-Limit erreicht: {self.processed_frames} Frames verarbeitet")
                    break

                # Keine künstliche Auto-Pause mehr – das Analysis-Limit steuert den Abbruch
                # (Optional kann eine Pause extern über /run/continue gesetzt werden.)

        except asyncio.CancelledError:
            print("Pipeline durch Cancel unterbrochen")
            raise
        except Exception as e:
            print(f"Pipeline-Fehler: {e}")
            raise
        finally:
            self._running = False

    async def _process_frame(self, frame: Frame) -> None:
        """Verarbeitet einen einzelnen Frame durch die Pipeline mit Top-K Fenster-Logik."""

        # Verarbeite alle Blöcke in der konfigurierten Reihenfolge
        current_frames = [frame]
        
        for i, block in enumerate(self.config.blocks):
            if not block.enabled:
                continue
                
            if block.type == BlockType.FILTER:
                # Triage-Verarbeitung
                if isinstance(self.triage, AsyncTriageWorker):
                    new_frames = []
                    for f in current_frames:
                        if getattr(self, '_skip_triage', False):
                            passed, diag, filters = True, {}, []
                        else:
                            passed, diag, filters = self.triage.process_one(f)
                        if passed:
                            # Score extrahieren
                            triage_score = float((f.meta.get("triage_diag") or {}).get("mad", 1.0))
                            
                            # Top-K Fenster-Manager prüfen
                            if i in self._triage_windows:
                                window_manager = self._triage_windows[i]
                                # Setze dynamische Fenster-Größe basierend auf eingehenden Frames
                                window_manager.set_dynamic_window_size(len(current_frames))
                                window_manager.add_frame(f, triage_score)
                                
                                # Im dynamischen Modus: warte auf alle Frames, dann Top-K
                                # (wird am Ende der Pipeline-Stufe verarbeitet)
                            else:
                                # Kein Top-K - Frame direkt weitergeben
                                new_frames.append(f)
                                
                            # Triage-Keep tappen
                            try:
                                if self.exporter is not None:
                                    await self.exporter.tap("triage_keep", f, f.meta)
                            except Exception:
                                pass
                        else:
                            # Triage-Drop tappen
                            try:
                                if self.exporter is not None:
                                    await self.exporter.tap("triage_drop", f, f.meta)
                            except Exception:
                                pass
                    
                    # Top-K Verarbeitung für Filter (nach allen Frames)
                    if i in self._triage_windows:
                        window_manager = self._triage_windows[i]
                        top_frames = window_manager.get_top_k_frames()
                        new_frames = top_frames
                        window_manager.reset_window()
                    
                    current_frames = new_frames
                    
            elif block.type == BlockType.AI:
                # AI-Verarbeitung
                if self.preprocessor and self.model and self.selector and self.deduplicator:
                    new_frames = []
                    for f in current_frames:
                        batch = self.preprocessor([f])
                        preds = self.model.infer(batch)
                        idxs = self.selector.select(preds)
                        
                        if 0 in idxs:
                            feat = preds.get("feat")[0] if "feat" in preds else None
                            if self.deduplicator.accept(f, feat):
                                # Score extrahieren
                                score_tensor = preds.get("is_cut") or preds.get("score")
                                try:
                                    score_val = float(score_tensor[0])
                                except Exception:
                                    score_val = 1.0
                                
                                # Top-K Fenster-Manager prüfen
                                if i in self._ai_windows:
                                    window_manager = self._ai_windows[i]
                                    # Setze dynamische Fenster-Größe basierend auf eingehenden Frames
                                    window_manager.set_dynamic_window_size(len(current_frames))
                                    window_manager.add_frame(f, score_val)
                                    # Im dynamischen Modus: warte auf alle Frames, dann Top-K
                                else:
                                    # Kein Top-K - Frame direkt weitergeben
                                    new_frames.append(f)
                                    
                                # AI-Selected tappen
                                try:
                                    if self.exporter is not None:
                                        await self.exporter.tap("selected", f, f.meta)
                                except Exception:
                                    pass
                    
                    # Top-K Verarbeitung für AI (nach allen Frames)
                    if i in self._ai_windows:
                        window_manager = self._ai_windows[i]
                        top_frames = window_manager.get_top_k_frames()
                        new_frames = top_frames
                        window_manager.reset_window()
                    
                    current_frames = new_frames

            elif block.type == BlockType.AUDIO_PEAK:
                if i in self._custom_blocks:
                     audio_block = self._custom_blocks[i]
                     new_frames = []
                     for f in current_frames:
                         # Audio Block updates metadata in place
                         f = audio_block.process(f)
                         new_frames.append(f)
                     current_frames = new_frames
        
        # Finale Frames emittieren
        for f in current_frames:
            try:
                if self.exporter is not None:
                    await self.exporter.emit(f, {"stage": "accepted", "ts_ms": f.ts_ms, "frame_id": f.meta.get("frame_id", 0)})
                    self.accepted_frames += 1
            except Exception:
                pass

    async def _pause_if_needed(self) -> None:
        """Pausiert die Pipeline falls nötig."""
        if self._pause_event is None:
            self._pause_event = asyncio.Event()

        # Setze Run-Status und warte auf Continue
        try:
            # TODO: Status in globale App-State setzen
            print("Pipeline pausiert nach 600 Frames")
        except Exception:
            pass

        await self._pause_event.wait()

    def resume(self) -> None:
        """Setzt die Pipeline fort."""
        if self._pause_event is not None:
            self._pause_event.set()
            self._pause_event = None
            self.processed_frames = 0  # Reset counter
            print("Pipeline fortgesetzt")

    def stop(self) -> None:
        """Stoppt die Pipeline."""
        self._running = False

    def get_status(self) -> Dict[str, Any]:
        """Gibt den aktuellen Status zurück."""
        return {
            "running": self._running,
            "session_id": self.session_id,
            "processed_frames": self.processed_frames,
            "accepted_frames": self.accepted_frames,
            "uptime_seconds": time.perf_counter() - self.session_start_time if self.session_start_time else 0,
        }


class SessionAwareExporter(Exporter):
    """Erweiterter Exporter mit Session-Unterstützung."""

    def __init__(self, export_block: 'ExportBlockConfig', session_id: Optional[str] = None):
        self.export_block = export_block
        self.session_id = session_id or f"session_{int(time.time())}"
        self.session_dir = None

        # Erstelle Session-Verzeichnis falls lokaler Export aktiviert
        if export_block.mode in ("ui_and_local", "local_only"):
            if export_block.local_directory:
                base_dir = Path(export_block.local_directory)
            else:
                base_dir = Path("exports") / "sessions"

            self.session_dir = base_dir / self.session_id
            self.session_dir.mkdir(parents=True, exist_ok=True)

        # Basis-Exporter für REST-API
        self.rest_exporter = RESTExporter(host="127.0.0.1", port=8080)

    async def tap(self, channel: str, frame: Frame, meta: Dict[str, Any]) -> None:
        """Sendet Frame an REST-Exporter."""
        await self.rest_exporter.tap(channel, frame, meta)

    async def emit(self, frame: Frame, meta: Dict[str, Any]) -> None:
        """Emitiert akzeptierten Frame."""

        # REST-Export (immer aktiv)
        if self.export_block.mode in ("ui_and_local", "ui_only"):
            await self.rest_exporter.emit(frame, meta)

        # Lokaler Export
        if self.export_block.mode in ("ui_and_local", "local_only"):
            await self._export_locally(frame, meta)

    async def _export_locally(self, frame: Frame, meta: Dict[str, Any]) -> None:
        """Exportiert Frame lokal."""

        if not self.session_dir:
            return

        frame_id = meta.get("frame_id", 0)

        # Bild speichern
        if self.export_block.image_format == "jpeg":
            ext = "jpg"
        else:
            ext = self.export_block.image_format

        image_path = self.session_dir / f"frame_{frame_id:06d}.{ext}"

        # Konvertiere Frame zu BGR falls nötig
        import cv2
        import numpy as np

        if hasattr(frame.data, 'cpu'):  # Torch Tensor
            img_array = frame.data.cpu().numpy()
            if img_array.shape[0] == 3:  # CHW -> HWC
                img_array = np.transpose(img_array, (1, 2, 0))
            img_array = (img_array * 255).astype(np.uint8)
        else:  # NumPy Array
            img_array = frame.data

        # Konvertiere zu BGR für OpenCV
        if len(img_array.shape) == 3 and img_array.shape[2] == 3:
            img_bgr = cv2.cvtColor(img_array, cv2.COLOR_RGB2BGR)
        else:
            img_bgr = img_array

        # Boxen einzeichnen, falls Detections vorhanden
        try:
            detections_json = meta.get("detections_json")
            if detections_json:
                detections = json.loads(detections_json)
                for det in detections:
                    box = det.get("box")
                    if box and len(box) == 4:
                        x1, y1, x2, y2 = map(int, box)
                        label = det.get("label", "obj")
                        conf = det.get("confidence", 0.0)
                        
                        # Zeichne Box
                        color = (0, 255, 0) # Grün
                        if label == "sports ball" or label == "ball":
                            color = (0, 0, 255) # Rot für Ball
                        elif label == "person":
                            color = (255, 0, 0) # Blau für Personen
                        elif label == "Arbitre":
                            color = (255, 255, 0) # Cyan für Schiri
                        elif label == "Gardien":
                            color = (0, 255, 255) # Gelb für Torwart
                            
                        cv2.rectangle(img_bgr, (x1, y1), (x2, y2), color, 2)
                        
                        # Zeichne Label
                        text = f"{label} {conf:.2f}"
                        # Hintergrund für Text
                        (w, h), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
                        cv2.rectangle(img_bgr, (x1, y1 - 20), (x1 + w, y1), color, -1)
                        cv2.putText(img_bgr, text, (x1, y1 - 5), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
        except Exception as e:
            print(f"Fehler beim Einzeichnen der Boxen: {e}")

        cv2.imwrite(str(image_path), img_bgr)

        # Metadaten speichern falls aktiviert
        if self.export_block.include_metrics:
            self._save_frame_metadata(frame, meta, frame_id)

    def _save_frame_metadata(self, frame: Frame, meta: Dict[str, Any], frame_id: int) -> None:
        """Speichert Metadaten für einen Frame."""

        if not self.session_dir:
            return

        metadata = {
            "frame_id": frame_id,
            "timestamp_ms": frame.ts_ms,
            "session_id": self.session_id,
            "meta": frame.meta,
            "export_meta": meta,
        }

        metadata_path = self.session_dir / f"frame_{frame_id:06d}_meta.json"
        with open(metadata_path, 'w', encoding='utf-8') as f:
            json.dump(metadata, f, indent=2)

    def finalize_session(self) -> None:
        """Finalisiert die Session und speichert Zusammenfassung."""

        if not self.session_dir or not self.export_block.include_filter_summary:
            return

        # Filter-Zusammenfassung speichern
        summary = {
            "session_id": self.session_id,
            "pipeline_config": self.export_block,  # TODO: Vollständige Config
            "statistics": {
                "processed_frames": self.processed_frames if hasattr(self, 'processed_frames') else 0,
                "accepted_frames": self.accepted_frames if hasattr(self, 'accepted_frames') else 0,
            },
            "created_at": str(int(time.time())),
        }

        summary_path = self.session_dir / "session_summary.json"
        with open(summary_path, 'w', encoding='utf-8') as f:
            json.dump(summary, f, indent=2)


# Factory-Funktion für Abwärtskompatibilität
def create_pipeline_from_config(config: PipelineConfig, legacy_config: Optional[Dict[str, Any]] = None) -> BlockBasedPipeline:
    """Erstellt eine neue Pipeline aus einer Konfiguration."""
    pipeline = BlockBasedPipeline(config, legacy_config)
    pipeline.initialize()
    return pipeline
