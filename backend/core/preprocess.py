import time
import torch
import torchvision.transforms.functional as F

from interfaces import Frame
from metrics import record as metrics_record


class TorchPreprocessor:
    def __init__(self, size=(224, 224), device: str | None = None):
        self.size = size
        if device is None:
            device = "cuda" if torch.cuda.is_available() else "cpu"
        self.device = device

    def __call__(self, frames: list[Frame]) -> torch.Tensor:
        t0 = time.perf_counter()
        batch = []
        for f in frames:
            x = torch.from_numpy(f.data)  # H,W,3 BGR uint8
            x = x.permute(2, 0, 1).to(torch.float32) / 255.0  # C,H,W
            # BGR -> RGB
            x = torch.stack([x[2], x[1], x[0]], dim=0)
            x = F.resize(x, self.size, antialias=True)
            x = (x - 0.5) / 0.5
            batch.append(x)
        out = torch.stack(batch, dim=0).to(self.device)  # (N,C,H,W)
        dt = (time.perf_counter() - t0) * 1000.0
        try:
            metrics_record("pipeline", "Preprocess", dt)
        except Exception:
            pass
        return out


