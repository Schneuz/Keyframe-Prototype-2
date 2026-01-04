from __future__ import annotations

from typing import Protocol, Iterable, Optional, Dict, Any, AsyncIterable


class Frame:
    """Container für einen Video-Frame.

    - data: Bilddaten (np.ndarray BGR oder torch.Tensor CHW)
    - ts_ms: Timestamp in Millisekunden
    - meta: freie Metadaten pro Frame
    """

    def __init__(self, data: Any, ts_ms: int, meta: Optional[Dict[str, Any]] = None):
        self.data = data
        self.ts_ms = ts_ms
        self.meta = meta or {}


class FrameSource(Protocol):
    async def frames(self) -> AsyncIterable[Frame]:
        ...


class Preprocessor(Protocol):
    def __call__(self, frames: list[Frame]):  # -> torch.Tensor (N,C,H,W)
        ...


class Triage(Protocol):
    def keep_mask(self, batch) -> Any:  # -> torch.Tensor bool (N,)
        ...


class SBDModel(Protocol):
    def infer(self, batch) -> Dict[str, Any]:  # {"is_cut": bool(N,), "feat": (N,D)}
        ...


class EventSelector(Protocol):
    def select(self, preds: Dict[str, Any]) -> list[int]:
        ...


class Deduplicator(Protocol):
    def accept(self, frame: Frame, feat: Optional[Any] = None) -> bool:
        ...


class Exporter(Protocol):
    async def tap(self, channel: str, frame: Frame, meta: Dict[str, Any]) -> None:
        ...
    async def emit(self, frame: Frame, meta: Dict[str, Any]) -> None:
        ...


