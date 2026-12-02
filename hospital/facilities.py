"""Departments, wards and beds.

Ward (abstract)
 ├── GeneralWard     – adults and children, standard rate
 ├── PaediatricWard  – patients under 16 only
 ├── MaternityWard   – female patients only
 └── IntensiveCareUnit – highest rate, needs a doctor's order
"""
from abc import ABC, abstractmethod
from decimal import Decimal

from .exceptions import CapacityError, ValidationError
from .validators import require_positive_int, require_text


class Bed:
    """A bed belongs to exactly one ward (composition)."""

    def __init__(self, ward, number):
        self.__ward = ward
        self.__number = number
        self.__occupant = None

    @property
    def ward(self):
        return self.__ward

    @property
    def code(self):
        return f"{self.__ward.code}-{self.__number:02d}"

    @property
    def occupant(self):
        return self.__occupant

    @property
    def is_free(self):
        return self.__occupant is None

    def _occupy(self, patient):          # only Admission calls these
        if not self.is_free:
            raise CapacityError(f"bed {self.code} is already occupied by {self.__occupant.name}")
        self.__occupant = patient

    def _release(self):
        self.__occupant = None

    def __repr__(self):
        return f"Bed({self.code}, {'free' if self.is_free else self.__occupant.name})"


class Ward(ABC):
    WARD_TYPE = "Ward"
    DAILY_RATE = Decimal("0.00")

    def __init__(self, name, code, bed_count):
        self.__name = require_text(name, "ward name")
        self.__code = require_text(code, "ward code").upper()
        bed_count = require_positive_int(bed_count, "bed count", maximum=200)
        self.__beds = tuple(Bed(self, n) for n in range(1, bed_count + 1))   # composition

    @property
    def name(self):
        return self.__name

    @property
    def code(self):
        return self.__code

    @property
    def beds(self):
        return self.__beds

    def free_beds(self):
        return [b for b in self.__beds if b.is_free]

    def occupancy(self) -> float:
        return 1 - len(self.free_beds()) / len(self.__beds)

    @property
    def daily_rate(self) -> Decimal:
        return self.DAILY_RATE

    @abstractmethod
    def _eligibility_problem(self, patient, ordered_by):
        """Return None if the patient may be placed here, otherwise the reason."""

    def check_admissible(self, patient, ordered_by=None):
        problem = self._eligibility_problem(patient, ordered_by)
        if problem:
            raise CapacityError(f"{patient.name} cannot be placed in {self.name}: {problem}")

    def first_free_bed(self):
        free = self.free_beds()
        if not free:
            raise CapacityError(f"{self.name} is full")
        return free[0]

    def describe(self):
        used = len(self.__beds) - len(self.free_beds())
        return (f"{self.WARD_TYPE:<18} {self.code:<5} {self.name:<22} "
                f"{used:>2}/{len(self.__beds):<2} beds  UGX {self.daily_rate:>10,.2f}/day")


class GeneralWard(Ward):
    WARD_TYPE = "General"
    DAILY_RATE = Decimal("50000.00")

    def _eligibility_problem(self, patient, ordered_by):
        return None


class PaediatricWard(Ward):
    WARD_TYPE = "Paediatric"
    DAILY_RATE = Decimal("60000.00")

    def _eligibility_problem(self, patient, ordered_by):
        return None if patient.is_minor() else "patient is 16 or older"


class MaternityWard(Ward):
    WARD_TYPE = "Maternity"
    DAILY_RATE = Decimal("70000.00")

    def _eligibility_problem(self, patient, ordered_by):
        return None if patient.sex == "F" else "maternity ward is for female patients"


class IntensiveCareUnit(Ward):
    WARD_TYPE = "ICU"
    DAILY_RATE = Decimal("450000.00")

    def _eligibility_problem(self, patient, ordered_by):
        from .people import Doctor
        if not isinstance(ordered_by, Doctor):
            return "ICU admission must be ordered by a doctor"
        return None


class Department:
    """Aggregation: groups staff and wards that exist independently of it."""

    def __init__(self, name):
        self.__name = require_text(name, "department name")
        self.__staff = []
        self.__wards = []
        self.__head = None

    @property
    def name(self):
        return self.__name

    @property
    def staff(self):
        return tuple(self.__staff)

    @property
    def wards(self):
        return tuple(self.__wards)

    @property
    def head(self):
        return self.__head

    def add_staff(self, member):
        from .people import StaffMember
        if not isinstance(member, StaffMember):
            raise ValidationError("only staff members can join a department")
        if member.department is not None and member.department is not self:
            raise ValidationError(f"{member.name} already belongs to {member.department.name}")
        if member not in self.__staff:
            self.__staff.append(member)
            member._set_department(self)
        return member

    def add_ward(self, ward):
        if not isinstance(ward, Ward):
            raise ValidationError("only Ward objects can be added")
        self.__wards.append(ward)
        return ward

    def appoint_head(self, doctor):
        from .people import Doctor
        if not isinstance(doctor, Doctor):
            raise ValidationError("the head of department must be a doctor")
        if doctor not in self.__staff:
            raise ValidationError(f"{doctor.name} is not in {self.name}")
        self.__head = doctor
