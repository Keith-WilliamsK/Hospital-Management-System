"""Emergency department triage queue (priority queue).

Patients are seen by urgency, not arrival order. Among patients with the same
urgency, whoever arrived first is seen first.
"""
import heapq
from dataclasses import dataclass, field
from datetime import datetime
from enum import IntEnum
from itertools import count

from .exceptions import DuplicateRecordError, ValidationError
from .people import Patient
from .validators import require_text


class TriageLevel(IntEnum):
    """Lower number = more urgent (based on 5-level emergency triage scales)."""
    RESUSCITATION = 1
    EMERGENT = 2
    URGENT = 3
    LESS_URGENT = 4
    NON_URGENT = 5


@dataclass(order=True, frozen=True)
class TriageTicket:
    level: TriageLevel
    sequence: int
    patient: Patient = field(compare=False)
    complaint: str = field(compare=False)
    arrived_at: datetime = field(compare=False, default_factory=datetime.now)


class EmergencyQueue:
    def __init__(self):
        self.__heap = []
        self.__waiting = set()                 # patient_ids currently queued
        self.__seq = count()

    def __len__(self):
        return len(self.__heap)

    def add(self, patient, level, complaint, at=None):
        if not isinstance(patient, Patient):
            raise ValidationError("only patients can be triaged")
        if not isinstance(level, TriageLevel):
            raise ValidationError("level must be a TriageLevel")
        if patient.patient_id in self.__waiting:
            raise DuplicateRecordError(f"{patient.name} is already in the queue")
        ticket = TriageTicket(level, next(self.__seq), patient,
                              require_text(complaint, "complaint"), at or datetime.now())
        heapq.heappush(self.__heap, ticket)
        self.__waiting.add(patient.patient_id)
        return ticket

    def peek(self):
        return self.__heap[0] if self.__heap else None

    def next_patient(self):
        if not self.__heap:
            raise ValidationError("the emergency queue is empty")
        ticket = heapq.heappop(self.__heap)
        self.__waiting.discard(ticket.patient.patient_id)
        return ticket

    def waiting(self):
        return tuple(sorted(self.__heap))
