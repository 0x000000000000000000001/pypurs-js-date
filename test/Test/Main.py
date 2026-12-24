# pypurs: raw
import time


class _DummyDate:
    _ps_tag = "Date"

    def __init__(self, ms):
        self._ms = ms

    def getTime(self):
        return self._ms


myDate = _DummyDate(float(int(time.time() * 1000.0)))
