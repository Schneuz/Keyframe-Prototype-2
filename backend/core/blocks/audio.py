"""
Audio Analysis Block for detecting high volume peaks (e.g. cheering, noise).
"""

import time
import asyncio
import threading
import numpy as np
from typing import Dict, Any, List, Optional, Tuple
from dataclasses import dataclass, field
import logging

from .base import BlockConfig, BlockType, BaseBlock

logger = logging.getLogger(__name__)

@dataclass
class AudioPeakBlockConfig(BlockConfig):
    """Configuration for Audio Peak Block."""
    type: BlockType = field(default=BlockType.FILTER, init=False)  # Acts as a filter/analyzer
    
    # Audio Analysis Parameters
    audio_path: Optional[str] = None  # If None, tries to use video source path
    threshold_rms: float = 0.1  # Root Mean Square threshold (0.0 to 1.0)
    window_size_ms: int = 500  # Smoothing window size in ms
    
    # Behavior
    mark_as_highlight: bool = True  # If True, sets frame.meta['highlight'] = True on peak
    
    def to_dict(self) -> Dict[str, Any]:
        data = super().to_dict()
        data.update({
            "audio_path": self.audio_path,
            "threshold_rms": self.threshold_rms,
            "window_size_ms": self.window_size_ms,
            "mark_as_highlight": self.mark_as_highlight,
        })
        return data
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'AudioPeakBlockConfig':
        obj = cls(
            id=data.get("id"),
            name=data.get("name", "Audio Peak Detector"),
            description=data.get("description", "Detects loud audio moments"),
            enabled=data.get("enabled", True),
            position=tuple(data.get("position", (0, 0))),
        )
        obj.audio_path = data.get("audio_path")
        obj.threshold_rms = data.get("threshold_rms", 0.1)
        obj.window_size_ms = data.get("window_size_ms", 500)
        obj.mark_as_highlight = data.get("mark_as_highlight", True)
        return obj

class AudioPeakBlock(BaseBlock):
    """
    Block that analyzes audio track in parallel/background to detect peaks.
    Adds 'audio_rms' and 'audio_peak' to frame metadata.
    """
    
    def __init__(self, config: AudioPeakBlockConfig):
        super().__init__(config)
        self.config = config  # Type hint refinement
        self._audio_levels: List[Tuple[float, float]] = []  # List of (timestamp_ms, rms_value)
        self._analysis_thread: Optional[threading.Thread] = None
        self._analysis_done = False
        self._analysis_error = None
        
        # Performance/Lookup optimization
        self._last_lookup_idx = 0
        
    def initialize(self) -> None:
        """Starts the background audio analysis."""
        if self._initialized:
            return
            
        target_path = self.config.audio_path
        if not target_path:
            # Try to find source path from context? 
            # In this architecture, blocks don't easily know about other blocks' config unless passed.
            # We will rely on the pipeline or user providing it.
            # However, usually the source path is available in the first frame's metadata 
            # OR we need to accept it being set later.
            pass
            
        # If we have a path, start analysis immediately
        if target_path:
            self._start_analysis(target_path)
            
        self._initialized = True

    def _start_analysis(self, path: str):
        if self._analysis_thread and self._analysis_thread.is_alive():
            return
            
        def analyze():
            try:
                import av
                container = av.open(path)
                if not container.streams.audio:
                    logger.warning(f"No audio stream found in {path}")
                    self._analysis_done = True
                    return

                audio_stream = container.streams.audio[0]
                
                # Resample to common rate for easier calculation (e.g., 16kHz mono)
                resampler = av.AudioResampler(format='s16', layout='mono', rate=16000)
                
                window_samples = int(16000 * (self.config.window_size_ms / 1000.0))
                current_window = []
                current_window_start_pts = 0
                
                # Simple sliding window or block approach
                # For speed, let's do block processing
                
                samples_accumulated = 0
                sq_sum = 0.0
                
                start_time = time.time()
                logger.info(f"Starting audio analysis for {path}")
                
                for frame in container.decode(audio_stream):
                    frame.pts = frame.pts or 0
                    
                    # Resample
                    resampled_frames = resampler.resample(frame)
                    if not resampled_frames:
                        continue
                        
                    # Usually just one frame returned from resampler
                    rf = resampled_frames[0]
                    pcm = rf.to_ndarray() # int16 array
                    
                    # Convert to float -1..1
                    floats = pcm.astype(np.float32) / 32768.0
                    
                    # Calculate RMS for this chunk and map to time
                    # To be more precise, we should accumulate for window_size
                    # But per-frame (packet) RMS is often enough if packets are small (~20ms)
                    
                    chunk_rms = np.sqrt(np.mean(floats**2))
                    timestamp_ms = (float(frame.pts) * audio_stream.time_base) * 1000.0
                    
                    self._audio_levels.append((timestamp_ms, float(chunk_rms)))
                
                # Sort just in case (though decoding is usually sequential)
                self._audio_levels.sort(key=lambda x: x[0])
                
                duration = time.time() - start_time
                logger.info(f"Audio analysis finished. {len(self._audio_levels)} points in {duration:.2f}s")
                
            except Exception as e:
                logger.error(f"Audio analysis failed: {e}")
                self._analysis_error = str(e)
            finally:
                self._analysis_done = True

        self._analysis_thread = threading.Thread(target=analyze, daemon=True)
        self._analysis_thread.start()

    def process(self, frame: Any) -> Any:
        # frame is expected to be backend.core.interfaces.Frame
        
        # Check if we need to start analysis using frame source path
        if not self._analysis_thread and not self._analysis_done and not self.config.audio_path:
            src_path = frame.meta.get("src_path")
            if src_path:
                self.config.audio_path = src_path
                self._start_analysis(src_path)
        
        # If no data yet, just pass through
        if not self._audio_levels:
            frame.meta['audio_rms'] = 0.0
            frame.meta['audio_peak'] = False
            return frame
            
        # Find RMS for current frame timestamp
        ts = frame.ts_ms
        
        # Search in _audio_levels
        # Since frames come sequentially, we can optimize search
        # Find the closest audio point
        
        # Simple linear scan from last position (assuming timestamps increase)
        # If reset (timestamp jump backwards), reset index
        if self._last_lookup_idx >= len(self._audio_levels):
             self._last_lookup_idx = 0
             
        if self._last_lookup_idx > 0 and self._audio_levels[self._last_lookup_idx][0] > ts:
            # Jumped backwards
            self._last_lookup_idx = 0
            
        best_rms = 0.0
        
        # Advance until we pass ts
        # We want to aggregate/find max RMS within a small window around the frame?
        # Or just the nearest point? Nearest point is easiest.
        
        # Let's find the point closest to ts
        # Since _audio_levels is sorted
        
        # Heuristic: Scan forward while current point is older than ts
        idx = self._last_lookup_idx
        while idx < len(self._audio_levels) - 1:
            curr_pt = self._audio_levels[idx]
            next_pt = self._audio_levels[idx+1]
            
            if next_pt[0] <= ts:
                idx += 1
            else:
                # next_pt is in future. 
                # Compare curr_pt and next_pt to see which is closer
                if abs(ts - curr_pt[0]) < abs(ts - next_pt[0]):
                    # curr is closer
                    pass
                else:
                    idx += 1
                break
        
        self._last_lookup_idx = idx
        
        if idx < len(self._audio_levels):
            # Check if it's within reasonable distance (e.g. 1 sec)
            # If video has no audio for a while, don't use old value
            if abs(self._audio_levels[idx][0] - ts) < 1000:
                best_rms = self._audio_levels[idx][1]
        
        frame.meta['audio_rms'] = best_rms
        
        is_peak = best_rms >= self.config.threshold_rms
        frame.meta['audio_peak'] = is_peak
        
        if is_peak and self.config.mark_as_highlight:
            # Don't overwrite if already True (maybe visual highlight)
            frame.meta['highlight'] = frame.meta.get('highlight', False) or True
            if 'highlight_reason' not in frame.meta:
                 frame.meta['highlight_reason'] = []
            if isinstance(frame.meta['highlight_reason'], list):
                 frame.meta['highlight_reason'].append('audio_peak')
        
        return frame

    def get_status(self) -> Dict[str, Any]:
        return {
            "initialized": self._initialized,
            "analysis_done": self._analysis_done,
            "data_points": len(self._audio_levels),
            "error": self._analysis_error
        }


