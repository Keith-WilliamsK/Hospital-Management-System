"""Strategy pattern: how much of each service an insurer pays.

InsurancePlan (abstract)
 ├── SelfPay            – patient pays everything
 ├── PrivateInsurance   – percentage cover up to an annual limit, with exclusions
 └── GovernmentScheme   – fixed cover per category

Invoice asks the patient's plan `insurer_share(service)` without knowing which
plan it is - plans can be swapped at runtime, and new plans added freely.
"""
from abc import ABC, abstractmethod
from datetime import date
from decimal import Decimal

from .exceptions import ValidationError
from .services import ServiceCategory
from .validators import money, require_fraction, require_text, to_money

ZERO = Decimal("0.00")


class InsurancePlan(ABC):
    def __init__(self, name, member_number=None):
        self.__name = require_text(name, "plan name")
        self.__member_number = require_text(member_number, "member number") if member_number else None

    @property
    def name(self):
        return self.__name

    @property
    def member_number(self):
        return self.__member_number

    @abstractmethod
    def insurer_share(self, service, on=None) -> Decimal:
        """Amount the insurer will pay for this service (never more than its cost)."""

    def _commit(self, amount):
        """Hook called when an invoice is issued, so plans with limits can track usage."""

    def describe(self):
        return self.name


class SelfPay(InsurancePlan):
    def __init__(self):
        super().__init__("Self-pay")

    def insurer_share(self, service, on=None):
        return ZERO


class PrivateInsurance(InsurancePlan):
    def __init__(self, name, member_number, coverage, annual_limit, valid_until,
                 excluded=(), consultation_copay=0):
        super().__init__(name, member_number)
        self.__coverage = require_fraction(coverage, "coverage")
        self.__limit = to_money(annual_limit, "annual limit", minimum=10_000, maximum=1_000_000_000)
        if not isinstance(valid_until, date):
            raise ValidationError("valid_until must be a date")
        self.__valid_until = valid_until
        if not all(isinstance(c, ServiceCategory) for c in excluded):
            raise ValidationError("excluded must contain ServiceCategory values")
        self.__excluded = frozenset(excluded)
        self.__copay = to_money(consultation_copay, "co-pay", allow_zero=True, maximum=1_000_000)
        self.__used = ZERO

    @property
    def remaining_limit(self):
        return self.__limit - self.__used

    @property
    def valid_until(self):
        return self.__valid_until

    def is_valid(self, on=None):
        return (on or date.today()) <= self.__valid_until

    def insurer_share(self, service, on=None):
        if not self.is_valid(on) or service.category in self.__excluded:
            return ZERO
        cost = service.cost()
        if service.category is ServiceCategory.CONSULTATION:
            cost = max(ZERO, cost - self.__copay)        # patient pays the co-pay
        return money(min(cost * self.__coverage, self.remaining_limit))

    def _commit(self, amount):
        if amount > self.remaining_limit:
            raise ValidationError("claim exceeds remaining annual limit")
        self.__used += amount

    def describe(self):
        return (f"{self.name} ({self.__coverage:.0%} cover, UGX {self.remaining_limit:,.0f} left, "
                f"valid to {self.__valid_until})")


class GovernmentScheme(InsurancePlan):
    COVER = {
        ServiceCategory.CONSULTATION: Decimal("1.0"),
        ServiceCategory.LABORATORY: Decimal("1.0"),
        ServiceCategory.MEDICATION: Decimal("1.0"),
        ServiceCategory.ACCOMMODATION: Decimal("0.5"),
        ServiceCategory.PROCEDURE: Decimal("0.0"),
    }

    def __init__(self, member_number):
        super().__init__("National Health Scheme", member_number)

    def insurer_share(self, service, on=None):
        return money(service.cost() * self.COVER.get(service.category, ZERO))
