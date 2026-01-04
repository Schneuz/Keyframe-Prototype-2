Titel: Performance & Echtzeit-Optimierung
Datum/Uhrzeit: 2025-10-17 00:00:00
Version: 1.0
Kurzfassung: Engpässe, Profiling-Plan und konkrete Optimierungsvorschläge für <30ms/Frame bei 30–60 FPS.

## Engpässe (Verdacht)

- I/O: VideoCapture Lesezeiten, Upload FS-Zugriffe
- CPU: Per-Frame OpenCV (cv2.cvtColor, resize) in Python-Loop
- Speicher: Speicherung vieler JPEGs in `exports/session_*` (I/O-Burst)
- Synchronisation: Globale Status-Maps, kein Backpressure

## Profiling-Plan

- cProfile + snakeviz für End-to-End Start→Stop
- line_profiler für `process_frame_through_blocks` und Filterfunktionen
- memory_profiler für Peak-Analyse; psutil bereits vorhanden
- OpenCV `cv2.getTickCount/Frequency` in kritischen Abschnitten (resize, blur)

## Optimierungen

- Vektorisierung: NumPy-Operationen bündeln; OpenCV Funktionen nutzen (bereits genutzt)
- Zero-Copy: Frames nicht kopieren; nur Referenzen weiterreichen; JPEG-Schreiben optional async/off-thread
- Frame-Pooling/Ringbuffer: Feste Anzahl Puffer; Reuse statt neu alloc
- Async Queues: Producer (Reader) → Queue → Worker (Filter, AI) → Aggregator (Export)
- GPU: Optional OpenCV-CUDA, TorchScript/ONNX für Modelle
- Adaptive FPS & Backpressure: Reader verlangsamen wenn Queue voll; Top-K früh anwenden

## Beispiel-Architektur (Async)

```python
async def run_pipeline(reader, workers, aggregator):
    queue = asyncio.Queue(maxsize=64)
    async def producer():
        async for frame in reader():
            await queue.put(frame)
    async def consumers():
        while True:
            frame = await queue.get()
            result = await process(frame)
            await aggregator(result)
            queue.task_done()
    await asyncio.gather(producer(), *(consumers() for _ in range(4)))
```

## Zielwerte

- <30ms/Frame durchschnittlich bei 720p, stabile 30–60 FPS
- Keine Frame-Drops außer intentional (Triage/Top-K)


