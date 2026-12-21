from __future__ import annotations

import json
import queue
import threading


class CompanionEventHub:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscribers: set[queue.Queue[dict[str, object]]] = set()
        self._snapshot: dict[str, object] = {}

    def subscribe(self) -> queue.Queue[dict[str, object]]:
        subscriber: queue.Queue[dict[str, object]] = queue.Queue(maxsize=64)
        with self._lock:
            self._subscribers.add(subscriber)
        return subscriber

    def unsubscribe(self, subscriber: queue.Queue[dict[str, object]]) -> None:
        with self._lock:
            self._subscribers.discard(subscriber)

    def snapshot(self) -> dict[str, object]:
        with self._lock:
            return json.loads(json.dumps(self._snapshot))

    def publish_snapshot(self, snapshot: dict[str, object]) -> None:
        with self._lock:
            self._snapshot = json.loads(json.dumps(snapshot))
        self._broadcast({"event": "snapshot", "data": snapshot})

    def publish(self, event: str, payload: dict[str, object]) -> None:
        self._broadcast({"event": event, "data": payload})

    def _broadcast(self, message: dict[str, object]) -> None:
        with self._lock:
            subscribers = list(self._subscribers)
        for subscriber in subscribers:
            try:
                subscriber.put_nowait(message)
            except queue.Full:
                try:
                    subscriber.get_nowait()
                except queue.Empty:
                    pass
                try:
                    subscriber.put_nowait(message)
                except queue.Full:
                    pass