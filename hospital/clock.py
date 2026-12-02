"""A controllable clock so demos and tests are repeatable.

Hospital accepts any zero-argument callable returning a datetime as its clock
(datetime.now by default). SimulatedClock lets us 'fast-forward' time, e.g. to
discharge a patient three days after admission without waiting three days.
"""
from datetime import datetime, timedelta


class SimulatedClock:
    def __init__(self, start):
        if not isinstance(start, datetime):
            raise TypeError("start must be a datetime")
        self.__now = start

    def __call__(self):
        return self.__now

    def advance(self, **delta):
        step = timedelta(**delta)
        if step.total_seconds() < 0:
            raise ValueError("time cannot go backwards")
        self.__now += step
        return self.__now

    def set(self, moment):
        if moment < self.__now:
            raise ValueError("time cannot go backwards")
        self.__now = moment
