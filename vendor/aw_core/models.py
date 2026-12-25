"""Chronolabe's stand-in for aw_core.models.Event: only what the two copied files use."""
from datetime import timedelta


class Event:
    def __init__(self, id=None, timestamp=None, duration=0, data=None):
        self.id = id
        self.timestamp = timestamp
        self.duration = duration if isinstance(duration, timedelta) else timedelta(seconds=duration)
        self.data = data or {}
