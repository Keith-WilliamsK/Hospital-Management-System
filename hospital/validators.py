"""Reusable validation helpers.

Constructors and setters call these BEFORE storing data, so an object can
never exist in an invalid state. Keeping them here means each rule is written
once and applied identically everywhere.
"""
import re
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from .exceptions import InvalidAmountError, ValidationError

CENTS = Decimal("0.01")
_PHONE = re.compile(r"^\+?\d{10,13}$")
_NIN = re.compile(r"^[A-Z0-9]{14}$")
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")
_LICENSE = re.compile(r"^[A-Z]{2,6}-\d{4,6}$")
BLOOD_GROUPS = frozenset({"A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"})
SEXES = frozenset({"M", "F"})


def to_money(value, field="amount", allow_zero=False) -> Decimal:
    """Convert to a 2-dp Decimal. Rejects bools, text, NaN/inf, negatives and (by default) zero."""
    if isinstance(value, bool):
        raise InvalidAmountError(f"{field} must be a number, not a boolean")
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise InvalidAmountError(f"{field} must be a number, got {value!r}") from None
    if not amount.is_finite():
        raise InvalidAmountError(f"{field} must be a finite number")
    amount = amount.quantize(CENTS, rounding=ROUND_HALF_UP)
    if amount < 0 or (amount == 0 and not allow_zero):
        raise InvalidAmountError(f"{field} must be greater than zero, got {amount}")
    return amount


def money(value) -> Decimal:
    """Round an already-trusted Decimal result to cents."""
    return Decimal(value).quantize(CENTS, rounding=ROUND_HALF_UP)


def require_text(value, field) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{field} cannot be empty")
    return " ".join(value.split())


def require_name(value, field="name") -> str:
    name = require_text(value, field)
    if any(ch.isdigit() for ch in name):
        raise ValidationError(f"{field} cannot contain digits: {name!r}")
    if len(name) < 2:
        raise ValidationError(f"{field} is too short: {name!r}")
    return name


def require_phone(value) -> str:
    phone = require_text(value, "phone").replace(" ", "")
    if not _PHONE.match(phone):
        raise ValidationError(f"invalid phone number: {value!r}")
    return phone


def require_email(value):
    if value is None:
        return None
    email = require_text(value, "email").lower()
    if not _EMAIL.match(email):
        raise ValidationError(f"invalid email address: {value!r}")
    return email


def require_national_id(value):
    if value is None:
        return None  # children and some foreigners have no NIN
    nin = require_text(value, "national ID").upper()
    if not _NIN.match(nin):
        raise ValidationError(f"national ID must be 14 letters/digits: {value!r}")
    return nin


def require_license(value) -> str:
    lic = require_text(value, "licence number").upper()
    if not _LICENSE.match(lic):
        raise ValidationError(f"licence number must look like 'UMDPC-12345': {value!r}")
    return lic


def require_date_of_birth(value, today=None) -> date:
    today = today or date.today()
    if not isinstance(value, date):
        raise ValidationError("date of birth must be a date")
    if value > today:
        raise ValidationError("date of birth cannot be in the future")
    if today.year - value.year > 130:
        raise ValidationError("date of birth is unrealistically old")
    return value


def require_choice(value, allowed, field):
    cleaned = require_text(value, field).upper()
    if cleaned not in allowed:
        raise ValidationError(f"{field} must be one of {sorted(allowed)}, got {value!r}")
    return cleaned


def require_positive_int(value, field, maximum=None) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValidationError(f"{field} must be a positive whole number, got {value!r}")
    if maximum is not None and value > maximum:
        raise ValidationError(f"{field} cannot exceed {maximum}, got {value}")
    return value


def require_fraction(value, field) -> Decimal:
    try:
        frac = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise ValidationError(f"{field} must be a number") from None
    if not (Decimal(0) <= frac <= Decimal(1)):
        raise ValidationError(f"{field} must be between 0 and 1, got {frac}")
    return frac
