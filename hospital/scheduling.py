"""Appointments and the Scheduler that prevents double-booking."""
from datetime import datetime, time, timedelta
from enum import Enum
from itertools import count

from .exceptions import SchedulingConflictError, ValidationError
from .people import Doctor, Patient
from .records import EntryType
from .services import ConsultationService
from .state import StateMachineMixin
from .validators import require_positive_int, require_text


class AppointmentStatus(Enum):
    SCHEDULED = "Scheduled"
    CHECKED_IN = "Checked in"
    IN_PROGRESS = "In progress"
    COMPLETED = "Completed"
    CANCELLED = "Cancelled"
    NO_SHOW = "No-show"


S = AppointmentStatus


class Appointment(StateMachineMixin):
    TRANSITIONS = {
        S.SCHEDULED: {S.CHECKED_IN, S.CANCELLED, S.NO_SHOW},
        S.CHECKED_IN: {S.IN_PROGRESS, S.CANCELLED},
        S.IN_PROGRESS: {S.COMPLETED},
    }
    ACTIVE = frozenset({S.SCHEDULED, S.CHECKED_IN, S.IN_PROGRESS})
    _ids = count(1)

    def __init__(self, patient, doctor, start, duration_minutes, reason):
        if not isinstance(patient, Patient):
            raise ValidationError("appointment patient must be a Patient")
        if not isinstance(doctor, Doctor):
            raise ValidationError("appointments are with a Doctor")
        if not isinstance(start, datetime):
            raise ValidationError("start must be a datetime")
        self.__id = f"A{next(Appointment._ids):05d}"
        self.__patient = patient
        self.__doctor = doctor
        self.__start = start.replace(second=0, microsecond=0)
        self.__duration = require_positive_int(duration_minutes, "duration", maximum=120)
        self.__reason = require_text(reason, "reason for visit")
        self.__cancel_reason = None
        self._init_state(S.SCHEDULED)

    def _state_label(self):
        return self.__id

    @property
    def appointment_id(self):
        return self.__id

    @property
    def patient(self):
        return self.__patient

    @property
    def doctor(self):
        return self.__doctor

    @property
    def start(self):
        return self.__start

    @property
    def end(self):
        return self.__start + timedelta(minutes=self.__duration)

    @property
    def reason(self):
        return self.__reason

    @property
    def cancel_reason(self):
        return self.__cancel_reason

    @property
    def is_active(self):
        return self.state in self.ACTIVE

    def overlaps(self, start, end) -> bool:
        return self.__start < end and start < self.end

    # life-cycle -------------------------------------------------------------
    def check_in(self, at=None):
        self._transition_to(S.CHECKED_IN, at)

    def begin(self, at=None):
        self._transition_to(S.IN_PROGRESS, at)

    def complete(self, notes, at=None, diagnosis=None, icd_code=None):
        """Finish the visit: writes to the medical record and returns the billable consultation."""
        self._require_state(S.IN_PROGRESS, action="complete")
        notes = require_text(notes, "consultation notes")
        record = self.__patient.medical_record
        record.add_entry(self.__doctor, EntryType.CONSULTATION, notes, at=at)
        if diagnosis:
            record.add_entry(self.__doctor, EntryType.DIAGNOSIS, diagnosis, icd_code, at=at)
        self._transition_to(S.COMPLETED, at)
        self.__doctor._record_consultation()
        return ConsultationService(self.__doctor, at=self.__start)

    def cancel(self, reason, at=None):
        reason = require_text(reason, "cancellation reason")
        self._transition_to(S.CANCELLED, at)
        self.__cancel_reason = reason

    def mark_no_show(self, at=None):
        self._transition_to(S.NO_SHOW, at)

    def __str__(self):
        return (f"{self.__id} {self.__start:%a %d %b %H:%M}-{self.end:%H:%M} "
                f"{self.__patient.name:<16} with {self.__doctor.name:<18} {self.state.value}")


class Scheduler:
    OPENING = time(8, 0)
    CLOSING = time(17, 0)
    WORKING_DAYS = range(0, 6)          # Monday (0) .. Saturday (5)

    def __init__(self):
        self.__appointments = []

    @property
    def appointments(self):
        return tuple(self.__appointments)

    def book(self, patient, doctor, start, duration_minutes, reason, now=None):
        appt = Appointment(patient, doctor, start, duration_minutes, reason)   # validates input
        now = now or datetime.now()
        if appt.start <= now:
            raise SchedulingConflictError("appointments must be booked in the future")
        if appt.start.weekday() not in self.WORKING_DAYS:
            raise SchedulingConflictError("clinics are closed on Sundays")
        if appt.start.time() < self.OPENING or appt.end.time() > self.CLOSING \
                or appt.end.date() != appt.start.date():
            raise SchedulingConflictError(
                f"appointments must be between {self.OPENING:%H:%M} and {self.CLOSING:%H:%M}")
        for other in self.__appointments:
            if not other.is_active or not other.overlaps(appt.start, appt.end):
                continue
            if other.doctor is doctor:
                raise SchedulingConflictError(
                    f"{doctor.name} is already booked {other.start:%H:%M}-{other.end:%H:%M}")
            if other.patient is patient:
                raise SchedulingConflictError(
                    f"{patient.name} already has an appointment {other.start:%H:%M}-{other.end:%H:%M}")
        self.__appointments.append(appt)
        return appt

    def for_doctor(self, doctor, day):
        return sorted((a for a in self.__appointments
                       if a.doctor is doctor and a.start.date() == day and a.is_active),
                      key=lambda a: a.start)

    def is_free(self, doctor, start, end) -> bool:
        """True if the doctor has no active appointment overlapping [start, end)."""
        return not any(a.doctor is doctor and a.is_active and a.overlaps(start, end) for a in self.__appointments)

    def free_doctors(self, doctors, start, duration_minutes=30):
        """The doctors (from the given list) who are free for the whole appointment."""
        end = start + timedelta(minutes=duration_minutes)
        return [d for d in doctors if self.is_free(d, start, end)]

    def is_open(self, start, duration_minutes=30) -> bool:
        """True if an appointment at this time would fall inside clinic hours."""
        end = start + timedelta(minutes=duration_minutes)
        return (start.weekday() in self.WORKING_DAYS and start.time() >= self.OPENING
                and end.time() <= self.CLOSING and end.date() == start.date())

    def free_slots(self, doctor, day, length=30):
        """Start times on `day` when `doctor` could take a `length`-minute appointment."""
        slots, cursor = [], datetime.combine(day, self.OPENING)
        closing = datetime.combine(day, self.CLOSING)
        busy = self.for_doctor(doctor, day)
        while cursor + timedelta(minutes=length) <= closing:
            end = cursor + timedelta(minutes=length)
            if not any(a.overlaps(cursor, end) for a in busy):
                slots.append(cursor)
            cursor += timedelta(minutes=length)
        return slots
