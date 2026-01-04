"""
Batch-Analyse-Block Implementierung mit AI-Filter-Integration.

Dieser Block analysiert nur jedes X-te Frame mit einem AI-Filter und sendet
bei Akzeptanz alle Frames des Batches weiter.
"""

from typing import Dict, Any, List, Optional, Tuple
from dataclasses import dataclass, field
import time
import torch
from collections import deque
from .base import BlockConfig, BlockType, BaseBlock
from ...models.registry import registry


@dataclass
class BatchAnalyzerConfig(BlockConfig):
    """Konfiguration für Batch-Analyse-Blöcke."""
    type: BlockType = field(default=BlockType.BATCH_ANALYZER, init=False)
    
    # Batch-Parameter
    batch_size: int = 30  # Jedes X-te Frame analysieren
    overlap_frames: int = 15  # Überlappung zwischen Batches (z.B. 270-330)
    
    # AI-Filter Integration
    ai_filter: Optional[Dict[str, Any]] = None  # AI-Filter-Konfiguration
    ai_threshold: float = 0.5  # Schwellenwert für AI-Entscheidung
    
    # Batch-Management
    buffer_size: int = 1000  # Maximale Frames im Buffer
    auto_flush: bool = True  # Automatisches Leeren bei Video-Ende
    
    # Debug-Optionen
    debug_mode: bool = False
    save_analyzed_frames: bool = False
    
    def to_dict(self) -> Dict[str, Any]:
        data = super().to_dict()
        data.update({
            "batch_size": self.batch_size,
            "overlap_frames": self.overlap_frames,
            "ai_filter": self.ai_filter,
            "ai_threshold": self.ai_threshold,
            "buffer_size": self.buffer_size,
            "auto_flush": self.auto_flush,
            "debug_mode": self.debug_mode,
            "save_analyzed_frames": self.save_analyzed_frames,
        })
        return data
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'BatchAnalyzerConfig':
        base = super().from_dict(data)
        return cls(
            id=base.id,
            name=base.name,
            description=base.description,
            enabled=base.enabled,
            position=base.position,
            batch_size=data.get("batch_size", 30),
            overlap_frames=data.get("overlap_frames", 15),
            ai_filter=data.get("ai_filter"),
            ai_threshold=data.get("ai_threshold", 0.5),
            buffer_size=data.get("buffer_size", 1000),
            auto_flush=data.get("auto_flush", True),
            debug_mode=data.get("debug_mode", False),
            save_analyzed_frames=data.get("save_analyzed_frames", False),
        )


class BatchManager:
    """Verwaltet Frame-Batches für die Batch-Analyse."""
    
    def __init__(self, batch_size: int, overlap_frames: int, buffer_size: int = 1000):
        self.batch_size = batch_size
        self.overlap_frames = overlap_frames
        self.frame_buffer: deque = deque(maxlen=buffer_size)
        self.current_batch_start = 0
        self.analyzed_frames: List[int] = []  # Frame-Indizes die analysiert wurden
        self.frame_counter = 0
        
    def add_frame(self, frame: Any) -> Optional[Tuple[int, Any]]:
        """
        Fügt Frame zum Buffer hinzu.
        Returns: (batch_index, frame_to_analyze) wenn Analyse fällig
        """
        self.frame_buffer.append(frame)
        self.frame_counter += 1
        
        # Prüfe ob Analyse fällig
        if self._should_analyze_frame(self.frame_counter - 1):
            return len(self.frame_buffer) - 1, frame
        
        return None
    
    def _should_analyze_frame(self, frame_index: int) -> bool:
        """Prüft ob Frame analysiert werden soll."""
        return frame_index % self.batch_size == 0
    
    def get_batch_for_acceptance(self, analyzed_frame_index: int) -> List[Any]:
        """Gibt alle Frames des Batches zurück wenn AI-Frame akzeptiert wurde."""
        batch_start = max(0, analyzed_frame_index - self.overlap_frames)
        batch_end = min(len(self.frame_buffer), analyzed_frame_index + self.overlap_frames + 1)
        
        return list(self.frame_buffer)[batch_start:batch_end]
    
    def clear_processed_batch(self, end_index: int):
        """Entfernt verarbeitete Frames aus dem Buffer."""
        frames_to_remove = end_index + 1
        for _ in range(min(frames_to_remove, len(self.frame_buffer))):
            if self.frame_buffer:
                self.frame_buffer.popleft()
    
    def get_buffer_status(self) -> Dict[str, Any]:
        """Gibt den aktuellen Buffer-Status zurück."""
        return {
            "buffer_size": len(self.frame_buffer),
            "frame_counter": self.frame_counter,
            "analyzed_frames": len(self.analyzed_frames),
            "next_analysis_frame": self.frame_counter + (self.batch_size - (self.frame_counter % self.batch_size))
        }


class AIFilterWrapper:
    """Wrapper für AI-Filter-Integration in Batch-Analyse."""
    
    def __init__(self, ai_filter_config: Dict[str, Any]):
        self.config = ai_filter_config
        self.model = None
        self._initialize_model()
    
    def _initialize_model(self):
        """Initialisiert das AI-Modell basierend auf der Konfiguration."""
        model_name = self.config.get('model_name')
        if not model_name:
            print("Batch-Analyzer: Kein AI-Modell konfiguriert")
            return
            
        model_params = self.config.get('parameters', {})
        
        try:
            self.model = registry.create_model_instance(model_name, **model_params)
            if self.model:
                self.model.initialize()
                print(f"Batch-Analyzer: AI-Modell '{model_name}' erfolgreich initialisiert")
            else:
                print(f"Batch-Analyzer: Fehler beim Erstellen des AI-Modells '{model_name}'")
        except Exception as e:
            print(f"Batch-Analyzer: Fehler beim Initialisieren des AI-Modells: {e}")
    
    def analyze_frame(self, frame: Any) -> Dict[str, Any]:
        """
        Analysiert einen Frame mit dem AI-Modell.
        Returns: {
            'accepted': bool,
            'confidence': float,
            'reason': str,
            'time_ms': float
        }
        """
        if not self.model:
            return {
                'accepted': False,
                'confidence': 0.0,
                'reason': 'AI-Modell nicht initialisiert',
                'time_ms': 0.0
            }
        
        start_time = time.perf_counter()
        
        try:
            # Frame zu Tensor konvertieren
            frame_tensor = self._frame_to_tensor(frame)
            
            # AI-Inferenz
            result = self.model.infer(frame_tensor)
            
            # Entscheidung basierend auf Schwellenwert
            scores = result.get('scores', [0.0])
            confidence = float(scores[0]) if scores else 0.0
            threshold = self.config.get('threshold', 0.5)
            accepted = confidence >= threshold
            
            return {
                'accepted': accepted,
                'confidence': confidence,
                'reason': 'AI-Analyse erfolgreich',
                'time_ms': (time.perf_counter() - start_time) * 1000.0,
                'raw_result': result,
                'threshold': threshold
            }
            
        except Exception as e:
            return {
                'accepted': False,
                'confidence': 0.0,
                'reason': f'AI-Analyse fehlgeschlagen: {str(e)}',
                'time_ms': (time.perf_counter() - start_time) * 1000.0
            }
    
    def _frame_to_tensor(self, frame: Any) -> torch.Tensor:
        """Konvertiert Frame zu PyTorch-Tensor."""
        try:
            # Annahme: Frame ist ein numpy array (BGR-Format)
            if hasattr(frame, 'shape'):
                # Konvertiere BGR zu RGB falls nötig
                if len(frame.shape) == 3 and frame.shape[2] == 3:
                    # BGR zu RGB
                    frame_rgb = frame[:, :, ::-1]
                else:
                    frame_rgb = frame
                
                # Normalisiere zu [0, 1]
                frame_normalized = frame_rgb.astype(float) / 255.0
                
                # Konvertiere zu Tensor und füge Batch-Dimension hinzu
                tensor = torch.from_numpy(frame_normalized).permute(2, 0, 1).unsqueeze(0)
                return tensor.float()
            else:
                # Fallback: Erstelle Dummy-Tensor
                return torch.randn(1, 3, 224, 224)
                
        except Exception as e:
            print(f"Batch-Analyzer: Fehler bei Frame-zu-Tensor-Konvertierung: {e}")
            # Fallback: Erstelle Dummy-Tensor
            return torch.randn(1, 3, 224, 224)


class BatchAnalyzerBlock(BaseBlock):
    """Batch-Analyse-Block mit AI-Filter-Integration."""
    
    def __init__(self, config: BatchAnalyzerConfig):
        super().__init__(config)
        self.config: BatchAnalyzerConfig = config
        
        # Komponenten
        self.batch_manager: Optional[BatchManager] = None
        self.ai_filter: Optional[AIFilterWrapper] = None
        
        # Statistiken
        self._stats = {
            'total_frames': 0,
            'analyzed_frames': 0,
            'accepted_batches': 0,
            'rejected_batches': 0,
            'frames_sent': 0,
            'ai_analysis_time_ms': 0.0,
            'total_processing_time_ms': 0.0
        }
        
        # Output-Queue für akzeptierte Frames
        self.output_queue: deque = deque()
    
    def initialize(self) -> None:
        """Initialisiert den Batch-Analyse-Block."""
        if self._initialized:
            return
        
        # Batch-Manager initialisieren
        self.batch_manager = BatchManager(
            batch_size=self.config.batch_size,
            overlap_frames=self.config.overlap_frames,
            buffer_size=self.config.buffer_size
        )
        
        # AI-Filter initialisieren
        if self.config.ai_filter:
            self.ai_filter = AIFilterWrapper(self.config.ai_filter)
        else:
            print("Batch-Analyzer: Kein AI-Filter konfiguriert")
        
        self._initialized = True
        print(f"Batch-Analyzer: Initialisiert mit batch_size={self.config.batch_size}, overlap={self.config.overlap_frames}")
    
    def process(self, frame_data: Any) -> Dict[str, Any]:
        """
        Verarbeitet einen Frame durch die Batch-Analyse.
        
        Args:
            frame_data: Frame-Daten
            
        Returns:
            Dict mit Verarbeitungsergebnissen und Output-Frames
        """
        if not self._initialized:
            self.initialize()
        
        start_time = time.perf_counter()
        self._stats['total_frames'] += 1
        
        # Frame zum Batch-Manager hinzufügen
        analysis_result = self.batch_manager.add_frame(frame_data)
        
        if analysis_result:
            batch_index, frame_to_analyze = analysis_result
            self._stats['analyzed_frames'] += 1
            
            if self.config.debug_mode:
                print(f"Batch-Analyzer: Analysiere Frame {self.batch_manager.frame_counter} (Index {batch_index})")
            
            # AI-Analyse durchführen
            if self.ai_filter:
                ai_result = self.ai_filter.analyze_frame(frame_to_analyze)
                self._stats['ai_analysis_time_ms'] += ai_result['time_ms']
                
                if ai_result['accepted']:
                    # Batch akzeptiert - alle Frames weiterleiten
                    batch_frames = self.batch_manager.get_batch_for_acceptance(batch_index)
                    self.output_queue.extend(batch_frames)
                    self._stats['accepted_batches'] += 1
                    self._stats['frames_sent'] += len(batch_frames)
                    
                    if self.config.debug_mode:
                        print(f"Batch-Analyzer: Batch akzeptiert! Sende {len(batch_frames)} Frames weiter (Confidence: {ai_result['confidence']:.3f})")
                    
                    # Buffer leeren
                    self.batch_manager.clear_processed_batch(batch_index)
                    
                    processing_time = (time.perf_counter() - start_time) * 1000.0
                    self._stats['total_processing_time_ms'] += processing_time
                    
                    return {
                        'accepted': True,
                        'frames_output': batch_frames,
                        'ai_result': ai_result,
                        'batch_size': len(batch_frames),
                        'processing_time_ms': processing_time
                    }
                else:
                    # Batch abgelehnt - Frames verwerfen
                    self._stats['rejected_batches'] += 1
                    self.batch_manager.clear_processed_batch(batch_index)
                    
                    if self.config.debug_mode:
                        print(f"Batch-Analyzer: Batch abgelehnt (Confidence: {ai_result['confidence']:.3f}, Threshold: {ai_result.get('threshold', 0.5):.3f})")
                    
                    processing_time = (time.perf_counter() - start_time) * 1000.0
                    self._stats['total_processing_time_ms'] += processing_time
                    
                    return {
                        'accepted': False,
                        'frames_output': [],
                        'ai_result': ai_result,
                        'batch_size': 0,
                        'processing_time_ms': processing_time
                    }
            else:
                # Kein AI-Filter - alle Frames durchlassen (Debug-Modus)
                batch_frames = self.batch_manager.get_batch_for_acceptance(batch_index)
                self.output_queue.extend(batch_frames)
                self._stats['accepted_batches'] += 1
                self._stats['frames_sent'] += len(batch_frames)
                
                if self.config.debug_mode:
                    print(f"Batch-Analyzer: Kein AI-Filter - sende {len(batch_frames)} Frames durch")
                
                self.batch_manager.clear_processed_batch(batch_index)
                
                processing_time = (time.perf_counter() - start_time) * 1000.0
                self._stats['total_processing_time_ms'] += processing_time
                
                return {
                    'accepted': True,
                    'frames_output': batch_frames,
                    'ai_result': {'accepted': True, 'reason': 'Kein AI-Filter konfiguriert'},
                    'batch_size': len(batch_frames),
                    'processing_time_ms': processing_time
                }
        
        # Keine Analyse fällig - Frame buffern
        processing_time = (time.perf_counter() - start_time) * 1000.0
        self._stats['total_processing_time_ms'] += processing_time
        
        return {
            'accepted': True,  # Frame wird gebuffert
            'frames_output': [],
            'ai_result': None,
            'batch_size': 0,
            'processing_time_ms': processing_time
        }
    
    def flush_remaining_frames(self) -> List[Any]:
        """Leert alle verbleibenden Frames aus dem Buffer (bei Video-Ende)."""
        if not self.batch_manager or not self.config.auto_flush:
            return []
        
        remaining_frames = list(self.batch_manager.frame_buffer)
        if remaining_frames:
            self.output_queue.extend(remaining_frames)
            self._stats['frames_sent'] += len(remaining_frames)
            self.batch_manager.frame_buffer.clear()
            
            if self.config.debug_mode:
                print(f"Batch-Analyzer: Flush - sende {len(remaining_frames)} verbleibende Frames")
        
        return remaining_frames
    
    def get_status(self) -> Dict[str, Any]:
        """Gibt den aktuellen Status des Blocks zurück."""
        if not self._initialized:
            return {'initialized': False}
        
        # Berechne Statistiken
        total = self._stats['total_frames']
        analyzed = self._stats['analyzed_frames']
        accepted = self._stats['accepted_batches']
        rejected = self._stats['rejected_batches']
        
        acceptance_rate = (accepted / (accepted + rejected) * 100) if (accepted + rejected) > 0 else 0.0
        avg_ai_time = (self._stats['ai_analysis_time_ms'] / analyzed) if analyzed > 0 else 0.0
        avg_processing_time = (self._stats['total_processing_time_ms'] / total) if total > 0 else 0.0
        
        buffer_status = self.batch_manager.get_buffer_status() if self.batch_manager else {}
        
        return {
            'initialized': True,
            'total_frames': total,
            'analyzed_frames': analyzed,
            'accepted_batches': accepted,
            'rejected_batches': rejected,
            'frames_sent': self._stats['frames_sent'],
            'acceptance_rate': acceptance_rate,
            'avg_ai_time_ms': avg_ai_time,
            'avg_processing_time_ms': avg_processing_time,
            'buffer_status': buffer_status,
            'output_queue_size': len(self.output_queue),
            'ai_filter_configured': self.ai_filter is not None,
            'config': {
                'batch_size': self.config.batch_size,
                'overlap_frames': self.config.overlap_frames,
                'ai_threshold': self.config.ai_threshold,
                'debug_mode': self.config.debug_mode
            }
        }
    
    def get_output_frames(self) -> List[Any]:
        """Gibt alle Frames aus der Output-Queue zurück und leert sie."""
        frames = list(self.output_queue)
        self.output_queue.clear()
        return frames
    
    def has_output_frames(self) -> bool:
        """Prüft ob Frames in der Output-Queue verfügbar sind."""
        return len(self.output_queue) > 0
