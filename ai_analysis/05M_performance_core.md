Titel: Modul-Performance – core
Datum/Uhrzeit: 2025-10-17 00:00:00
Version: 1.0
Kurzfassung: Async-Queues, Ringbuffer, Zero-Copy, frühes Top-K.

- Reader→Queue→Workers→Aggregator (maxsize Backpressure).
- Reuse Frame-Puffer; JPEG-Write off-thread.
- Messpunkte: resize, cvtColor, AI infer.


