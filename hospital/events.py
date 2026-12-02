"""Observer pattern: the hospital publishes events, listeners react.

The core classes never call SMS or email code directly. They publish an Event
and any number of listeners (audit log, SMS, email, ...) handle it. New
listeners can be added without changing a single line of the core.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from types import MappingProxyType


@dataclass(frozen=True)
class Event:
    name: str
    payload: MappingProxyType          # read-only dict
    timestamp: datetime = field(default_factory=datetime.now)


class EventListener(ABC):
    #: event names this listener cares about; None means "all events"
    INTERESTED_IN = None

    def handles(self, event) -> bool:
        return self.INTERESTED_IN is None or event.name in self.INTERESTED_IN

    @abstractmethod
    def notify(self, event):
        """React to an event."""


class EventBus:
    def __init__(self, clock=datetime.now):
        self.__listeners = []
        self.__clock = clock          # same clock as the hospital, so timestamps agree

    def subscribe(self, listener):
        if not isinstance(listener, EventListener):
            raise TypeError("listener must be an EventListener")
        self.__listeners.append(listener)
        return listener

    def publish(self, name, **payload):
        event = Event(name, MappingProxyType(dict(payload)), self.__clock())
        for listener in self.__listeners:
            if listener.handles(event):
                listener.notify(event)   # polymorphic call
        return event


class AuditLog(EventListener):
    """Keeps an append-only history of everything that happened."""

    def __init__(self):
        self.__entries = []

    def notify(self, event):
        self.__entries.append(event)

    @property
    def entries(self):
        return tuple(self.__entries)

    def lines(self):
        return [f"{e.timestamp:%d %b %H:%M} {e.name:<24} "
                + ", ".join(f"{k}={v}" for k, v in e.payload.items() if not k.endswith("_obj"))
                for e in self.__entries]


class NotificationChannel(EventListener):
    """Template for patient-facing channels. Subclasses decide the recipient
    address, message format and delivery; messages are kept in an outbox
    (simulating a real gateway)."""

    MESSAGES = {
        "appointment.booked": "Dear {patient}, your appointment with {doctor} is on {when}.",
        "appointment.cancelled": "Dear {patient}, your appointment on {when} was cancelled.",
        "prescription.dispensed": "Dear {patient}, your medicine is ready for collection.",
        "invoice.issued": "Dear {patient}, invoice {invoice} of UGX {due} is due.",
    }
    INTERESTED_IN = frozenset(MESSAGES)

    def __init__(self):
        self.__outbox = []

    @property
    def outbox(self):
        return tuple(self.__outbox)

    def notify(self, event):
        patient = event.payload.get("patient_obj")
        address = self._address_of(patient) if patient else None
        if not address:
            return  # patient has no contact for this channel
        text = self.MESSAGES[event.name].format(**event.payload)
        self.__outbox.append(self._format(address, text))

    @abstractmethod
    def _address_of(self, patient):
        """Return the recipient address, or None."""

    @abstractmethod
    def _format(self, address, text):
        """Build the message in this channel's format."""


class SmsNotifier(NotificationChannel):
    MAX_LENGTH = 160

    def _address_of(self, patient):
        return patient.phone

    def _format(self, address, text):
        return f"SMS to {address}: {text[:self.MAX_LENGTH]}"


class EmailNotifier(NotificationChannel):
    def _address_of(self, patient):
        return patient.email

    def _format(self, address, text):
        return f"EMAIL to {address} | Subject: Hospital notification | {text}"
