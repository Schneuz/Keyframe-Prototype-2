import asyncio
import time
import threading
from typing import AsyncIterable, Optional

import numpy as np
import cv2

from interfaces import Frame


def _resize_bgr(img, w, h):
    """Resize BGR-uint8 Bild auf (w,h) via OpenCV (INTER_AREA)."""
    return cv2.resize(img, (w, h), interpolation=cv2.INTER_AREA)


def _safe_put_nowait(q: "asyncio.Queue", item):
    try:
        q.put_nowait(item)
    except asyncio.QueueFull:
        # Bei vollem Puffer leise droppen, um Exception-Flut zu vermeiden
        pass


class SyntheticSource:
    """Erzeugt synthetische Frames für Smoke-Tests (ohne externe Dateien).

    - count: Anzahl Frames
    - width/height: Auflösung
    - period_ms: Wartezeit zwischen Frames
    """

    def __init__(self, count: int = 32, width: int = 320, height: int = 240, period_ms: int = 10,
                 downscale_w: int | None = None, downscale_h: int | None = None):
        self.count = count
        self.width = width
        self.height = height
        self.period_ms = period_ms
        self._ds = (downscale_w, downscale_h) if (downscale_w and downscale_h) else None

    async def frames(self) -> AsyncIterable[Frame]:
        for i in range(self.count):
            # Farbbalken + wandernder Block, BGR uint8
            img = np.zeros((self.height, self.width, 3), dtype=np.uint8)
            img[..., 0] = (i * 7) % 256
            img[..., 1] = (i * 3) % 256
            img[..., 2] = (i * 11) % 256
            x0 = (i * 5) % (self.width - 40)
            y0 = (i * 3) % (self.height - 30)
            img[y0 : y0 + 30, x0 : x0 + 40, :] = 255 - img[y0 : y0 + 30, x0 : x0 + 40, :]
            if self._ds:
                img = _resize_bgr(img, self._ds[0], self._ds[1])
            yield Frame(img, ts_ms=int(time.time() * 1000), meta={"src_index": i, "src_path": None})
            await asyncio.sleep(self.period_ms / 1000.0)


class PyAVFrameSource:
    """Liest Frames via PyAV (Datei oder RTSP). Optional: period_ms simuliert Live-Stream."""

    def __init__(self, url: str, rtsp_udp: bool = True, period_ms: int | None = None,
                 downscale_w: int | None = None, downscale_h: int | None = None):
        self.url = url
        self.rtsp_udp = rtsp_udp
        self.period_ms = period_ms
        self._ds = (downscale_w, downscale_h) if (downscale_w and downscale_h) else None

    async def frames(self) -> AsyncIterable[Frame]:
        try:
            import av  # lazy import
        except Exception as exc:  # pragma: no cover
            raise RuntimeError("PyAV ist nicht installiert. Bitte 'pip install av' ausführen.") from exc

        options = {}
        if self.url.startswith("rtsp://"):
            options = {
                "rtsp_transport": "udp" if self.rtsp_udp else "tcp",
                "fflags": "nobuffer",
                "flags": "low_delay",
            }

        loop = asyncio.get_running_loop()
        q: asyncio.Queue[Frame | object] = asyncio.Queue(maxsize=64)
        SENTINEL = object()

        def producer():
            try:
                t0_open = time.perf_counter()
                with av.open(self.url, options=options) as container:
                    open_ms = (time.perf_counter() - t0_open) * 1000.0
                    try:
                        from metrics import record as metrics_record
                        metrics_record("io", "PyAV_open", open_ms)
                    except Exception:
                        pass
                    stream = container.streams.video[0]
                    idx = 0
                    for packet in container.demux(stream):
                        for frm in packet.decode():
                            img = frm.to_ndarray(format="bgr24")
                            if self._ds:
                                img = _resize_bgr(img, self._ds[0], self._ds[1])
                            f = Frame(img, ts_ms=int(time.time() * 1000), meta={"src_index": idx, "src_path": self.url})
                            idx += 1
                            # thread-safe Enqueue ins asyncio-Loop (mit QueueFull-Schutz)
                            loop.call_soon_threadsafe(_safe_put_nowait, q, f)
            except Exception:
                # Bei Fehlern Stream sauber schließen
                pass
            finally:
                loop.call_soon_threadsafe(_safe_put_nowait, q, SENTINEL)

        threading.Thread(target=producer, daemon=True).start()

        while True:
            item = await q.get()
            if item is SENTINEL:
                break
            yield item  # type: ignore[misc]
            if self.period_ms:
                await asyncio.sleep(self.period_ms / 1000.0)


class OpenCVFileSource:
    """Liest Video-Datei über OpenCV. period_ms simuliert Live-Stream."""

    def __init__(self, path: str, period_ms: int | None = 33,
                 downscale_w: int | None = None, downscale_h: int | None = None):
        self.path = path
        self.period_ms = period_ms
        self._ds = (downscale_w, downscale_h) if (downscale_w and downscale_h) else None

    async def frames(self) -> AsyncIterable[Frame]:
        import cv2  # lazy import

        loop = asyncio.get_running_loop()
        q: asyncio.Queue[Frame | object] = asyncio.Queue(maxsize=64)
        SENTINEL = object()

        def producer():
            cap = cv2.VideoCapture(self.path)
            try:
                import time as _t
                t0_read = _t.perf_counter()
                idx = 0
                while True:
                    ok, frame = cap.read()
                    if not ok:
                        break
                    if self._ds:
                        frame = _resize_bgr(frame, self._ds[0], self._ds[1])
                    f = Frame(frame, ts_ms=int(time.time() * 1000), meta={"src_index": idx, "src_path": self.path})
                    idx += 1
                    loop.call_soon_threadsafe(_safe_put_nowait, q, f)
            except Exception:
                pass
            finally:
                cap.release()
                try:
                    from metrics import record as metrics_record
                    metrics_record("io", "OpenCV_read_loop", (time.perf_counter() - t0_read) * 1000.0)
                except Exception:
                    pass
                loop.call_soon_threadsafe(_safe_put_nowait, q, SENTINEL)

        threading.Thread(target=producer, daemon=True).start()

        while True:
            item = await q.get()
            if item is SENTINEL:
                break
            yield item  # type: ignore[misc]
            if self.period_ms:
                await asyncio.sleep(self.period_ms / 1000.0)


