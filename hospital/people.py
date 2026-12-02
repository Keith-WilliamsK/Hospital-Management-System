"""People: an abstract Person, Patients, and a Staff hierarchy.

Person (abstract)
 ├── Patient
 └── StaffMember (abstract)
      ├── Administrator   – overall power: registers staff and manages their logins
      ├── Receptionist    – front desk: patients, appointments, payments
      ├── Doctor
      │    └── Surgeon
      ├── Nurse
      └── Pharmacist
"""
from abc import ABC, abstractmethod
from datetime import date
from decimal import Decimal
from itertools import count

from .exceptions import ValidationError
from .records import EntryType, MedicalRecord
from .validators import (BLOOD_GROUPS, SEXES, require_choice, require_date_of_birth,
                         require_email, require_license, require_name, require_national_id,
                         require_phone, require_text, require_words, to_money)


class Person(ABC):
    """Identity data shared by everyone. Abstract: nobody is 'just a person'."""

    def __init__(self, name, date_of_birth, sex, phone, email=None, national_id=None):
        self.__name = require_name(name)
        self.__dob = require_date_of_birth(date_of_birth)
        self.__sex = require_choice(sex, SEXES, "sex")
        self.__phone = require_phone(phone)
        self.__email = require_email(email)
        self.__national_id = require_national_id(national_id)
        if self.__national_id and self.__national_id[1] != self.__sex:
            raise ValidationError(  # Ugandan NINs start CM for males and CF for females
                f"national ID {self.__national_id} is a {'male' if self.__national_id[1] == 'M' else 'female'} "
                f"ID but sex is {self.__sex}")

    # read-only identity -----------------------------------------------------
    @property
    def date_of_birth(self):
        return self.__dob

    @property
    def sex(self):
        return self.__sex

    @property
    def national_id(self):
        return self.__national_id

    def age(self, on=None) -> int:
        on = on or date.today()
        years = on.year - self.__dob.year
        if (on.month, on.day) < (self.__dob.month, self.__dob.day):
            years -= 1
        return years

    # editable contact details (re-validated on every change) ------------------
    @property
    def name(self):
        return self.__name

    @name.setter
    def name(self, value):
        self.__name = require_name(value)

    @property
    def phone(self):
        return self.__phone

    @phone.setter
    def phone(self, value):
        self.__phone = require_phone(value)

    @property
    def email(self):
        return self.__email

    @email.setter
    def email(self, value):
        self.__email = require_email(value)

    # polymorphic interface ---------------------------------------------------
    @abstractmethod
    def role(self) -> str:
        """Short role label."""

    def introduce(self) -> str:
        return f"{self.name} ({self.role()}, age {self.age()})"

    def __str__(self):
        return self.introduce()


class Patient(Person):
    _ids = count(1)

    def __init__(self, name, date_of_birth, sex, phone, blood_group=None, email=None,
                 national_id=None, next_of_kin=None, next_of_kin_phone=None):
        super().__init__(name, date_of_birth, sex, phone, email, national_id)
        self.__patient_id = f"P{next(Patient._ids):05d}"
        self.__blood_group = (require_choice(blood_group, BLOOD_GROUPS, "blood group")
                              if blood_group else None)
        self.__allergies = set()
        self.__next_of_kin = require_name(next_of_kin, "next of kin") if next_of_kin else None
        self.__next_of_kin_phone = require_phone(next_of_kin_phone) if next_of_kin_phone else None
        self.__insurance = None
        # Composition: the record is created with the patient and belongs only to them.
        self.__record = MedicalRecord(self)

    @property
    def patient_id(self):
        return self.__patient_id

    @property
    def blood_group(self):
        return self.__blood_group

    @property
    def next_of_kin(self):
        return self.__next_of_kin, self.__next_of_kin_phone

    @property
    def medical_record(self):
        return self.__record

    @property
    def allergies(self):
        return frozenset(self.__allergies)   # read-only view

    def add_allergy(self, substance):
        self.__allergies.add(require_text(substance, "allergy").lower())

    def is_allergic_to(self, drug) -> bool:
        return bool({drug.name.lower(), (drug.allergen_class or "").lower()} & self.__allergies)

    @property
    def insurance(self):
        return self.__insurance

    @insurance.setter
    def insurance(self, plan):
        from .insurance import InsurancePlan    # local import: insurance imports nothing from here
        if plan is not None and not isinstance(plan, InsurancePlan):
            raise ValidationError("insurance must be an InsurancePlan or None")
        self.__insurance = plan

    def is_minor(self, on=None) -> bool:
        return self.age(on) < 16

    def role(self):
        return "Patient"

    def introduce(self):
        plan = self.__insurance.name if self.__insurance else "self-pay"
        return f"{super().introduce()} {self.patient_id}, blood {self.blood_group or '?'}, {plan}"


class StaffMember(Person):
    """Abstract employee. Subclasses define pay and clinical permissions."""

    _ids = count(1)
    ROLE = "Staff"
    MIN_AGE, MAX_AGE = 18, 75                        # working age
    MIN_SALARY, MAX_SALARY = 150_000, 50_000_000     # realistic monthly salary range (UGX)

    def __init__(self, name, date_of_birth, sex, phone, base_salary, email=None, national_id=None):
        super().__init__(name, date_of_birth, sex, phone, email, national_id)
        if not self.MIN_AGE <= self.age() <= self.MAX_AGE:
            raise ValidationError(f"staff must be aged {self.MIN_AGE} to {self.MAX_AGE}, got {self.age()}")
        self.__staff_id = f"S{next(StaffMember._ids):04d}"
        self.__base_salary = to_money(base_salary, "base salary", minimum=self.MIN_SALARY,
                                      maximum=self.MAX_SALARY)
        self.__department = None

    @property
    def staff_id(self):
        return self.__staff_id

    @property
    def base_salary(self):
        return self.__base_salary

    @property
    def department(self):
        return self.__department

    def _set_department(self, department):   # called only by Department.add_staff
        self.__department = department

    # permissions: safe defaults, widened by subclasses -----------------------
    @property
    def can_prescribe(self) -> bool:
        return False

    @property
    def can_dispense(self) -> bool:
        return False

    @property
    def can_operate(self) -> bool:
        return False

    @property
    def can_manage_staff(self) -> bool:
        """Register staff and manage their login accounts."""
        return False

    @property
    def can_handle_front_desk(self) -> bool:
        """Register patients, book appointments and take payments."""
        return False

    @property
    def can_work_night_shifts(self) -> bool:
        return False

    def can_write(self, entry_type) -> bool:
        """Which kinds of medical-record entries this role may write."""
        return False

    # payroll: template method -------------------------------------------------
    @abstractmethod
    def monthly_pay(self) -> Decimal:
        """Pay earned in the current period. Each role is paid differently."""

    def _reset_period(self):
        """Hook: clear per-period counters. Default: nothing to reset."""

    def close_pay_period(self) -> Decimal:
        pay = self.monthly_pay()
        self._reset_period()
        return pay

    def role(self):
        return self.ROLE

    def introduce(self):
        dept = self.__department.name if self.__department else "unassigned"
        return f"{self.name} ({self.role()}, {self.staff_id}, {dept})"


class Administrator(StaffMember):
    """The person with overall power over staff: registers employees and manages their logins.

    Deliberately has NO clinical permissions: running the hospital's system does not make
    someone qualified to diagnose or prescribe.
    """
    ROLE = "Administrator"

    @property
    def can_manage_staff(self):
        return True

    @property
    def can_handle_front_desk(self):
        return True

    def monthly_pay(self):
        return self.base_salary


class Receptionist(StaffMember):
    """Front desk: registers patients, books appointments and takes payments."""
    ROLE = "Receptionist"

    @property
    def can_handle_front_desk(self):
        return True

    def monthly_pay(self):
        return self.base_salary


class Doctor(StaffMember):
    ROLE = "Doctor"
    PER_CONSULTATION_BONUS = Decimal("5000.00")
    MIN_FEE, MAX_FEE = 5_000, 1_000_000

    def __init__(self, name, date_of_birth, sex, phone, base_salary, specialty, license_no,
                 consultation_fee, email=None, national_id=None):
        super().__init__(name, date_of_birth, sex, phone, base_salary, email, national_id)
        self.__specialty = require_words(specialty, "specialty")
        self.__license = require_license(license_no)
        self.__fee = to_money(consultation_fee, "consultation fee", minimum=self.MIN_FEE,
                              maximum=self.MAX_FEE)
        self.__consultations = 0

    @property
    def specialty(self):
        return self.__specialty

    @property
    def license_no(self):
        return self.__license

    @property
    def consultation_fee(self):
        return self.__fee

    @property
    def consultations_this_period(self):
        return self.__consultations

    def _record_consultation(self):          # called by Appointment.complete()
        self.__consultations += 1

    @property
    def can_prescribe(self):
        return True

    def can_write(self, entry_type):
        return True                          # doctors may write every kind of entry

    def monthly_pay(self):
        return self.base_salary + self.PER_CONSULTATION_BONUS * self.__consultations

    def _reset_period(self):
        self.__consultations = 0

    def role(self):
        return f"{self.ROLE} - {self.specialty}"


class Surgeon(Doctor):
    ROLE = "Surgeon"
    PER_OPERATION_BONUS = Decimal("150000.00")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.__operations = 0

    @property
    def operations_this_period(self):
        return self.__operations

    def _record_operation(self):             # called by ProcedureService
        self.__operations += 1

    @property
    def can_operate(self):
        return True

    def monthly_pay(self):
        return super().monthly_pay() + self.PER_OPERATION_BONUS * self.__operations

    def _reset_period(self):
        super()._reset_period()
        self.__operations = 0


class Nurse(StaffMember):
    ROLE = "Nurse"
    NIGHT_SHIFT_ALLOWANCE = Decimal("30000.00")
    MAX_NIGHT_SHIFTS = 15                    # labour rule: protects staff and patients
    _WRITABLE = frozenset({EntryType.VITALS, EntryType.NURSING_NOTE})

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.__night_shifts = 0
        self.__shift_dates = set()

    @property
    def night_shifts_this_period(self):
        return self.__night_shifts

    @property
    def night_shift_dates(self):
        return tuple(sorted(self.__shift_dates))

    @property
    def can_work_night_shifts(self):
        return True

    def record_night_shift(self, on=None, today=None):
        """Sign up for (or record) a night shift. With a date: no past dates and no date twice."""
        if self.__night_shifts >= self.MAX_NIGHT_SHIFTS:
            raise ValidationError(f"{self.name} has reached {self.MAX_NIGHT_SHIFTS} night shifts")
        if on is not None:
            if not isinstance(on, date):
                raise ValidationError("shift date must be a date")
            if on < (today or date.today()):
                raise ValidationError("you cannot sign up for a night shift in the past")
            if on in self.__shift_dates:
                raise ValidationError(f"{self.name} is already on the night shift on {on}")
            self.__shift_dates.add(on)
        self.__night_shifts += 1

    def can_write(self, entry_type):
        return entry_type in self._WRITABLE

    def monthly_pay(self):
        return self.base_salary + self.NIGHT_SHIFT_ALLOWANCE * self.__night_shifts

    def _reset_period(self):
        self.__night_shifts = 0
        self.__shift_dates.clear()


class Pharmacist(StaffMember):
    ROLE = "Pharmacist"

    def __init__(self, name, date_of_birth, sex, phone, base_salary, license_no,
                 email=None, national_id=None):
        super().__init__(name, date_of_birth, sex, phone, base_salary, email, national_id)
        self.__license = require_license(license_no)

    @property
    def license_no(self):
        return self.__license

    @property
    def can_dispense(self):
        return True

    def monthly_pay(self):
        return self.base_salary
