"""A reusable finite-state-machine mixin.

Appointments, admissions, prescriptions and invoices all have a life-cycle.
Instead of re-writing "is this move legal?" four times, each class declares a
TRANSITIONS table and inherits the checking logic from this mixin.
"""
from datetime import datetime

from .exceptions import InvalidStateTransitionError


class StateMachineMixin:
    #: {current_state: {allowed next states}} - overridden by each class
    TRANSITIONS = {}

    def _init_state(self, initial, at=None):
        self.__state = initial
        self.__history = [(initial, at or datetime.now())]

    @property
    def state(self):
        return self.__state

    @property
    def state_history(self):
        """Read-only audit trail of (state, when) pairs."""
        return tuple(self.__history)

    def can_transition_to(self, new_state) -> bool:
        return new_state in self.TRANSITIONS.get(self.__state, ())

    def _transition_to(self, new_state, at=None):
        if not self.can_transition_to(new_state):
            raise InvalidStateTransitionError(
                f"{type(self).__name__} {self._state_label()}: cannot move from "
                f"{self.__state.value} to {new_state.value}")
        self.__state = new_state
        self.__history.append((new_state, at or datetime.now()))

    def _require_state(self, *allowed, action="do this"):
        if self.__state not in allowed:
            raise InvalidStateTransitionError(
                f"{type(self).__name__} {self._state_label()}: cannot {action} while "
                f"{self.__state.value}")

    def _state_label(self) -> str:
        """Identifier shown in error messages; classes override to show their ID."""
        return ""
