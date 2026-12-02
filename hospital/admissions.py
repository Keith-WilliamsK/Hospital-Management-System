"""In-patient admissions: bed allocation, transfers and discharge."""
from datetime import datetime
from enum import Enum
from itertools import count

from .exceptions import CapacityError, ValidationError
from .facilities import Bed
from .people import Doctor, Patient
from .records import EntryType
from .services import BedStayService
from .state import StateMachineMixin
from .validators import require_text


class AdmissionStatus(Enum):
    ADMITTED = "Admitted"
    DISCHARGED = "Discharged"


class Admission(StateMachineMixin):
    TRANSITIONS = {AdmissionStatus.ADMITTED: {AdmissionStatus.DISCHARGED}}
    _ids = count(1)

    def __init__(self, patient, doctor, bed, reason, at=None):
        if not isinstance(patient, Patient):
            raise ValidationError("only patients can be admitted")
        if not isinstance(doctor, Doctor):
            raise ValidationError("an admission must be ordered by a doctor")
        if not isinstance(bed, Bed):
            raise ValidationError("bed must be a Bed")
        reason = require_text(reason, "admission reason")
        at = at or datetime.now()
        bed.ward.check_admissible(patient, doctor)   # polymorphic ward rules
        bed._occupy(patient)                         # raises if taken - nothing else changed yet
        self.__id = f"AD{next(Admission._ids):05d}"
        self.__patient = patient
        self.__doctor = doctor
        self.__bed = bed
        self.__reason = reason
        self.__admitted_at = at
        self.__discharged_at = None
        self.__stays = []                 # closed (ward, start, end) segments
        self.__segment_start = at
        self._init_state(AdmissionStatus.ADMITTED, at)
        patient.medical_record.add_entry(doctor, EntryType.ADMISSION,
                                         f"Admitted to {bed.code}: {reason}", at=at)

    def _state_label(self):
        return self.__id

    @property
    def admission_id(self):
        return self.__id

    @property
    def patient(self):
        return self.__patient

    @property
    def doctor(self):
        return self.__doctor

    @property
    def bed(self):
        return self.__bed

    @property
    def admitted_at(self):
        return self.__admitted_at

    @property
    def discharged_at(self):
        return self.__discharged_at

    @property
    def is_active(self):
        return self.state is AdmissionStatus.ADMITTED

    @staticmethod
    def _nights(start, end):
        """Midnight census: one bed-day for every midnight spent in a ward."""
        return (end.date() - start.date()).days

    def transfer(self, new_bed, ordered_by, at=None):
        self._require_state(AdmissionStatus.ADMITTED, action="transfer")
        if not isinstance(ordered_by, Doctor):
            raise ValidationError("a transfer must be ordered by a doctor")
        if not isinstance(new_bed, Bed):
            raise ValidationError("new_bed must be a Bed")
        at = at or datetime.now()
        if new_bed is self.__bed:
            raise CapacityError("patient is already in that bed")
        if at < self.__segment_start:
            raise ValidationError("transfer time is before the current stay began")
        new_bed.ward.check_admissible(self.__patient, ordered_by)
        new_bed._occupy(self.__patient)               # occupy new first: atomic move
        self.__bed._release()
        self.__stays.append((self.__bed.ward, self.__segment_start, at))
        self.__patient.medical_record.add_entry(
            ordered_by, EntryType.ADMISSION, f"Transferred {self.__bed.code} -> {new_bed.code}", at=at)
        self.__bed, self.__segment_start = new_bed, at

    def discharge(self, doctor, summary, at=None):
        """Discharge and return one BedStayService per ward the patient stayed in."""
        self._require_state(AdmissionStatus.ADMITTED, action="discharge")
        if not isinstance(doctor, Doctor):
            raise ValidationError("a discharge must be signed by a doctor")
        summary = require_text(summary, "discharge summary")
        at = at or datetime.now()
        if at < self.__segment_start:
            raise ValidationError("discharge time is before admission")
        self.__stays.append((self.__bed.ward, self.__segment_start, at))
        self.__bed._release()
        self.__discharged_at = at
        self._transition_to(AdmissionStatus.DISCHARGED, at)
        self.__patient.medical_record.add_entry(doctor, EntryType.DISCHARGE, summary, at=at)
        charges = [BedStayService(ward, nights, at=end)
                   for ward, start, end in self.__stays
                   if (nights := self._nights(start, end)) > 0]
        if not charges:                        # same-day stay: minimum charge of one day
            first_ward, _, end = self.__stays[0]
            charges = [BedStayService(first_ward, 1, at=end)]
        return charges

    def __str__(self):
        return (f"{self.__id} {self.__patient.name:<16} bed {self.__bed.code:<7} "
                f"since {self.__admitted_at:%d %b %H:%M}  {self.state.value}")
