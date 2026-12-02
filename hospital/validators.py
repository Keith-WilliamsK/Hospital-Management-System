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
# Ugandan numbers: 07X/03X/04X followed by 7 digits, or the same without the 0 after +256 / 256.
_PHONE = re.compile(r"^(?:0|\+?256)[347]\d{8}$")
# Ugandan National Identification Number: CM (male) or CF (female) followed by 12 letters/digits.
_NIN = re.compile(r"^C[MF][A-Z0-9]{12}$")
# Letters (any alphabet) separated by single spaces, hyphens, apostrophes or full stops, e.g. "Dr. Ruth O'Neil-Nankya".
_NAME = re.compile(r"^[^\W\d_]+(?:[ .'\-]{1,2}[^\W\d_]+)*\.?$")
_WORDS = re.compile(r"^[^\W\d_]+(?:(?: ?[&/\-] ?| )[^\W\d_]+)*$")
MAX_NAME_LENGTH = 60
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")
_LICENSE = re.compile(r"^[A-Z]{2,6}-\d{4,6}$")
BLOOD_GROUPS = frozenset({"A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"})
SEXES = frozenset({"M", "F"})


def to_money(value, field="amount", allow_zero=False, minimum=None, maximum=None) -> Decimal:
    """Convert to a 2-dp Decimal. Rejects bools, text, NaN/inf, negatives, zero (by default)
    and, when given, values outside a realistic [minimum, maximum] range."""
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
    if minimum is not None and amount < Decimal(str(minimum)):
        raise InvalidAmountError(f"{field} of {amount:,.2f} is unrealistically low (minimum {Decimal(str(minimum)):,.2f})")
    if maximum is not None and amount > Decimal(str(maximum)):
        raise InvalidAmountError(f"{field} of {amount:,.2f} is unrealistically high (maximum {Decimal(str(maximum)):,.2f})")
    return amount


def money(value) -> Decimal:
    """Round an already-trusted Decimal result to cents."""
    return Decimal(value).quantize(CENTS, rounding=ROUND_HALF_UP)


def require_text(value, field) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{field} cannot be empty")
    return " ".join(value.split())


def require_name(value, field="name") -> str:
    """A person's name: letters only, words joined by spaces, hyphens, apostrophes or full stops."""
    name = require_text(value, field)
    if any(ch.isdigit() for ch in name):
        raise ValidationError(f"{field} cannot contain digits: {name!r}")
    if sum(ch.isalpha() for ch in name) < 2:
        raise ValidationError(f"{field} is too short: {name!r}")
    if len(name) > MAX_NAME_LENGTH:
        raise ValidationError(f"{field} is longer than {MAX_NAME_LENGTH} characters")
    if not _NAME.match(name):
        raise ValidationError(f"{field} may only contain letters, spaces, hyphens, apostrophes and full stops: {name!r}")
    return name


def require_words(value, field, max_length=60) -> str:
    """Short descriptive text such as a medical specialty: letters and spaces (plus & / -), no digits or symbols."""
    text = require_text(value, field)
    if len(text) > max_length or not _WORDS.match(text) or sum(ch.isalpha() for ch in text) < 2:
        raise ValidationError(f"{field} must be words made of letters (max {max_length} characters): {text!r}")
    return text


def require_phone(value) -> str:
    """A Ugandan phone number, e.g. 0772123456, +256772123456 or 256772123456 (spaces/dashes ignored)."""
    phone = require_text(value, "phone").replace(" ", "").replace("-", "")
    if not _PHONE.match(phone):
        raise ValidationError(f"invalid phone number {value!r}: use 07XXXXXXXX, 03XXXXXXXX, 04XXXXXXXX or +256XXXXXXXXX")
    if len(set(phone[-7:])) == 1:
        raise ValidationError(f"invalid phone number {value!r}: the number is not realistic")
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
        raise ValidationError(f"national ID must start with CM or CF followed by 12 letters/digits: {value!r}")
    return nin


def require_license(value) -> str:
    lic = require_text(value, "licence number").upper()
    if not _LICENSE.match(lic):
        raise ValidationError(f"licence number must look like 'UMDPC-12345': {value!r}")
    return lic


MAX_AGE = 120


def require_date_of_birth(value, today=None) -> date:
    today = today or date.today()
    if not isinstance(value, date):
        raise ValidationError("date of birth must be a date")
    if value > today:
        raise ValidationError("date of birth cannot be in the future")
    age = today.year - value.year - ((today.month, today.day) < (value.month, value.day))
    if age > MAX_AGE:
        raise ValidationError(f"date of birth gives an age of {age}, which is unrealistic (maximum {MAX_AGE})")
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
