import collections
from typing import Dict, Any

import cv2
import numpy as np


class ThresholdSelector:
    def __init__(self, thr: float = 0.6, use_key: str | None = None):
        self.thr = float(thr)
        self.use_key = use_key

    def select(self, preds: Dict[str, Any]) -> list[int]:
        # Primär: Ästhetik-Score
        key = self.use_key or ("score" if "score" in preds else None)
        if key is not None and key in preds:
            scores = preds[key]
            try:
                mask = (scores >= self.thr)
                idxs = mask.nonzero(as_tuple=False).flatten().tolist()
                return idxs
            except Exception:
                pass
        # Fallback: boolsche is_cut-Maske
        flags = preds.get("is_cut")
        if flags is None:
            return []
        try:
            flags = flags.tolist()
        except Exception:
            pass
        return [i for i, v in enumerate(flags) if bool(v)]


class PHADeduplicator:
    def __init__(self, eps: int = 6, window: int = 5):
        self.eps = int(eps)
        self.mem = collections.deque(maxlen=int(window))

    def _phash(self, bgr: np.ndarray) -> int:
        g = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        g = cv2.resize(g, (32, 32), interpolation=cv2.INTER_AREA)
        dct = cv2.dct(np.float32(g))
        d = dct[:8, :8]
        m = np.median(d)
        bits = (d > m).astype(np.uint8).flatten()
        v = 0
        for b in bits:
            v = (v << 1) | int(b)
        return int(v)

    def accept(self, frame, feat=None) -> bool:
        h = self._phash(frame.data)
        for old in self.mem:
            if (h ^ old).bit_count() <= self.eps:
                return False
        self.mem.append(h)
        return True


