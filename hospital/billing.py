"""Invoices and payments.

An invoice collects BillableServices while in DRAFT. When issued, the
patient's insurance plan (Strategy) decides each line's insurer share, the
lines are frozen, and the patient pays only their own share - never more.
"""
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from enum import Enum
from itertools import count

from .exceptions import OverpaymentError, ValidationError
from .insurance import SelfPay
from .people import Patient
from .services import BillableService
from .state import StateMachineMixin
from .validators import require_text, to_money

ZERO = Decimal("0.00")


class PaymentMethod(Enum):
    CASH = "Cash"
    MOBILE_MONEY = "Mobile money"
    CARD = "Card"


@dataclass(frozen=True)
class InvoiceLine:
    description: str
    category: str
    amount: Decimal
    insurer_share: Decimal

    @property
    def patient_share(self):
        return self.amount - self.insurer_share


@dataclass(frozen=True)
class Payment:
    amount: Decimal
    method: PaymentMethod
    reference: str
    at: datetime = field(default_factory=datetime.now)


class InvoiceStatus(Enum):
    DRAFT = "Draft"
    ISSUED = "Issued"
    PARTIALLY_PAID = "Partially paid"
    PAID = "Paid"
    VOID = "Void"


I = InvoiceStatus


class Invoice(StateMachineMixin):
    TRANSITIONS = {
        I.DRAFT: {I.ISSUED, I.VOID},
        I.ISSUED: {I.PARTIALLY_PAID, I.PAID, I.VOID},
        I.PARTIALLY_PAID: {I.PAID},
    }
    _ids = count(1)

    def __init__(self, patient):
        if not isinstance(patient, Patient):
            raise ValidationError("invoices are raised for patients")
        self.__id = f"INV{next(Invoice._ids):05d}"
        self.__patient = patient
        self.__services = []
        self.__lines = ()
        self.__payments = []
        self.__plan_name = None
        self.__void_reason = None
        self._init_state(I.DRAFT)

    def _state_label(self):
        return self.__id

    invoice_id = property(lambda self: self.__id)
    patient = property(lambda self: self.__patient)
    lines = property(lambda self: self.__lines)
    payments = property(lambda self: tuple(self.__payments))
    plan_name = property(lambda self: self.__plan_name)
    void_reason = property(lambda self: self.__void_reason)

    def add(self, service):
        self._require_state(I.DRAFT, action="add services")
        if not isinstance(service, BillableService):
            raise ValidationError("only billable services can be invoiced")
        if service.is_billed or service in self.__services:
            raise ValidationError(f"'{service.description}' has already been billed")
        self.__services.append(service)
        return service

    def issue(self, on=None):
        """Freeze the invoice: price every line and apply the insurance plan."""
        self._require_state(I.DRAFT, action="issue")
        if not self.__services:
            raise ValidationError("cannot issue an empty invoice")
        if any(s.is_billed for s in self.__services):
            raise ValidationError("a service on this invoice was billed elsewhere")
        plan = self.__patient.insurance or SelfPay()
        on = on or datetime.now().date()
        lines = []
        for service in self.__services:
            amount = service.cost()                              # polymorphic pricing
            share = min(plan.insurer_share(service, on), amount)  # polymorphic coverage
            plan._commit(share)                                  # limits update per line
            lines.append(InvoiceLine(service.description, service.category.value, amount, share))
            service._mark_billed()
        self.__lines = tuple(lines)
        self.__plan_name = plan.name
        self._transition_to(I.ISSUED)
        if self.balance_due == 0:            # insurance covered everything
            self._transition_to(I.PAID)

    # totals ---------------------------------------------------------------
    @property
    def total(self):
        return sum((l.amount for l in self.__lines), ZERO)

    @property
    def insurer_total(self):
        return sum((l.insurer_share for l in self.__lines), ZERO)

    @property
    def patient_total(self):
        return sum((l.patient_share for l in self.__lines), ZERO)

    @property
    def amount_paid(self):
        return sum((p.amount for p in self.__payments), ZERO)

    @property
    def balance_due(self):
        return self.patient_total - self.amount_paid

    # payments -------------------------------------------------------------
    def pay(self, amount, method, reference, at=None):
        self._require_state(I.ISSUED, I.PARTIALLY_PAID, action="accept payment")
        amount = to_money(amount, "payment")
        if not isinstance(method, PaymentMethod):
            raise ValidationError("method must be a PaymentMethod")
        reference = require_text(reference, "payment reference")
        if amount > self.balance_due:
            raise OverpaymentError(
                f"payment {amount:,.2f} exceeds balance due {self.balance_due:,.2f}")
        payment = Payment(amount, method, reference, at or datetime.now())
        self.__payments.append(payment)
        if self.balance_due == 0:
            self._transition_to(I.PAID, at)
        elif self.state is I.ISSUED:
            self._transition_to(I.PARTIALLY_PAID, at)
        return payment

    def void(self, reason):
        if self.__payments:
            raise ValidationError("cannot void an invoice that has payments; issue a refund instead")
        reason = require_text(reason, "void reason")
        self._transition_to(I.VOID)
        self.__void_reason = reason

    def render(self) -> str:
        out = [f"INVOICE {self.__id}  Patient: {self.__patient.name} ({self.__patient.patient_id})"
               f"  Plan: {self.__plan_name or '-'}  Status: {self.state.value}",
               f"  {'Item':<52}{'Amount':>13}{'Insurer':>13}{'Patient':>13}"]
        for l in self.__lines:
            out.append(f"  {l.description[:51]:<52}{l.amount:>13,.2f}{l.insurer_share:>13,.2f}"
                       f"{l.patient_share:>13,.2f}")
        out.append(f"  {'TOTAL':<52}{self.total:>13,.2f}{self.insurer_total:>13,.2f}"
                   f"{self.patient_total:>13,.2f}")
        for p in self.__payments:
            out.append(f"  Paid {p.amount:,.2f} by {p.method.value} (ref {p.reference})")
        out.append(f"  Balance due: UGX {self.balance_due:,.2f}")
        return "\n".join(out)
