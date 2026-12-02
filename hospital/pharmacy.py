"""Pharmacy: drug catalogue, batch stock with expiry, prescriptions and dispensing."""
from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum
from itertools import count

from .exceptions import (AllergyConflictError, AuthorizationError, DuplicateRecordError,
                         InsufficientStockError, ValidationError)
from .people import Patient
from .records import EntryType
from .services import MedicationService
from .state import StateMachineMixin
from .validators import require_positive_int, require_text, to_money


class Drug:
    MAX_UNIT_PRICE = 5_000_000

    def __init__(self, code, name, unit_price, form="tablet", allergen_class=None, controlled=False):
        self.__code = require_text(code, "drug code").upper()
        self.__name = require_text(name, "drug name")
        self.__price = to_money(unit_price, "unit price", maximum=self.MAX_UNIT_PRICE)
        self.__form = require_text(form, "dosage form")
        self.__allergen_class = require_text(allergen_class, "allergen class") if allergen_class else None
        self.__controlled = bool(controlled)

    code = property(lambda self: self.__code)
    name = property(lambda self: self.__name)
    unit_price = property(lambda self: self.__price)
    form = property(lambda self: self.__form)
    allergen_class = property(lambda self: self.__allergen_class)
    controlled = property(lambda self: self.__controlled)

    def __repr__(self):
        return f"Drug({self.code}, {self.name})"


class StockBatch:
    MAX_QUANTITY = 100_000

    def __init__(self, drug, batch_no, quantity, expiry):
        if not isinstance(expiry, date):
            raise ValidationError("expiry must be a date")
        self.__drug = drug
        self.__batch_no = require_text(batch_no, "batch number").upper()
        self.__quantity = require_positive_int(quantity, "quantity", maximum=self.MAX_QUANTITY)
        self.__expiry = expiry

    drug = property(lambda self: self.__drug)
    batch_no = property(lambda self: self.__batch_no)
    quantity = property(lambda self: self.__quantity)
    expiry = property(lambda self: self.__expiry)

    def is_expired(self, on):
        return self.__expiry <= on

    def _take(self, qty):
        if qty > self.__quantity:
            raise InsufficientStockError("batch does not hold that many units")
        self.__quantity -= qty


@dataclass(frozen=True)
class PrescriptionItem:
    drug: Drug
    dose: str
    times_per_day: int
    days: int

    def __post_init__(self):
        if not isinstance(self.drug, Drug):
            raise ValidationError("prescription item needs a Drug")
        require_text(self.dose, "dose")
        require_positive_int(self.times_per_day, "times per day", maximum=6)
        require_positive_int(self.days, "days", maximum=90)

    @property
    def quantity(self):
        return self.times_per_day * self.days

    def __str__(self):
        return f"{self.drug.name} {self.dose} x{self.times_per_day}/day for {self.days} days ({self.quantity})"


class PrescriptionStatus(Enum):
    PENDING = "Pending"
    DISPENSED = "Dispensed"
    CANCELLED = "Cancelled"


class Prescription(StateMachineMixin):
    TRANSITIONS = {PrescriptionStatus.PENDING: {PrescriptionStatus.DISPENSED,
                                                PrescriptionStatus.CANCELLED}}
    MAX_CONTROLLED_DAYS = 7
    _ids = count(1)

    def __init__(self, patient, prescriber, items, at=None):
        if not isinstance(patient, Patient):
            raise ValidationError("prescriptions are for patients")
        if not getattr(prescriber, "can_prescribe", False):     # polymorphic permission
            raise AuthorizationError(f"{getattr(prescriber, 'name', prescriber)} is not allowed to prescribe")
        items = tuple(items or ())
        if not items:
            raise ValidationError("a prescription needs at least one item")
        if not all(isinstance(i, PrescriptionItem) for i in items):
            raise ValidationError("items must be PrescriptionItem objects")
        codes = [i.drug.code for i in items]
        if len(codes) != len(set(codes)):
            raise ValidationError("the same drug appears twice in one prescription")
        for item in items:                                       # patient safety checks
            if patient.is_allergic_to(item.drug):
                raise AllergyConflictError(
                    f"{patient.name} is allergic to {item.drug.allergen_class or item.drug.name}; "
                    f"cannot prescribe {item.drug.name}")
            if item.drug.controlled and item.days > self.MAX_CONTROLLED_DAYS:
                raise ValidationError(
                    f"{item.drug.name} is controlled: max {self.MAX_CONTROLLED_DAYS} days")
        self.__id = f"RX{next(Prescription._ids):05d}"
        self.__patient = patient
        self.__prescriber = prescriber
        self.__items = items
        self.__dispensed_by = None
        self._init_state(PrescriptionStatus.PENDING, at)
        patient.medical_record.add_entry(prescriber, EntryType.PRESCRIPTION,
                                         "; ".join(str(i) for i in items), at=at)

    def _state_label(self):
        return self.__id

    prescription_id = property(lambda self: self.__id)
    patient = property(lambda self: self.__patient)
    prescriber = property(lambda self: self.__prescriber)
    items = property(lambda self: self.__items)
    dispensed_by = property(lambda self: self.__dispensed_by)

    def _mark_dispensed(self, pharmacist, at=None):
        self._transition_to(PrescriptionStatus.DISPENSED, at)
        self.__dispensed_by = pharmacist

    def cancel(self, at=None):
        self._transition_to(PrescriptionStatus.CANCELLED, at)


class Pharmacy:
    LOW_STOCK_THRESHOLD = 50

    def __init__(self):
        self.__catalogue = {}            # code -> Drug
        self.__batches = {}              # code -> [StockBatch]

    def add_drug(self, drug):
        if not isinstance(drug, Drug):
            raise ValidationError("catalogue entries must be Drug objects")
        if drug.code in self.__catalogue:
            raise DuplicateRecordError(f"drug code {drug.code} already exists")
        self.__catalogue[drug.code] = drug
        self.__batches[drug.code] = []
        return drug

    def drug(self, code):
        try:
            return self.__catalogue[code.upper()]
        except KeyError:
            raise ValidationError(f"unknown drug code {code!r}") from None

    @property
    def catalogue(self):
        return tuple(self.__catalogue.values())

    def receive_stock(self, drug, batch_no, quantity, expiry, on=None):
        on = on or date.today()
        if drug.code not in self.__catalogue:
            raise ValidationError(f"{drug.name} is not in the catalogue")
        batch = StockBatch(drug, batch_no, quantity, expiry)
        if batch.is_expired(on):
            raise ValidationError(f"batch {batch.batch_no} is already expired")
        if any(b.batch_no == batch.batch_no for b in self.__batches[drug.code]):
            raise DuplicateRecordError(f"batch {batch.batch_no} already received")
        self.__batches[drug.code].append(batch)
        return batch

    def available(self, drug, on=None) -> int:
        on = on or date.today()
        return sum(b.quantity for b in self.__batches.get(drug.code, []) if not b.is_expired(on))

    def batches(self, drug):
        return tuple(self.__batches.get(drug.code, []))

    def dispense(self, prescription, pharmacist, on=None, at=None):
        """Dispense all items or nothing. Uses First-Expiry-First-Out batch selection."""
        if not getattr(pharmacist, "can_dispense", False):
            raise AuthorizationError("only a pharmacist can dispense")
        prescription._require_state(PrescriptionStatus.PENDING, action="dispense")
        on = on or date.today()
        for item in prescription.items:                      # 1) check everything first
            have = self.available(item.drug, on)
            if have < item.quantity:
                raise InsufficientStockError(
                    f"{item.drug.name}: need {item.quantity}, only {have} unexpired in stock")
        for item in prescription.items:                      # 2) then take stock (FEFO)
            needed = item.quantity
            usable = sorted((b for b in self.__batches[item.drug.code]
                             if not b.is_expired(on) and b.quantity), key=lambda b: b.expiry)
            for batch in usable:
                take = min(needed, batch.quantity)
                batch._take(take)
                needed -= take
                if needed == 0:
                    break
        prescription._mark_dispensed(pharmacist, at)
        return MedicationService(prescription, at=at or datetime.now())

    def remove_expired(self, on=None):
        on = on or date.today()
        removed = []
        for code, batches in self.__batches.items():
            removed += [b for b in batches if b.is_expired(on)]
            self.__batches[code] = [b for b in batches if not b.is_expired(on)]
        return removed

    def low_stock(self, on=None):
        return [d for d in self.__catalogue.values()
                if self.available(d, on) < self.LOW_STOCK_THRESHOLD]
