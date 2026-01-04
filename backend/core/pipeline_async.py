"""
Async Pipeline Skelett: Reader → Queue → Workers → Aggregator
"""
from typing import AsyncIterator, Callable, Any
import asyncio


async def run_pipeline(
    reader: Callable[[], AsyncIterator[Any]],
    process_frame: Callable[[Any], Any],
    aggregate_result: Callable[[Any], Any],
    worker_count: int = 4,
    max_queue_size: int = 64,
):
    queue: asyncio.Queue[Any] = asyncio.Queue(maxsize=max_queue_size)
    stop_event = asyncio.Event()

    async def producer():
        try:
            async for frame in reader():
                await queue.put(frame)
        finally:
            stop_event.set()

    async def consumer():
        while not (stop_event.is_set() and queue.empty()):
            try:
                frame = await asyncio.wait_for(queue.get(), timeout=0.1)
            except asyncio.TimeoutError:
                continue
            try:
                result = await process_frame(frame)
                await aggregate_result(result)
            finally:
                queue.task_done()

    consumers = [asyncio.create_task(consumer()) for _ in range(worker_count)]
    prod = asyncio.create_task(producer())
    await prod
    await queue.join()
    for c in consumers:
        c.cancel()
    return True


