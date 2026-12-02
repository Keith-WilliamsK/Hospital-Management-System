"""Billable services - every chargeable thing the hospital does.

BillableService (abstract)
 ├── ConsultationService
 ├── LabTestService
 ├── ProcedureService
 ├── BedStayService
 └── MedicationService

Each subclass computes cost() differently (polymorphism); the Invoice simply
calls service.cost() without knowing which kind of service it is.
"""
from abc import ABC, abstractmethod
from datetime import datetime
from decimal import Decimal
from enum import Enum

from .exceptions import AuthorizationError, ValidationError
from .validators import money, require_positive_int, require_text, to_money


class ServiceCategory(Enum):
    CONSULTATION = "Consultation"
    LABORATORY = "Laboratory"
    PROCEDURE = "Procedure"
    ACCOMMODATION = "Accommodation"
    MEDICATION = "Medication"


class BillableService(ABC):
    CATEGORY = None

    def __init__(self, description, at=None):
        self.__description = require_text(description, "service description")
        self.__at = at or datetime.now()
        self.__billed = False

    @property
    def description(self):
        return self.__description

    @property
    def category(self):
        return self.CATEGORY

    @property
    def performed_at(self):
        return self.__at

    @property
    def is_billed(self):
        return self.__billed

    def _mark_billed(self):              # called by Invoice: a service is billed only once
        if self.__billed:
            raise ValidationError(f"'{self.description}' has already been billed")
        self.__billed = True

    @abstractmethod
    def cost(self) -> Decimal:
        """Price of this service."""

    def __str__(self):
        return f"{self.category.value:<13} {self.description:<40} UGX {self.cost():>12,.2f}"


class ConsultationService(BillableService):
    CATEGORY = ServiceCategory.CONSULTATION
    AFTER_HOURS_SURCHARGE = Decimal("0.5")

    def __init__(self, doctor, at=None):
        super().__init__(f"Consultation - {doctor.name} ({doctor.specialty})", at)
        self.__fee = doctor.consultation_fee

    def cost(self):
        hour = self.performed_at.hour
        after_hours = hour < 8 or hour >= 17 or self.performed_at.weekday() == 6
        return money(self.__fee * (1 + self.AFTER_HOURS_SURCHARGE) if after_hours else self.__fee)


class LabTestService(BillableService):
    CATEGORY = ServiceCategory.LABORATORY
    URGENT_MULTIPLIER = Decimal("1.5")
    MIN_PRICE, MAX_PRICE = 1_000, 5_000_000

    def __init__(self, test_name, price, urgent=False, at=None):
        super().__init__(f"Lab: {require_text(test_name, 'test name')}{' (urgent)' if urgent else ''}", at)
        self.__price = to_money(price, "test price", minimum=self.MIN_PRICE, maximum=self.MAX_PRICE)
        self.__urgent = bool(urgent)

    def cost(self):
        return money(self.__price * self.URGENT_MULTIPLIER if self.__urgent else self.__price)


class ProcedureService(BillableService):
    CATEGORY = ServiceCategory.PROCEDURE
    THEATRE_RATE_PER_HOUR = Decimal("200000.00")
    MIN_PRICE, MAX_PRICE = 10_000, 100_000_000

    def __init__(self, name, surgeon, base_price, theatre_hours, at=None):
        from .people import Surgeon
        if not isinstance(surgeon, Surgeon):
            raise AuthorizationError("procedures must be performed by a surgeon")
        super().__init__(f"Procedure: {require_text(name, 'procedure')} - {surgeon.name}", at)
        self.__base = to_money(base_price, "procedure price", minimum=self.MIN_PRICE, maximum=self.MAX_PRICE)
        self.__hours = require_positive_int(theatre_hours, "theatre hours", maximum=24)
        surgeon._record_operation()

    def cost(self):
        return money(self.__base + self.THEATRE_RATE_PER_HOUR * self.__hours)


class BedStayService(BillableService):
    CATEGORY = ServiceCategory.ACCOMMODATION

    def __init__(self, ward, days, at=None):
        super().__init__(f"Bed stay: {ward.name} x {days} day(s)", at)
        self.__rate = ward.daily_rate
        self.__days = require_positive_int(days, "days")

    def cost(self):
        return money(self.__rate * self.__days)


class MedicationService(BillableService):
    CATEGORY = ServiceCategory.MEDICATION

    def __init__(self, prescription, at=None):
        super().__init__(f"Medication: prescription {prescription.prescription_id}", at)
        self.__lines = tuple((item.drug.unit_price, item.quantity) for item in prescription.items)

    def cost(self):
        return money(sum((price * qty for price, qty in self.__lines), Decimal(0)))
