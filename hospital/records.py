"""Electronic medical record: an append-only list of immutable clinical entries."""
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from itertools import count

from .exceptions import AuthorizationError, ValidationError
from .validators import require_text

_entry_ids = count(1)


class EntryType(Enum):
    CONSULTATION = "Consultation"
    DIAGNOSIS = "Diagnosis"
    VITALS = "Vital signs"
    NURSING_NOTE = "Nursing note"
    LAB_RESULT = "Lab result"
    PROCEDURE = "Procedure"
    PRESCRIPTION = "Prescription"
    ADMISSION = "Admission"
    DISCHARGE = "Discharge"


@dataclass(frozen=True)
class VitalSigns:
    """Validated on creation: physiologically impossible readings are rejected."""
    temperature_c: float
    pulse_bpm: int
    systolic: int
    diastolic: int
    spo2_pct: int

    _RANGES = {"temperature_c": (30, 45), "pulse_bpm": (20, 250), "systolic": (50, 260),
               "diastolic": (30, 160), "spo2_pct": (50, 100)}

    def __post_init__(self):
        for name, (low, high) in self._RANGES.items():
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
                raise ValidationError(f"{name} must be between {low} and {high}, got {value!r}")
        if self.diastolic >= self.systolic:
            raise ValidationError("diastolic pressure must be lower than systolic")

    @property
    def alerts(self):
        """Simple early-warning flags."""
        flags = []
        if self.temperature_c >= 38:
            flags.append("fever")
        if self.spo2_pct < 92:
            flags.append("low oxygen")
        if self.systolic >= 140 or self.diastolic >= 90:
            flags.append("high blood pressure")
        if self.pulse_bpm > 120:
            flags.append("tachycardia")
        return tuple(flags)

    def __str__(self):
        return (f"T {self.temperature_c}C, P {self.pulse_bpm}, BP {self.systolic}/{self.diastolic}, "
                f"SpO2 {self.spo2_pct}%")


@dataclass(frozen=True)
class ClinicalEntry:
    entry_type: EntryType
    author_id: str
    author_name: str
    text: str
    code: str = None                     # e.g. ICD-10 code for a diagnosis
    timestamp: datetime = field(default_factory=datetime.now)
    entry_id: str = field(default_factory=lambda: f"E{next(_entry_ids):06d}")

    def __str__(self):
        code = f" [{self.code}]" if self.code else ""
        return (f"{self.timestamp:%Y-%m-%d %H:%M} {self.entry_type.value:<13} "
                f"{self.text}{code} - {self.author_name}")


class MedicalRecord:
    """Append-only: entries can be added but never edited or deleted.

    Corrections are made by adding a new entry, exactly as in real clinical
    practice, so the history is always trustworthy.
    """

    def __init__(self, patient):
        self.__patient = patient
        self.__entries = []

    @property
    def patient(self):
        return self.__patient

    @property
    def entries(self):
        return tuple(self.__entries)

    def add_entry(self, author, entry_type, text, code=None, at=None):
        from .people import StaffMember   # local import breaks the people <-> records cycle
        if not isinstance(author, StaffMember):
            raise AuthorizationError("only hospital staff can write in a medical record")
        if not isinstance(entry_type, EntryType):
            raise ValidationError("entry_type must be an EntryType")
        if not author.can_write(entry_type):          # polymorphic permission check
            raise AuthorizationError(f"a {author.ROLE} cannot write {entry_type.value} entries")
        entry = ClinicalEntry(entry_type, author.staff_id, author.name,
                              require_text(text, "entry text"),
                              code.strip().upper() if code else None,
                              at or datetime.now())
        self.__entries.append(entry)
        return entry

    def record_vitals(self, author, vitals, at=None):
        if not isinstance(vitals, VitalSigns):
            raise ValidationError("vitals must be a VitalSigns object")
        alerts = f" ALERT: {', '.join(vitals.alerts)}" if vitals.alerts else ""
        return self.add_entry(author, EntryType.VITALS, f"{vitals}{alerts}", at=at)

    def entries_of(self, entry_type):
        return tuple(e for e in self.__entries if e.entry_type is entry_type)

    def diagnoses(self):
        return self.entries_of(EntryType.DIAGNOSIS)

    def summary(self) -> str:
        lines = [f"Medical record of {self.__patient.name} ({self.__patient.patient_id})",
                 f"  Allergies: {', '.join(sorted(self.__patient.allergies)) or 'none known'}"]
        lines += [f"  {e}" for e in self.__entries] or ["  (no entries)"]
        return "\n".join(lines)
