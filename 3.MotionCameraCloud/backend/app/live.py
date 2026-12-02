"""Live view relay.

The Pi asks "is anyone watching?" (long-poll). When a signed-in user opens the
Live page, the Pi starts pushing JPEG frames over HTTPS, and the backend fans
them out to every viewer. Nothing ever connects *to* the Pi.
"""
import asyncio
import time


class LiveChannel:
    def __init__(self) -> None:
        self.frame: bytes | None = None
        self.frame_at = 0.0          # monotonic time of the last frame
        self.polled_at = 0.0         # last time the camera checked in
        self.device_name: str | None = None
        self.viewers = 0
        self._cond = asyncio.Condition()
        self._wanted = asyncio.Event()

    # ----- camera side -----
    async def publish(self, frame: bytes, device_name: str) -> None:
        async with self._cond:
            self.frame = frame
            self.frame_at = time.monotonic()
            self.device_name = device_name
            self._cond.notify_all()

    def camera_checked_in(self, device_name: str) -> None:
        self.polled_at = time.monotonic()
        self.device_name = device_name

    async def wait_for_viewer(self, timeout: float) -> bool:
        if self.viewers > 0:
            return True
        try:
            await asyncio.wait_for(self._wanted.wait(), timeout)
            return True
        except TimeoutError:
            return False

    # ----- viewer side -----
    def viewer_joined(self) -> None:
        self.viewers += 1
        self._wanted.set()

    def viewer_left(self) -> None:
        self.viewers = max(0, self.viewers - 1)
        if self.viewers == 0:
            self._wanted.clear()

    async def next_frame(self, timeout: float) -> bytes | None:
        async with self._cond:
            try:
                await asyncio.wait_for(self._cond.wait(), timeout)
            except TimeoutError:
                return None
            return self.frame

    # ----- status -----
    @property
    def camera_connected(self) -> bool:
        return time.monotonic() - max(self.polled_at, self.frame_at) < 40

    @property
    def streaming(self) -> bool:
        return time.monotonic() - self.frame_at < 5


channel = LiveChannel()
