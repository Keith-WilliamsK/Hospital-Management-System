"""Exception hierarchy for the Hospital Management System.

Every business-rule violation raises a subclass of HospitalError, so a user
interface can catch them all in one place while programming bugs still crash.
"""


class HospitalError(Exception):
    """Base class for every business-rule error."""


class ValidationError(HospitalError):
    """Input data is invalid (empty name, bad phone, impossible date...)."""


class InvalidAmountError(ValidationError):
    """A money amount or quantity is zero, negative or not numeric."""


class InvalidStateTransitionError(HospitalError):
    """An object was asked to move to a state that is not allowed from its current one."""


class AuthorizationError(HospitalError):
    """A staff member tried to do something their role does not permit."""


class SchedulingConflictError(HospitalError):
    """An appointment clashes with another one or falls outside working hours."""


class CapacityError(HospitalError):
    """No bed is free, or the bed/ward cannot take this patient."""


class AllergyConflictError(HospitalError):
    """A prescription contains a drug the patient is allergic to."""


class InsufficientStockError(HospitalError):
    """The pharmacy does not hold enough unexpired stock."""


class OverpaymentError(HospitalError):
    """A payment is larger than the amount still owed."""


class DuplicateRecordError(HospitalError):
    """A record with the same unique identity already exists."""


class AuthenticationError(HospitalError):
    """Login failed: wrong username/password, locked or deactivated account, or an ended session."""
