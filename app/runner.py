import queue
import threading
from typing import Callable, Protocol


class JobRunner(Protocol):
    def submit(self, job_id: int) -> None: ...


class InProcessRunner:
    def __init__(self, handler: Callable[[int], None], threads: int = 4):
        self.handler = handler
        self.queue: queue.Queue[int] = queue.Queue()
        for _ in range(threads):
            threading.Thread(target=self.loop, daemon=True).start()

    def submit(self, job_id: int) -> None:
        self.queue.put(job_id)

    def loop(self):
        while True:
            self.handler(self.queue.get())
